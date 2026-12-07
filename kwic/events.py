from dataclasses import dataclass


@dataclass(frozen=True)
class RawLine:
    text: str


@dataclass(frozen=True)
class Words:
    items: tuple[str, ...]


@dataclass(frozen=True)
class Shift:
    text: str


@dataclass(frozen=True)
class InputComplete:
    pass


@dataclass(frozen=True)
class SortedLines:
    items: tuple[str, ...]
