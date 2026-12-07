from typing import Callable, Iterable
from .events import RawLine, InputComplete


def publish_input(lines: Iterable[str], publish: Callable[[object], None]) -> None:
    for line in lines:
        publish(RawLine(line))
    publish(InputComplete())
