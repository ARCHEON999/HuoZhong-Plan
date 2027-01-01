"""Install a pinned ZIM reader and optionally llama.cpp on the target host.

Only prepare() may fetch files. Neither extraction nor verification runs any
downloaded code. Archives remain in packages/ for subsequent offline installs.
"""
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import platform
import re
import shutil
import stat
import sys
import sysconfig
import tarfile
import tempfile
import zipfile

import antivirus


def host():
    """Select a wheel for the running Python process, including Rosetta."""
    if (sys.implementation.name != "cpython" or not (3, 11) <= sys.version_info[:2] < (3, 16)
            or sys.maxsize < 2**32 or sysconfig.get_config_var("Py_GIL_DISABLED")):
        raise RuntimeError("请使用标准 64 位 CPython / Use standard 64-bit CPython 3.11–3.15")
    machine = platform.machine().lower()
    if sys.platform == "darwin":
        if int(platform.mac_ver()[0].split(".")[0] or "0") < 13:
            raise RuntimeError("需要 macOS 13 或更高版本 / Requires macOS 13+")
        if machine == "arm64":
            return "macos-arm64"
        if machine == "x86_64":
            return "macos-x64"
    if machine in ("amd64", "x86_64"):
        if sys.platform == "win32":
            return "windows-x64"
        if sys.platform == "linux":
            libc, version = platform.libc_ver()
            if libc == "glibc" and tuple(map(int, version.split(".")[:2])) >= (2, 27):
                return "linux-x64"
            raise RuntimeError("此版本需要 glibc / Requires glibc 2.27+")
    raise RuntimeError(f"未支持的平台 / Unsupported platform: {sys.platform} {machine}")


def _member(name):
    """Treat names as untrusted on both Windows and POSIX."""
    path = PurePosixPath(name)
    if (not path.parts or path.is_absolute() or "\\" in name or ":" in name
            or any(ord(c) < 32 for c in name)
            or any(p.endswith((" ", ".")) or re.fullmatch(
                r"(?i)con|prn|aux|nul|conin\$|conout\$|(?:com|lpt)[1-9¹²³]",
                p.split(".", 1)[0].rstrip()) for p in path.parts)):
        raise ValueError(f"不安全的路径 / Unsafe path: {name!r}")
    return path


def _unpack(archive, folder, limit):
    """Expand into a new private directory. Do not create actual links."""
    files, links = {}, {}
    used = 0

    def reserve(size):
        nonlocal used
        used += size
        if size < 0 or used > limit or len(files) + len(links) >= 4096:
            raise ValueError("压缩包过大 / Archive exceeds limits")

    def target(key):
        if key in files or key in links:
            raise ValueError(f"压缩包中有重复路径 / Duplicate archive member: {key}")
        dst = folder / key
        dst.parent.mkdir(parents=True, exist_ok=True)
        return dst

    def write(key, source, size):
        reserve(size)
        dst = target(key)
        with dst.open("xb") as out:
            shutil.copyfileobj(source, out, 1024 * 1024)
        if dst.stat().st_size != size:
            raise ValueError(f"文件不完整 / Incomplete file: {key}")
        files[key] = dst

    if archive.name.endswith(".tar.gz"):
        with tarfile.open(archive, "r:gz") as package:
            for m in package:
                if m.isdir():
                    continue  # Parent directories are created only as needed.
                key = _member(m.name)
                if m.isfile():
                    with package.extractfile(m) as src:
                        write(key, src, m.size)
                elif m.issym() or m.islnk():
                    reserve(0)
                    target(key)
                    dest = _member(m.linkname)
                    links[key] = key.parent / dest if m.issym() else dest
                else:
                    raise ValueError(f"不支持的文件类型 / Special file: {key}")
    else:
        with zipfile.ZipFile(archive) as package:
            for m in package.infolist():
                if m.is_dir():
                    continue
                key = _member(m.orig_filename)
                if stat.S_IFMT(m.external_attr >> 16) not in (0, stat.S_IFREG):
                    raise ValueError(f"禁止 ZIP 链接或特殊文件 / Unsafe ZIP member: {key}")
                with package.open(m) as src:
                    write(key, src, m.file_size)

    # Shared library aliases from the tarball also work on exFAT. Only
    # materialize a regular file already extracted from this exact archive.
    while links:
        for key, dest in list(links.items()):
            if dest in files:
                del links[key]
                with files[dest].open("rb") as src:
                    write(key, src, files[dest].stat().st_size)
                break
        else:
            raise ValueError("链接无法解析 / Missing or cyclic archive link")
    return files


def _check_path(path):
    """Reject symlinks, dangling links and Windows directory junctions."""
    try:
        st = path.lstat()
    except FileNotFoundError:
        return
    if (stat.S_ISLNK(st.st_mode)
            or getattr(st, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
        raise ValueError(f"拒绝使用链接 / Refusing linked path: {path}")


def _digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def _snapshot(folder):
    _check_path(folder)
    result = {}
    for child in folder.iterdir():
        _check_path(child)
        if child.is_dir():
            result[child.name] = _snapshot(child)
        elif child.is_file():
            if not child.name.startswith("._") and child.name != ".DS_Store":
                result[child.name] = _digest(child)
        else:
            raise ValueError(f"特殊文件 / Unexpected file: {child}")
    return result


def _install(root, archive, kind, server, guard):
    dst = root / kind
    _check_path(dst)
    with tempfile.TemporaryDirectory(prefix=".runtime-", dir=root) as temp:
        stage = Path(temp) / "files"
        stage.mkdir()
        files = _unpack(archive, stage, 180_000_000 if kind == "vendor" else 450_000_000)
        # Scan all unpacked files in private staging before granting execute
        # permission or making a directory importable. Check for quarantine,
        # changes to earlier files and new entries while the scan was running.
        snapshot = _snapshot(stage)
        for candidate in sorted(files.values()):
            _check_path(candidate)
            guard.scan(candidate, "unpack_scan")
        if _snapshot(stage) != snapshot:
            raise antivirus.Blocked(antivirus.INTERFERENCE)
        if kind == "engine":
            binaries = [p for p in stage.rglob(server) if p.is_file()]
            if len(binaries) != 1:
                raise ValueError("引擎文件异常 / Expected exactly one llama-server executable")
            binary = binaries[0]
            stage = binary.parent
            if os.name != "nt" and not os.access(binary, os.X_OK):
                binary.chmod(0o755)
        elif not any(f.is_file() and f.suffix in (".pyd", ".so") for f in stage.glob("libzim*")):
            raise ValueError("找不到阅读器 / Missing libzim extension")
        expected = _snapshot(stage)
        if dst.exists():
            if not dst.is_dir() or _snapshot(dst) != expected:
                raise FileExistsError(f"已有文件不同，请备份后移开 / Move existing files aside first: {dst}")
        else:
            stage.rename(dst)
        # Recheck the exact installed files after long model and book transfers.
        guard.runtime_checks.append(lambda: _snapshot(dst) == expected)


def prepare(root: Path, fetch, need_model: bool, *, guard=None):
    """fetch(item, directory) returns the local path to a verified archive."""
    key = host()
    if guard is None:
        guard = antivirus.preflight()
    catalog = json.loads(Path(__file__).with_name("runtimes.json").read_text(encoding="utf-8"))
    root = Path(root).absolute()
    _check_path(root)
    root.mkdir(parents=True, exist_ok=True)
    packages = root / "packages"
    _check_path(packages)
    packages.mkdir(exist_ok=True)
    server = "llama-server.exe" if key == "windows-x64" else "llama-server"
    for kind in ("vendor", "engine") if need_model else ("vendor",):
        item = catalog[key][kind]
        if _member(item["file"]).name != item["file"]:
            raise ValueError("压缩包名称异常 / Invalid archive filename")
        archive = packages / item["file"]
        _check_path(archive)
        _check_path(root / kind)
        result = Path(fetch(dict(item), packages))
        _check_path(archive)
        if (result.absolute() != archive or archive.stat().st_size != item["bytes"]
                or _digest(archive) != item["sha256"]):
            raise ValueError(f"安装包校验失败 / Invalid package: {archive.name}")
        guard.confirm(archive)
        _install(root, archive, kind, server, guard)
    return root / "engine" / server if need_model else None
