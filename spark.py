#!/usr/bin/env python3
"""火种计划 · Project Spark. Local planning, direct downloads, offline learning."""
import argparse
import http.client
import json
import os
from pathlib import Path
import shutil
import secrets
import socket
import string
import subprocess
import sys
import time
from urllib.parse import urlsplit

import antivirus
import direct
import runtime
from planner import HERE, GB, checked, encode, load, plan, wizard

MARKER = "ARK_VOLUME_INFO.json"
PENDING = (".spark-data-pending", ".spark-runtime-pending")
KIT = ("spark.py", "deployment.py", "destinations.py", "launch.py", "direct.py", "planner.py", "runtime.py", "hub.py", "wizard.html",
       "antivirus.py", "clamav.py", "defender.py",
       "runtimes.json", "catalog.json", "models.json", "example.json", "guides/zh.md", "guides/en.md",
       "README.md", "README.en.md", "AGENTS.md", "START.command", "START.bat", "start.sh")
NOTICE = ("仅直连，不用系统或环境代理。系统级 VPN、TUN 或网关仍可能计费。\n"
          "Direct only. No system or environment proxies. VPN, TUN and gateway charges may still apply.")


def summary(p):
    print(f"{p['name']} · {p['set_id']} · AI {p['model']}")
    for v in p["volumes"]:
        print(f"  {v['index']}/{len(p['volumes'])}  {v['label']} · {len(v['items'])} files · "
              f"{v['used']/GB:.3f} / {v['budget']/GB:.3f} GB")
    for note in p["warnings"]:
        print(note)


def safe_dir(path):
    runtime._check_path(path)
    if not path.is_dir():
        raise ValueError(f"目录不存在 / Directory not found: {path}")


def new_file(path, content):
    runtime._check_path(path)
    if path.exists():
        if not path.is_file() or path.stat().st_nlink > 1 or path.stat().st_size != len(content) or path.read_bytes() != content:
            raise FileExistsError(f"拒绝覆盖 / Refusing to overwrite: {path}")
        return
    with path.open("xb") as f:
        f.write(content)


def where(path):
    raw = Path(path).expanduser().absolute()
    runtime._check_path(raw)
    safe_dir(raw.parent)
    return raw.parent.resolve(strict=True) / raw.name


def volume_info(p, n):
    if not 1 <= n <= len(p["volumes"]):
        raise ValueError("分卷编号无效 / Invalid volume number")
    return {"set_id": p["set_id"], "index": n, "total": len(p["volumes"])}


def space(root, p, n):
    """Do not create a missing mount point or merge unrelated directories."""
    expected = volume_info(p, n)
    existing = 0
    if os.path.ismount(root):
        raise ValueError("请选择盘下的文件夹 / Choose a folder below the mount point")
    if root.exists():
        safe_dir(root)
        marker = root / MARKER
        runtime._check_path(marker)
        if any(root.iterdir()) and (not marker.is_file() or json.loads(load(marker)) != expected):
            raise ValueError("请选择空文件夹或这套方案的同一分卷 / Need an empty folder or its original volume")
        data = root / "data"
        runtime._check_path(data)
        if data.is_dir():
            for a in p["volumes"][n-1]["items"]:
                for suffix in ("", ".part"):
                    path = data / (a["file"] + suffix)
                    runtime._check_path(path)
                    if path.is_file():
                        existing += min(a["bytes"], path.stat().st_size)
                        break
    volume = p["volumes"][n-1]
    free = shutil.disk_usage(root if root.exists() else root.parent).free
    needed = volume["used"] - existing + volume["capacity"] - volume["budget"]
    if free < needed:
        raise RuntimeError(f"可用空间不足，含预留 / Insufficient space incl. reserve: {free/GB:.2f} < {needed/GB:.2f} GB")
    return needed


def stage(root, p, n):
    space(root, p, n)
    root.mkdir(exist_ok=True)
    new_file(root / MARKER, encode(volume_info(p, n)).encode())
    new_file(root / "plan.json", encode(p).encode())
    lines = [p["name"], f"本盘 / This volume · {n}/{len(p['volumes'])} · {p['set_id']}",
             "计划清单，实际完成情况请用 verify 核对。 / Planned files. Run verify to check.", ""]
    for v in p["volumes"]:
        lines.append(f"[{v['index']}] {v['label']} · {v['used']/GB:.3f} GB")
        for a in v["items"]:
            lines.append(f"  {a['zh']} · {a['en']}   {a['file']}")
    new_file(root / "CONTENTS.txt", ("\n".join(lines) + "\n").encode())
    for folder in ("data", "guides"):
        dst = root / folder
        runtime._check_path(dst)
        dst.mkdir(exist_ok=True)
    for rel in KIT:
        if n == 1 or rel.startswith("guides/"):
            new_file(root / rel, (HERE / rel).read_bytes())
            if rel.endswith((".sh", ".command")) and os.name != "nt":
                (root / rel).chmod(0o755)


def confirm(yes):
    print(NOTICE)
    if not yes and input("核对目录和线路后输入 BUILD / Type BUILD to continue: ").strip() != "BUILD":
        raise SystemExit("未开始 / Cancelled")


def begin_scan(root, p, n, kind=0):
    # A disconnected or interrupted drive must remain blocked across restarts.
    path = root / PENDING[kind]
    runtime._check_path(path)
    present = path.exists()
    new_file(path, encode(volume_info(p, n)).encode())
    return present


def finish_scan(root, p, n, kind=0):
    path = root / PENDING[kind]
    runtime._check_path(path)
    expected = encode(volume_info(p, n)).encode()
    if (not path.is_file() or path.stat().st_nlink != 1 or path.stat().st_size != len(expected)
            or path.read_bytes() != expected):
        raise antivirus.Blocked(antivirus.INTERFERENCE)
    path.unlink()


def check_ready(root):
    for flag in PENDING:
        path = root / flag
        runtime._check_path(path)
        if path.exists():
            raise antivirus.Blocked("本卷查毒未完成，请回原安装器恢复方案。"
                                    " / Scans incomplete. Resume this plan in the original installer.")


def console_scan(phase, file, name):
    print(f"查毒 / Scanning · {name} · {file}", flush=True)


def prepare(root, p, guard=None):
    platform = runtime.host().split("-")[0]
    if {"macos": "mac"}.get(platform, platform) != p["config"]["platform"]:
        raise RuntimeError("请到目标系统执行 prepare / Run prepare on the target OS")
    if guard is None:
        guard = antivirus.preflight(console_scan)
    begin_scan(root, p, 1, 1)
    def fetch(item, folder):
        return direct.fetch(item, folder, guard=guard)
    runtime.prepare(root, fetch, p["model"] != "none", guard=guard)
    guard.recheck()
    finish_scan(root, p, 1, 1)
    print("已准备离线运行环境 / Offline runtime prepared")


def build(args):
    p = checked(args.plan)
    n, root = args.volume, where(args.target)
    summary(p)
    space(root, p, n)
    v = p["volumes"][n-1]
    items = v["items"]
    if args.only:
        items = [a for a in items if a["id"] in args.only]
        if set(args.only) != {a["id"] for a in items}:
            raise ValueError("此盘没有该编号 / ID not assigned to this volume")
    print(f"目标 / Target · {n} · {v['label']} → {root}\n"
          f"本次所选 / Selected · {sum(i['bytes'] for i in items)/GB:.4f} GB")
    install = n == 1 and not args.no_runtime and not args.only
    if install:
        print("另备阅读器和引擎，已预留 1 GB / Reader and engine included in 1 GB reserve")
    confirm(args.yes)
    guard = antivirus.preflight(console_scan)
    stage(root, p, n)
    pending = begin_scan(root, p, n)
    for a in items:
        direct.fetch(a, root / "data", guard=guard)
    if install:
        prepare(root, p, guard)
    guard.recheck()
    if not (pending and args.only):
        finish_scan(root, p, n)
    print("所选文件校验和查毒通过 / Selected files verified and scanned", root)
    if args.only or (n == 1 and not install):
        print("分步制作，完整状态请用 verify 核对 / Partial build. Run verify to check.")


def identify(root):
    safe_dir(root)
    for name in ("plan.json", MARKER):
        runtime._check_path(root / name)
    p = checked(root / "plan.json")
    meta = json.loads(load(root / MARKER))
    n = meta["index"]
    if volume_info(p, n) != meta:
        raise ValueError("分卷与计划不符 / Volume mismatch")
    return p, n


def discover(p, root, extra):
    """Look only for known marker paths. Never crawl a user's files."""
    if len(p["volumes"]) == 1:
        return {1: root}
    paths = [Path(x).expanduser().resolve() for x in extra]
    paths.append(Path.home() / "Spark")
    drives = []
    if sys.platform == "darwin":
        drives = list(Path("/Volumes").glob("*"))
    elif os.name == "nt":
        drives = [Path(x + ":/") for x in string.ascii_uppercase[2:] if Path(x + ":/").is_dir()]
    elif sys.platform == "linux":
        for parent in (Path("/mnt"), Path("/media"), Path("/run/media")):
            if parent.is_dir():
                drives.extend(parent.glob("*"))
                if parent != Path("/mnt"):
                    drives.extend(parent.glob("*/*"))
    paths.extend(d / "Spark" for d in drives)
    roots = {1: root}
    for path in paths:
        try:
            marker = path / MARKER
            if not marker.is_file() or marker.stat().st_size > 1024:
                continue
            safe_dir(path)
            runtime._check_path(marker)
            meta = json.loads(load(marker))
            index = meta["index"]
            if type(index) is int and index > 1 and volume_info(p, index) == meta:
                check_ready(path)
                roots.setdefault(index, path)
        except (ValueError, OSError, TypeError, KeyError, antivirus.Blocked):
            continue
    return roots


def start_engine(root, item):
    model = root / "data" / item["file"]
    binary = root / "engine" / ("llama-server.exe" if os.name == "nt" else "llama-server")
    for path in (model.parent, binary.parent, model, binary):
        runtime._check_path(path)
    if not binary.is_file() or not model.is_file() or model.stat().st_size != item["bytes"]:
        raise RuntimeError("缺少模型或引擎，请完成 build 和 prepare / Missing model or engine")
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    env = dict(os.environ)
    if sys.platform == "linux":
        env["LD_LIBRARY_PATH"] = str(binary.parent)
    for key in tuple(env):
        if key.startswith("LLAMA_ARG_"):
            del env[key]
    key = secrets.token_hex(24)
    env["LLAMA_API_KEY"] = key
    env["HF_HUB_OFFLINE"] = "1"
    cmd = [str(binary), "-m", str(model), "--alias", "huozhong", "--host", "127.0.0.1",
           "--port", str(port), "--api-key", key, "--parallel", "1", "--ctx-size", "4096", "--reasoning", "off", "--offline", "--no-webui"]
    proc = subprocess.Popen(cmd, cwd=binary.parent, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL)
    try:
        for _ in range(360):
            if proc.poll() is not None:
                raise RuntimeError(f"引擎启动失败 / Engine exited {proc.returncode}")
            conn = http.client.HTTPConnection("127.0.0.1", port, timeout=3)
            try:
                conn.request("GET", "/health", headers={"Authorization": "Bearer " + key})
                res = conn.getresponse()
                res.read(4096)
                if res.status == 200:
                    import hub
                    hub.AI_PORT, hub.AI_TOKEN = port, key
                    return proc
            except (OSError, http.client.HTTPException):
                pass
            finally:
                conn.close()
            time.sleep(0.5)
        raise RuntimeError("引擎超时 / Engine timed out")
    except BaseException:
        stop(proc)
        raise


def stop(proc):
    if proc and proc.poll() is None:
        proc.terminate()
        try:
            proc.wait(timeout=12)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait()


def serve(args, root, p):
    check_ready(root)
    roots = discover(p, root, args.extra)
    print("已连接 / Connected", sorted(roots))
    runtime._check_path(root / "vendor")
    sys.path.insert(0, str(root / "vendor"))
    import hub
    model = next((a for a in p["volumes"][0]["items"] if a["group"] == "model"), None)
    proc = None
    try:
        if model and not args.reader_only:
            proc = start_engine(root, model)
        hub.AI_ENABLED = bool(proc)
        hub.serve(p, roots, port=args.port, open_browser=not args.no_browser)
    finally:
        stop(proc)


def probe(data_only=False):
    # Check representative origins without requesting their bodies.
    items = [json.loads(load(HERE / "catalog.json"))[0], json.loads(load(HERE / "models.json"))["8b"]]
    if not data_only:
        items.extend(json.loads(load(HERE / "runtimes.json"))[runtime.host()].values())
    print(NOTICE)
    errors = 0
    for item in items:
        for url in direct.urls(item):
            try:
                with direct.response(url, method="HEAD") as res:
                    print(urlsplit(url).hostname, res.status)
                    if res.status == 200:
                        declared = res.getheader("Content-Length")
                        if declared is None or int(declared) == item["bytes"]:
                            break
                        print("源文件大小有变 / Unexpected size")
            except (OSError, http.client.HTTPException) as exc:
                print(exc)
        else:
            errors += 1
    if errors:
        raise RuntimeError("部分来源无法直连 / Some sources unavailable directly")


def check_av():
    """Expose the installer's actual preflight to desktop assistants, without a job."""
    result = {"scanner": "", "scan_passed": False, "error": ""}

    def identify_scanner(phase, file, name):
        result["scanner"] = name

    try:
        antivirus.preflight(identify_scanner)
    except antivirus.Blocked as exc:
        result["error"] = str(exc)
    except (OSError, ValueError, subprocess.SubprocessError):
        result["error"] = antivirus.INTERFERENCE
    else:
        result["scan_passed"] = True
    print(json.dumps(result))
    if not result["scan_passed"]:
        raise SystemExit(1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    cmd = parser.add_subparsers(dest="action", required=True)
    w = cmd.add_parser("wizard", help="图形安装 / Open the installer")
    w.add_argument("--port", type=int, default=18087)
    w.add_argument("--no-browser", action="store_true")
    new = cmd.add_parser("plan", help="离线规划 / Plan without downloading")
    new.add_argument("config", type=Path)
    new.add_argument("-o", "--output", type=Path, default=Path("plan.json"))
    cmd.add_parser("probe", help="直连检查 / Direct HEAD probes").add_argument("--data-only", action="store_true")
    cmd.add_parser("check-av", help="本机杀毒试扫，不执行更新或下载 / Local antivirus test only")
    make = cmd.add_parser("build", help="制作指定分卷 / Build one volume")
    make.add_argument("plan", type=Path)
    make.add_argument("--target", required=True)
    make.add_argument("--volume", type=int, default=1)
    make.add_argument("--only", nargs="+", metavar="ID")
    make.add_argument("--no-runtime", action="store_true")
    make.add_argument("--yes", action="store_true")
    for action in ("verify", "prepare", "serve"):
        sub = cmd.add_parser(action)
        sub.add_argument("--target", default=str(HERE))
        if action == "prepare":
            sub.add_argument("--yes", action="store_true")
        if action == "serve":
            sub.add_argument("--extra", action="append", default=[])
            sub.add_argument("--port", type=int, default=18088)
            sub.add_argument("--no-browser", action="store_true")
            sub.add_argument("--reader-only", action="store_true")
    args = parser.parse_args(sys.argv[1:] or ["wizard", "--port", "0"])
    if args.action == "check-av":
        return check_av()
    if args.action == "wizard":
        return wizard(args.port, not args.no_browser)
    if args.action == "plan":
        p = plan(json.loads(load(args.config)))
        summary(p)
        new_file(args.output, encode(p).encode())
        return
    if args.action == "probe":
        return probe(args.data_only)
    if args.action == "build":
        return build(args)
    root = where(args.target)
    p, n = identify(root)
    if args.action == "verify":
        safe_dir(root / "data")
        errors = 0
        for a in p["volumes"][n-1]["items"]:
            try:
                direct.verify(a, root / "data" / a["file"])
            except (ValueError, OSError) as exc:
                print(exc)
                errors += 1
        if errors:
            raise RuntimeError(f"异常 / Failed: {errors}")
        print(f"本卷资料及模型校验通过 / Volume {n} data verified")
        return
    if n != 1:
        raise ValueError("请指定第 1 卷 / Use the primary volume")
    if args.action == "prepare":
        print(root)
        confirm(args.yes)
        return prepare(root, p)
    serve(args, root, p)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n已停止 / Stopped")
        sys.exit(130)
    except (OSError, RuntimeError, ValueError, KeyError, TypeError, EOFError) as exc:
        sys.exit(f"已停止 / Stopped · {exc}")
