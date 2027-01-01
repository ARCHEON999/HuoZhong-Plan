"""Direct HTTPS only. No proxy discovery, cookies, uploads or shell downloads."""
from contextlib import contextmanager
import hashlib
import http.client
import ipaddress
import os
from pathlib import Path
import re
import shutil
import socket
import ssl
import subprocess
import sys
import time
from urllib.parse import urljoin, urlsplit

from runtime import _check_path

MIRRORS = ("https://mirrors.dotsrc.org/kiwix", "https://ftp.fau.de/kiwix")
CHUNK = 2**20


class RouteError(RuntimeError):
    pass


def interface(ip):
    """Ask the OS for the IPv4 route to this particular public address."""
    if not ipaddress.IPv4Address(ip).is_global or ipaddress.IPv4Address(ip).is_multicast:
        raise RouteError("非公网或代理模拟地址，已停止 / Non-public or synthetic IP. Stopped.")
    if sys.platform == "darwin":
        command = ["/sbin/route", "-n", "get", ip]
        pattern = r"interface:\s*(\S+)"
    elif sys.platform == "linux":
        command = ["ip", "-4", "route", "get", ip]
        pattern = r"\bdev\s+(\S+)"
    elif sys.platform == "win32":
        command = ["powershell.exe", "-NoProfile", "-NonInteractive", "-Command",
                   f"$i=(Find-NetRoute -RemoteIPAddress '{ip}' | Select-Object -First 1).InterfaceIndex; "
                   "Get-NetAdapter -Physical | Where-Object ifIndex -eq $i | Select-Object -ExpandProperty ifIndex"]
        pattern = r"(?m)^\s*(\d+)\s*$"
    else:
        raise RouteError("无法确认线路 / Route checks unsupported on this OS")
    try:
        out = subprocess.check_output(command, stderr=subprocess.DEVNULL, timeout=12)
        match = re.search(pattern, out.decode(errors="replace"))
    except (OSError, subprocess.SubprocessError) as e:
        raise RouteError("无法读取网络路由 / Route check failed") from e
    if not match or not re.fullmatch(r"(en[a-zA-Z0-9_.-]+|eth\d+|wl[a-zA-Z0-9_.-]+|\d+)", match[1]):
        raise RouteError("疑似隧道或未知网卡，已停。请检查 VPN/TUN。 / Unknown or tunnel route. Stopped.")
    return match[1]


class Direct(http.client.HTTPSConnection):
    def connect(self):
        # Resolve once. Inspect the exact IP that will receive this TLS connection.
        addresses = socket.getaddrinfo(self.host, 443, socket.AF_INET, socket.SOCK_STREAM)
        last = OSError("无 IPv4 地址 / No IPv4 address")
        for family, kind, proto, _, addr in addresses[:3]:
            nic = interface(addr[0])
            sock = socket.socket(family, kind, proto)
            try:
                sock.settimeout(self.timeout)
                if sys.platform == "darwin":
                    # IP_BOUND_IF, also pin each redirected request to this route.
                    sock.setsockopt(socket.IPPROTO_IP, 25, socket.if_nametoindex(nic))
                sock.connect(addr)
                self.sock = self._context.wrap_socket(sock, server_hostname=self.host)
                print(f"直连 / Direct  {self.host}  [{nic}]")
                return
            except OSError as e:
                last = e
                sock.close()
        raise last


@contextmanager
def response(url, offset=0, method="GET"):
    headers = {"User-Agent": "Project-Spark/1.0", "Accept-Encoding": "identity"}
    if urlsplit(url).hostname == "api.github.com":
        headers["Accept"] = "application/octet-stream"
    if offset:
        headers["Range"] = f"bytes={offset}-"
    for _ in range(7):
        u = urlsplit(url)
        if u.scheme != "https" or u.port not in (None, 443) or u.username is not None or not u.hostname:
            raise ValueError("仅允许 HTTPS / HTTPS only")
        client = Direct(u.hostname, 443, timeout=18, context=ssl.create_default_context())
        try:
            client.request(method, (u.path or "/") + ("?" + u.query if u.query else ""), headers=headers)
            res = client.getresponse()
            if res.status in (301, 302, 303, 307, 308) and res.getheader("Location"):
                url = urljoin(url, res.getheader("Location"))
                continue
            yield res
            return
        finally:
            client.close()
    raise OSError("重定向过多 / Too many redirects")


def urls(item):
    parts = urlsplit(item["url"])
    if parts.hostname == "download.kiwix.org":
        for mirror in MIRRORS:
            yield mirror + parts.path
    if parts.hostname == "github.com" and item.get("api"):
        yield item["api"]
    yield item["url"]
    if parts.hostname in ("github.com", "www.modelscope.cn", "files.pythonhosted.org"):
        for delay in (2, 5):
            print("重试直连 / Retrying direct", parts.hostname)
            time.sleep(delay)
            yield item["url"]


def verify(item, path):
    """Check pinned SHA-256 or the ZIM checksum over all but the last 16 bytes."""
    _check_path(path)
    if not path.is_file() or path.stat().st_size != item["bytes"]:
        raise ValueError(f"大小不符或文件缺失 / Wrong size or missing: {path.name}")
    expected = item.get("sha256")
    md5 = item.get("zim_md5")
    if not expected and not md5:
        raise ValueError("无校验值 / Missing digest")
    with path.open("rb") as source:
        if expected:
            digest = hashlib.sha256()
            for chunk in iter(lambda: source.read(4 * CHUNK), b""):
                digest.update(chunk)
            ok = digest.hexdigest() == expected
        else:
            digest = hashlib.md5(usedforsecurity=False)
            left = item["bytes"] - 16
            while left > 0:
                chunk = source.read(min(left, 4 * CHUNK))
                if not chunk:
                    raise ValueError("文件截断 / Truncated file")
                digest.update(chunk)
                left -= len(chunk)
            ok = digest.hexdigest() == md5 == source.read(16).hex()
    if not ok:
        raise ValueError(f"校验失败，请隔离后重试 / Checksum mismatch, move aside and retry: {path.name}")


def transfer(res, part, offset, total):
    if res.status != (206 if offset else 200):
        raise OSError(f"HTTP {res.status} (requested offset {offset})")
    if offset and res.getheader("Content-Range") != f"bytes {offset}-{total-1}/{total}":
        raise OSError("断点位置不符 / Range mismatch")
    size = res.getheader("Content-Length")
    if size is not None and int(size) != total - offset:
        raise OSError("源文件大小变动 / Source size changed")
    if res.getheader("Content-Encoding", "identity").lower() != "identity":
        raise OSError("不支持压缩传输 / Unexpected content encoding")
    then = time.monotonic()
    done = offset
    with part.open("ab" if part.exists() else "xb") as f:
        while done < total:
            block = res.read(min(CHUNK, total - done))
            if not block:
                raise OSError("连接中断 / Stream ended early")
            f.write(block)
            done += len(block)
            if time.monotonic() - then > 4:
                print(f"  {done / total:.1%}  {done / 1e9:.2f} / {total / 1e9:.2f} GB", flush=True)
                then = time.monotonic()
        f.flush()
        os.fsync(f.fileno())


def fetch(item, directory):
    """Only fixed, checked manifest items are allowed by the CLI."""
    _check_path(directory)
    name, total = item["file"], item["bytes"]
    if not re.fullmatch(r"[A-Za-z0-9_+.-]+", name) or name.startswith("."):
        raise ValueError("文件名无效 / Unsafe filename")
    final, part = directory / name, directory / (name + ".part")
    for path in (final, part):
        _check_path(path)
        if path.exists() and (not path.is_file() or path.stat().st_nlink > 1):
            raise ValueError(f"拒绝写入 / Refusing path: {path}")
    if final.exists():
        verify(item, final)
        return final
    print(name, flush=True)
    for url in urls(item):
        offset = part.stat().st_size if part.exists() else 0
        if offset >= total:
            break
        if shutil.disk_usage(directory).free < total - offset + 10_000_000:
            raise RuntimeError("可用空间不足 / Insufficient free space")
        try:
            with response(url, offset) as res:
                transfer(res, part, offset, total)
            break
        except (OSError, http.client.HTTPException) as e:
            print(f"{urlsplit(url).hostname}: {e}")
    if not part.exists() or part.stat().st_size != total:
        raise RuntimeError(f"直连中断，保留进度，未切代理 / Direct only, resume later: {name}")
    verify(item, part)
    if final.exists():
        raise FileExistsError(final)
    part.rename(final)
    return final
