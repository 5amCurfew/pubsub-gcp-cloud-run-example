import datetime
import logging
from typing import Any, Dict

from event_context import EventContext
from exceptions import EventProcessingError
from helpers import build_signed_up_properties, fetch_profile_traits

#################################################################################
# Handle Signed Up Event
# 1. Build Properties
# 2. Fetch Profile Traits (namely consent_ads in the case of Signed Up)
# 3. Send Identify & Track Calls to Segment
#################################################################################
def handle_signed_up(context: EventContext) -> Dict[str, Any]:

    # Signed Up properties contains PII except consent_ads
    properties = build_signed_up_properties(context.data, context.user_id, context.event_suffix)
    context.recorded_at = properties.get("created_date")
    
    traits = {}
    try:
        # consent_ads is fetched from Segment Profiles
        traits = fetch_profile_traits(
            context.user_guid, 
            context.user_id, 
            context.data
        )
    except Exception as exc:
        logging.debug(f"Failed to fetch profile traits for {context.user_id} on Signed Up event")
    
    timestamp = datetime.datetime.utcnow()

    try:
        context.analytics.identify(
            user_id=context.user_id,
            traits=properties,
            timestamp=timestamp,
        )

        logging.info(f"Segment identify (Signed Up) sent successfully {context.user_id}")

        properties["consent_ads"] = traits.get("consent", False)

        context.analytics.track(
            user_id=context.user_id,
            event=context.msg_type,
            properties=properties,
            timestamp=datetime.datetime.utcnow(),
        )

        logging.info(f"Segment track (Signed Up) sent successfully {context.user_id}")
    except Exception as exc:
        logging.debug(f"Segment identify/track (Signed Up) call failed for {context.user_id}")
        raise EventProcessingError(f"Segment calls failed for Signed Up {context.user_id}") from exc

    return properties
