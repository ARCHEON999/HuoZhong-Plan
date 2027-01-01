"""Find a compatible local Python, then start the installer or the prepared library."""
import argparse
import http.client
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import time

ROOT = Path(__file__).resolve().parent
VERSIONS = ("3.12", "3.13", "3.14", "3.11", "3.15")
NEED = "需要标准 64 位 Python 3.11–3.15，请让本机助手准备。 / Ask your assistant to set up standard 64-bit CPython 3.11–3.15."


def interpreters():
    yield [sys.executable]
    for v in VERSIONS:
        if os.name == "nt" and shutil.which("py"):
            yield [shutil.which("py"), "-" + v]
        name = "python" + v
        candidates = [shutil.which(name), Path.home() / ".local" / "bin" / name]
        if sys.platform == "darwin":
            candidates.extend([Path("/Library/Frameworks/Python.framework/Versions") / v / "bin" / name,
                               Path("/opt/homebrew/bin") / name, Path("/usr/local/bin") / name])
        for item in candidates:
            if item and Path(item).is_file() and os.access(item, os.X_OK):
                yield [str(item)]


def choose():
    check = ("import sys,sysconfig; print(sys.executable if sys.implementation.name=='cpython' "
             "and (3,11)<=sys.version_info[:2]<(3,16) and sys.maxsize>2**32 "
             "and not sysconfig.get_config_var('Py_GIL_DISABLED') else '')")
    for candidate in interpreters():
        try:
            selected = subprocess.check_output(candidate + ["-I", "-B", "-c", check],
                                               stderr=subprocess.DEVNULL, timeout=8, text=True).strip()
            if selected and Path(selected).is_file():
                return selected
        except (OSError, subprocess.SubprocessError, UnicodeError):
            continue
    raise SystemExit(NEED)


def background(cmd):
    # Keep downloads alive after the assistant's current shell exits.
    flags = (dict(creationflags=subprocess.CREATE_NEW_PROCESS_GROUP | subprocess.CREATE_NO_WINDOW)
             if os.name == "nt" else dict(start_new_session=True))
    with tempfile.TemporaryDirectory(prefix="spark-ui-") as d:
        ready = Path(d) / "ready"
        proc = subprocess.Popen(cmd, cwd=ROOT, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                stderr=subprocess.DEVNULL, env={**os.environ, "SPARK_READY":str(ready)}, **flags)
        for _ in range(300):
            if proc.poll() is not None:
                break
            if ready.is_file():
                url = ready.read_text(encoding="ascii").strip()
                if re.fullmatch(r"http://127[.]0[.]0[.]1:[0-9]+/", url):
                    con = http.client.HTTPConnection("127.0.0.1", int(url.split(":")[-1][:-1]), timeout=3)
                    try:
                        con.request("GET", "/")
                        res = con.getresponse()
                        if res.status == 200 and b"spark-token" in res.read(262144):
                            print(url, flush=True)
                            return
                    except OSError:
                        pass
                    finally:
                        con.close()
            time.sleep(0.1)
        if proc.poll() is None:
            proc.terminate()
        raise SystemExit("安装器未能启动 / Installer did not start")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--background", action="store_true")
    parser.add_argument("--no-browser", action="store_true")
    args = parser.parse_args()
    installed = (ROOT / "ARK_VOLUME_INFO.json").is_file()
    cmd = [choose(), "-B", "-s", str(ROOT / "spark.py"), "serve" if installed else "wizard", "--port", "0"]
    if args.no_browser:
        cmd.append("--no-browser")
    if args.background and not installed:
        return background(cmd)
    os.chdir(ROOT)
    os.execv(cmd[0], cmd)


if __name__ == "__main__":
    main()
