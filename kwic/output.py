from typing import TextIO
from .events import SortedLines


class TextOutput:
    def __init__(self, sink: TextIO) -> None:
        self._sink = sink

    def on_sorted(self, event: SortedLines) -> None:
        for line in event.items:
            self._sink.write(line + chr(10))
