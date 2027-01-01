"""Offline plan and local wizard tests. No socket, model or external drive needed."""
from copy import deepcopy
from http.client import HTTPResponse
import io
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import planner
from deployment import Installer


def options(*sizes, **settings):
    volumes = [{"label": f"盘 {i}", "gb": gb} for i, gb in enumerate(sizes, 1)]
    return {"volumes": volumes, **settings}


class PlanTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.catalog = json.loads(planner.load(planner.HERE / "catalog.json"))
        cls.models = json.loads(planner.load(planner.HERE / "models.json"))

    def check_layout(self, raw):
        """Account for each selected package exactly once, including skipped items."""
        data = planner.plan(raw)
        self.assertEqual(data, planner.plan(deepcopy(raw)))
        self.assertEqual(len(data["volumes"]), len(raw["volumes"]))
        expected = [item for item in self.catalog if item["group"] in data["config"]["groups"]]
        items = []
        for i, (vol, requested) in enumerate(zip(data["volumes"], raw["volumes"]), 1):
            capacity = int(requested["gb"] * 10**9)
            self.assertEqual((vol["index"], vol["label"]), (i, requested["label"]))
            self.assertEqual(vol["capacity"], capacity)
            self.assertEqual(vol["budget"], capacity * 96 // 100 - (planner.APP if i == 1 else 0))
            self.assertEqual(vol["used"], sum(item["bytes"] for item in vol["items"]))
            self.assertLessEqual(vol["used"], vol["budget"])
            models = [item for item in vol["items"] if item["group"] == "model"]
            has_model = i == 1 and data["model"] != "none"
            self.assertEqual(models, [self.models[data["model"]]] if has_model else [])
            items.extend(x for x in vol["items"] if x["group"] != "model")
        items.extend(data["skipped"])
        def by_id(item):
            return item["id"]
        self.assertEqual(sorted(items, key=by_id), sorted(expected, key=by_id))
        self.assertEqual(len({item["id"] for item in items}), len(items))
        biggest_gap = max(v["budget"] - v["used"] for v in data["volumes"])
        for item in data["skipped"]:
            self.assertGreater(item["bytes"], biggest_gap)
        return data

    def test_one_512_and_four_500(self):
        one = self.check_layout(options(512, ram=16, platform="mac"))
        self.assertEqual(one["model"], "8b")
        self.assertTrue(one["skipped"])
        self.assertTrue(one["warnings"])
        four = self.check_layout(options(500, 500, 500, 500, ram=64, platform="windows"))
        self.assertEqual(four["model"], "32b")
        self.assertEqual(four["skipped"], [])
        self.assertTrue(all(v["used"] for v in four["volumes"]))
        self.assertNotEqual(one["set_id"], four["set_id"])

    def test_unequal_drives_and_decimal_units(self):
        raw = options(5, 16.375, 256, 64.125, platform="linux", ram=48)
        raw["volumes"][1]["label"] = "D: · 教材"
        result = self.check_layout(raw)
        # The larger secondary drives cannot substitute for room on the primary.
        self.assertEqual(result["model"], "4b")
        self.assertEqual(result["volumes"][1]["capacity"], 16_375_000_000)
        self.check_layout(options(*([12.5] * 16)))

    def test_library_only_and_selected_groups(self):
        data = self.check_layout(options(256, model="none", groups=["maps", "health", "maps"]))
        self.assertEqual(data["model"], "none")
        self.assertEqual(data["config"]["groups"], ["health", "maps"])
        self.assertEqual({i["group"] for i in data["volumes"][0]["items"]}, {"health", "maps"})

    def test_ram_and_primary_budget(self):
        for ram, expected in [(2, "none"), (4, "0.6b"), (6, "1.7b"), (8, "4b"),
                              (16, "8b"), (24, "14b"), (32, "30b-a3b"), (48, "32b")]:
            with self.subTest(ram=ram):
                result = planner.plan(options(64, ram=ram))
                self.assertEqual(result["model"], expected)
                if expected == "none":
                    self.assertTrue(result["warnings"])
        self.assertEqual(planner.plan(options(128, model="1.7b", ram=64))["model"], "1.7b")
        self.assertEqual(planner.plan(options(1.1, 512, ram=64))["model"], "none")
        for raw in (options(128, model="8b", ram=8), options(5, 512, model="8b", ram=64)):
            with self.assertRaises(ValueError):
                planner.plan(raw)

    def test_atomic_files_exact_fit_and_preferred_language(self):
        # One file fits exactly on the main drive, another only in aggregate.
        budget = 10 * 10**9 * 96 // 100 - planner.APP
        def book(lang, size):
            return dict(id=lang, file=f"book_{lang}_all.zim", group="learn", tier=2, bytes=size)
        books = [book("en", budget), book("zh", budget), book("large", budget + 1)]
        with patch.object(planner, "load", side_effect=lambda p: "{}" if p.name == "models.json"
                          else json.dumps(books)):
            for lang in ("zh", "en"):
                data = planner.plan(options(10, model="none", prefer=lang))
                self.assertEqual([i["id"] for i in data["volumes"][0]["items"]], [lang])
            data = planner.plan(options(10, 8, model="none"))
            self.assertEqual(data["volumes"][0]["used"], budget)
            self.assertEqual(data["volumes"][1]["used"], 0)
            self.assertIn(books[2], data["skipped"])
            empty = planner.plan(options(2, 2, model="none"))
            self.assertCountEqual([i["id"] for i in empty["skipped"]], ["zh", "en", "large"])
            self.assertTrue(empty["warnings"])

    def test_invalid_config(self):
        cases = [None, [], {}, options(), options(*([10] * 17)), options(1), {"volumes": [None]}]
        for gb in (0, -1, True, "4", float("inf"), float("nan"), None, 1_000_001):
            cases.append(options(gb))
        for change in [{"platform": "other"}, {"prefer": "xx"}, {"groups": []},
                       {"groups": ["learn", "other"]}, {"groups": "maps"},
                       {"model": "unknown"}, {"name": " "}, {"name": "bad\nname"},
                       {"name": "A" * 97}, {"ram": True}, {"ram": 8.5}, {"ram": 4097},
                       {"ram": 0}, {"volumes": [{"gb": 64, "label": " "}]}]:
            cases.append(dict(options(64), **change))
        for raw in cases:
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                planner.plan(raw)

    def test_check_only_accepts_regenerated_plan(self):
        original = planner.plan(options(64, 32, name="我的火种 / My Spark"))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "plan.json"
            # JSON.stringify in the wizard serializes 64.0 as 64.
            downloaded = deepcopy(original)
            downloaded["config"]["volumes"][0]["gb"] = 64
            path.write_text(json.dumps(downloaded), encoding="utf-8-sig")
            self.assertEqual(planner.checked(path), original)
            for keys, value in [
                (["set_id"], "changed"),
                (["config", "volumes", 0, "gb"], 65),
                (["volumes", 0, "budget"], 999 * 10**9),
                (["volumes", 0, "items", 0, "file"], "../other"),
                (["volumes", 0, "items", 0, "url"], "https://example.invalid/file"),
                (["volumes", 0, "items", 0, "sha256"], "0" * 64),
                (["volumes", 1, "items"], []),
                (["skipped"], []),
            ]:
                altered = deepcopy(original)
                node = altered
                for key in keys[:-1]:
                    node = node[key]
                node[keys[-1]] = value
                self.assertNotEqual(altered, original)
                path.write_text(planner.encode(altered), encoding="utf-8")
                with self.subTest(keys=keys), self.assertRaises(ValueError):
                    planner.checked(path)


class WizardTests(unittest.TestCase):
    host = "127.0.0.1:17891"

    def request(self, method="POST", path="/plan", body=None, **headers):
        # Pass a complete HTTP/1.1 request through the real handler without binding a port.
        if body is None:
            body = json.dumps(options(32)).encode()
        headers = {"Host": self.host, "Origin":"http://" + self.host, "X-Spark":"test", "Content-Type": "application/json",
                   "Content-Length": str(len(body)), **headers}
        lines = [f"{method} {path} HTTP/1.1", *(f"{k}: {v}" for k, v in headers.items()), "", ""]
        raw = "\r\n".join(lines).encode("ascii") + body
        wire = io.BytesIO()
        conn = SimpleNamespace(makefile=lambda *a: io.BytesIO(raw), sendall=wire.write)
        with patch.object(planner.Wizard, "log_message"):
            server = SimpleNamespace(server_port=17891, token="test", jobs=Installer(False),
                                     shutdown=lambda: setattr(self, "sent_on_exit", wire.getvalue()))
            planner.Wizard(conn, ("127.0.0.1", 12345), server)
        with HTTPResponse(SimpleNamespace(makefile=lambda *a: io.BytesIO(wire.getvalue()))) as response:
            response.begin()
            return response.status, response.headers, response.read()

    def test_wizard_binds_loopback_only(self):
        with patch.object(planner, "ThreadingHTTPServer") as server, \
             patch.object(planner.webbrowser, "open") as launch, patch("builtins.print"):
            planner.wizard(0, open_browser=False)
            server.assert_called_once_with(("127.0.0.1", 0), planner.Wizard)
            launch.assert_not_called()

    def test_exit_delivers_response_first(self):
        self.assertEqual(self.request(path="/quit", Origin="null")[0], 403)
        self.assertFalse(hasattr(self, "sent_on_exit"))
        status, _, raw = self.request(path="/quit", body=b"{}")
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(raw), {"ok": True})
        self.assertTrue(self.sent_on_exit.endswith(raw))

    def test_get_and_post(self):
        code, headers, html = self.request("GET", "/", b"")
        self.assertEqual(code, 200)
        self.assertEqual(headers.get_content_type(), "text/html")
        self.assertIn("frame-ancestors 'none'", headers["Content-Security-Policy"])
        self.assertIn("火种计划", html.decode("utf-8"))
        self.assertIn(b"Project Spark", html)
        code, headers, result = self.request(Origin="http://" + self.host)
        self.assertEqual(code, 200)
        self.assertEqual(headers.get_content_type(), "application/json")
        self.assertEqual(headers["Cache-Control"], "no-store")
        data = json.loads(result)
        self.assertEqual(data["ticket"], "")
        self.assertTrue(data["blocked"])
        self.assertEqual(data["volumes"], planner.plan(options(32))["volumes"])
        self.assertEqual(self.request(**{"X-Spark": "forged"})[0], 403)
        self.assertEqual(self.request(path="/start", **{"X-Spark": ""})[0], 403)
        self.assertEqual(self.request(path="/pick", Origin="null")[0], 403)
        self.assertEqual(self.request(path="/start", body=b'{"ticket":"unknown"}')[0], 400)

    def test_only_local_host_and_origin(self):
        for headers in [{"Host": "example.invalid"}, {"Host": "127.0.0.1:1"},
                        {"Origin": "https://example.invalid"}, {"Origin": "null"}]:
            with self.subTest(headers=headers):
                self.assertEqual(self.request("GET", "/", b"", **headers)[0], 404)
                self.assertEqual(self.request(**headers)[0], 403)
        self.assertEqual(self.request("GET", "/catalog.json", b"")[0], 404)
        self.assertEqual(self.request(path="/build")[0], 403)
        self.assertEqual(self.request(**{"Content-Type": "text/plain"})[0], 403)

    def test_bad_json_and_length_bound(self):
        for body in (b"", b"{", b"[]", b'{"volumes":[]}', b"x" * 32769):
            with self.subTest(length=len(body)):
                code, headers, result = self.request(body=body)
                self.assertEqual(code, 400)
                self.assertEqual(headers.get_content_type(), "application/json")
                self.assertIn("error", json.loads(result))


if __name__ == "__main__":
    unittest.main()
