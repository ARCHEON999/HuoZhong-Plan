"""Require an explicit local antivirus verdict for each artifact. No network calls."""
import os
from pathlib import Path
import stat
import subprocess
import sys

import clamav
import defender


class Blocked(RuntimeError):
    """The installer must pause. Never try a mirror or a second engine on a finding."""


INTERFERENCE = ("文件被移走、修改或拒绝访问。请核对磁盘权限和杀毒软件的防护历史、隔离区。"
                " / File removed, changed or inaccessible. Check drive permissions, antivirus history and quarantine.")
UNAVAILABLE = ("没有可用的逐文件杀毒工具。请检查已安装的 ClamAV 和病毒库。"
               " / No supported scanner. Check the local ClamAV installation and its signature database.")


def detect():
    """Look only in trusted installation locations. Never accept a command from a plan."""
    try:
        if sys.platform == "win32":
            exe = defender.detect()
            if exe:
                return "Microsoft Defender", exe, defender.scan
        exe = clamav.detect()
        if exe:
            return "ClamAV", exe, clamav.scan
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError) as exc:
        raise Blocked(INTERFERENCE) from exc
    if sys.platform == "darwin":
        raise Blocked("XProtect 无法按文件返回查毒结果。请先准备可用的 ClamAV 和病毒库。"
                      " / XProtect has no per-file verdict. Set up ClamAV and its database first.")
    if sys.platform == "win32":
        raise Blocked("无法调用 Defender 或 ClamAV。请检查安全软件状态。360 等防护可能已接管。"
                      " / Defender and ClamAV unavailable. Check your security provider, including 360.")
    raise Blocked(UNAVAILABLE)


def info():
    try:
        return {"name": detect()[0], "error": ""}
    except Blocked as exc:
        return {"name": "", "error": str(exc)}


def identity(path):
    try:
        s = path.lstat()
    except OSError as exc:
        raise Blocked(INTERFERENCE) from exc
    if (not stat.S_ISREG(s.st_mode) or s.st_nlink != 1
            or getattr(s, "st_file_attributes", 0) & stat.FILE_ATTRIBUTE_REPARSE_POINT):
        raise Blocked(INTERFERENCE)
    return s.st_dev, s.st_ino, s.st_size, s.st_mtime_ns, s.st_ctime_ns


class Guard:
    """Transient scan records belong to this attempt only. Retries always rescan."""
    def __init__(self, notify=None, checkpoint=None):
        self.name, self.exe, self.run = detect()
        self.notify = notify
        self.checkpoint = checkpoint
        self.records = {}
        self.runtime_checks = []

    def scan(self, path, phase="scan", label=None):
        path = Path(path).absolute()
        before = identity(path)
        if self.checkpoint:
            self.checkpoint()
        if self.notify:
            self.notify(phase, label or path.name, self.name)
        try:
            if self.name == "ClamAV":
                verdict = self.run(self.exe, path, checkpoint=self.checkpoint)
            else:
                verdict = self.run(self.exe, path)
        except (PermissionError, FileNotFoundError) as exc:
            raise Blocked(INTERFERENCE) from exc
        except (OSError, subprocess.SubprocessError, ValueError):
            verdict = "error"
        if verdict == "threat":
            raise Blocked(f"{self.name} 报告威胁，已停止。请查看防护历史，勿打开或恢复该文件。"
                          f" / {self.name} reported a threat. Check protection history. Do not open or restore the file.")
        if verdict == "database":
            raise Blocked("ClamAV 无法加载病毒库。请让本机 AI 检查病毒库位置和读取权限，缺库时用官方工具更新并试扫。"
                          " / ClamAV cannot load its database. Ask your desktop AI to check the path and permissions, fetch missing definitions with the official updater and test again.")
        if verdict == "stale":
            raise Blocked("ClamAV 报告病毒库过旧。请让本机 AI 用官方工具更新、复查并试扫。"
                          " / ClamAV reports outdated definitions. Ask your desktop AI to update them with the official tool, recheck and test again.")
        if verdict != "clean":
            raise Blocked(f"{self.name} 未能确认扫描通过。请检查病毒库、访问权限、扫描限制和防护记录。"
                          f" / No clean result from {self.name}. Check definitions, permissions, limits and protection history.")
        if identity(path) != before:
            raise Blocked(INTERFERENCE)
        if self.checkpoint:
            self.checkpoint()
        if phase == "scan":
            self.records[path] = before

    def promoted(self, part, final):
        # A same-folder rename changes ctime, but must preserve the actual file.
        prior = self.records.pop(part.absolute())
        now = identity(final)
        if prior[:4] != now[:4]:
            raise Blocked(INTERFERENCE)
        self.records[final.absolute()] = now

    def confirm(self, path):
        path = path.absolute()
        if path not in self.records:
            self.scan(path)
        elif identity(path) != self.records[path]:
            raise Blocked(INTERFERENCE)

    def recheck(self):
        for path in self.records:
            self.confirm(path)
        for check in self.runtime_checks:
            try:
                if not check():
                    raise Blocked(INTERFERENCE)
            except (OSError, ValueError) as exc:
                raise Blocked(INTERFERENCE) from exc


def preflight(notify=None, checkpoint=None):
    """Probe a known, public project file. Refuse unusable engines before any transfer."""
    guard = Guard(notify, checkpoint)
    guard.scan(Path(__file__).resolve().with_name("catalog.json"), phase="preflight")
    return guard
