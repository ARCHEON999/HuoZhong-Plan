"""Offline installer flow with disposable drives, in-memory downloads and a fake reader."""
from contextlib import ExitStack, redirect_stdout
import hashlib
import io
from pathlib import Path
import socket
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch
import zipfile

import antivirus
import deployment
import destinations
import direct
import planner
import runtime
import spark


class Reply(io.BytesIO):
    def __init__(self, data, offset):
        super().__init__(data[offset:])
        self.status = 206 if offset else 200
        self.getheader = {"Content-Range": f"bytes {offset}-{len(data)-1}/{len(data)}",
                          "Content-Length": str(len(data)-offset)}.get


class DeploymentTests(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        use = stack.enter_context
        self.verdict = Mock(return_value="clean")
        self.detect = use(patch.object(antivirus, "detect", return_value=("Fixture", None, self.verdict)))
        base = Path(use(tempfile.TemporaryDirectory())).resolve()
        self.a, self.b = base / "drive A", base / "drive B"
        self.devices = {self.a: "device-A", self.b: "device-B"}
        self.free, self.limit = 8 * planner.GB, None
        self.calls, self.events = [], []
        self.hold = False
        self.blocked, self.release = threading.Event(), threading.Event()

        # The tiny synthetic wheel is only unpacked, never imported or executed.
        wheel = io.BytesIO()
        with zipfile.ZipFile(wheel, "w") as archive:
            archive.writestr("libzim.abi3.so", b"test fixture")
        self.bodies = {}

        def asset(key, group, body, suffix=".zim"):
            self.bodies["https://fixture.invalid/" + key] = body
            return dict(id=key, zh=key, en=key, file=key + suffix, url="https://fixture.invalid/" + key,
                        bytes=len(body), sha256=hashlib.sha256(body).hexdigest(), group=group, tier=3)

        reader = asset("reader", "tool", wheel.getvalue(), ".whl")
        catalog = [asset("water", "survival", b"water article"), asset("lever", "industry", b"lever text")]
        for name, data in [("catalog.json", catalog), ("models.json", {}),
                           ("runtimes.json", {"linux-x64": {"vendor": reader}})]:
            (base / name).write_text(planner.encode(data), encoding="utf-8")

        def inspect(root):
            self.assertIn(root, self.devices)
            return dict(path=str(root), device=self.devices[root], label=root.name, kind="folder",
                        free=self.free, max_file=self.limit)

        def response(url, offset):
            self.calls.append((url.split("/")[-1], offset))
            return Reply(self.bodies[url], offset)

        original_fetch = direct.fetch

        def fetch(item, directory, progress=None, *, guard=None):
            def report(phase, count, total):
                self.events.append((item["id"], phase, count, total))
                progress(phase, count, total)
                if self.hold and item["id"] == "water" and phase == "download" and count == 4:
                    self.blocked.set()
                    if not self.release.wait(5):
                        raise RuntimeError("Timed out waiting for test")
                    progress(phase, count, total)  # Deliver pause before writing another chunk.
            return original_fetch(item, directory, progress=report, guard=guard)

        use(redirect_stdout(io.StringIO()))
        use(patch.object(planner, "HERE", base))
        use(patch.object(deployment, "HERE", base))
        use(patch.object(runtime, "__file__", str(base / "runtime.py")))
        use(patch.object(runtime, "host", return_value="linux-x64"))
        use(patch.object(spark, "KIT", ("guides/zh.md", "guides/en.md")))
        use(patch.object(spark.shutil, "disk_usage", return_value=Mock(free=8 * planner.GB)))
        use(patch.object(destinations, "scan", side_effect=lambda: list(self.devices)))
        use(patch.object(destinations, "memory_gb", return_value=8))
        use(patch.object(destinations, "inspect_target", side_effect=inspect))
        use(patch.object(socket, "getaddrinfo", side_effect=AssertionError("No DNS in fixture")))
        use(patch.object(socket, "socket", side_effect=AssertionError("No networking in fixture")))
        self.response = use(patch.object(direct, "response", side_effect=response))
        use(patch.object(direct, "fetch", side_effect=fetch))
        use(patch.object(direct, "CHUNK", 4))
        self.app = deployment.Installer(open_browser=False)
        self.proc = Mock()
        self.proc.poll.return_value = None

        def launch(job):
            self.app.reader = self.proc
            return "http://127.0.0.1:1234/"

        self.launch = use(patch.object(self.app, "_launch", side_effect=launch))
        self.addCleanup(self.app.close)
        self.addCleanup(self.release.set)
        self.ids = [row["id"] for row in self.app.setup({})["targets"]]
        self.options = dict(platform="linux", model="none", groups=["survival", "industry"],
                            ids=["water"], volumes=[{"gb": 2}], targets=self.ids[:1])

    def preview(self, **kwargs):
        return self.app.preview(dict(self.options, **kwargs))

    def start(self, **kwargs):
        result = self.preview(**kwargs)
        self.assertTrue(result["ticket"], result["blocked"])
        return self.app.start({"ticket": result["ticket"]})

    def wait_for(self, state):
        self.app.worker.join(timeout=5)
        self.assertFalse(self.app.worker.is_alive())
        view = self.app.status()
        self.assertEqual(view["state"], state, view.get("error"))
        return view

    def assert_unstarted(self):
        self.assertFalse(self.a.exists())
        self.assertFalse(self.b.exists())
        self.assertFalse(self.calls)
        self.assertIsNone(self.app.worker)
        self.launch.assert_not_called()

    def test_preview_and_invalid_tickets_do_not_write(self):
        old = self.preview()
        current = self.preview()
        self.assertTrue(current["ticket"])
        self.assertNotEqual(old["ticket"], current["ticket"])
        for payload in ({}, {"ticket": old["ticket"]}, {"ticket": "made-up"},
                        {"ticket": current["ticket"], "target": str(self.b)}):
            with self.subTest(payload=payload), self.assertRaises(ValueError):
                self.app.start(payload)
        self.assert_unstarted()

    def test_reject_raw_paths_invalid_ids_and_duplicate_volumes(self):
        old = self.preview()
        for targets in ([str(self.a)], ["missing"], [None], [], self.ids[0]):
            result = self.preview(targets=targets)
            self.assertFalse(result["ticket"])
            self.assertTrue(result["blocked"])
        with self.assertRaises(ValueError):
            self.app.start({"ticket": old["ticket"]})
        duplicate = self.preview(targets=self.ids[:1] * 2, volumes=[{"gb": 2}, {"gb": 1}])
        self.assertFalse(duplicate["ticket"])
        with self.assertRaises(ValueError):
            self.preview(ids=["unknown"])
        with self.assertRaises(ValueError):
            self.preview(groups=["industry"], ids=["water"])
        self.assert_unstarted()

    def test_bad_options_revoke_previous_ticket(self):
        ticket = self.preview()["ticket"]
        with self.assertRaises(ValueError):
            self.preview(volumes=[{"gb": -1}])
        with self.assertRaises(ValueError):
            self.app.start({"ticket": ticket})
        self.assert_unstarted()

    def test_shared_space_and_file_size_limits(self):
        self.devices[self.b] = self.devices[self.a]
        ids = [row["id"] for row in self.app.setup({})["targets"]]
        self.free = 1_100_000_000  # Each volume fits alone, their combined reserve does not.
        options = dict(targets=ids, volumes=[{"gb": 2}, {"gb": 1}], ids=["water", "lever"])
        result = self.preview(**options)
        self.assertFalse(result["ticket"])
        self.assertIn("shared space", result["blocked"])
        self.free = 2 * planner.GB
        self.assertTrue(self.preview(**options)["ticket"])
        self.limit = 5
        self.assertFalse(self.preview(**options)["ticket"])
        self.assert_unstarted()

    def test_swap_between_approval_and_start(self):
        ticket = self.preview()["ticket"]
        self.devices[self.a] = "replacement"
        with self.assertRaises(ValueError):
            self.app.start({"ticket": ticket})
        self.assert_unstarted()

    def test_one_selected_package_and_stop(self):
        view = self.start()
        self.assertEqual(view["state"], "running")
        result = self.wait_for("done")
        self.assertEqual(result["done"], result["total"])
        self.assertEqual(result["url"], "http://127.0.0.1:1234/")
        self.assertEqual(self.calls, [("reader", 0), ("water", 0)])
        self.assertEqual([p.name for p in (self.a / "data").iterdir()], ["water.zim"])
        self.assertEqual((self.a / "data/water.zim").read_bytes(), b"water article")
        self.assertFalse(self.b.exists())
        self.assertIn(("water", "verify", 13, 13), self.events)
        self.assertEqual(self.app.setup({})["targets"][0]["existing"]["config"]["ids"], ["water"])
        with self.assertRaises(RuntimeError):
            self.app.request_exit()
        self.assertEqual(self.app.stop_reader({})["state"], "stopped")
        self.assertEqual(self.app.stop_reader({})["url"], "")
        self.proc.stdin.close.assert_called_once()
        self.proc.wait.assert_called_once()
        self.launch.assert_called_once()

    def test_pause_double_click_resume_and_recheck_device(self):
        self.hold = True
        ticket = self.preview()["ticket"]
        self.app.start({"ticket": ticket})
        self.assertTrue(self.blocked.wait(5), self.app.status())
        with self.assertRaises(ValueError):
            self.app.start({"ticket": ticket})
        with self.assertRaises(ValueError):
            self.app.resume({})
        self.assertEqual(self.app.pause({})["state"], "pausing")
        self.release.set()
        self.wait_for("paused")
        self.launch.assert_not_called()
        part = self.a / "data/water.zim.part"
        self.assertEqual(part.read_bytes(), b"wate")
        self.assertFalse((self.a / "data/water.zim").exists())
        self.devices[self.a] = "replacement"
        with self.assertRaises(ValueError):
            self.app.resume({})
        self.assertEqual(part.read_bytes(), b"wate")
        self.devices[self.a] = "device-A"
        self.app.resume({})
        self.wait_for("done")
        self.assertFalse(part.exists())
        self.assertEqual(self.calls, [("reader", 0), ("water", 0), ("water", 4)])
        self.launch.assert_called_once()

    def test_disk_swapped_during_download(self):
        self.hold = True
        clock = Mock()
        clock.monotonic.return_value = 100
        with patch.object(deployment, "time", clock):
            self.start()
            self.assertTrue(self.blocked.wait(5), self.app.status())
            self.devices[self.a] = "replacement"
            clock.monotonic.return_value = 104
            self.release.set()
            view = self.wait_for("error")
        self.assertIn("Drive or plan changed", view["error"])
        self.assertEqual((self.a / "data/water.zim.part").read_bytes(), b"wate")
        self.launch.assert_not_called()

    def test_retry_after_connection_failure(self):
        original = self.response.side_effect

        def disconnect(url, offset):
            reply = original(url, offset)
            if url.endswith("/water"):
                reply.truncate(4)
            return reply

        self.response.side_effect = disconnect
        self.start()
        self.wait_for("error")
        self.launch.assert_not_called()
        self.assertEqual((self.a / "data/water.zim.part").read_bytes(), b"wate")
        self.response.side_effect = original
        self.app.resume({})
        self.wait_for("done")
        self.assertEqual(self.calls[-1], ("water", 4))
        self.launch.assert_called_once()

    def test_two_volumes_are_identified_after_completion(self):
        self.start(ids=["water", "lever"], targets=self.ids, volumes=[{"gb": 2}, {"gb": 1}])
        self.wait_for("done")
        first, n = spark.identify(self.a)
        second, m = spark.identify(self.b)
        self.assertEqual(first, second)
        self.assertEqual((n, m), (1, 2))
        self.assertEqual((self.a / "data/water.zim").read_bytes(), b"water article")
        self.assertEqual((self.b / "data/lever.zim").read_bytes(), b"lever text")
        self.assertFalse((self.b / "vendor").exists())

    def test_missing_or_unusable_scanner_pauses_before_disk_or_network(self):
        self.detect.side_effect = antivirus.Blocked("Unavailable")
        self.assertEqual(self.preview()["antivirus"]["error"], "Unavailable")
        self.start()
        self.assertEqual(self.wait_for("blocked")["phase"], "preflight")
        self.detect.side_effect = None
        self.verdict.return_value = "error"
        self.app.resume({})
        self.assertEqual(self.wait_for("blocked")["done"], 0)
        self.assertFalse(self.a.exists())
        self.assertFalse(self.calls)
        self.launch.assert_not_called()
        self.verdict.return_value = "clean"
        self.app.resume({})
        self.assertEqual(self.wait_for("done")["scanned"], 2)

    def test_first_alert_blocks_install_before_unpacking_and_retry_rescans(self):
        self.verdict.side_effect = lambda _, path: "threat" if path.name == "reader.whl.part" else "clean"
        with patch.object(runtime, "_unpack") as unpack:
            self.start()
            state = self.wait_for("blocked")
            unpack.assert_not_called()
        self.assertEqual(state["scanner"], "Fixture")
        self.assertIn("threat", state["error"])
        self.assertEqual(state["file"], "reader.whl")
        self.assertEqual(state["scanned"], 0)
        self.assertEqual(self.calls, [("reader", 0)])
        self.assertFalse((self.a / "packages/reader.whl").exists())
        self.assertTrue((self.a / "packages/reader.whl.part").is_file())
        self.launch.assert_not_called()
        with self.assertRaises(antivirus.Blocked):
            spark.serve(Mock(), self.a, spark.identify(self.a)[0])
        self.verdict.side_effect = None
        self.verdict.reset_mock()
        self.app.resume({})
        self.wait_for("done")
        self.assertEqual([c.args[1].name for c in self.verdict.call_args_list],
                         ["catalog.json", "reader.whl.part", "libzim.abi3.so", "water.zim.part"])
        self.assertEqual(self.calls, [("reader", 0), ("water", 0)])
        spark.check_ready(self.a)

    def test_extracted_threat_never_installed(self):
        self.verdict.side_effect = lambda _, path: "threat" if path.name.endswith(".so") else "clean"
        self.start()
        view = self.wait_for("blocked")
        self.assertEqual(view["phase"], "unpack_scan")
        self.assertEqual(view["file"], "libzim.abi3.so")
        self.assertFalse((self.a / "vendor").exists())
        self.assertFalse(list(self.a.glob(".runtime-*")))
        self.assertEqual(self.calls, [("reader", 0)])
        self.launch.assert_not_called()

    def test_download_order_and_cached_file_alert(self):
        def check(_, path):
            if path.name == "water.zim.part":
                self.assertNotIn(("lever", 0), self.calls)
                return "threat"
            return "clean"
        self.verdict.side_effect = check
        self.start(ids=["water", "lever"], targets=self.ids, volumes=[{"gb": 2}, {"gb": 1}])
        self.assertEqual(self.wait_for("blocked")["scanned"], 1)
        self.assertEqual(self.calls, [("reader", 0), ("water", 0)])
        self.launch.assert_not_called()
        self.verdict.side_effect = lambda _, path: "threat" if path.name == "reader.whl" else "clean"
        self.app.resume({})
        self.assertEqual(self.wait_for("blocked")["file"], "reader.whl")
        self.assertEqual(len(self.calls), 2)
        self.launch.assert_not_called()

    def test_quarantine_or_denied_access_does_not_trigger_network_retry(self):
        def quarantine(_, path):
            if path.name == "water.zim.part":
                path.unlink()
            return "clean"
        self.verdict.side_effect = quarantine
        self.start()
        self.assertIn("quarantine", self.wait_for("blocked")["error"])
        self.assertEqual(self.calls, [("reader", 0), ("water", 0)])
        self.launch.assert_not_called()
        with patch.object(direct, "transfer", side_effect=PermissionError("blocked by protection")):
            self.app.resume({})
            self.wait_for("blocked")
            self.assertEqual(self.calls[-1], ("water", 0))
            self.assertEqual(len(self.calls), 3)
            self.launch.assert_not_called()

    def test_late_removal_of_a_library_blocks_launch(self):
        def altered(_, path):
            if path.name == "water.zim.part":
                (self.a / "vendor/libzim.abi3.so").unlink()
            return "clean"
        self.verdict.side_effect = altered
        self.start()
        self.wait_for("blocked")
        self.launch.assert_not_called()


if __name__ == "__main__":
    unittest.main()
