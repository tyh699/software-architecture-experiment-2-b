from dataclasses import FrozenInstanceError
from io import StringIO
import unittest
from kwic.bus import EventBus
from kwic.events import RawLine, Words, Shift, InputComplete, SortedLines
from kwic.input import publish_input
from kwic.normalize import Normalizer
from kwic.shift import CircularShifter
from kwic.sort import Alphabetizer
from kwic.output import TextOutput
from kwic.app import run


class BusTests(unittest.TestCase):
    def test_order_snapshot_nested(self):
        bus, seen = EventBus(), []
        def first(event):
            seen.append("first")
            bus.subscribe(RawLine, lambda e: seen.append("late"))
            bus.publish(InputComplete())
        bus.subscribe(RawLine, first)
        bus.subscribe(RawLine, lambda e: seen.append("second"))
        bus.subscribe(InputComplete, lambda e: seen.append("nested"))
        bus.publish(RawLine("x"))
        self.assertEqual(seen, ["first", "nested", "second"])
        seen.clear()
        bus.publish(RawLine("x"))
        self.assertEqual(seen, ["first", "nested", "second", "late"])

    def test_exact_type_and_instance_isolation(self):
        bus, seen = EventBus(), []
        class Child(RawLine):
            pass
        bus.subscribe(RawLine, seen.append)
        bus.publish(Child("x"))
        EventBus().publish(RawLine("y"))
        self.assertEqual(seen, [])

    def test_exception_propagates(self):
        bus, seen = EventBus(), []
        def fail(event):
            raise RuntimeError("failure")
        bus.subscribe(RawLine, fail)
        bus.subscribe(RawLine, seen.append)
        with self.assertRaisesRegex(RuntimeError, "failure"):
            bus.publish(RawLine("x"))
        self.assertEqual(seen, [])


class StageTests(unittest.TestCase):
    def test_input_and_empty(self):
        seen = []
        publish_input(iter(["a", "b"]), seen.append)
        self.assertEqual(seen, [RawLine("a"), RawLine("b"), InputComplete()])
        seen.clear()
        publish_input([], seen.append)
        self.assertEqual(seen, [InputComplete()])

    def test_unicode_normalization_and_blank(self):
        seen = []
        normalizer = Normalizer(seen.append)
        normalizer.on_line(RawLine(" " + chr(9) + chr(8195) + chr(10)))
        normalizer.on_line(RawLine(" A" + chr(9) + "Straße 猫 B "))
        self.assertEqual(seen, [Words(("A", "Straße", "猫", "B"))])

    def test_single_shift_order_duplicates(self):
        seen = []
        shifter = CircularShifter(seen.append)
        for words in [("one",), ("a", "b", "c"), ("x", "x")]:
            shifter.on_words(Words(words))
        self.assertEqual(seen, [Shift(x) for x in
                         ["one", "a b c", "b c a", "c a b", "x x", "x x"]])

    def test_stable_casefold_and_completion(self):
        seen = []
        sorter = Alphabetizer(seen.append)
        for text in ["z", "Straße", "STRASSE", "strasse", "a"]:
            sorter.on_shift(Shift(text))
        self.assertEqual(seen, [])
        sorter.on_complete(InputComplete())
        self.assertEqual(seen, [SortedLines(("a", "Straße", "STRASSE", "strasse", "z"))])
        seen.clear()
        Alphabetizer(seen.append).on_complete(InputComplete())
        self.assertEqual(seen, [SortedLines(())])

    def test_frozen_events(self):
        for event in [RawLine("a"), Words(("a",)), Shift("a"),
                      InputComplete(), SortedLines(("a",))]:
            with self.assertRaises(FrozenInstanceError):
                event.extra = 1
        self.assertIsInstance(Words(("a",)).items, tuple)
        self.assertIsInstance(SortedLines(()).items, tuple)

    def test_reverse_sort_stability_duplicates_and_empty(self):
        seen = []
        sorter = Alphabetizer(seen.append, reverse=True)
        for text in ["a", "Straße", "STRASSE", "strasse", "z", "Straße"]:
            sorter.on_shift(Shift(text))
        self.assertEqual(seen, [])
        sorter.on_complete(InputComplete())
        self.assertEqual(seen, [SortedLines(
            ("z", "Straße", "STRASSE", "strasse", "Straße", "a"))])
        seen.clear()
        Alphabetizer(seen.append, reverse=True).on_complete(InputComplete())
        self.assertEqual(seen, [SortedLines(())])

    def test_run_reverse_and_default_isolation(self):
        lines = ["a A", "A a", "Straße", "STRASSE", "z", "x x"]
        descending, default, explicit = StringIO(), StringIO(), StringIO()
        run(lines, descending, reverse=True)
        run(lines, default)
        run(lines, explicit, reverse=False)
        self.assertEqual(descending.getvalue(), "\n".join(
            ["z", "x x", "x x", "Straße", "STRASSE", "a A", "A a", "A a", "a A", ""]))
        self.assertEqual(default.getvalue(), "\n".join(
            ["a A", "A a", "A a", "a A", "Straße", "STRASSE", "x x", "x x", "z", ""]))
        self.assertEqual(default.getvalue(), explicit.getvalue())

    def test_output(self):
        sink = StringIO()
        output = TextOutput(sink)
        output.on_sorted(SortedLines(()))
        self.assertEqual(sink.getvalue(), "")
        output.on_sorted(SortedLines(("a", "猫")))
        self.assertEqual(sink.getvalue(), "a" + chr(10) + "猫" + chr(10))

    def test_run_stability_and_isolation(self):
        first, second = StringIO(), StringIO()
        run(["a A", "A a"], first)
        run([], second)
        self.assertEqual(first.getvalue(), chr(10).join(["a A", "A a", "A a", "a A", ""]))
        self.assertEqual(second.getvalue(), "")
