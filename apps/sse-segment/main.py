import base64
import json
import logging
import traceback

from flask import Flask, request
from google.cloud import logging as cloudlogging

import segment.analytics as analytics

from event_context import EventContext
from event_handlers import determine_event_definition
from exceptions import EventProcessingError
from helpers import extract_user_id, get_segment_secrets, sink_to_bigquery

cloudlogging.Client().setup_logging(log_level=logging.INFO)
app = Flask(__name__)

#################################################################################
# Cloud Function Entry Point
#################################################################################
@app.post("/")
def run(request):
    """Triggered by a Pub/Sub message containing either a Signed Up, Account Update (Account Changes) or First Time Deposit event (Wallet Transactions)."""
    data = {}
    user_guid = None
    msg_type = "Unknown"
    error_sunk = False

    try:
        #################################################################################
        # Parse Pub/Sub Message
        #################################################################################
        envelope = request.get_json()
        message = envelope["message"]

        if "data" not in message:
            err_msg = "Missing data field in Pub/Sub message"
            logging.debug(err_msg)
            sink_to_bigquery("Input issue", message, err_msg)
            error_sunk = True
            raise ValueError(err_msg)

        data_raw = base64.b64decode(message["data"]).decode("utf-8")
        data = json.loads(data_raw)
        logging.info(f"Decoded data: {data}")


        #################################################################################
        analytics.write_key = get_segment_secrets("segment-python-server-source-write-key")

        #################################################################################
        # Determine User ID & Event Definition (Signed Up, Account Update, First Time Deposit)
        #################################################################################
        event_definition = determine_event_definition(data)
        msg_type = event_definition.msg_type

        try:
            user_guid = data.get(event_definition.guid_key)
            if not user_guid:
                raise ValueError(f"Missing user_guid in {msg_type} payload")

            user_id = extract_user_id(user_guid)
        except ValueError as exc:
            err_msg = str(exc)
            logging.debug(err_msg)
            sink_to_bigquery(user_guid, data, err_msg)
            error_sunk = True
            raise

        #################################################################################
        # Event Processing:Build Event Context & Call Event Handler
        #################################################################################
        event_context = EventContext(
            data=data,
            user_guid=user_guid,
            user_id=user_id,
            msg_type=msg_type,
            event_suffix=event_definition.event_suffix,
            analytics=analytics,
        )

        try:
            msg_properties = event_definition.handler(event_context)
        except EventProcessingError as exc:
            err_msg = f"{msg_type} handler failed for user {user_guid}: {exc}"
            logging.debug(err_msg)
            sink_to_bigquery(user_guid, data, err_msg)
            error_sunk = True
            raise

        analytics.flush()
    
        logging.info(f"Processed {user_id} {msg_type} successfully: {msg_properties}")

        return ("OK", 200)

    except Exception as exc:
        error_trace = traceback.format_exc()

        if not error_sunk:
            sink_to_bigquery(user_guid, data, error_trace)

        logging.error(
            f"Error processing {msg_type} event: {error_trace}",
        )

        return ("Processed with errors, logged", 200)