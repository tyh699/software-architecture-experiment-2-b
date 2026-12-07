"""Synchronous exact-type dispatch with a snapshot per publication."""
from typing import Callable


class EventBus:
    def __init__(self) -> None:
        self._subscribers: dict[type, list[Callable[[object], None]]] = {}

    def subscribe(self, event_type: type, handler: Callable[[object], None]) -> None:
        self._subscribers.setdefault(event_type, []).append(handler)

    def publish(self, event: object) -> None:
        for handler in tuple(self._subscribers.get(type(event), ())):
            handler(event)
