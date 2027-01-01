"""Offline tests. No model, external files or network services required."""
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import hub


class ReadingRoomTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name) / "Home"
        self.second = Path(self.tmp.name) / "Data"
        (self.root / "guides").mkdir(parents=True)
        (self.second / "data").mkdir(parents=True)
        (self.root / "guides" / "1.md").write_text(
            "# 灌溉 / Irrigation\n水渠输水。<script>alert(1)</script>", encoding="utf8")
        (self.second / "data" / "sample.zim").write_bytes(b"sample")
        item = {"id": "1", "zh": "农业", "en": "Farming", "file": "sample.zim", "bytes": 6}
        self.plan = {"volumes": [{"index": 1, "label": "One", "items": []},
                                 {"index": 2, "label": "Two", "items": [item]}]}
        self.roots = {1: self.root, 2: self.second}
        self.lib = hub.Library(self.plan, self.roots)

    def test_offline_guides_and_missing_disk(self):
        library = hub.Library(self.plan, {1: self.root})
        self.assertIn("Two 未连接", hub.render(library, "xxx", {}))
        self.assertIn("Two is missing", hub.render(library, "xxx", {"lang": "en"}))
        for term in ["Irrigation", "如何灌溉", "水渠"]:
            hits, errors = library.search(term)
            self.assertEqual(len(hits), 1)
            self.assertEqual(errors, [])
        self.assertEqual(library.search("unknown"), ([], []))

    def test_missing_dependencies_and_safe_text(self):
        with patch.object(hub, "Archive", None), patch.object(hub, "ask", return_value=""):
            page = hub.render(self.lib, "abc", {"mode": "ask", "q": "灌溉"})
        self.assertIn("本地 AI 未就绪", page)
        self.assertIn("缺少 libzim", page)
        self.assertIn("水渠输水", page)
        for output in [page, hub.render(self.lib, "abc", {"book": "0"})]:
            self.assertNotIn("<script>", output)
            self.assertIn("&lt;script&gt;", output)

    def test_disk_boundaries(self):
        for bad in ["../../secret.md", "/etc/hosts", r"..\file", "C:/file", "file:stream", "//remote/file", "nul.md", "COM1.md"]:
            self.assertIsNone(hub.valid_path(self.root, "guides", bad))
        with self.assertRaises(ValueError):
            self.lib.read(-1)
        original = self.lib.books[1]
        self.assertTrue(self.lib.file(original))
        (self.second / "data" / "sample.zim").write_bytes(b"cut")
        self.assertIsNone(self.lib.file(original))

    def test_reject_symlink(self):
        link = self.root / "guides" / "link.md"
        outside = self.root.parent / "outside.md"
        outside.write_text("private")
        try:
            link.symlink_to(outside)
        except OSError:
            self.skipTest("Symlink creation unavailable")
        self.assertIsNone(hub.valid_path(self.root, "guides", link.name))

    def test_archive_versions_and_body(self):
        old = SimpleNamespace(getResults=lambda start, count: ["water"])
        new = SimpleNamespace(get_results=lambda start, count: [SimpleNamespace(path="water")])
        self.assertEqual(hub.results(old), hub.results(new))
        item = SimpleNamespace(mimetype="text/html", content=b"<h1>Plant</h1><script>evil()</script><p>Water</p>")
        entry = SimpleNamespace(is_redirect=False, get_item=lambda: item, title="Plant")
        archive = SimpleNamespace(get_entry_by_path=lambda path: entry)
        searcher = SimpleNamespace(search=lambda query: new)
        with patch.object(hub, "Archive", return_value=archive), \
             patch.object(hub, "Searcher", return_value=searcher, create=True), \
             patch.object(hub, "Query", create=True):
            rows, failures = self.lib.search("water", "1")
            self.assertFalse(failures)
            self.assertEqual(rows, [(1, "water", "Plant", "Plant\nWater")])
            self.assertEqual(self.lib.read(1, "water"), ("Plant", "Plant\nWater"))

    def test_no_unearned_citations_or_model_html(self):
        with patch.object(hub, "AI_ENABLED", True), patch.object(hub, "Archive", None), patch.object(hub, "ask", return_value="<script>"):
            page = hub.render(self.lib, "abc", {"mode": "ask", "q": "no-match", "lang": "en"})
        self.assertIn("No sources found", page)
        self.assertNotIn("<script>", page)

    def test_fixed_model_destination_and_citations(self):
        with patch.object(hub.http.client, "HTTPConnection") as connection:
            client = connection.return_value
            response = client.getresponse.return_value
            response.status = 200
            response.read.return_value = b'{"choices":[{"message":{"content":"See [1]"}}]}'
            result = hub.ask("question", [(0, "", "Guide", "facts")], "en")
            connection.assert_called_once_with("127.0.0.1", 8080, timeout=150)
            method, url, raw, headers = client.request.call_args.args
            self.assertEqual((method, url), ("POST", "/v1/chat/completions"))
            payload = json.loads(raw)
            self.assertEqual(payload["model"], "huozhong")
            self.assertIn("[1] Guide", payload["messages"][1]["content"])
            self.assertEqual(result, "See [1]")
            response.status = 307
            self.assertEqual(hub.ask("test", [], "en"), "")


if __name__ == "__main__":
    unittest.main()
