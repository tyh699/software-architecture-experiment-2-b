from typing import Callable
from .events import RawLine, Words


class Normalizer:
    def __init__(self, publish: Callable[[object], None]) -> None:
        self._publish = publish

    def on_line(self, event: RawLine) -> None:
        words = tuple(event.text.split())
        if words:
            self._publish(Words(words))
