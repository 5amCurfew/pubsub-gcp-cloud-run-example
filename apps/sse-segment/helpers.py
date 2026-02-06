import datetime
import json
import logging
import os
import time
from typing import Any, Dict, Optional

import requests
from google.cloud import bigquery, secretmanager

from exceptions import EventProcessingError

PROJECT_ID = os.environ.get("PROJECT_ID")
SEGMENT_SPACE_ID = os.environ.get("SEGMENT_SPACE_ID")


#################################################################################
# Extract User ID from the user_guid field in the payload
#################################################################################
def extract_user_id(user_guid: str) -> str:
    """Derive the consistent Segment user id from the guid payload."""
    if not user_guid:
        raise ValueError("user_guid is required to derive user_id")
    parts = user_guid.split("/")
    if len(parts) != 2 or not parts[1]:
        raise ValueError(f"Unexpected user_guid format: {user_guid}")
    return parts[1]


#################################################################################
# Convert milliseconds to ISO 8601 datetime string
#################################################################################
def ms_to_datetime(ms: Optional[int], is_millis: bool = True) -> Optional[str]:
    if ms is None:
        return None
    ts = ms / 1000 if is_millis else ms
    return datetime.datetime.utcfromtimestamp(ts).isoformat(timespec="milliseconds") + "Z"


#################################################################################
# Segment Write-Key Secret
#################################################################################
def get_segment_secrets(secret_name: str) -> str:
    client = secretmanager.SecretManagerServiceClient()
    secret_path = f"projects/{PROJECT_ID}/secrets/{secret_name}/versions/latest"
    response = client.access_secret_version(name=secret_path)
    return response.payload.data.decode("utf-8")


#################################################################################
# BigQuery Sink Configuration
#################################################################################
def sink_to_bigquery(guid: Optional[str], data: Dict[str, Any], error_reason: str) -> None:
    client = bigquery.Client()
    table_id = f"{PROJECT_ID}.realtime_segment.ftd_segment_errors"

    rows_to_insert = [{
        "guid": guid if guid else "MISSING_GUID",
        "payload": json.dumps(data),
        "errorReason": error_reason,
        "timestamp": datetime.datetime.utcnow().isoformat()
    }]

    try:
        errors = client.insert_rows_json(table_id, rows_to_insert)
        if errors:
            logging.debug(f"Failed to insert into BigQuery: {errors}")
        else:
            logging.info(f"Successfully inserted failure for {guid} into BigQuery.")
    except Exception as exc:
        logging.exception(f"BigQuery insert failed: {exc}")


#################################################################################
# Fetch Profile Traits from Segment Profiles API
#################################################################################
def fetch_profile_traits(
    guid: str,
    user_id: str,
    data: Dict[str, Any],
    max_retries: Optional[int] = None,
) -> Dict[str, Any]:
    profile_token_secret = "segment-space-access-token"
    api_token = get_segment_secrets(profile_token_secret)

    url = (
        f"https://profiles.segment.com/v1/spaces/{SEGMENT_SPACE_ID}/collections/users/profiles/"
        f"user_id:{user_id}/traits?include=advertising_and_marketing_consent_bet_latest_value,"
        "all_consent_bet_latest_value,first_name,last_name,email,postcode,date_of_birth,mobile_number"
    )

    # Backoff retry defaults to 3 -> 9 -> 27 seconds unless overridden
    retries_allowed = max_retries if max_retries is not None else 4

    if retries_allowed <= 0:
        raise ValueError("max_retries must be greater than 0")

    wait_time = 3
    for attempt in range(1, retries_allowed + 1):
        try:
            resp = requests.get(url, auth=(api_token, ""))

            if resp.status_code == 404:
                if attempt == retries_allowed:
                    logging.warning(
                        f"User {user_id} not found after {retries_allowed} attempts. Sinking to BigQuery."
                    )
                    raise EventProcessingError(
                        f"Segment profile not found for user {user_id}"
                    )
                time.sleep(wait_time)
                wait_time *= 3
                continue

            resp.raise_for_status()
            profile = resp.json()
            traits = profile.get("traits", {})
            logging.info(f"Retrieved traits for user {user_id}: {traits}")

            consent_value = traits.get("advertising_and_marketing_consent_bet_latest_value")
            all_consent = traits.get("all_consent_bet_latest_value")
            consent = consent_value == "true" or all_consent in {"accept_all", "allow_all"}

            return {
                "consent": consent,
                "first_name": traits.get("first_name"),
                "last_name": traits.get("last_name"),
                "email": traits.get("email"),
                "postcode": traits.get("postcode"),
                "date_of_birth": traits.get("date_of_birth"),
                "mobile_number": traits.get("mobile_number"),
            }

        except Exception as exc:
            err_msg = f"Failed to query Segment Profiles for user {user_id}: {exc}"
            logging.debug(err_msg)
            raise EventProcessingError(err_msg) from exc

    raise EventProcessingError(f"Unable to retrieve Segment traits for user {user_id}") from exc
            

#################################################################################
# Pluck FTD Properties from original payload
#################################################################################
def build_first_time_deposit_properties(
    data: Dict[str, Any], user_id: str, event_suffix: str
) -> Dict[str, Any]:
    deposit_value = data.get("value")
    if deposit_value is not None:
        deposit_value = deposit_value / 100

    return {
        "event_id": f"{user_id}{event_suffix}",
        "domain": data.get("domain"),
        "event_source": data.get("eventSource"),
        "account_id": data.get("accountId"),
        "transaction_id": data.get("transactionId"),
        "deposit_value": deposit_value,
        "status": data.get("status"),
        "status_detail": data.get("statusDetail"),
        "transaction_remark": data.get("transactionRemark"),
        "created_date": ms_to_datetime(data.get("createdDate")),
        "updated_date": ms_to_datetime(data.get("updatedDate")),
    }

#################################################################################
# Pluck Signed Up & Account Update Properties from original payload
#################################################################################
def _build_user_event_properties(
    data: Dict[str, Any], user_id: str, event_suffix: str
) -> Dict[str, Any]:
    return {
        "event_id": f"{user_id}{event_suffix}",
        "domain": data.get("domainDwh") or data.get("domain"),
        "user_id": user_id,
        "user_guid": data.get("userGuid"),
        "email": data.get("email"),
        "mobile_number": data.get("phoneNumber"),
        "first_name": data.get("firstName"),
        "last_name": data.get("lastName"),
        "date_of_birth": data.get("dobStr"),
        "created_date": ms_to_datetime(data.get("creationTimestamp")),
        "processed_at": ms_to_datetime(data.get("processingTime")),
        "account_status": data.get("accountStatus"),
        "KYC_status": data.get("kycStatus"),
        "istest": data.get("isTest"),
        "is_account_open": data.get("isAccountOpen"),
        "is_kycverified": data.get("isKycVerified"),
        "acquisition_channel": data.get("acquisitionChannel"),
        "postcode": data.get("postCode"),
        "registration_date": ms_to_datetime(data.get("regDateLong"), is_millis=False),
    }


def build_signed_up_properties(data: Dict[str, Any], user_id: str, event_suffix: str) -> Dict[str, Any]:
    return _build_user_event_properties(data, user_id, event_suffix)

def build_account_update_properties(data: Dict[str, Any], user_id: str, event_suffix: str) -> Dict[str, Any]:
    return _build_user_event_properties(data, user_id, event_suffix)
