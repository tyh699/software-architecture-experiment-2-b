"""Composition root and owner of file and socket resources."""
import argparse
from contextlib import ExitStack
import socket
import sys
from typing import Iterable, TextIO
from .bus import EventBus
from .events import RawLine, Words, Shift, InputComplete, SortedLines
from .input import publish_input
from .normalize import Normalizer
from .shift import CircularShifter
from .sort import Alphabetizer
from .output import TextOutput


def run(lines: Iterable[str], sink: TextIO, *, reverse: bool = False) -> None:
    bus = EventBus()
    normalizer = Normalizer(bus.publish)
    shifter = CircularShifter(bus.publish)
    alphabetizer = Alphabetizer(bus.publish, reverse=reverse)
    output = TextOutput(sink)
    bus.subscribe(RawLine, normalizer.on_line)
    bus.subscribe(Words, shifter.on_words)
    bus.subscribe(Shift, alphabetizer.on_shift)
    bus.subscribe(InputComplete, alphabetizer.on_complete)
    bus.subscribe(SortedLines, output.on_sorted)
    publish_input(lines, bus.publish)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Event-driven UTF-8 KWIC")
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument("--input", metavar="PATH")
    source.add_argument("--listen", nargs=2, metavar=("HOST", "PORT"))
    parser.add_argument("--output", required=True, metavar="PATH")
    parser.add_argument("--reverse", action="store_true",
                        help="sort by str.casefold in descending order, preserving ties")
    args = parser.parse_args(argv)
    if args.listen:
        try:
            port = int(args.listen[1])
            if not 0 <= port <= 65535:
                raise ValueError
        except ValueError:
            parser.error("PORT must be an integer between 0 and 65535")
    try:
        with ExitStack() as resources:
            if args.input:
                lines = resources.enter_context(
                    open(args.input, encoding="utf-8-sig", newline=None))
            else:
                server = resources.enter_context(socket.socket(socket.AF_INET, socket.SOCK_STREAM))
                server.bind((args.listen[0], port))
                server.listen(1)
                host, bound_port = server.getsockname()
                print(f"LISTENING {host} {bound_port}", file=sys.stderr, flush=True)
                connection, _ = server.accept()
                resources.enter_context(connection)
                lines = resources.enter_context(
                    connection.makefile("r", encoding="utf-8-sig", newline=None))
            sink = resources.enter_context(
                open(args.output, "w", encoding="utf-8", newline=chr(10)))
            run(lines, sink, reverse=args.reverse)
        return 0
    except (OSError, UnicodeError) as error:
        print(f"kwic: {error}", file=sys.stderr)
        return 1
