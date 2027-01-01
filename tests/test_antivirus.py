"""Exercise fail-closed policies with ordinary text and simulated process results."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch

import antivirus
import spark


class AntivirusTests(unittest.TestCase):
    def check_command(self, verdict):
        out = io.StringIO()
        run = Mock(return_value=verdict)
        with patch.object(spark.sys, "argv", ["spark.py", "check-av"]), redirect_stdout(out), \
             patch.object(antivirus, "detect", return_value=("Fixture", None, run)), \
             patch.object(spark.direct, "response", side_effect=AssertionError("no transfers")), \
             patch.object(subprocess, "Popen", side_effect=AssertionError("no updater")):
            if verdict == "clean":
                spark.main()
            else:
                with self.assertRaises(SystemExit) as exit_code:
                    spark.main()
                self.assertEqual(exit_code.exception.code, 1)
        run.assert_called_once_with(None, Path(antivirus.__file__).resolve().with_name("catalog.json"))
        return json.loads(out.getvalue())

    def test_check_av_reports_only_scan_result(self):
        self.assertEqual(self.check_command("clean"), {"scanner": "Fixture", "scan_passed": True, "error": ""})

    def test_check_av_reports_missing_stale_threat_and_unknown(self):
        for reason, text in [("database", "cannot load"), ("stale", "outdated"),
                             ("threat", "threat"), ("error", "No clean result")]:
            with self.subTest(reason=reason):
                result = self.check_command(reason)
                self.assertFalse(result["scan_passed"])
                self.assertIn(text, result["error"])

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.file = Path(temp.name).resolve() / "book.zim.part"
        self.file.write_text("example", encoding="utf-8")

    def test_no_scanner_no_pass(self):
        with patch.object(antivirus.clamav, "detect", return_value=None), \
             patch.object(antivirus.defender, "detect", return_value=None):
            for platform in ["darwin", "linux", "win32"]:
                with patch.object(antivirus.sys, "platform", platform):
                    info = antivirus.info()
                    self.assertEqual(info["name"], "")
                    self.assertTrue(info["error"])
                    with self.assertRaises(antivirus.Blocked):
                        antivirus.preflight()

    def test_no_silent_fallback_if_defender_reports_a_threat(self):
        with patch.object(antivirus.sys, "platform", "win32"), \
             patch.object(antivirus.defender, "detect", return_value=Path("fixture")), \
             patch.object(antivirus.defender, "scan", return_value="threat"), \
             patch.object(antivirus.clamav, "detect") as other:
            with self.assertRaisesRegex(antivirus.Blocked, "threat"):
                antivirus.Guard().scan(self.file)
            other.assert_not_called()

    def test_uncertain_reports_never_pass(self):
        for result in [None, "", "unknown", 0, False, "skipped", "error",
                       subprocess.TimeoutExpired("fixture", 2), PermissionError("denied")]:
            run = Mock(side_effect=[result])
            with self.subTest(result=result), patch.object(antivirus, "detect", return_value=("Test", None, run)):
                guard = antivirus.Guard()
                with self.assertRaises(antivirus.Blocked):
                    guard.scan(self.file)
                self.assertFalse(guard.records)

    def test_changed_during_scan(self):
        def scan(_, path):
            path.write_bytes(b"changed file")
            return "clean"
        with patch.object(antivirus, "detect", return_value=("Test", None, scan)):
            with self.assertRaises(antivirus.Blocked):
                antivirus.Guard().scan(self.file)

    def test_quarantine_after_success(self):
        with patch.object(antivirus, "detect", return_value=("Test", None, lambda *a: "clean")):
            guard = antivirus.Guard()
            guard.scan(self.file)
            final = self.file.with_suffix("")
            self.file.rename(final)
            guard.promoted(self.file, final)
            guard.recheck()
            final.unlink()
            with self.assertRaises(antivirus.Blocked):
                guard.recheck()


if __name__ == "__main__":
    unittest.main()
