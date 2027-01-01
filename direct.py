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
import stat
import subprocess
import sys
import time
from urllib.parse import urljoin, urlsplit

import antivirus
from runtime import _check_path, _member

MIRRORS = ("https://mirrors.dotsrc.org/kiwix", "https://ftp.fau.de/kiwix")
CHUNK = 2**20


class RouteError(RuntimeError):
    pass


class TransferIssue(OSError):
    """Safe to display. Use only local descriptions and numeric status codes."""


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
        try:
            u = urlsplit(url)
            allowed = (u.scheme == "https" and u.port in (None, 443)
                       and u.username is None and u.hostname)
        except ValueError:
            allowed = False  # Never echo a malformed or signed redirect URL.
        if not allowed:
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


def _directory(path, original=None):
    _check_path(path)
    info = path.lstat()
    if not stat.S_ISDIR(info.st_mode) or (original and not os.path.samestat(original, info)):
        raise ValueError("目录已更换或不可用 / Destination directory changed or unavailable")
    return info


def _regular(path):
    _check_path(path)
    try:
        info = path.lstat()
    except FileNotFoundError:
        return None
    if not stat.S_ISREG(info.st_mode) or info.st_nlink > 1:
        raise ValueError(f"拒绝使用 / Refusing path: {path.name}")
    return info


def _unchanged(path, expected, actual):
    if (not expected or not actual or not os.path.samestat(expected, actual)
            or actual.st_size != expected.st_size or actual.st_mtime_ns != expected.st_mtime_ns
            or not stat.S_ISREG(actual.st_mode) or actual.st_nlink > 1):
        raise ValueError(f"文件已变化 / File changed: {path.name}")


def _opener(path, flags):
    # A resume must never recreate a missing partial or overwrite its prefix.
    if flags & os.O_APPEND:
        flags &= ~os.O_CREAT
    return os.open(path, flags | getattr(os, "O_NOFOLLOW", 0), 0o600)


def verify(item, path, progress=None):
    """Check pinned SHA-256 or the ZIM checksum over all but the last 16 bytes."""
    _directory(path.parent)
    before = _regular(path)
    total = item["bytes"]
    if not before or before.st_size != total:
        raise ValueError(f"大小不符或文件缺失 / Wrong size or missing: {path.name}")
    expected = item.get("sha256")
    md5 = item.get("zim_md5")
    if not expected and (not md5 or total < 16):
        raise ValueError("缺少或无效的校验值 / Missing or invalid digest")
    digest = hashlib.sha256() if expected else hashlib.md5(usedforsecurity=False)
    limit = total if expected else total - 16
    done = 0
    with open(path, "rb", opener=_opener) as source:
        _unchanged(path, before, os.fstat(source.fileno()))
        if progress is not None:
            progress("verify", 0, total)
        while done < limit:
            chunk = source.read(min(4 * CHUNK, limit - done))
            if not chunk:
                raise ValueError("文件截断 / Truncated file")
            digest.update(chunk)
            done += len(chunk)
            if progress is not None:
                progress("verify", done, total)
        if expected:
            ok = digest.hexdigest() == expected
        else:
            footer = source.read(16)
            ok = digest.hexdigest() == md5 == footer.hex()
            if progress is not None:
                progress("verify", done + len(footer), total)
    _unchanged(path, before, _regular(path))
    if not ok:
        raise ValueError(f"校验失败，请隔离后重试 / Checksum mismatch, move aside and retry: {path.name}")


def transfer(res, part, offset, total, progress=None):
    """Only append the requested byte range. Cancellation leaves a resumable part."""
    if not 0 <= offset < total:
        raise ValueError("无效的断点 / Invalid offset")
    if res.status != (206 if offset else 200):
        raise TransferIssue(f"HTTP {int(res.status)} (requested offset {offset})")
    if offset and res.getheader("Content-Range") != f"bytes {offset}-{total-1}/{total}":
        raise TransferIssue("断点位置不符 / Range mismatch")
    size = res.getheader("Content-Length")
    if size is not None and str(size).strip() != str(total - offset):
        raise TransferIssue("源文件大小变动 / Source size changed")
    if res.getheader("Content-Encoding", "identity").lower() != "identity":
        raise TransferIssue("不支持压缩传输 / Unexpected content encoding")
    _directory(part.parent)
    before = _regular(part)
    if offset != (before.st_size if before else 0):
        raise ValueError("断点文件已变化 / Partial file changed")
    then = time.monotonic()
    done = offset
    # HTTPResponse.read1 returns available bytes without waiting for an entire
    # MiB on slow connections. Always check cancellation after each write.
    read = getattr(res, "read1", None) or res.read
    with open(part, "ab" if before else "xb", buffering=0, opener=_opener) as f:
        if before:
            _unchanged(part, before, os.fstat(f.fileno()))
        try:
            while done < total:
                try:
                    block = read(min(CHUNK, total - done))
                except (OSError, http.client.HTTPException) as e:
                    raise TransferIssue("连接中断 / Connection interrupted") from e
                if not block or len(block) > total - done:
                    raise TransferIssue("连接中断或数据异常 / Unexpected stream length")
                info = os.fstat(f.fileno())
                if info.st_size != done or info.st_nlink > 1:
                    raise ValueError("断点文件已变化 / Partial file changed")
                try:
                    if f.write(block) != len(block):
                        raise OSError("Short write")
                except OSError as e:
                    raise RuntimeError("写盘失败，保留断点 / Disk write failed, partial retained") from e
                done += len(block)
                if progress is not None:
                    progress("download", done, total)
                elif time.monotonic() - then > 4:
                    print(f"  {done / total:.1%}  {done / 1e9:.2f} / {total / 1e9:.2f} GB", flush=True)
                    then = time.monotonic()
        finally:
            try:
                os.fsync(f.fileno())
            except OSError as e:
                raise RuntimeError("写盘同步失败 / Disk sync failed") from e


def fetch(item, directory, progress=None, *, guard=None):
    """Download and verify. A progress callback may raise RuntimeError to stop."""
    if guard is None:
        guard = antivirus.preflight()
    directory = Path(directory)
    root = _directory(directory)
    name, total = item["file"], item["bytes"]
    if (not re.fullmatch(r"[A-Za-z0-9_+.-]+", name) or name.startswith(".")
            or _member(name).name != name or total <= 0):
        raise ValueError("文件名或大小无效 / Unsafe filename or size")
    final, part = directory / name, directory / (name + ".part")
    complete = _regular(final)
    partial = _regular(part)
    if complete:
        verify(item, final, progress)
        guard.scan(final)
        _unchanged(final, complete, _regular(final))
        return final
    if partial and partial.st_size > total:
        raise ValueError("断点文件过大，已保留 / Oversized partial retained")
    print(name, flush=True)
    received = False
    for url in urls(item):
        _directory(directory, root)
        partial = _regular(part)
        offset = partial.st_size if partial else 0
        if offset >= total:
            break
        if progress is not None:
            progress("download", offset, total)
        if shutil.disk_usage(directory).free < total - offset + 10_000_000:
            raise RuntimeError("可用空间不足 / Insufficient free space")
        try:
            with response(url, offset) as res:
                # DNS, TLS and redirects can take time. Recheck the directory
                # and partial before using the server's range response.
                _directory(directory, root)
                current = _regular(part)
                if partial or current:
                    _unchanged(part, partial, current)
                try:
                    transfer(res, part, offset, total, progress)
                    received = True
                except TransferIssue:
                    raise
                except OSError as exc:
                    # A local deny/quarantine is not a reason to fetch a second copy.
                    raise antivirus.Blocked(antivirus.INTERFERENCE) from exc
            break
        except (PermissionError, FileNotFoundError) as exc:
            raise antivirus.Blocked(antivirus.INTERFERENCE) from exc
        except (OSError, http.client.HTTPException) as e:
            # Raw network exceptions can contain signed redirect URLs.
            reason = str(e) if isinstance(e, TransferIssue) else type(e).__name__
            print(f"{urlsplit(url).hostname}: {reason}")
            if partial and not _regular(part):
                raise antivirus.Blocked(antivirus.INTERFERENCE)
    _directory(directory, root)
    partial = _regular(part)
    if received and not partial:
        raise antivirus.Blocked(antivirus.INTERFERENCE)
    if not partial or partial.st_size != total:
        raise RuntimeError(f"直连中断，保留进度，未切代理 / Direct only, resume later: {name}")
    verify(item, part, progress)
    guard.scan(part, label=name)
    _directory(directory, root)
    _unchanged(part, partial, _regular(part))
    if _regular(final):
        raise FileExistsError(final)
    # Rename in the same directory. External exFAT volumes lack hard links.
    part.rename(final)
    guard.promoted(part, final)
    return final
