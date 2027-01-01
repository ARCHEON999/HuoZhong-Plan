"""Synthetic clamscan reports and harmless byte patterns. Never launch a scanner."""
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch, Mock

import clamav as av


def report(path, read="1.00 MiB", scanned="1.00 MiB"):
    return f"""{path}: OK

----------- SCAN SUMMARY -----------
Known viruses: 999999
Engine version: 1.4.3
Scanned directories: 0
Scanned files: 1
Infected files: 0
Data scanned: {scanned}
Data read: {read} (ratio 1.00:1)
Time: 1.200 sec (0 m 1 s)
Start Date: 2026:01:01 10:00:00
End Date:   2026:01:01 10:00:01
""".encode()


class ClamTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parent)
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        self.file = self.folder / "书.zim.part"
        self.file.write_bytes(bytes(range(96)))
        self.exe = self.folder / "clamscan"

    def test_untrusted_scanner(self):
        with patch.object(av, "_locations", return_value=()), patch.object(av.subprocess, "Popen") as run:
            self.assertIsNone(av.detect())
            self.assertEqual(av.scan(self.exe, self.file), "error")
            self.assertEqual(av.scan(Path("clamscan"), self.file), "error")
            run.assert_not_called()

    def test_reports(self):
        self.assertEqual(av._verdict(0, report(self.file), self.file, av._MIB), "clean")
        for archive in ("lib.whl.part", "llama.tar.gz.part"):
            path = self.folder / archive
            out = report(path, "2.50 MB", "8.09 MB")
            self.assertEqual(av._verdict(0, out, path, 5 * av._MIB // 2), "clean")
        out = report(self.file)
        bad = [b"", b"stdin: OK", b"skipped\n" + out, out + b"WARNING: inaccessible",
               out.replace(b"files: 1", b"files: 0"), out.replace(b"files: 0", b"files: 1"),
               out.replace(b"Known viruses: 999999", b"Known viruses: 0"),
               out.replace(b"1.00 MiB", b"0.00 MB"), out.replace(b"1.00 MiB", b"0.50 MiB"),
               out.replace(b"Data read", b"Skipped"), out.replace(b": OK", b": ERROR"),
               out + b"LibClamAV Error: file skipped", out.replace(b"Data scanned: 1.00 MiB", b"Data scanned: 0 B")]
        for item in bad:
            self.assertEqual(av._verdict(0, item, self.file, av._MIB), "error")
        self.assertEqual(av._verdict(2, out, self.file, av._MIB), "error")
        self.assertEqual(av._verdict(1, b"test: Example.Alert FOUND", self.file, 3), "threat")
        for issue in [b"Heuristics.Limits.Exceeded.MaxFileSize", b"Heuristics.Encrypted.Zip"]:
            self.assertEqual(av._verdict(1, b"test: " + issue + b" FOUND", self.file, 3), "error")

    def test_legacy_rounding_does_not_override_missing_proof(self):
        rounded = report(self.file, "0.00 MB", "0.00 MB")
        self.assertEqual(av._verdict(0, rounded, self.file, 4096), "clean")
        for size in (0, 5243, 3 * av._MIB):
            self.assertEqual(av._verdict(0, rounded, self.file, size), "error")
        for out in (rounded.splitlines()[0], rounded.replace(b"Time:", b"Other:"),
                    rounded.replace(b"0.00 MB", b"0 B"), rounded + b"SKIPPED"):
            self.assertEqual(av._verdict(0, out, self.file, 4096), "error")

    def test_all_window_bytes_and_overlap(self):
        for suffix in ("zim.part", "gguf.part", "zim", "gguf"):
            with self.subTest(suffix=suffix):
                path = self.folder / ("large." + suffix)
                path.write_bytes(self.file.read_bytes())
                blocks = []

                def check(exe, chunk, folder, checkpoint):
                    self.assertEqual(chunk.parent, folder)
                    self.assertEqual(folder.parent, self.folder)
                    blocks.append(chunk.read_bytes())
                    return "clean"

                with patch.object(av, "detect", return_value=self.exe), \
                     patch.multiple(av, _WHOLE=48, _WINDOW=36, _OVERLAP=8, _IO_SIZE=7), \
                     patch.object(av, "_run", side_effect=check):
                    self.assertEqual(av.scan(self.exe, path), "clean")
                self.assertEqual(blocks, [bytes(range(36)), bytes(range(28, 64)),
                                          bytes(range(56, 92)), bytes(range(84, 96))])
                self.assertFalse(list(self.folder.glob(".spark-av-*")))

    def test_error_threat_and_changed_source(self):
        with patch.object(av, "detect", return_value=self.exe), \
             patch.multiple(av, _WHOLE=48, _WINDOW=36, _OVERLAP=8):
            for code in ("threat", "error"):
                with patch.object(av, "_run", side_effect=["clean", code]) as run:
                    self.assertEqual(av.scan(self.exe, self.file), code)
                    self.assertEqual(run.call_count, 2)
            other = self.folder / "archive.whl.part"
            other.write_bytes(bytes(96))
            self.assertEqual(av.scan(self.exe, other), "error")
            with patch.object(av, "_run", side_effect=lambda *args: self.file.write_bytes(b"x") and "clean"):
                with self.assertRaises(OSError):
                    av.scan(self.exe, self.file)
            self.assertFalse(list(self.folder.glob(".spark-av-*")))

    def test_cancelled_process_and_scratch_cleanup(self):
        class Cancelled(Exception):
            pass

        proc = Mock()
        proc.poll.return_value = None
        with patch.object(av, "detect", return_value=self.exe), \
             patch.object(av.subprocess, "Popen") as start:
            start.return_value.__enter__.return_value = proc
            with self.assertRaises(Cancelled):
                av.scan(self.exe, self.file, checkpoint=Mock(side_effect=[None, Cancelled()]))
            proc.kill.assert_called_once()
            proc.communicate.assert_called_once()
            self.assertFalse(list(self.folder.glob(".spark-av-*")))

    def test_command_flags_and_complete_output(self):
        proc = Mock()
        proc.poll.return_value = proc.returncode = 0
        proc.communicate.side_effect = [subprocess.TimeoutExpired([], 0.5),
                                        (report(self.file, "96 B", "96 B"), None)]
        with patch.object(av, "detect", return_value=self.exe), \
             patch.object(av.subprocess, "Popen") as start:
            start.return_value.__enter__.return_value = proc
            self.assertEqual(av.scan(self.exe, self.file), "clean")
            args = start.call_args.args[0]
            self.assertIn("--alert-exceeds-max=yes", args)
            self.assertIn("--alert-encrypted=yes", args)
            self.assertEqual(args[-1], str(self.file))
            self.assertEqual(args[0], str(self.exe))
            proc.kill.assert_not_called()

    def test_missing_and_outdated_definitions_are_distinct_failures(self):
        for code, output, result in [
            (2, b"LibClamAV Error: cl_load: No such file or directory", "database"),
            (0, b"LibClamAV Warning: The virus database is older than 7 days!\n" +
             report(self.file, "96 B", "96 B"), "stale")
        ]:
            proc = Mock()
            proc.poll.return_value = proc.returncode = code
            proc.communicate.return_value = (output, None)
            with patch.object(av, "detect", return_value=self.exe), \
                 patch.object(av.subprocess, "Popen") as start:
                start.return_value.__enter__.return_value = proc
                self.assertEqual(av.scan(self.exe, self.file), result)

    def test_symlink_and_empty_file_refused(self):
        with patch.object(av, "detect", return_value=self.exe), patch.object(av, "_run") as run:
            self.file.write_bytes(b"")
            with self.assertRaises(OSError):
                av.scan(self.exe, self.file)
            link = self.folder / "linked"
            try:
                link.symlink_to(self.file)
            except OSError:
                self.skipTest("No symlink permission")
            with self.assertRaises(OSError):
                av.scan(self.exe, link)
            run.assert_not_called()


if __name__ == "__main__":
    unittest.main()
