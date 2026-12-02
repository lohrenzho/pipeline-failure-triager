"""Offline tests for triage.py. They never call the Claude API.

Run from the repo root:  python -m unittest discover tests
"""

import io
import os
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)

import triage  # noqa: E402

SAMPLES = os.path.join(ROOT, "samples")


class TrimLogTests(unittest.TestCase):
    def test_short_log_is_unchanged_except_colors(self):
        self.assertEqual(triage.trim_log("\x1b[31mError: boom\x1b[0m\nok"), "Error: boom\nok")

    def test_long_log_keeps_early_errors_and_the_tail(self):
        lines = [f"noise line {i}" for i in range(5000)]
        lines[100] = "Error: the early real failure"
        lines[-1] = "##[error]Process completed with exit code 1."
        trimmed = triage.trim_log("\n".join(lines), max_chars=5000)

        self.assertLessEqual(len(trimmed), 5600)  # budget plus trim markers
        self.assertIn("Error: the early real failure", trimmed)
        self.assertIn("exit code 1", trimmed)
        self.assertIn("lines trimmed", trimmed)


class RedactTests(unittest.TestCase):
    def test_masks_secret_looking_values(self):
        text = "password=hunter2\nAuthorization: Bearer abc.def\nkey sk-ant-api03-XYZ\nAccountKey=Zm9v"
        out = triage.redact(text)
        for secret in ("hunter2", "abc.def", "sk-ant-api03-XYZ", "Zm9v"):
            self.assertNotIn(secret, out)

    def test_leaves_normal_lines_alone(self):
        line = "error CS0246: The type or namespace name 'IDistributedCache' could not be found"
        self.assertEqual(triage.redact(line), line)


class CommandLineTests(unittest.TestCase):
    def test_defaults(self):
        args = triage.parse_args([])
        self.assertEqual(args.log, "-")
        self.assertEqual(args.model, triage.DEFAULT_MODEL)
        self.assertFalse(args.dry_run)

    def test_dry_run_on_each_sample(self):
        for name in sorted(os.listdir(SAMPLES)):
            with self.subTest(sample=name):
                out, err = io.StringIO(), io.StringIO()
                with redirect_stdout(out), redirect_stderr(err):
                    code = triage.main([os.path.join(SAMPLES, name), "--dry-run"])
                self.assertEqual(code, 0)
                self.assertIn("error", out.getvalue().lower())
                self.assertIn("[dry run]", err.getvalue())

    def test_missing_api_key_gives_a_clear_message(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            with self.assertRaises(SystemExit) as ctx:
                triage.triage("some log")
        self.assertIn("ANTHROPIC_API_KEY", str(ctx.exception))

    def test_empty_log_is_rejected(self):
        with mock.patch("sys.stdin", io.StringIO("   \n")), redirect_stderr(io.StringIO()):
            self.assertEqual(triage.main([]), 1)


if __name__ == "__main__":
    unittest.main()
