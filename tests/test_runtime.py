"""Offline fixture tests. No downloaded programs are run."""
import hashlib
import io
import json
import os
from pathlib import Path
import stat
import tarfile
import tempfile
import unittest
from unittest.mock import patch
import zipfile

import antivirus
import runtime


def _zip(*entries):
    stream = io.BytesIO()
    with zipfile.ZipFile(stream, "w") as package:
        for name, data in entries:
            package.writestr(name, data)
    return stream.getvalue()


def _tar(*entries):
    stream = io.BytesIO()
    with tarfile.open(fileobj=stream, mode="w:gz") as package:
        for name, data in entries:
            info = tarfile.TarInfo(name)
            if isinstance(data, str):
                info.type = tarfile.SYMTYPE
                info.linkname = data
                package.addfile(info)
            else:
                info.size = len(data)
                package.addfile(info, io.BytesIO(data))
    return stream.getvalue()


class RuntimeTests(unittest.TestCase):
    def setUp(self):
        scanner = patch.object(antivirus, "detect", return_value=("Fixture", None, lambda *a: "clean"))
        scanner.start()
        self.addCleanup(scanner.stop)
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / "ark"
        self.wheel = _zip(("libzim.abi3.so", b"fixture"), ("libzim/data", b"text"))
        self.tar = _tar(("bundle/llama-server", b"fixture"),
                        ("bundle/lib.so", "lib.so.1"), ("bundle/lib.so.1", "lib.so.1.1"),
                        ("bundle/lib.so.1.1", b"shared"))

    def install(self, model=True, windows=False, corrupt=False):
        key = "windows-x64" if windows else "linux-x64"
        bundles = ({"vendor": ("reader.whl", _zip(("libzim.pyd", b"reader"))),
                    "engine": ("engine.zip", _zip(("llama-server.exe", b"fixture")))}
                   if windows else {"vendor": ("reader.whl", self.wheel),
                                    "engine": ("engine.tar.gz", self.tar)})
        catalog = {k: {"id": k, "file": fn, "bytes": len(data),
                       "sha256": hashlib.sha256(data).hexdigest()}
                   for k, (fn, data) in bundles.items()}

        def fetch(item, folder):
            path = folder / item["file"]
            if not path.exists():
                data = bundles[item["id"]][1]
                path.write_bytes(bytes(len(data)) if corrupt else data)
            return path

        with patch.object(runtime, "host", return_value=key), \
             patch.object(runtime.json, "loads", return_value={key: catalog}):
            return runtime.prepare(self.root, fetch, model)

    def test_offline_reinstall_and_library_aliases(self):
        self.assertIsNone(self.install(model=False))
        self.assertFalse((self.root / "engine").exists())
        server = self.install()
        self.assertEqual(server, self.root / "engine" / "llama-server")
        self.assertEqual(server.read_bytes(), b"fixture")
        self.assertTrue(os.access(server, os.X_OK))
        self.assertEqual((server.parent / "lib.so").read_bytes(), b"shared")
        self.assertFalse((server.parent / "lib.so").is_symlink())
        self.assertEqual(self.install(), server)

    def test_windows(self):
        self.assertEqual(self.install(windows=True).name, "llama-server.exe")
        self.assertTrue((self.root / "vendor" / "libzim.pyd").is_file())

    def test_changed_contents_are_preserved(self):
        server = self.install()
        server.write_bytes(b"modified")
        with self.assertRaises(FileExistsError):
            self.install()
        self.assertEqual(server.read_bytes(), b"modified")

    def test_invalid_package(self):
        with self.assertRaises(ValueError):
            self.install(corrupt=True)
        self.assertFalse((self.root / "vendor").exists())

    def test_symlink_target(self):
        self.root.mkdir()
        try:
            (self.root / "vendor").symlink_to(self.root.parent, target_is_directory=True)
        except OSError:
            self.skipTest("This system does not permit symbolic links")
        with self.assertRaises(ValueError):
            self.install()
        self.assertFalse((self.root.parent / "libzim.abi3.so").exists())

    def test_member_paths(self):
        for name in ["/etc/foo", "../outside", "foo/../../bar", r"C:\bad", "f:bar",
                     "CON.txt", "a/b:c", r"bad\path", "LPT1", "a/../b"]:
            with self.subTest(name=name), self.assertRaises(ValueError):
                runtime._member(name)

    def test_malformed_archives(self):
        link = zipfile.ZipInfo("link")
        link.external_attr = (stat.S_IFLNK | 0o777) << 16
        for idx, (extension, data) in enumerate([
            ("zip", _zip((link, b"../../outside"))),
            ("zip", _zip(("../outside", b"bad"))),
            ("zip", _zip(("too-big", bytes(101)))),
            ("tar.gz", _tar(("bad", "../outside"))),
            ("tar.gz", _tar(("a", "b"), ("b", "a"))),
            ("tar.gz", _tar(("a", "missing"))),
            ("tar.gz", _tar(("a", bytes(60)), ("b", "a"))),
        ]):
            stage = self.root.parent / str(idx)
            stage.mkdir()
            archive = self.root.parent / f"test.{extension}"
            archive.write_bytes(data)
            with self.subTest(idx=idx), self.assertRaises(ValueError):
                runtime._unpack(archive, stage, 100)
            self.assertFalse((self.root.parent / "outside").exists())

    def test_pin_metadata(self):
        table = json.loads(Path(runtime.__file__).with_name("runtimes.json").read_text())
        self.assertEqual(set(table), {"windows-x64", "macos-arm64", "macos-x64", "linux-x64"})
        for row in table.values():
            self.assertEqual(set(row), {"vendor", "engine"})
            self.assertTrue(row["vendor"]["url"].startswith("https://files.pythonhosted.org/"))
            self.assertTrue(row["engine"]["url"].startswith(
                "https://github.com/ggml-org/llama.cpp/releases/download/"))
            for package in row.values():
                self.assertEqual(package["url"].split("/")[-1], package["file"])
                self.assertRegex(package["sha256"], "^[0-9a-f]{64}$")
                self.assertGreater(package["bytes"], 0)


if __name__ == "__main__":
    unittest.main()
