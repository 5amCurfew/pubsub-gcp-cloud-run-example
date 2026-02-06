from dataclasses import dataclass
from typing import Any, Dict, Optional


@dataclass
class EventContext:
    data: Dict[str, Any]
    user_guid: str
    user_id: str
    msg_type: str
    event_suffix: str
    analytics: Any
    recorded_at: Optional[str] = None
