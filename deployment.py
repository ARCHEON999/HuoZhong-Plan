"""Loopback installer. Browsers choose opaque target IDs and approve a server-side plan."""
from dataclasses import dataclass
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import threading
import time
import webbrowser

import antivirus
import destinations
import direct
import planner
import runtime
import spark

HERE = planner.HERE
EXPIRED = "硬盘或方案已变化，请刷新并重新预览 / Drive or plan changed. Refresh and preview again."
BUSY = "当前任务尚未停止 / A task is still active"


@dataclass(frozen=True)
class Target:
    root: Path
    device: str

    def check(self):
        fresh = destinations.inspect_target(self.root)
        if fresh["device"] != self.device or Path(fresh["path"]) != self.root:
            raise ValueError(EXPIRED)
        return fresh


@dataclass(frozen=True)
class Job:
    plan: dict
    targets: tuple
    packages: tuple

    def validate(self):
        # Two folders can draw on the very same free space. Count it only once.
        used = {}
        if len(self.targets) != len(self.plan["volumes"]) or not self.targets:
            raise ValueError("请为每一卷选择硬盘或文件夹 / Select a destination for each volume")
        for n, target in enumerate(self.targets, 1):
            root = target.root
            if any(root == other.root or root in other.root.parents or other.root in root.parents
                   for other in self.targets[:n-1]):
                raise ValueError("不能使用重复或嵌套的目标目录 / Duplicate or nested destinations")
            current = target.check()
            limit = current["max_file"]
            if limit and any(a["bytes"] > limit for a in self.plan["volumes"][n-1]["items"]):
                raise ValueError(f"卷 {n} 不支持这么大的文件 / Volume {n} cannot store this file size")
            required = spark.space(root, self.plan, n)
            used[target.device] = used.get(target.device, 0) + required
            if used[target.device] > current["free"]:
                raise ValueError(f"第 {n} 卷所在磁盘空间不足 / Insufficient shared space on volume {n}")


class Paused(RuntimeError):
    pass


def packages_for(p):
    key = runtime.host()
    if key.split("-")[0] != {"mac": "macos"}.get(p["config"]["platform"], p["config"]["platform"]):
        raise ValueError("请在运行火种的电脑上制作，系统应与本机一致 / Select this computer's operating system")
    catalog = json.loads(planner.load(HERE / "runtimes.json"))[key]
    return (catalog["vendor"],) + ((catalog["engine"],) if p["model"] != "none" else ())


def existing_volume(root):
    marker = root / spark.MARKER
    runtime._check_path(marker)
    if not marker.exists():
        return None
    saved = root / "plan.json"
    runtime._check_path(saved)
    if not marker.is_file() or marker.stat().st_size > 1024 or not saved.is_file() or saved.stat().st_size > 512000:
        raise ValueError("无法确认旧分卷 / Invalid existing volume")
    p, n = spark.identify(root)
    return dict(index=n, set_id=p["set_id"], config=p["config"])


class Installer:
    """Own one job at a time. No API accepts a URL, shell command or destination path."""
    def __init__(self, open_browser=True):
        self.browser = open_browser
        self.mutex = threading.RLock()
        self.pick_lock = threading.Lock()
        self.targets = {}
        self.chosen = set()
        self.ticket = self.preview_job = self.job = None
        self.worker = self.reader = None
        self.cancel = threading.Event()
        self.closed = False
        self.view = dict(state="idle", phase="check", done=0, total=0, speed=0, volume=1,
                         file="", error="", url="", paths=[], scanner="", scanned=0)
        self.actions = {
            "/setup": self.setup, "/pick": self.pick, "/plan": self.preview, "/start": self.start,
            "/status": self.status, "/pause": self.pause, "/resume": self.resume,
            "/open": self.status, "/stop": self.stop_reader, "/quit": self.request_exit
        }

    def pick(self, data):
        if not self.pick_lock.acquire(False):
            raise RuntimeError("已有文件夹选择窗口 / Folder picker is open")
        try:
            selected = destinations.pick_folder()
            if selected:
                destinations.inspect_target(selected)
                with self.mutex:
                    self.chosen.add(selected)
            return self.setup({}, selected)
        finally:
            self.pick_lock.release()

    def setup(self, data, selected=None):
        warning = ""
        try:
            runtime.host()
        except RuntimeError as exc:
            warning = str(exc)
        platform = {"darwin": "mac", "win32": "windows"}.get(sys.platform, "linux")
        result = dict(platform=platform, ram=destinations.memory_gb(), targets=[], warning=warning, antivirus=antivirus.info(),
                      catalog=json.loads(planner.load(HERE / "catalog.json")))
        with self.mutex:
            roots = list(dict.fromkeys([*destinations.scan(), *sorted(self.chosen)]))
            known = {v:k for k,v in self.targets.items()}
            current = {}
            for root in roots:
                try:
                    info = destinations.inspect_target(root)
                    target = Target(Path(info["path"]), info["device"])
                except (OSError, ValueError, RuntimeError):
                    if root == selected:
                        raise
                    continue
                key = known.get(target) or secrets.token_urlsafe(18)
                if key in current:
                    continue
                current[key] = target
                row = dict(id=key, name=info["label"], path=str(target.root), free=info["free"],
                           kind=info["kind"], existing=None, error="")
                try:
                    row["existing"] = existing_volume(target.root)
                except (OSError, ValueError, TypeError, KeyError, RuntimeError, RecursionError):
                    row["error"] = "已有其他内容，请另选目录 / Existing files. Choose another folder."
                result["targets"].append(row)
                if root == selected:
                    result["picked"] = key
            self.targets = current
        return result

    def preview(self, data):
        with self.mutex:
            self.ticket = self.preview_job = None
            p = planner.plan(data)
            result = dict(p, runtime_bytes=0, ticket="", paths=[], blocked="", antivirus=antivirus.info())
            try:
                packages = packages_for(p)
                result["runtime_bytes"] = sum(a["bytes"] for a in packages)
                ids = data.get("targets", [])
                if not isinstance(ids, list) or not all(isinstance(x, str) and x in self.targets for x in ids):
                    raise ValueError("请先选择实际的目标目录 / Select actual destinations first")
                targets = tuple(self.targets[x] for x in ids)
                job = Job(p, targets, packages)
                result["paths"] = [str(t.root) for t in targets]
                job.validate()
                self.preview_job = job
                self.ticket = result["ticket"] = secrets.token_urlsafe(24)
            except (OSError, ValueError, RuntimeError) as exc:
                result["blocked"] = str(exc)
        return result

    def status(self, data=None):
        with self.mutex:
            if self.view["state"] == "done" and self.reader and self.reader.poll() is not None:
                self.reader = None
                self.view.update(state="error", url="", error="工作台已退出 / Reading room closed")
            return dict(self.view)

    def update(self, **kwargs):
        with self.mutex:
            self.view.update(kwargs)

    def start(self, data):
        with self.mutex:
            if not self.ticket or data.get("ticket") != self.ticket or set(data) != {"ticket"}:
                raise ValueError(EXPIRED)
            job = self.preview_job
            self.ticket = self.preview_job = None
            return self._begin(job)

    def resume(self, data):
        with self.mutex:
            if not self.job or self.view["state"] not in ("paused", "blocked", "error", "stopped"):
                raise ValueError(EXPIRED)
            return self._begin(self.job)

    def _begin(self, job):
        if self.closed or self.reader or (self.worker and self.worker.is_alive()):
            raise RuntimeError(BUSY)
        job.validate()
        self.job = job
        self.cancel.clear()
        size = sum(v["used"] for v in job.plan["volumes"]) + sum(a["bytes"] for a in job.packages)
        self.view.update(state="running", phase="preflight", file="", volume=1, done=0, total=size,
                         scanner="", scanned=0, speed=0, error="", url="", paths=[str(t.root) for t in job.targets])
        self.worker = threading.Thread(target=self._run, args=(job,), name="spark-build", daemon=True)
        self.worker.start()
        return dict(self.view)

    def pause(self, data):
        with self.mutex:
            if self.view["state"] == "running":
                self.cancel.set()
                self.view.update(state="pausing")
            return self.status()

    def checkpoint(self):
        if self.cancel.is_set():
            raise Paused()

    def _run(self, job):
        try:
            self._install(job)
            self.checkpoint()
            self.update(phase="launch", volume=1, file="", speed=0)
            url = self._launch(job)
            with self.mutex:
                self.checkpoint()
                self.view.update(state="done", phase="ready", url=url, done=self.view["total"])
            if self.browser:
                try:
                    webbrowser.open(url)
                except (OSError, webbrowser.Error):
                    pass
        except Exception as exc:
            self._close_reader()
            phase = self.status()["phase"]
            if (isinstance(exc, (antivirus.Blocked, PermissionError, FileNotFoundError))
                    or (phase in ("scan", "unpack_scan", "preflight", "verify") and not isinstance(exc, Paused))):
                msg = str(exc) if isinstance(exc, antivirus.Blocked) else antivirus.INTERFERENCE
                if phase == "verify" and isinstance(exc, ValueError):
                    msg = "文件校验未通过，请核对来源。 / Integrity check failed. Verify the source."
                self.update(state="blocked", error=msg, speed=0, url="")
            elif self.cancel.is_set():
                self.update(state="paused", speed=0, url="")
            else:
                self.update(state="error", error=str(exc)[:500] or type(exc).__name__, speed=0, url="")

    def _install(self, job):
        completed = 0
        def announce(phase, file, name):
            self.update(phase=phase, file=file, scanner=name, speed=0)

        guard = antivirus.preflight(announce, self.checkpoint)
        for n, target in enumerate(job.targets, 1):
            self.checkpoint()
            target.check()
            self.update(volume=n, phase="check", file="", speed=0)
            spark.stage(target.root, job.plan, n)
            spark.begin_scan(target.root, job.plan, n)
            if n == 1:
                spark.begin_scan(target.root, job.plan, n, 1)

        def receive(item, directory):
            nonlocal completed
            self.checkpoint()
            target.check()
            self.update(phase="check", file=item["file"], speed=0, done=completed)
            then, last = time.monotonic(), None
            checked_at, reported_at = then, 0.0

            def report(phase, count, total):
                nonlocal last, checked_at, reported_at
                self.checkpoint()
                now = time.monotonic()
                if phase == "download" and last is None:
                    last = count
                if count in (0, total) or now - reported_at >= 0.2:
                    reported_at = now
                    if now - checked_at >= 3:
                        # Recheck the selected device, including after a long read.
                        target.check()
                        checked_at = now
                    speed = 0
                    if phase == "download" and now - then > 0.1:
                        speed = int(max(0, count - last) / (now - then))
                    self.update(phase=phase, done=completed + (count if phase == "download" else total),
                                verified=count if phase == "verify" else 0, file_bytes=total, speed=speed)

            path = direct.fetch(item, directory, progress=report, guard=guard)
            guard.confirm(path)
            completed += item["bytes"]
            self.update(done=completed, phase="install", speed=0, scanned=len(guard.records))
            self.checkpoint()
            target.check()
            return path

        # Install the pinned runtime first to catch OS or connection issues early.
        target = job.targets[0]
        self.update(volume=1, phase="install")
        runtime.prepare(target.root, receive, job.plan["model"] != "none", guard=guard)
        for n, target in enumerate(job.targets, 1):
            self.update(volume=n, speed=0)
            for item in job.plan["volumes"][n-1]["items"]:
                receive(item, target.root / "data")
        for target in job.targets:
            target.check()
        self.checkpoint()
        guard.recheck()
        for n in range(len(job.targets), 0, -1):
            spark.finish_scan(job.targets[n-1].root, job.plan, n)
        spark.finish_scan(job.targets[0].root, job.plan, 1, 1)

    def _launch(self, job):
        # The child imports verified native extensions in its own interpreter.
        # Its stdin closes with the installer, so it can also reap its model.
        cmd = [sys.executable, "-B", "-s", "-u", str(HERE / "deployment.py"), "--worker"]
        proc = subprocess.Popen(cmd, cwd=HERE, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                encoding="utf-8", env={**os.environ, "PYTHONIOENCODING":"utf-8"})
        self.reader = proc
        proc.stdin.write(json.dumps({"config":job.plan["config"], "roots":[str(t.root) for t in job.targets]}) + "\n")
        proc.stdin.flush()
        reply = proc.stdout.readline()
        if not reply:
            raise RuntimeError("工作台启动失败，请检查卷和执行权限 / Failed to launch. Check drive permissions.")
        message = json.loads(reply)
        if message.get("blocked"):
            raise antivirus.Blocked(antivirus.INTERFERENCE)
        if "error" in message:
            raise RuntimeError(message["error"])
        return f"http://127.0.0.1:{int(message['port'])}/"

    def _close_reader(self):
        proc, self.reader = self.reader, None
        if proc:
            proc.stdin.close()
            try:
                proc.wait(timeout=20)
            except subprocess.TimeoutExpired:
                proc.terminate()
                proc.wait(timeout=10)
            finally:
                proc.stdout.close()

    def stop_reader(self, data):
        with self.mutex:
            if self.view["state"] == "done":
                self._close_reader()
                self.view.update(state="stopped", url="", speed=0)
            return dict(self.view)

    def request_exit(self, data=None):
        with self.mutex:
            if self.view["state"] in ("running", "pausing", "done"):
                raise RuntimeError(BUSY)
            self.closed = True
            return {"ok": True}

    def close(self):
        with self.mutex:
            self.closed = True
            self.cancel.set()
        if self.worker:
            self.worker.join(timeout=3)
        self._close_reader()


def reader():
    """Use the trusted application code, never Python scripts supplied by a volume."""
    engine = server = None
    try:
        info = json.loads(sys.stdin.readline())
        p = planner.plan(info["config"])
        roots = {i: Path(root) for i, root in enumerate(info["roots"], 1)}
        root = roots[1]
        for i, path in roots.items():
            spark.check_ready(path)
            if spark.identify(path) != (p, i):
                raise ValueError(EXPIRED)
        runtime._check_path(root / "vendor")
        # Import application modules from here, with only libzim from the volume.
        sys.path.insert(1, str(root / "vendor"))
        import hub
        if hub.Archive is None:
            raise RuntimeError("离线阅读器载入失败 / Failed to load the offline reader")
        model = next((a for a in p["volumes"][0]["items"] if a["group"] == "model"), None)
        if model:
            engine = spark.start_engine(root, model)
        hub.AI_ENABLED = bool(engine)
        server = hub.make_server(p, roots, 0)
        threading.Thread(target=server.serve_forever, daemon=True).start()
        print(json.dumps({"port":server.server_port}), flush=True)
        while sys.stdin.readline():
            pass
    except Exception as exc:
        print(json.dumps({"error": str(exc)[:500],
                          "blocked": isinstance(exc, (PermissionError, FileNotFoundError, antivirus.Blocked))}), flush=True)
    finally:
        if server:
            server.shutdown()
            server.server_close()
        spark.stop(engine)


if __name__ == "__main__" and sys.argv[1:] == ["--worker"]:
    reader()
