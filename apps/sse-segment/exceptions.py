class EventProcessingError(Exception):
    """Raised when an event handler cannot complete processing."""


__all__ = ["EventProcessingError"]
