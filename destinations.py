"""Read-only destination discovery. Paths originate on the host, never in a browser."""
from __future__ import annotations

import ctypes
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys

from runtime import _check_path

_MARKER = "ARK_VOLUME_INFO.json"
_FAT = {"fat", "fat12", "fat16", "fat32", "msdos", "msdosfs", "vfat"}
_SYSTEM = {"macintosh hd", "recovery", "preboot", "vm", "update", "system volume information"}
_UNSAFE = "请选择已挂载、可写的本地磁盘 / Choose a mounted, writable local disk"


def memory_gb() -> int:
    """Physical RAM, rounded to GiB. Fall back to a conservative planning value."""
    try:
        if os.name == "nt":
            class Memory(ctypes.Structure):
                _fields_ = [("size", ctypes.c_uint32), ("load", ctypes.c_uint32),
                            ("total", ctypes.c_uint64), ("rest", ctypes.c_uint64 * 6)]
            value = Memory()
            value.size = ctypes.sizeof(value)
            if not ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(value)):
                return 4
            total = value.total
        else:
            total = os.sysconf("SC_PHYS_PAGES") * os.sysconf("SC_PAGE_SIZE")
        return round(total / 2**30) if total >= 2**30 else 4
    except (AttributeError, OSError, ValueError):
        return 4


def _linux_mounts():
    # The kernel escapes spaces, tabs, newlines and backslashes in mount paths.
    with open("/proc/self/mountinfo", encoding="utf-8", errors="surrogateescape") as table:
        for line in table:
            left, _, right = line.partition(" - ")
            fields, fs = left.split(), right.split()
            if len(fields) < 6 or len(fs) < 2:
                continue
            name = re.sub(r"\\([0-7]{3})", lambda m: chr(int(m[1], 8)), fields[4])
            yield Path(name), fs[0], fs[1], "ro" in fields[5].split(",")


def _mac_disk(path):
    # Darwin statfs64 reports the actual volume even for APFS firmlinks.
    class StatFS(ctypes.Structure):
        _fields_ = [("sizes", ctypes.c_uint32 * 2), ("counts", ctypes.c_uint64 * 5),
                    ("fsid", ctypes.c_uint32 * 2), ("owner", ctypes.c_uint32),
                    ("type", ctypes.c_uint32), ("flags", ctypes.c_uint32),
                    ("subtype", ctypes.c_uint32), ("name", ctypes.c_char * 16),
                    ("mount", ctypes.c_char * 1024), ("unused", ctypes.c_char * 2048)]
    lib = ctypes.CDLL(None, use_errno=True)
    statfs = getattr(lib, "statfs$INODE64", None) or lib.statfs
    info = StatFS()
    if statfs(os.fsencode(path), ctypes.byref(info)) != 0:
        raise OSError(ctypes.get_errno(), _UNSAFE)
    if not info.flags & 0x1000 or info.flags & 1:  # MNT_LOCAL, MNT_RDONLY
        raise ValueError(_UNSAFE)
    return Path(os.fsdecode(info.mount)), os.fsdecode(info.name).lower()


def _windows_disk(path):
    kernel = ctypes.windll.kernel32
    anchor = path.anchor
    if not re.fullmatch(r"[a-zA-Z]:[\\/]", anchor) or kernel.GetDriveTypeW(anchor) not in (2, 3):
        raise ValueError(_UNSAFE)
    serial = ctypes.c_uint32()
    flags = ctypes.c_uint32()
    fs = ctypes.create_unicode_buffer(64)
    if not kernel.GetVolumeInformationW(anchor, None, 0, ctypes.byref(serial), None,
                                        ctypes.byref(flags), fs, len(fs)) or flags.value & 0x80000:
        raise ValueError(_UNSAFE)
    return Path(anchor), fs.value.lower(), str(serial.value)


def _disk(parent):
    if os.name == "nt":
        return _windows_disk(parent)
    if sys.platform == "darwin":
        mount, fs = _mac_disk(parent)
        if parent.is_relative_to("/Volumes") and not mount.is_relative_to("/Volumes"):
            raise ValueError(_UNSAFE)  # A removed drive may leave an ordinary folder.
    elif sys.platform == "linux":
        entries = [m for m in _linux_mounts() if parent.is_relative_to(m[0])]
        if not entries:
            raise ValueError(_UNSAFE)
        mount, fs, source, readonly = max(reversed(entries), key=lambda m: len(m[0].parts))
        local = {"ext2", "ext3", "ext4", "btrfs", "xfs", "f2fs", "zfs", "ntfs",
                 "ntfs3", "exfat", "hfsplus", "overlay", "bcachefs"} | _FAT
        if readonly or (fs not in local and not (fs == "fuseblk" and source.startswith("/dev/"))):
            raise ValueError(_UNSAFE)
        if _media(parent) and not _media(mount):
            raise ValueError(_UNSAFE)
    else:
        raise ValueError(_UNSAFE)
    if os.statvfs(parent).f_flag & os.ST_RDONLY:
        raise ValueError(_UNSAFE)
    return mount, fs, str(parent.stat().st_dev)


def _media(path):
    return any(path.is_relative_to(base) for base in ("/media", "/run/media", "/mnt"))


def _drives():
    if os.name == "nt":
        mask = ctypes.windll.kernel32.GetLogicalDrives()
        system = os.environ.get("SystemDrive", "C:").upper()
        for n in range(26):
            letter = chr(65 + n) + ":"
            if mask & (1 << n) and letter != system:
                yield Path(letter + "/")
    elif sys.platform == "darwin":
        yield from Path("/Volumes").iterdir()
    elif sys.platform == "linux":
        for mount, _, _, _ in _linux_mounts():
            if _media(mount):
                yield mount


def inspect_target(root: Path) -> dict:
    """Recompute path, mount identity and free space immediately before use.

    A marker is only a candidate. The builder checks its exact set and volume
    before writing. Discovery never opens a user's files or creates directories.
    """
    root = Path(root)
    parent = root.parent
    if (not root.is_absolute() or ".." in root.parts or not root.name
            or str(root).startswith(("//", "\\\\")) or any(ord(c) < 32 for c in str(root))):
        raise ValueError(_UNSAFE)
    if os.name == "nt":
        if parent == Path(os.environ.get("SystemDrive", "C:") + "/"):
            raise ValueError(_UNSAFE)
        _windows_disk(parent)  # Reject remote drives before touching their contents.
    elif parent == Path("/") or parent == Path("/Volumes"):
        raise ValueError(_UNSAFE)
    for path in reversed(root.parents):
        _check_path(path)
    if not parent.is_dir():
        raise ValueError(_UNSAFE)
    mount, fs, device = _disk(parent)
    if mount.name.casefold() in _SYSTEM:
        raise ValueError(_UNSAFE)
    _check_path(root)  # Do not probe a Spark directory on a rejected network share.
    probe = root if root.exists() else parent
    if not probe.is_dir() or not os.access(probe, os.W_OK | os.X_OK):
        raise ValueError(_UNSAFE)
    if root.exists():
        if os.path.ismount(root) or root.stat().st_dev != parent.stat().st_dev:
            raise ValueError(_UNSAFE)
        if any(root.iterdir()):
            marker = root / _MARKER
            _check_path(marker)
            if (not marker.is_file() or marker.stat().st_nlink != 1
                    or not 0 < marker.stat().st_size <= 1024):
                raise ValueError("目标非空且无火种标记 / Nonempty destination without a Spark marker")
    kind = "local" if root == Path.home() / "Spark" else "drive" if mount == parent else "folder"
    label = "本机 / Local" if kind == "local" else (parent.name or parent.drive)
    return {"path": str(root), "kind": kind, "free": shutil.disk_usage(probe).free,
            "device": hashlib.sha256(f"{sys.platform}:{device}".encode()).hexdigest()[:24],
            "label": label[:48], "max_file": 2**32 - 1 if fs in _FAT else None}


def scan() -> list[Path]:
    """One destination per mounted filesystem. Prefer the user's home folder."""
    result, seen = [], set()
    parents = [Path.home()]
    try:
        parents.extend(_drives())
    except OSError:
        pass
    for parent in parents:
        try:
            root = parent / "Spark"
            item = inspect_target(root)
            if item["kind"] != "folder" and item["device"] not in seen:
                result.append(root)
                seen.add(item["device"])
        except (OSError, ValueError):
            continue
    return result


def _choose():
    if sys.platform == "darwin":
        script = ('try\nset d to choose folder with prompt "选择火种存放位置 / Choose a Spark folder"'
                  '\nreturn POSIX path of d\non error number -128\nreturn ""\nend try')
        return subprocess.check_output(["/usr/bin/osascript", "-e", script],
                                       encoding="utf-8", stderr=subprocess.PIPE).rstrip("\n")
    script = """import json, tkinter as tk
from tkinter import filedialog
root = tk.Tk()
root.withdraw()
print(json.dumps(filedialog.askdirectory(title='选择火种存放位置 / Choose a Spark folder', mustexist=True)))
root.destroy()"""
    return json.loads(subprocess.check_output([sys.executable, "-I", "-B", "-c", script],
                                              stderr=subprocess.PIPE))


def pick_folder() -> Path | None:
    try:
        choice = _choose()
    except (OSError, ValueError, subprocess.SubprocessError) as e:
        raise RuntimeError("无法打开选择框，请检查图形环境和 Tk，或使用已列出的盘。"
                           " / Picker unavailable. Check the desktop and Tk, or select a listed drive.") from e
    if not choice:
        return None
    selected = Path(choice)
    chosen_kit = selected.name.casefold() == "spark" and not (
        selected.parent == Path("/Volumes") or (sys.platform == "linux" and _media(selected)
            and any(row[0] == selected for row in _linux_mounts())))
    root = selected if chosen_kit else selected / "Spark"
    inspect_target(root)
    return root
