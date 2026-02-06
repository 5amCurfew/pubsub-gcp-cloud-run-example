from dataclasses import dataclass
from typing import Any, Callable, Dict

from event_context import EventContext

from .account_update import handle_account_update
from .first_time_deposit import handle_first_time_deposit
from .signed_up import handle_signed_up

@dataclass(frozen=True)
class EventDefinition:
    msg_type: str
    guid_key: str
    event_suffix: str
    handler: Callable[[EventContext], Dict[str, Any]]

EVENT_DEFINITIONS = {
    "First Time Deposit Kafka": EventDefinition(
        msg_type="First Time Deposit Kafka",
        guid_key="playerGuid",
        event_suffix="FTD",
        handler=handle_first_time_deposit,
    ),
    "Signed Up Kafka": EventDefinition(
        msg_type="Signed Up Kafka",
        guid_key="userGuid",
        event_suffix="REG",
        handler=handle_signed_up,
    ),
    "Account Update Kafka": EventDefinition(
        msg_type="Account Update Kafka",
        guid_key="userGuid",
        event_suffix="AU",
        handler=handle_account_update,
    ),
}


def determine_event_definition(data: Dict[str, Any]) -> EventDefinition:
    if data.get("dataType") == "WALLET_TRANSACTIONS":
        return EVENT_DEFINITIONS["First Time Deposit Kafka"]

    event_name = "Signed Up Kafka" if data.get("eventType") == "CREATE" else "Account Update Kafka"
    return EVENT_DEFINITIONS[event_name]
