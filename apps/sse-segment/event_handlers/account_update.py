import datetime
import logging
from typing import Any, Dict

from event_context import EventContext
from exceptions import EventProcessingError
from helpers import build_account_update_properties

#################################################################################
# Handle Account Update Event
# Trigger by pushed Account Update messages https://console.cloud.google.com/cloudpubsub/subscription/detail/kafka-user-info-push?project=<PROJECT_ID>
# See https://github.com/livescore-data/martech-kafka/blob/master/src/infrastructure/pubsub.tf#L14
# 1. Build Properties
# 2. Send Identify Call to Segment
#################################################################################
def handle_account_update(context: EventContext) -> Dict[str, Any]:
    properties = build_account_update_properties(
        context.data, context.user_id, context.event_suffix
    )
    context.recorded_at = properties.get("created_date")
    try:
        context.analytics.identify(
            user_id=context.user_id,
            traits=properties,
            timestamp=datetime.datetime.utcnow(),
        )
        logging.info(f"Segment identify (Account Update) sent successfully {context.user_id}")
    except Exception as exc:
        logging.debug(f"Segment identify (Account Update) call failed for {context.user_id}.")
        raise EventProcessingError(f"Segment identify failed for Account Update {context.user_id}") from exc

    return properties
