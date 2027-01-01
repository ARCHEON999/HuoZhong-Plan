"""Read-only adapter for a local Windows Defender custom file scan.

Microsoft documents exit 0 for *both* no malware and successful remediation,
and 2 for both malware and errors. Never trust an exit code in isolation.
https://learn.microsoft.com/defender-endpoint/command-line-arguments-microsoft-defender-antivirus
"""
import ctypes
import os
from pathlib import Path, PureWindowsPath
import re
import stat
import subprocess
import sys

TIMEOUT = 600


def _running():
    """Query the local Service Control Manager. Never start or reconfigure a service."""
    from ctypes import wintypes as w
    api = ctypes.WinDLL("advapi32.dll", winmode=0x800)  # LOAD_LIBRARY_SEARCH_SYSTEM32
    api.OpenSCManagerW.argtypes = [w.LPCWSTR, w.LPCWSTR, w.DWORD]
    api.OpenSCManagerW.restype = w.HANDLE
    api.OpenServiceW.argtypes = [w.HANDLE, w.LPCWSTR, w.DWORD]
    api.OpenServiceW.restype = w.HANDLE
    api.QueryServiceStatus.argtypes = [w.HANDLE, ctypes.POINTER(w.DWORD)]
    api.QueryServiceStatus.restype = w.BOOL
    api.CloseServiceHandle.argtypes = [w.HANDLE]
    api.CloseServiceHandle.restype = w.BOOL
    manager = api.OpenSCManagerW(None, None, 1)  # SC_MANAGER_CONNECT
    if not manager:
        return False
    try:
        service = api.OpenServiceW(manager, "WinDefend", 4)  # SERVICE_QUERY_STATUS
        if not service:
            return False
        try:
            status = (w.DWORD * 7)()  # SERVICE_STATUS.dwCurrentState is the second DWORD.
            return bool(api.QueryServiceStatus(service, status)) and status[1] == 4
        finally:
            api.CloseServiceHandle(service)
    finally:
        api.CloseServiceHandle(manager)


def _companion(image):
    # The absolute service path comes from HKLM, never PATH, ProgramData
    # environment overrides, the selected drive, or a web request.
    if not isinstance(image, str):
        return None
    image = image.strip()
    if image.startswith('"') and image.endswith('"'):
        image = image[1:-1]
    pattern = (r"[A-Z]:\\(?:Program Files\\Windows Defender|ProgramData\\Microsoft\\Windows "
               r"Defender\\Platform\\[0-9]+(?:\.[0-9]+){3}(?:-[0-9]+)?)\\MsMpEng\.exe")
    if not re.fullmatch(pattern, image, re.IGNORECASE | re.ASCII):
        return None
    return PureWindowsPath(image).with_name("MpCmdRun.exe")


def _regular(path):
    """Require a plain local file. Do not follow junctions or symlinks."""
    if not path.is_absolute() or ".." in path.parts or any(ord(c) < 32 for c in str(path)):
        raise ValueError("Expected an absolute file path")
    if sys.platform == "win32" and (not re.fullmatch("[a-zA-Z]:", path.drive)
                                    or ":" in str(path)[2:]):
        raise ValueError("Expected a local file path")
    for part in [*reversed(path.parents), path]:
        info = part.lstat()
        if (stat.S_ISLNK(info.st_mode) or
                getattr(info, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
            raise ValueError("Linked or redirected path")
    if not stat.S_ISREG(info.st_mode):
        raise ValueError("Expected one file")
    return info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns


def detect():
    """Use only MpCmdRun next to the registered, running Defender service."""
    if sys.platform != "win32":
        return None
    try:
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Services\WinDefend") as key:
            if winreg.QueryValueEx(key, "Start")[0] == 4:  # SERVICE_DISABLED
                return None
            candidate = _companion(winreg.QueryValueEx(key, "ImagePath")[0])
        if not candidate or not _running():
            return None
        exe = Path(candidate)
        _regular(exe.with_name("MsMpEng.exe"))
        _regular(exe)
        return exe
    except (ImportError, OSError, ValueError, AttributeError):
        return None


def _report(text, filename, code):
    """Only an entire, unambiguous transcript for this exact file may pass.

    Console wording is not a stable API. Unknown formats, extra warning lines,
    skipped files and ambiguous status codes must all stop installation.
    """
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    if code not in (0, 2):
        return "error"
    if any(re.fullmatch(r"(?:Threat|威胁名称|威胁)\s*[:：]\s*\S.+", line, re.I)
           for line in lines):
        return "threat"
    if len(lines) != 3:
        return "error"
    start, finish, result = lines
    name = re.escape(filename)
    if (start, finish) == ("Scan starting...", "Scan finished."):
        if re.fullmatch(rf"Scanning {name} found [1-9][0-9]* threats?\.", result):
            return "threat"
        if code == 0 and result == f"Scanning {filename} found no threats.":
            return "clean"
    if (re.fullmatch(r"(?:开始扫描|正在启动扫描|扫描正在启动)(?:\.{3}|…+)", start)
            and re.fullmatch(r"扫描(?:已)?完成[。.]?", finish)):
        if re.fullmatch(rf"(?:正在)?扫描 *{name} *(?:时)?[，, ]*发现了? *[1-9][0-9]* *个威胁[。.]?", result):
            return "threat"
        if code == 0 and re.fullmatch(
                rf"(?:正在)?扫描 *{name} *(?:时)?[，, ]*未发现(?:任何)?威胁[。.]?", result):
            return "clean"
    return "error"


def _verdict(proc, path):
    if proc.stderr or not proc.stdout or len(proc.stdout) > 65536:
        return "error"
    # Redirected Windows tool output can use OEM, ANSI or Unicode. Never
    # replace malformed bytes or treat an untranslated exit 0 as proof.
    for encoding in ("utf-8-sig", "utf-16", "utf-16-le", "oem", "mbcs"):
        try:
            text = proc.stdout.decode(encoding, errors="strict")
        except (UnicodeError, LookupError):
            continue
        result = _report(text, str(path), proc.returncode)
        if result != "error":
            return result
    return "error"


def scan(exe: Path, path: Path):
    """Inspect one file without requesting elevation, removal or settings changes.

    A timeout or process error propagates to the caller, never as a clean scan.
    """
    exe, path = Path(exe), Path(path)
    if detect() != exe:
        return "error"
    try:
        before = _regular(path)
    except (OSError, ValueError):
        return "error"
    args = [str(exe), "-Scan", "-ScanType", "3", "-File", str(path), "-DisableRemediation"]
    proc = subprocess.run(args, shell=False, check=False, cwd=str(exe.parent),
                          stdin=subprocess.DEVNULL, capture_output=True, timeout=TIMEOUT,
                          env=dict(os.environ, PATH=str(exe.parent)),
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
    verdict = _verdict(proc, path)
    if verdict == "clean":
        try:
            if detect() != exe or _regular(path) != before:
                return "error"
        except (OSError, ValueError):
            return "error"
    return verdict
