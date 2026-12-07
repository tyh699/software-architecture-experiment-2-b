from typing import Callable
from .events import Shift, InputComplete, SortedLines


class Alphabetizer:
    def __init__(self, publish: Callable[[object], None]) -> None:
        self._publish = publish
        self._shifts: list[str] = []

    def on_shift(self, event: Shift) -> None:
        self._shifts.append(event.text)

    def on_complete(self, event: InputComplete) -> None:
        self._publish(SortedLines(tuple(sorted(self._shifts, key=str.casefold))))
