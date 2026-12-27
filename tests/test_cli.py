import subprocess
import sys
import unittest
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent


def run_cli(*args):
    return subprocess.run(
        [sys.executable, "-m", "cronlens", *args],
        capture_output=True,
        text=True,
        cwd=PROJECT_ROOT,
    )


class TestCli(unittest.TestCase):
    def test_default_output_both_languages(self):
        result = run_cli(
            "*/15 9-17 * * 1-5", "--from", "2026-12-26T10:00:00"
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("每周一至周五", result.stdout)
        self.assertIn("Monday through Friday", result.stdout)
        self.assertIn("2026-12-28 09:00", result.stdout)

    def test_next_and_lang_options(self):
        result = run_cli(
            "30 9 * * 1-5",
            "--from", "2026-12-26T10:00:00",
            "--next", "2",
            "--lang", "en",
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Every Monday through Friday at 09:30", result.stdout)
        self.assertNotIn("中文:", result.stdout)
        self.assertIn("2026-12-28 09:30", result.stdout)
        self.assertIn("2026-12-29 09:30", result.stdout)
        self.assertNotIn("2026-12-30", result.stdout)

    def test_lang_zh(self):
        result = run_cli("0 9 * * *", "--lang", "zh",
                         "--from", "2026-12-26T10:00:00")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("每天 09:00", result.stdout)
        self.assertNotIn("English:", result.stdout)

    def test_validate_valid(self):
        result = run_cli("@daily", "--validate")
        self.assertEqual(result.returncode, 0)
        self.assertIn("valid", result.stdout)

    def test_validate_invalid_exit_code(self):
        result = run_cli("61 * * * *", "--validate")
        self.assertEqual(result.returncode, 1)
        self.assertIn("invalid", result.stdout)

    def test_invalid_expression_errors(self):
        result = run_cli("not a cron")
        self.assertEqual(result.returncode, 1)
        self.assertIn("error", result.stderr)

    def test_impossible_expression_still_described(self):
        result = run_cli(
            "0 0 30 2 *", "--from", "2026-01-01T00:00:00"
        )
        self.assertEqual(result.returncode, 1)
        self.assertIn("2 月 30 日", result.stdout)
        self.assertIn("error", result.stderr)

    def test_version(self):
        result = run_cli("--version")
        self.assertEqual(result.returncode, 0)
        self.assertIn("cronlens", result.stdout)

    def test_bad_from_time(self):
        result = run_cli("0 9 * * *", "--from", "yesterday-ish")
        self.assertEqual(result.returncode, 1)
        self.assertIn("--from", result.stderr)


if __name__ == "__main__":
    unittest.main()
