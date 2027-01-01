"""Synthetic Defender transcripts only. Never invoke a scanner or use threat files."""
from contextlib import ExitStack
from pathlib import Path, PureWindowsPath
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

import defender


class DefenderTests(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        self.root = Path(stack.enter_context(tempfile.TemporaryDirectory())).resolve()
        self.exe = self.root / "Windows Defender" / "MpCmdRun.exe"
        self.file = self.root / "测试文档 [1]+.txt"
        self.file.write_bytes(b"ordinary local test text")
        self.run = stack.enter_context(patch.object(subprocess, "run"))
        self.en = f"Scan starting...\r\nScan finished.\r\nScanning {self.file} found no threats.\r\n"
        self.zh = f"正在启动扫描...\r\n扫描已完成。\r\n正在扫描 {self.file}，未发现任何威胁。\r\n"

    def simulate(self, stdout, code=0, stderr=b"", encoding="utf-8"):
        self.run.return_value = subprocess.CompletedProcess([], code, stdout.encode(encoding), stderr)
        with patch.object(defender, "detect", return_value=self.exe):
            return defender.scan(self.exe, self.file)

    def test_official_locations_only(self):
        for folder in (r"C:\Program Files\Windows Defender",
                       r"D:\ProgramData\Microsoft\Windows Defender\Platform\4.18.25020.1009-0"):
            self.assertEqual(defender._companion(f'"{folder}\\MsMpEng.exe"'),
                             PureWindowsPath(folder) / "MpCmdRun.exe")
        for image in (r"MsMpEng.exe", r"%ProgramFiles%\Windows Defender\MsMpEng.exe",
                      r"C:\Downloads\Windows Defender\MsMpEng.exe",
                      r"C:\ProgramData\Microsoft\Windows Defender\Platform\..\MsMpEng.exe",
                      r"\\server\share\Program Files\Windows Defender\MsMpEng.exe",
                      r"C:\Program Files\Windows Defender\MsMpEng.exe -anything"):
            self.assertIsNone(defender._companion(image))
        self.run.assert_not_called()

    def test_no_disabled_or_unavailable_service(self):
        registry = Mock()
        registry.OpenKey.return_value = Mock()
        registry.OpenKey.return_value.__enter__ = Mock(return_value=object())
        registry.OpenKey.return_value.__exit__ = Mock(return_value=False)
        with patch.dict(sys.modules, {"winreg": registry}), patch.object(sys, "platform", "win32"), \
             patch.object(defender, "_running", return_value=False):
            registry.QueryValueEx.return_value = (4, 4)
            self.assertIsNone(defender.detect())
            registry.QueryValueEx.side_effect = [(2, 4), (r"C:\Program Files\Windows Defender\MsMpEng.exe", 1)]
            self.assertIsNone(defender.detect())
            registry.OpenKey.side_effect = PermissionError
            self.assertIsNone(defender.detect())
        self.run.assert_not_called()

    def test_exact_file_and_read_only_custom_scan(self):
        self.assertEqual(self.simulate(self.en), "clean")
        args, options = self.run.call_args
        self.assertEqual(args[0], [str(self.exe), "-Scan", "-ScanType", "3", "-File",
                                   str(self.file), "-DisableRemediation"])
        self.assertIs(options["shell"], False)
        self.assertEqual(options["cwd"], str(self.exe.parent))
        self.assertEqual(options["env"]["PATH"], str(self.exe.parent))
        self.assertGreater(options["timeout"], 0)

    def test_utf16_chinese_and_empty_file_still_require_confirmation(self):
        self.file.write_bytes(b"")
        self.assertEqual(self.simulate(self.zh, encoding="utf-16-le"), "clean")
        self.assertEqual(self.simulate(self.zh, encoding="utf-16"), "clean")
        self.assertEqual(self.simulate("文件为空，已跳过扫描。"), "error")
        self.assertEqual(self.run.call_count, 3)

    def test_no_inference_from_return_code_or_partial_transcript(self):
        for output in ("", "Scan finished.", self.en.replace(str(self.file), "other.txt"),
                       self.en + "Skipped: access denied", "Successful remediation",
                       self.zh + "已隔离", self.zh.replace("未发现任何威胁", "未完成扫描"),
                       "防病毒引擎已经禁用", "扫描已跳过", "扫描已完成。已处理威胁。",
                       "Überprüfung beendet.", "未发现任何威胁。"):
            with self.subTest(output=output):
                self.assertEqual(self.simulate(output), "error")
        for code in (2, 5, -1, 0x80070005):
            self.assertEqual(self.simulate(self.zh, code), "error")
        self.assertEqual(self.simulate(self.en, stderr=b"access denied"), "error")
        self.assertEqual(self.simulate("扫描失败", 2), "error")

    def test_explicit_detections(self):
        positive = self.en.replace("found no threats", "found 1 threat")
        self.assertEqual(self.simulate(positive, 2), "threat")
        positive = self.zh.replace("未发现任何威胁", "发现了 2 个威胁")
        self.assertEqual(self.simulate(positive, 2), "threat")
        self.assertNotEqual(self.simulate(positive + "已处理", 0), "clean")

    def test_untrusted_executable_or_non_file(self):
        with patch.object(defender, "detect", return_value=self.exe):
            self.assertEqual(defender.scan(self.root / "MpCmdRun.exe", self.file), "error")
            for target in (self.root, self.root / "missing", Path("relative")):
                self.assertEqual(defender.scan(self.exe, target), "error")
        self.run.assert_not_called()

    def test_file_or_service_changed_during_scan(self):
        clean = subprocess.CompletedProcess([], 0, self.en.encode(), b"")
        with patch.object(defender, "detect", side_effect=[self.exe, None]):
            self.run.return_value = clean
            self.assertEqual(defender.scan(self.exe, self.file), "error")

        def change(*args, **kwargs):
            self.file.write_bytes(b"new text")
            return clean

        with patch.object(defender, "detect", return_value=self.exe):
            self.run.side_effect = change
            self.assertEqual(defender.scan(self.exe, self.file), "error")

    def test_timeout_and_permission_errors_propagate(self):
        for exception in (subprocess.TimeoutExpired("scan", 1), PermissionError("denied")):
            self.run.side_effect = exception
            with self.assertRaises(type(exception)):
                self.simulate(self.en)


if __name__ == "__main__":
    unittest.main()
