"""Local clamscan adapter. Never fetch signatures, submit samples or remove files.

A clean result means no detection in the completed scans. For GGUF/ZIM beyond
ClamAV's file limit this covers overlapping raw byte windows, not an unpacking
of every embedded object or a whole-file signature check. Keep hash verification.
"""
from __future__ import annotations

import ctypes
import errno
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import tempfile
import time


_MIB = 1 << 20
_WHOLE = 2046 * _MIB  # Keep below ClamAV's internal 2 GiB single-file limit.
_WINDOW = _WHOLE
_OVERLAP = _MIB
_IO_SIZE = 4 * _MIB
_TIMEOUT = 660


def _locations():
    if os.name == "nt":
        # Program Files and Program Files (x86), from the OS rather than PATH.
        for folder_id in (38, 42):
            buf = ctypes.create_unicode_buffer(260)
            if ctypes.windll.shell32.SHGetFolderPathW(None, folder_id, None, 0, buf) == 0:
                yield Path(buf.value) / "ClamAV" / "clamscan.exe"
    else:
        for folder in ("/usr/bin", "/opt/homebrew/bin", "/usr/local/bin",
                       "/opt/local/bin", "/usr/local/clamav/bin", "/opt/clamav/bin"):
            yield Path(folder) / "clamscan"


def detect() -> Path | None:
    """Look only in conventional installation locations. Never execute a probe."""
    for candidate in _locations():
        try:
            real = candidate.resolve(strict=True)
            if not real.is_file() or not os.access(real, os.X_OK):
                continue
            if os.name == "nt":
                if real == candidate and re.fullmatch(r"[a-zA-Z]:", real.drive):
                    return real
                continue
            if candidate != real:
                # Homebrew installs bin/clamscan as a link into its versioned Cellar.
                cellar = candidate.parent.parent / "Cellar" / "clamav"
                if not real.is_relative_to(cellar) or real.name != "clamscan":
                    continue
            if real.stat().st_mode & stat.S_IWGRP:
                continue
            for entry in (real, *real.parents):
                attrs = entry.stat()
                if attrs.st_uid not in (0, os.getuid()) or attrs.st_mode & stat.S_IWOTH:
                    break
            else:
                return real
        except (OSError, RuntimeError):
            continue
    return None


def _counter(summary, key):
    """Read clamscan's rounded counters. Older engines report MiB as MB."""
    values = re.findall(rf"^{key}:\s*([0-9]+(?:\.[0-9]+)?) (B|KiB|MiB|GiB|MB)\b",
                        summary, re.MULTILINE)
    if len(values) != 1:
        return None
    amount, unit = values[0]
    multiplier = {"B": 1, "KiB": 1024, "MiB": _MIB, "GiB": 1024 * _MIB, "MB": _MIB}[unit]
    # Two displayed decimals. Legacy MB calculations also discard partial blocks.
    tolerance = 0 if unit == "B" else multiplier / 200 + (4096 if unit == "MB" else 0)
    return float(amount) * multiplier, tolerance, (amount, unit) == ("0.00", "MB")


def _verdict(code, output, path, size):
    text = output.decode("utf-8", "replace").replace("\r\n", "\n")
    if re.search(r"Heuristics\.(Limits\.Exceeded|Encrypted)", text, re.I):
        return "error"
    if code == 1 and re.search(r"^.+: .+ FOUND$", text, re.M):
        return "threat"
    if size <= 0 or code != 0 or "\n" in str(path) or "\r" in str(path):
        return "error"
    # Reject unknown diagnostics, partial results and zero-file 'success'.
    lines = [s.strip() for s in text.splitlines() if s.strip()]
    if len(lines) < 3 or lines[0] != f"{path}: OK" or "SCAN SUMMARY" not in lines[1]:
        return "error"
    summary = "\n".join(lines[2:])
    if (not re.search(r"^Known viruses: [1-9][0-9]*$", summary, re.M)
            or not re.search(r"^Scanned files: 1$", summary, re.M)
            or not re.search(r"^Infected files: 0$", summary, re.M)
            or re.search(r"skip|error|warn|timeout|limit|denied|failed|excluded|incomplete|FOUND",
                         summary, re.I)):
        return "error"
    read, scanned = _counter(summary, "Data read"), _counter(summary, "Data scanned")
    if not read or not scanned:
        return "error"
    if min(read[0], scanned[0]) == 0:
        # Old clamscan rounds tiny inputs to 0.00 MB. Accept only genuine
        # sub-half-unit files, both legacy counters and a complete report.
        if (size > _MIB // 200 or not read[2] or not scanned[2]
                or not re.search(r"^Engine version: \d+\.", summary, re.M)
                or not re.search(r"^Scanned directories: 0$", summary, re.M)
                or not re.search(r"^Time: [0-9]", summary, re.M)):
            return "error"
    if abs(read[0] - size) > read[1] or scanned[0] + scanned[1] < size:
        return "error"
    return "clean"


def _stamp(path):
    info = path.lstat()
    if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_size <= 0
            or getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
        raise OSError("Expected one ordinary, nonempty local file")
    return info.st_size, info.st_dev, info.st_ino, info.st_mtime_ns, info.st_ctime_ns


def _check(checkpoint):
    if checkpoint is not None:
        checkpoint()


def _run(exe, path, directory, checkpoint):
    before = _stamp(path)
    args = [str(exe), "--stdout", "--alert-exceeds-max=yes", "--alert-encrypted=yes",
            "--max-filesize=2047M", "--max-scansize=4095M", "--max-scantime=600000",
            "--tempdir=" + str(directory), str(path)]
    env = {"LANG": "C", "LC_ALL": "C", "PATH": os.defpath}
    if os.name == "nt":
        env.update(SystemRoot=os.environ["SystemRoot"], TEMP=str(directory), TMP=str(directory))
    end = time.monotonic() + _TIMEOUT
    with subprocess.Popen(args, cwd=directory, env=env, stdin=subprocess.DEVNULL,
                          stdout=subprocess.PIPE, stderr=subprocess.STDOUT) as proc:
        try:
            while True:
                _check(checkpoint)
                if time.monotonic() >= end:
                    raise subprocess.TimeoutExpired(args, _TIMEOUT)
                try:
                    output, _ = proc.communicate(timeout=0.5)
                    break
                except subprocess.TimeoutExpired:
                    continue
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.communicate()
    _check(checkpoint)
    if _stamp(path) != before:
        return "error"
    result = _verdict(proc.returncode, output, path, before[0])
    if result == "error":
        if b"virus database is older than" in output:
            return "stale"
        if b"cl_load:" in output or b"Can't open file or directory" in output and b"Known viruses: 0" in output:
            return "database"
    return result


def _copy_window(source, target, length, checkpoint):
    # On local Linux filesystems let the kernel clone/copy the range. Avoid
    # retaining a GiB-sized input buffer on other systems and on USB drives.
    fast = getattr(os, "copy_file_range", None)
    with target.open("xb", buffering=0) as dst:
        while length:
            _check(checkpoint)
            count = min(length, _IO_SIZE)
            if fast:
                try:
                    done = fast(source.fileno(), dst.fileno(), count)
                except OSError as exc:
                    if exc.errno not in (errno.ENOSYS, errno.EOPNOTSUPP, errno.EXDEV, errno.EINVAL):
                        raise
                    fast = None
                    continue
            else:
                block = source.read(count)
                done = dst.write(block)
                if done != len(block):
                    raise OSError("Short write while preparing scan")
            if not done:
                raise OSError("Short read while preparing scan")
            length -= done


def _segments(exe, path, directory, before, checkpoint):
    # clamscan itself spools stdin to disk. Use one explicit private file so we
    # can confirm its byte count, keep it on the chosen volume and remove it.
    total = before[0]
    chunk = directory / "window.bin"
    width = min(_WINDOW, shutil.disk_usage(directory).free - 32 * _MIB)
    if width <= 2 * _OVERLAP:
        return "error"
    with path.open("rb", buffering=0) as source:
        initial = os.fstat(source.fileno())
        if (initial.st_dev, initial.st_ino) != before[1:3]:
            return "error"
        start = 0
        while start < total:
            length = min(width, total - start)
            source.seek(start)
            _copy_window(source, chunk, length, checkpoint)
            if _stamp(chunk)[0] != length or _stamp(path) != before:
                return "error"
            verdict = _run(exe, chunk, directory, checkpoint)
            chunk.unlink()
            if verdict != "clean":
                return verdict
            if start + length == total:
                return "clean"
            start += length - _OVERLAP
    return "error"


def scan(exe: Path, path: Path, checkpoint=None) -> str:
    """Only 'clean' is success. I/O, scanner and cancellation errors propagate."""
    _check(checkpoint)
    if not exe or not Path(exe).is_absolute() or Path(exe) != detect():
        return "error"
    path = Path(path).absolute()
    before = _stamp(path)
    suffix = Path(path.name.lower().removesuffix(".part")).suffix
    if before[0] > _WHOLE and suffix not in (".gguf", ".zim"):
        return "error"  # Never split an installer or generic archive.
    with tempfile.TemporaryDirectory(prefix=".spark-av-", dir=path.parent) as temp:
        directory = Path(temp)
        if before[0] <= _WHOLE:
            verdict = _run(exe, path, directory, checkpoint)
        else:
            verdict = _segments(exe, path, directory, before, checkpoint)
    _check(checkpoint)
    return verdict if _stamp(path) == before else "error"
