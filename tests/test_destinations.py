"""Temporary directories, synthetic mount tables and a mocked folder dialog."""
import os
from pathlib import Path, PureWindowsPath
import subprocess
import unittest
from unittest.mock import patch, mock_open, Mock
from tempfile import TemporaryDirectory

import destinations as dest


class DestinationTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory(dir=Path(__file__).resolve().parent)
        self.addCleanup(tmp.cleanup)
        self.base = Path(tmp.name)
        self.root = self.base / "Spark"

    def test_read_only_inspection(self):
        data = dest.inspect_target(self.root)
        self.assertEqual(set(data), {"path", "kind", "free", "device", "label", "max_file"})
        self.assertEqual(data["path"], str(self.root))
        self.assertEqual(data["kind"], "folder")
        self.assertIsInstance(data["free"], int)
        self.assertGreaterEqual(data["free"], 0)
        self.assertTrue(data["device"])
        self.assertEqual(data["device"], dest.inspect_target(self.base / "Other")["device"])
        self.assertFalse(self.root.exists())
        self.assertGreater(dest.memory_gb(), 0)

    def test_no_personal_data_is_opened(self):
        self.root.mkdir()
        document = self.root / "notes.txt"
        document.write_text("keep", encoding="utf-8")
        with patch.object(Path, "open", side_effect=AssertionError("unexpected read")):
            with self.assertRaises(ValueError):
                dest.inspect_target(self.root)
        marker = self.root / "ARK_VOLUME_INFO.json"
        marker.write_text('{"set_id":"abc","index":1,"total":1}', encoding="utf-8")
        with patch.object(Path, "open", side_effect=AssertionError("unexpected read")):
            self.assertEqual(dest.inspect_target(self.root)["path"], str(self.root))
        marker.write_bytes(bytes(1200))
        with self.assertRaises(ValueError):
            dest.inspect_target(self.root)
        self.assertEqual(document.read_text(encoding="utf-8"), "keep")

    def test_reject_invalid_locations(self):
        system = Path(os.environ.get("SystemDrive", "C:") + "/") if os.name == "nt" else Path("/")
        for path in [Path("relative"), system / "Spark", self.base / "missing" / "Spark",
                     self.base / ".." / "Spark", self.base / "bad\nname"]:
            with self.subTest(path=path), self.assertRaises(ValueError):
                dest.inspect_target(path)
        with patch.object(dest.os, "access", return_value=False):
            with self.assertRaises(ValueError):
                dest.inspect_target(self.root)

    def test_no_linked_ancestors_or_markers(self):
        real = self.base / "real"
        real.mkdir()
        try:
            self.root.symlink_to(real, target_is_directory=True)
        except OSError:
            self.skipTest("OS does not permit symbolic links")
        for target in [self.root, self.root / "Spark"]:
            with self.assertRaises(ValueError):
                dest.inspect_target(target)
        source = self.base / "marker"
        source.write_bytes(b"{}")
        (real / "ARK_VOLUME_INFO.json").symlink_to(source)
        with self.assertRaises(ValueError):
            dest.inspect_target(real)

    def test_scan_prefers_home_deduplicates_and_detects_fat(self):
        external = self.base / "外置 盘"
        second = self.base / "another"
        external.mkdir()
        second.mkdir()

        def disk(parent):
            if parent == self.base:
                return self.base, "exfat", "local"
            return parent, "fat32", "same-device"

        with patch.object(Path, "home", return_value=self.base), \
             patch.object(dest, "_drives", return_value=[external, second]), \
             patch.object(dest, "_disk", side_effect=disk):
            roots = dest.scan()
            self.assertEqual(roots, [self.root, external / "Spark"])
            local, drive = map(dest.inspect_target, roots)
            self.assertEqual(local["kind"], "local")
            self.assertEqual(drive["kind"], "drive")
            self.assertEqual(drive["label"], external.name)
            self.assertIsNone(local["max_file"])
            self.assertEqual(drive["max_file"], 4_294_967_295)
            self.assertFalse(roots[1].exists())

    def test_picker_cancel_selected_parent_kit_and_failure(self):
        self.root.mkdir()
        with patch.object(dest, "_choose", side_effect=[
                "", str(self.base), str(self.root), subprocess.CalledProcessError(1, "picker")]):
            self.assertIsNone(dest.pick_folder())
            self.assertEqual(dest.pick_folder(), self.root)
            self.assertEqual(dest.pick_folder(), self.root)
            with self.assertRaisesRegex(RuntimeError, "Picker unavailable"):
                dest.pick_folder()

    @unittest.skipIf(os.name == "nt", "POSIX mount paths")
    def test_linux_mount_table(self):
        text = ("60 20 8:2 / /media/me/Fast\\040Disk rw,nodev - vfat /dev/sdb1 rw\n"
                "61 20 0:7 / /mnt/nas rw - nfs4 remote:/shared rw\n"
                "62 20 8:3 / /mnt/locked ro - ext4 /dev/sdc1 ro\n")
        with patch("builtins.open", mock_open(read_data=text)):
            rows = list(dest._linux_mounts())
        self.assertEqual(rows[0], (Path("/media/me/Fast Disk"), "vfat", "/dev/sdb1", False))
        self.assertTrue(rows[2][-1])
        with patch.object(dest.sys, "platform", "linux"), patch.object(dest, "_linux_mounts", return_value=rows):
            for folder in ["/mnt/nas", "/mnt/locked", "/mnt/unmounted"]:
                with self.assertRaises(ValueError):
                    dest._disk(Path(folder))

    def test_unc_and_mapped_network_drives_are_rejected(self):
        native = Mock()
        native.kernel32.GetDriveTypeW.return_value = 4
        with patch.object(dest.ctypes, "windll", native, create=True):
            for path in [PureWindowsPath("//server/share/folder"), PureWindowsPath("X:/")]:
                with self.assertRaises(ValueError):
                    dest._windows_disk(path)
        native.kernel32.GetVolumeInformationW.assert_not_called()


if __name__ == "__main__":
    unittest.main()
