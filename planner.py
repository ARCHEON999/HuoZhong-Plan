"""Deterministic offline packing for whole ZIM files. No network or disk writes."""
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import math
import os
from pathlib import Path
import re
import secrets
import webbrowser

HERE = Path(__file__).resolve().parent
GB = 10**9
GROUPS = ("learn", "reference", "survival", "health", "agriculture", "industry",
          "science", "digital", "maps", "culture")
RAM = {"0.6b": 4, "1.7b": 6, "4b": 8, "8b": 16, "14b": 24, "30b-a3b": 32, "32b": 48}
APP = GB  # libzim, llama.cpp, compressed installers and temporary space


def load(path):
    return Path(path).read_text(encoding="utf-8-sig")


def encode(data):
    return json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False) + "\n"


def title(s):
    if not isinstance(s, str) or not 1 <= len(s.strip()) <= 96 or not s.isprintable():
        raise ValueError("请填写 1–96 个可打印字符 / Enter 1–96 printable characters")
    return s.strip()


def config(raw):
    if not isinstance(raw, dict):
        raise ValueError("配置无效 / Invalid options")
    dirs = raw.get("volumes")
    if not isinstance(dirs, list) or not 1 <= len(dirs) <= 16:
        raise ValueError("支持 1–16 个分卷 / Use 1–16 volumes")
    vols = []
    for i, d in enumerate(dirs, 1):
        gb = d.get("gb") if isinstance(d, dict) else None
        if type(gb) not in (int, float) or not 0 < gb <= 1000000 or not math.isfinite(gb):
            raise ValueError("请填写有效的可用 GB / Enter a positive budget in GB")
        vols.append({"label": title(d.get("label", f"Spark {i}")), "gb": float(gb)})
    ram = raw.get("ram", 16)
    platform = raw.get("platform", "mac")
    lang = raw.get("prefer", "zh")
    groups = raw.get("groups", list(GROUPS))
    model = raw.get("model", "auto")
    if (type(ram) is not int or not 1 <= ram <= 4096 or lang not in ("zh", "en")
            or platform not in ("mac", "windows", "linux") or model not in ("auto", "none", *RAM)
            or not isinstance(groups, list) or not groups or not all(g in GROUPS for g in groups)):
        raise ValueError("检查系统、内存、语言、方向及模型 / Check platform, RAM, language, subjects and model")
    return dict(name=title(raw.get("name", "火种计划 · Project Spark")), platform=platform,
                ram=ram, prefer=lang, model=model, groups=[g for g in GROUPS if g in groups], volumes=vols)


def plan(raw):
    cfg = config(raw)
    volumes = []
    for n, v in enumerate(cfg["volumes"], 1):
        capacity = int(v["gb"] * GB)
        budget = capacity * 96 // 100 - (APP if n == 1 else 0)
        if budget < 1_000_000:
            raise ValueError("主盘需 1.1 GB，副盘至少 2 MB / Allow 1.1 GB on primary, 2 MB per additional drive")
        volumes.append(dict(index=n, label=v["label"], capacity=capacity, budget=budget, used=0, items=[]))
    main = volumes[0]
    warnings = []
    catalog = json.loads(load(HERE / "catalog.json"))
    models = json.loads(load(HERE / "models.json"))
    wanted = [a for a in catalog if a["group"] in cfg["groups"]]
    # Keep the original plan ID stable when no explicit selection is made.
    if "ids" in raw:
        requested = raw["ids"]
        if (not isinstance(requested, list) or not requested or len(requested) > len(catalog)
                or not all(isinstance(i, str) for i in requested)
                or not set(requested) <= {a["id"] for a in wanted}):
            raise ValueError("请勾选所选方向中的资料 / Choose packages in the selected subjects")
        wanted = [a for a in wanted if a["id"] in requested]
        cfg["ids"] = [a["id"] for a in wanted]
    choice = cfg["model"]
    if choice == "auto":
        # Leave some space for books, particularly on very small drives.
        floor = min(main["budget"] // 3, 600_000_000)
        choice = next((m for m in reversed(RAM) if RAM[m] <= cfg["ram"]
                       and models[m]["bytes"] <= main["budget"] - floor), "none")
        if choice == "none":
            warnings.append("主盘空间或内存较小，推荐纯资料模式。 / Low storage or RAM. Library only.")
    if choice != "none":
        model = models[choice]
        if RAM[choice] > cfg["ram"] or model["bytes"] > main["budget"]:
            raise ValueError("模型超过推荐内存或主盘预算，请选自动。 / Model too large. Choose Auto.")
        main["items"].append(model)
        main["used"] += model["bytes"]

    def priority(a):
        local = bool(re.search("_" + cfg["prefer"] + r"[_-]", a["file"]))
        return (a["tier"] + (0 if local else 1), not local, a["bytes"], a["id"])

    # Keep a small starter collection together. Fit large packages before
    # distributing other material so a single encyclopedia never gets split.
    essential = sorted((a for a in wanted if a["tier"] == 1 and a["bytes"] < GB), key=priority)
    rest = sorted((a for a in wanted if a not in essential), key=priority)
    if len(volumes) > 1:
        rest.sort(key=lambda a: -a["bytes"])
    skipped = []
    for item in essential + rest:
        fit = [v for v in volumes if v["budget"] - v["used"] >= item["bytes"]]
        if not fit:
            skipped.append(item)
            continue
        if item in essential and main in fit:
            dest = main
        else:
            dest = min(fit, key=lambda v: (v["used"] / v["budget"], v["index"]))
        dest["used"] += item["bytes"]
        dest["items"].append(item)
    if skipped:
        warnings.append(f"有 {len(skipped)} 个整包放不下，详见清单。 / {len(skipped)} packages did not fit.")
    if len(skipped) == len(wanted):
        warnings.append("只有入门指南，未选入 ZIM。 / Guides only. No ZIM fits.")
    data = dict(version=1, config=cfg, name=cfg["name"], model=choice, volumes=volumes,
                skipped=skipped, warnings=warnings)
    data["set_id"] = sha256(encode(data).encode()).hexdigest()[:20]
    return data


def checked(path):
    """Never let a downloaded plan specify new URLs, paths or executable code."""
    data = json.loads(load(path))
    if not isinstance(data, dict) or "config" not in data:
        raise ValueError("不是火种计划文件 / Not a Spark plan")
    trusted = plan(data["config"])
    if data != trusted:
        raise ValueError("计划与此版本目录不符，请用原版程序或重新规划。 / Changed plan or catalog. Regenerate.")
    return trusted


class Wizard(BaseHTTPRequestHandler):
    def allowed(self):
        local = f"127.0.0.1:{self.server.server_port}"
        return self.headers.get("Host") == local and self.headers.get("Origin", "http://" + local) == "http://" + local

    def send(self, body, html=False, code=200):
        raw = body if html else encode(body).encode()
        self.send_response(code)
        self.send_header("Content-Type", ("text/html" if html else "application/json") + "; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "same-origin")
        self.send_header("Content-Security-Policy", "default-src 'none'; connect-src 'self'; img-src data:; "
                         "script-src 'unsafe-inline'; style-src 'unsafe-inline'; frame-ancestors 'none'")
        self.end_headers()
        self.wfile.write(raw)

    def log_message(self, *args):
        pass

    def do_GET(self):
        if not self.allowed() or self.path != "/":
            return self.send_error(404)
        page = load(HERE / "wizard.html").replace("__SPARK_TOKEN__", self.server.token)
        self.send(page.encode(), html=True)

    def do_POST(self):
        local = f"http://127.0.0.1:{self.server.server_port}"
        if (not self.allowed() or self.headers.get("Origin") != local
                or self.headers.get_content_type() != "application/json"
                or self.headers.get("Transfer-Encoding")
                or not secrets.compare_digest(self.headers.get("X-Spark", "").encode(), self.server.token.encode())
                or self.path not in self.server.jobs.actions):
            return self.send({"error": "请重新打开向导 / Reopen the installer"}, code=403)
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= 32768:
                raise ValueError("无效请求 / Invalid request")
            data = json.loads(self.rfile.read(length))
            if not isinstance(data, dict):
                raise ValueError("无效配置 / Invalid configuration")
            result = self.server.jobs.actions[self.path](data)
        except (ValueError, KeyError, TypeError, OverflowError, RecursionError, OSError, RuntimeError) as exc:
            return self.send({"error": str(exc)[:500]}, code=400)
        try:
            self.send(result)
            self.wfile.flush()
        finally:
            # This handler runs on a request thread. Finish the reply before
            # stopping serve_forever, or the launcher can exit mid-response.
            if self.path == "/quit":
                self.server.shutdown()


def wizard(port, open_browser):
    from deployment import Installer
    with ThreadingHTTPServer(("127.0.0.1", port), Wizard) as server:
        server.token = secrets.token_hex(32)
        server.jobs = Installer(open_browser)
        url = f"http://127.0.0.1:{server.server_port}/"
        print(url, "  火种计划 / Project Spark", flush=True)
        try:
            ready = os.environ.pop("SPARK_READY", "")
            if ready:
                with open(ready, "x", encoding="ascii") as output:
                    output.write(url)
            if open_browser:
                try:
                    webbrowser.open(url)
                except (OSError, webbrowser.Error):
                    pass
            server.serve_forever()
        finally:
            server.jobs.close()
