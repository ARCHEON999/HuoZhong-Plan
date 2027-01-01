"""Exercise the builder with temporary folders only, including a two-volume restart."""
import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import antivirus
import planner
import spark


class BuildTests(unittest.TestCase):
    def setUp(self):
        scanner = patch.object(antivirus, "detect", return_value=("Fixture", None, lambda *a: "clean"))
        scanner.start()
        self.addCleanup(scanner.stop)
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.base = Path(directory.name).resolve()
        self.one = self.base / "1"
        self.two = self.base / "2"
        self.p = planner.plan({"model": "none", "groups": ["digital"],
                               "volumes": [{"gb": 1.1}, {"gb": 0.1}]})
        mock_disk = patch.object(spark.shutil, "disk_usage")
        self.disk = mock_disk.start()
        self.addCleanup(mock_disk.stop)
        self.disk.return_value.free = 4 * planner.GB

    def test_two_volumes(self):
        for i, root in enumerate([self.one, self.two], 1):
            spark.stage(root, self.p, i)
            spark.stage(root, self.p, i)
            self.assertEqual(spark.identify(root), (self.p, i))
            self.assertEqual((root / "spark.py").exists(), i == 1)
            self.assertIn("This volume", (root / "CONTENTS.txt").read_text(encoding="utf-8"))
            self.assertTrue((root / "guides/en.md").exists())
        self.assertEqual(spark.discover(self.p, self.one, [self.two]),
                         {1: self.one, 2: self.two})
        wrong = dict(self.p, set_id="another")
        self.assertEqual(spark.discover(wrong, self.one, [self.two]), {1: self.one})
        with self.assertRaises(ValueError):
            spark.stage(self.one, self.p, 2)
        with self.assertRaises(ValueError):
            spark.stage(self.two, self.p, 3)

    def test_restart_with_library_on_computer(self):
        local = self.base / "Spark"
        spark.stage(self.one, self.p, 1)
        spark.stage(local, self.p, 2)
        with patch.object(Path, "home", return_value=self.base):
            self.assertEqual(spark.discover(self.p, self.one, []), {1: self.one, 2: local})

    def test_low_space_refuses_before_writing(self):
        self.disk.return_value.free = 10
        with self.assertRaises(RuntimeError):
            spark.stage(self.one, self.p, 1)
        self.assertFalse(self.one.exists())

    def test_nonempty_folder_and_edited_file(self):
        self.one.mkdir()
        personal = self.one / "other.txt"
        personal.write_bytes(b"untouched")
        with self.assertRaises(ValueError):
            spark.stage(self.one, self.p, 1)
        self.assertEqual(personal.read_bytes(), b"untouched")
        spark.stage(self.two, self.p, 2)
        edited = self.two / "CONTENTS.txt"
        edited.write_bytes(b"keep")
        with self.assertRaises(FileExistsError):
            spark.stage(self.two, self.p, 2)
        self.assertEqual(edited.read_bytes(), b"keep")

    def test_unmounted_parent(self):
        with self.assertRaises(ValueError):
            spark.where(self.base / "missing" / "Spark")

    def test_only_downloads_selected_id(self):
        config = self.base / "plan.json"
        config.write_text(planner.encode(self.p), encoding="utf-8")
        item = self.p["volumes"][0]["items"][0]
        cmd = ["spark.py", "build", str(config), "--target", str(self.one), "--only", item["id"]]
        with patch.object(spark.sys, "argv", cmd), patch.object(spark.direct, "fetch") as fetch, \
             patch.object(spark, "prepare") as install, contextlib.redirect_stdout(io.StringIO()):
            with patch("builtins.input", return_value="no"), self.assertRaises(SystemExit):
                spark.main()
            self.assertFalse(self.one.exists())
            fetch.assert_not_called()
            with patch("builtins.input", return_value="BUILD"):
                spark.main()
            fetch.assert_called_once_with(item, self.one / "data", guard=unittest.mock.ANY)
            install.assert_not_called()

    def test_tampered_plan(self):
        spark.stage(self.one, self.p, 1)
        path = self.one / "plan.json"
        fake = json.loads(planner.load(path))
        fake["volumes"][0]["items"][0]["file"] = "../../wrong"
        path.write_text(planner.encode(fake), encoding="utf-8")
        with self.assertRaises(ValueError):
            spark.identify(self.one)

    def test_cli_yes_does_not_bypass_antivirus(self):
        config = self.base / "plan.json"
        config.write_text(planner.encode(self.p), encoding="utf-8")
        cmd = ["spark.py", "build", str(config), "--target", str(self.one), "--yes", "--no-runtime"]
        with patch.object(spark.sys, "argv", cmd), patch.object(spark.direct, "fetch") as fetch, \
             patch.object(antivirus, "detect", side_effect=antivirus.Blocked("offline")), \
             contextlib.redirect_stdout(io.StringIO()), self.assertRaises(antivirus.Blocked):
            spark.main()
        self.assertFalse(self.one.exists())
        fetch.assert_not_called()

    def test_pending_second_volume_is_not_opened(self):
        spark.stage(self.one, self.p, 1)
        spark.stage(self.two, self.p, 2)
        spark.begin_scan(self.two, self.p, 2)
        self.assertEqual(spark.discover(self.p, self.one, [self.two]), {1: self.one})
        spark.finish_scan(self.two, self.p, 2)
        self.assertEqual(spark.discover(self.p, self.one, [self.two])[2], self.two)


if __name__ == "__main__":
    unittest.main()
