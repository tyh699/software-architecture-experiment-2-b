from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import socket
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

ROOT = Path(__file__).resolve().parents[1]


class CliTests(unittest.TestCase):
    def cli(self, *args):
        return subprocess.run([sys.executable, "-m", "kwic", *map(str, args)],
                              cwd=ROOT, capture_output=True, timeout=10)

    def test_file_bytes_and_empty_variants(self):
        cases = [
            (b"", b""),
            (bytes.fromhex("efbbbf"), b""),
            ((" " + chr(9) + chr(13) + chr(10) + " ").encode(), b""),
            ((chr(65279) + "猫").encode(), ("猫" + chr(10)).encode()),
            ((chr(65279) + "a A" + chr(13) + chr(10) + "A a").encode(),
             (chr(10).join(["a A", "A a", "A a", "a A", ""])).encode()),
        ]
        with TemporaryDirectory() as directory:
            source, output = Path(directory) / "in.txt", Path(directory) / "out.txt"
            for payload, expected in cases:
                with self.subTest(payload=payload):
                    source.write_bytes(payload)
                    output.write_bytes(b"stale output")
                    result = self.cli("--input", source, "--output", output)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertEqual(output.read_bytes(), expected)

    def socket_result(self, payload, output, close_write, *, reverse=False):
        process = subprocess.Popen(
            [sys.executable, "-m", "kwic", "--listen", "127.0.0.1", "0",
             "--output", str(output), *(["--reverse"] if reverse else [])],
            cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        try:
            with ThreadPoolExecutor(max_workers=1) as executor:
                ready = executor.submit(process.stderr.readline)
                try:
                    line = ready.result(timeout=10)
                except TimeoutError:
                    process.kill()
                    raise
            self.assertTrue(line.startswith(b"LISTENING "), line)
            port = int(line.split()[-1])
            with socket.create_connection(("127.0.0.1", port), timeout=5) as client:
                # Split BOM/multibyte data across writes; stream decoding must cope.
                for index in range(0, len(payload), 2):
                    client.sendall(payload[index:index + 2])
                if close_write:
                    self.assertIsNone(process.poll(), "server must wait for EOF")
                    client.shutdown(socket.SHUT_WR)
                    self.assertEqual(client.recv(1), b"")
            stdout, stderr = process.communicate(timeout=10)
            self.assertEqual(process.returncode, 0, stderr)
            self.assertEqual(stdout, b"")
            return output.read_bytes()
        finally:
            if process.poll() is None:
                process.kill()
            process.communicate()

    def test_multiline_socket_matches_file_and_expected(self):
        payload = (chr(65279) + chr(10) + "Straße" + chr(13) + chr(10) +
                   "STRASSE" + chr(10) + "x x" + chr(10) + "猫").encode()
        expected = (chr(10).join(["Straße", "STRASSE", "x x", "x x", "猫", ""])).encode()
        with TemporaryDirectory() as directory:
            source, file_out = Path(directory) / "in", Path(directory) / "file-out"
            source.write_bytes(payload)
            result = self.cli("--input", source, "--output", file_out)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(file_out.read_bytes(), expected)
            for close_write in [True, False]:
                with self.subTest(close_write=close_write):
                    actual = self.socket_result(payload, Path(directory) / "socket-out", close_write)
                    self.assertEqual(actual, expected)

    def test_empty_socket(self):
        with TemporaryDirectory() as directory:
            self.assertEqual(self.socket_result(b"", Path(directory) / "out", True), b"")

    def test_reverse_file_socket_and_default_bytes(self):
        payload = ("\ufeffa\u2003A\r\nA a\nStraße\nSTRASSE\nx x\nz").encode()
        ascending = "\n".join([
            "a A", "A a", "A a", "a A", "Straße", "STRASSE", "x x", "x x", "z", ""]).encode()
        descending = "\n".join([
            "z", "x x", "x x", "Straße", "STRASSE", "a A", "A a", "A a", "a A", ""]).encode()
        cases = [(payload, False, ascending), (payload, True, descending)]
        for empty in [b"", b"\xef\xbb\xbf", "\ufeff \t\r\n\u2003".encode()]:
            cases.append((empty, True, b""))
        with TemporaryDirectory() as directory:
            source, output = Path(directory) / "in", Path(directory) / "out"
            for data, reverse, expected in cases:
                with self.subTest(data=data, reverse=reverse):
                    source.write_bytes(data)
                    output.write_bytes(b"stale output")
                    flags = ["--reverse"] if reverse else []
                    result = self.cli("--input", source, "--output", output, *flags)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    self.assertEqual(output.read_bytes(), expected)
                    for close_write in [True, False]:
                        with self.subTest(close_write=close_write):
                            actual = self.socket_result(data, output, close_write, reverse=reverse)
                            self.assertEqual(actual, expected)

    def test_cli_errors(self):
        for args in [[], ["--input", "x", "--listen", "127.0.0.1", "1", "--output", "x"],
                     ["--listen", "127.0.0.1", "bad", "--output", "x"],
                     ["--listen", "127.0.0.1", "65536", "--output", "x"]]:
            with self.subTest(args=args):
                self.assertEqual(self.cli(*args).returncode, 2)
        with TemporaryDirectory() as directory:
            source, output = Path(directory) / "in", Path(directory) / "out"
            self.assertEqual(self.cli("--input", source, "--output", output).returncode, 1)
            source.write_bytes(bytes([255]))
            result = self.cli("--input", source, "--output", output)
            self.assertEqual(result.returncode, 1)
            self.assertIn(b"kwic:", result.stderr)
