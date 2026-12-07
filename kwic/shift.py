from typing import Callable
from .events import Words, Shift


class CircularShifter:
    def __init__(self, publish: Callable[[object], None]) -> None:
        self._publish = publish

    def on_words(self, event: Words) -> None:
        words = event.items
        for start in range(len(words)):
            self._publish(Shift(" ".join(words[start:] + words[:start])))
