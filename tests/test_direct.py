"""Offline tests of the HTTPS policy, resumable transfer and integrity checks."""
from contextlib import redirect_stdout
import hashlib
import io
import os
from pathlib import Path
import socket
import tempfile
import unittest
from unittest.mock import MagicMock, patch

import antivirus
import direct


class Response(io.BytesIO):
    def __init__(self, data=b"", status=200, **headers):
        super().__init__(data)
        self.status = status
        self.getheader = headers.get


PROXIES = {k: "http://proxy.invalid:8080" for k in
           ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy")}


class DirectTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.final = self.root / "sample.zim"
        self.part = self.root / "sample.zim.part"
        self.body = b"one-two"
        self.item = {"file": self.final.name, "bytes": len(self.body),
                     "url": "https://library.invalid/sample.zim",
                     "sha256": hashlib.sha256(self.body).hexdigest()}
        # Unexpected DNS or socket use must fail even on machines with internet.
        self.verdict = MagicMock(return_value="clean")
        for guard in (patch.object(antivirus, "detect", return_value=("Fixture", None, self.verdict)),
                      patch.object(socket, "getaddrinfo", side_effect=AssertionError("unexpected DNS")),
                      patch.object(socket, "socket", side_effect=AssertionError("unexpected network")),
                      patch.dict(os.environ, PROXIES), redirect_stdout(io.StringIO())):
            guard.__enter__()
            self.addCleanup(guard.__exit__, None, None, None)

    def test_direct_socket_ignores_proxy_environment(self):
        client = direct.Direct("library.invalid", timeout=1)
        addr = ("8.8.8.8", 443)
        answers = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", addr)]
        with patch.object(socket, "getaddrinfo", return_value=answers) as lookup, \
             patch.object(socket, "socket") as sock, \
             patch.object(direct, "interface", return_value="eth0") as route, \
             patch.object(direct.sys, "platform", "linux"), \
             patch.object(client, "_context") as tls:
            client.connect()
            lookup.assert_called_once_with("library.invalid", 443, socket.AF_INET, socket.SOCK_STREAM)
            route.assert_called_once_with(addr[0])
            sock.return_value.connect.assert_called_once_with(addr)
            tls.wrap_socket.assert_called_once_with(sock.return_value, server_hostname="library.invalid")
            client.close()

    def test_connection_failure_does_not_use_proxy(self):
        with patch.object(direct, "Direct", side_effect=OSError("offline")) as connect, \
             self.assertRaisesRegex(RuntimeError, "Direct only"):
            direct.fetch(self.item, self.root)
        self.assertEqual([call.args[:2] for call in connect.call_args_list], [("library.invalid", 443)])
        self.assertFalse(self.final.exists())

    def test_blocked_route_is_terminal(self):
        item = dict(self.item, url="https://download.kiwix.org/zim/test.zim")
        with patch.object(direct, "Direct", side_effect=direct.RouteError("tunnel")) as connect, \
             self.assertRaises(direct.RouteError):
            direct.fetch(item, self.root)
        self.assertEqual(connect.call_count, 1)
        for ip in ("127.0.0.1", "192.168.1.1", "198.18.0.1", "224.0.0.1"):
            with self.subTest(ip=ip), self.assertRaises(direct.RouteError):
                direct.interface(ip)
        with patch.object(direct.sys, "platform", "darwin"), \
             patch.object(direct.subprocess, "check_output", return_value=b"interface: utun9\n"), \
             self.assertRaises(direct.RouteError):
            direct.interface("8.8.8.8")

    def test_redirect_and_range_header(self):
        first, second = MagicMock(), MagicMock()
        first.getresponse.return_value = Response(status=302, Location="https://files.invalid/asset?x=1")
        second.getresponse.return_value = Response(b"two", 206)
        with patch.object(direct, "Direct", side_effect=[first, second]):
            with direct.response(self.item["url"], 4) as stream:
                self.assertEqual(stream.read(), b"two")
        for connection in (first, second):
            self.assertEqual(connection.request.call_args.kwargs["headers"]["Range"], "bytes=4-")
            connection.close.assert_called_once()
        self.assertEqual(second.request.call_args.args, ("GET", "/asset?x=1"))

    def test_invalid_destinations_and_downgrade(self):
        for url in ("http://library.invalid/file", "https://user@library.invalid/file",
                    "https://library.invalid:8080/file", "file:///tmp/unsafe"):
            with self.subTest(url=url), self.assertRaises(ValueError), direct.response(url):
                self.fail("accepted invalid URL")
        with patch.object(direct, "Direct") as connection:
            connection.return_value.getresponse.return_value = Response(status=307, Location="http://unsafe.invalid")
            with self.assertRaises(ValueError), direct.response(self.item["url"]):
                self.fail("accepted insecure redirect")
            self.assertEqual(connection.call_count, 1)

    def test_interrupted_then_resumed(self):
        with patch.object(direct, "response", return_value=Response(b"one-")), self.assertRaises(RuntimeError):
            direct.fetch(self.item, self.root)
        self.assertEqual(self.part.read_bytes(), b"one-")
        self.assertFalse(self.final.exists())
        reply = Response(b"two", 206, **{"Content-Range": "bytes 4-6/7", "Content-Length": "3"})
        with patch.object(direct, "response", return_value=reply) as response:
            self.assertEqual(direct.fetch(self.item, self.root), self.final)
            response.assert_called_once_with(self.item["url"], 4)
        self.assertEqual(self.final.read_bytes(), self.body)
        self.assertFalse(self.part.exists())
        with patch.object(direct, "response", side_effect=AssertionError("should reuse verified file")):
            self.assertEqual(direct.fetch(self.item, self.root), self.final)

    def test_pause_and_resume_preserves_range_and_progress(self):
        events = []
        item = dict(self.item, url="https://download.kiwix.org/zim/test.zim")

        def pause(*event):
            events.append(event)
            if event[1] == 4:
                raise RuntimeError("pause")

        with patch.object(direct, "CHUNK", 2), \
             patch.object(direct, "response", return_value=Response(self.body)) as request, \
             self.assertRaisesRegex(RuntimeError, "pause"):
            direct.fetch(item, self.root, progress=pause)
        self.assertEqual(request.call_count, 1)  # Never try the second mirror on cancellation.
        self.assertEqual(events, [("download", n, 7) for n in (0, 2, 4)])
        self.assertEqual(self.part.read_bytes(), b"one-")
        self.assertFalse(self.final.exists())
        events.clear()
        reply = Response(b"two", 206, **{"Content-Range": "bytes 4-6/7"})
        with patch.object(direct, "response", return_value=reply) as request:
            direct.fetch(item, self.root, lambda *event: events.append(event))
            self.assertEqual(request.call_args.args[1], 4)
        self.assertEqual(events, [("download", 4, 7), ("download", 7, 7),
                                  ("verify", 0, 7), ("verify", 7, 7)])
        self.assertEqual(self.final.read_bytes(), self.body)

    def test_verify_pause_preserves_complete_part_and_uses_no_network(self):
        def pause(phase, done, total):
            if phase == "verify" and done:
                raise RuntimeError("pause")

        with patch.object(direct, "response", return_value=Response(self.body)), \
             self.assertRaisesRegex(RuntimeError, "pause"):
            direct.fetch(self.item, self.root, progress=pause)
        self.assertFalse(self.final.exists())
        self.assertEqual(self.part.read_bytes(), self.body)
        with patch.object(direct, "response", side_effect=AssertionError("unnecessary request")):
            for _ in range(2):  # First use the complete partial, then the existing final.
                events = []
                with patch.object(direct, "CHUNK", 1):
                    result = direct.fetch(self.item, self.root, lambda *event: events.append(event))
                self.assertEqual(events, [("verify", n, 7) for n in (0, 4, 7)])
                self.assertEqual(result.read_bytes(), self.body)

    def test_zim_footer_counts_toward_progress(self):
        footer = hashlib.md5(self.body, usedforsecurity=False).digest()
        self.final.write_bytes(self.body + footer)
        item = {"bytes": len(self.body) + 16, "zim_md5": footer.hex()}
        events = []
        direct.verify(item, self.final, lambda *event: events.append(event))
        self.assertEqual(events, [("verify", n, 23) for n in (0, 7, 23)])

    def test_changed_partial_cannot_take_old_range(self):
        self.part.write_bytes(b"one-")

        def changed(url, offset):
            self.part.write_bytes(b"changed")
            return Response(b"two", 206, **{"Content-Range": "bytes 4-6/7"})

        with patch.object(direct, "response", side_effect=changed), self.assertRaises(ValueError):
            direct.fetch(self.item, self.root)
        self.assertEqual(self.part.read_bytes(), b"changed")
        self.assertFalse(self.final.exists())

    def test_concurrent_append_is_preserved(self):
        self.part.write_bytes(b"one-")

        def external_append(phase, done, total):
            if phase == "download" and done == 6:
                with self.part.open("ab") as stream:
                    stream.write(b"keep")

        reply = Response(b"two", 206, **{"Content-Range": "bytes 4-6/7"})
        with patch.object(direct, "response", return_value=reply), \
             patch.object(direct, "CHUNK", 2), self.assertRaises(ValueError):
            direct.fetch(self.item, self.root, external_append)
        self.assertEqual(self.part.read_bytes(), b"one-twkeep")
        self.assertFalse(self.final.exists())

    def test_existing_destination_appears_during_verify(self):
        def save_other_file(phase, done, total):
            if phase == "verify" and done == total:
                self.final.write_bytes(b"keep")

        with patch.object(direct, "response", return_value=Response(self.body)), \
             self.assertRaises(FileExistsError):
            direct.fetch(self.item, self.root, save_other_file)
        self.assertEqual(self.final.read_bytes(), b"keep")
        self.assertEqual(self.part.read_bytes(), self.body)

    def test_bad_size_and_disk_sync_are_not_retried(self):
        self.part.write_bytes(b"oversize")
        with self.assertRaises(ValueError):
            direct.fetch(self.item, self.root)
        self.assertEqual(self.part.read_bytes(), b"oversize")
        self.part.write_bytes(b"")
        with patch.object(direct, "response", return_value=Response(self.body)), \
             patch.object(os, "fsync", side_effect=OSError("disk failure")), \
             self.assertRaisesRegex(RuntimeError, "sync failed"):
            direct.fetch(self.item, self.root)
        self.assertEqual(self.part.read_bytes(), self.body)
        self.assertFalse(self.final.exists())

    def test_network_errors_hide_signed_urls(self):
        log = io.StringIO()
        with redirect_stdout(log), \
             patch.object(direct, "response", side_effect=OSError("https://example.invalid/?test_value=sensitive")), \
             self.assertRaises(RuntimeError) as error:
            direct.fetch(self.item, self.root)
        self.assertNotIn("sensitive", str(error.exception) + log.getvalue())

    def test_mismatched_responses_never_append(self):
        self.part.write_bytes(b"one-")
        for response in (Response(self.body), Response(b"two", 206, **{"Content-Range": "bytes 1-3/7"}),
                         Response(b"two", 206, **{"Content-Range": "bytes 4-6/7", "Content-Length": "4"}),
                         Response(b"two", 206, **{"Content-Range": "bytes 4-6/7", "Content-Encoding": "gzip"})):
            with self.subTest(status=response.status), self.assertRaises(OSError):
                direct.transfer(response, self.part, 4, 7)
            self.assertEqual(self.part.read_bytes(), b"one-")

    def test_corruption_cannot_be_promoted_or_overwritten(self):
        with patch.object(direct, "response", return_value=Response(b"one-xxx")), self.assertRaises(ValueError):
            direct.fetch(self.item, self.root)
        self.assertFalse(self.final.exists())
        self.assertEqual(self.part.read_bytes(), b"one-xxx")
        self.final.write_bytes(b"original")
        with self.assertRaises(ValueError):
            direct.fetch(self.item, self.root)
        self.assertEqual(self.final.read_bytes(), b"original")

    def test_zim_footer_and_pinned_digest(self):
        footer = hashlib.md5(self.body, usedforsecurity=False).digest()
        item = {"bytes": len(self.body) + 16, "zim_md5": footer.hex()}
        self.final.write_bytes(self.body + footer)
        direct.verify(item, self.final)
        with self.assertRaises(ValueError):
            direct.verify({"bytes": item["bytes"]}, self.final)
        for bad in (self.body + bytes(16), bytes(len(self.body)) + footer):
            self.final.write_bytes(bad)
            with self.assertRaises(ValueError):
                direct.verify(item, self.final)

    def test_refuses_directories_and_invalid_names(self):
        for name in ("/bad", "../other", "child/file", r"sub\file", ".hidden", "test:stream", "NUL.zip", "trailing."):
            with self.subTest(name=name), self.assertRaises(ValueError):
                direct.fetch(dict(self.item, file=name), self.root)
        for path in (self.part, self.final):
            path.mkdir()
            with self.assertRaises(ValueError):
                direct.fetch(self.item, self.root)
            path.rmdir()

    def test_refuses_symlinked_directory_and_partial(self):
        linked = self.root / "linked"
        try:
            linked.symlink_to(self.root, target_is_directory=True)
            self.part.symlink_to(self.root / "absent")
        except OSError:
            self.skipTest("Symlinks unavailable")
        with self.assertRaises(ValueError):
            direct.fetch(self.item, linked)
        with self.assertRaises(ValueError):
            direct.fetch(self.item, self.root)
        self.assertFalse((self.root / "absent").exists())


if __name__ == "__main__":
    unittest.main()
