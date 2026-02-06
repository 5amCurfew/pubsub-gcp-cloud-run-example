import datetime
import logging
from typing import Any, Dict

from event_context import EventContext
from exceptions import EventProcessingError
from helpers import build_first_time_deposit_properties, fetch_profile_traits

DOMAIN_MAP = {
    "livescore_uk": "LiveScoreBetUK",
    "livescore_ie": "LiveScoreBetIE",
    "livescore_nigeria": "LiveScoreBetNG",
    "virginbet_za": "VirginBetSA",
    "virginbet_uk": "VirginBet",
}

#################################################################################
# Handle First Time Deposit Event
# 1. Map Domain
# 2. Build Properties
# 3. Fetch Profile Traits (PII in the case of FTD)
# 4. Send Track Call to Segment
#################################################################################
def handle_first_time_deposit(context: EventContext) -> Dict[str, Any]:

    try:
        context.data["domain"] = DOMAIN_MAP[context.data["domain"]]
    except KeyError as exc:
        logging.debug(f"Invalid domain in FTD payload: {context.data.get('domain')}")
        raise EventProcessingError(f"Invalid domain {context.data.get('domain')} on {context.user_guid}") from exc

    # FTD properties (no PII available in original payload)
    properties = build_first_time_deposit_properties(
        context.data, context.user_id, context.event_suffix
    )
    context.recorded_at = properties.get("created_date")
    
    traits = {}
    try:
        # PII traits fetched from Segment Profiles (Set by identify in Signed Up/Account Update events)
        traits = fetch_profile_traits(
            context.user_guid, 
            context.user_id, 
            context.data, 
            max_retries=5 # Increase the retry backoff for FTD in the case we receive the FTD event before the Account Create event (allow for up to 120s)
        )
    except Exception as exc:
        logging.debug(f"Failed to fetch profile traits for {context.user_id} on First Time Deposit event")

    properties["consent_ads"] = traits.get("consent", False)
    properties["first_name"] = traits.get("first_name")
    properties["last_name"] = traits.get("last_name")
    properties["email"] = traits.get("email")
    properties["postcode"] = traits.get("postcode")
    properties["date_of_birth"] = traits.get("date_of_birth")
    properties["mobile_number"] = traits.get("mobile_number")

    try:
        context.analytics.track(
            user_id=context.user_id,
            event=context.msg_type,
            properties=properties,
            timestamp=datetime.datetime.utcnow(),
        )
        logging.info(f"Segment track (First Time Deposit) sent successfully {context.user_id}")
    except Exception as exc:
        logging.debug(f"Segment track (First Time Deposit) call failed for {context.user_id}")
        raise EventProcessingError(f"Segment track failed for First Time Deposit {context.user_id}") from exc

    return properties
