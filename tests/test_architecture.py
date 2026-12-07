"""Executable checks for the repository architecture contract."""
import ast
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]


class ArchitectureTests(unittest.TestCase):
    def test_module_list_size_and_python310_syntax(self):
        expected = {"__init__", "__main__", "events", "bus", "input",
                    "normalize", "shift", "sort", "output", "app"}
        files = list((ROOT / "kwic").rglob("*.py"))
        self.assertEqual({p.stem for p in files}, expected)
        self.assertEqual(len(files), len(expected))
        for path in files:
            with self.subTest(path=path.name):
                text = path.read_text(encoding="utf-8")
                self.assertLessEqual(len(text.splitlines()), 200)
                ast.parse(text, feature_version=(3, 10))

    def test_dependency_direction_and_standard_library(self):
        stages = {"input", "normalize", "shift", "sort", "output"}
        for path in (ROOT / "kwic").glob("*.py"):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        self.assertIn(alias.name.split(".")[0], sys.stdlib_module_names)
                if isinstance(node, ast.ImportFrom):
                    if node.level:
                        allowed = {"events"} if path.stem in stages | {"bus"} else set()
                        if path.stem == "app":
                            allowed = stages | {"events", "bus"}
                        if path.stem == "__main__":
                            allowed = {"app"}
                        self.assertIn(node.module, allowed)
                    else:
                        self.assertIn(node.module.split(".")[0], sys.stdlib_module_names)

    def test_no_global_mutable_state_and_io_only_in_app(self):
        forbidden = {"open", "print", "input", "socket", "ArgumentParser",
                     "parse_args", "makefile", "bind", "listen", "accept"}
        for path in (ROOT / "kwic").glob("*.py"):
            tree = ast.parse(path.read_text(encoding="utf-8"))
            for node in tree.body:
                if isinstance(node, (ast.Assign, ast.AnnAssign)):
                    self.assertFalse(any(isinstance(item, (ast.List, ast.Dict, ast.Set, ast.Call))
                                         for item in ast.walk(node.value)))
                self.assertFalse(isinstance(node, (ast.Global, ast.Nonlocal)))
            for node in ast.walk(tree):
                self.assertFalse(isinstance(node, ast.Global))
                if path.stem != "app" and isinstance(node, ast.Call):
                    name = getattr(node.func, "id", getattr(node.func, "attr", ""))
                    self.assertNotIn(name, forbidden)
