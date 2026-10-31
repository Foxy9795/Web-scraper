"""PriceHound launcher (this file is turned into PriceHound.exe by share/make_package.py).

Double-click it: the first time it prepares everything (a few minutes), then it starts PriceHound and opens it in the browser. Close the window to stop.
It needs Python 3.10 - 3.12 and Node.js 20+ installed once (it says so, with the download links, when one is missing).

  PriceHound.exe                      normal start (backend port 8010, app port 3010)
  PriceHound.exe --ports 8110 3110    other ports (a second copy, or a test)
  PriceHound.exe --no-browser         do not open the browser
  PriceHound.exe --setup-only         prepare and stop
"""
import argparse
import os
import shutil
import subprocess
import sys
import time
import urllib.request
import webbrowser

HOME = os.path.dirname(os.path.abspath(sys.executable if getattr(sys, "frozen", False) else __file__))
BACKEND = os.path.join(HOME, "backend")
FRONTEND = os.path.join(HOME, "frontend")
RUNTIME = os.path.join(HOME, "runtime")
VENV = os.path.join(RUNTIME, "venv")
DATA = os.path.join(HOME, "data")
LOGS = os.path.join(RUNTIME, "logs")
CREATE_NO_WINDOW = 0x08000000 if os.name == "nt" else 0
children = []
_job = None


def _make_job():
    """A Windows job object that ends every program started in it when this launcher exits for ANY reason, including the window being closed."""
    global _job
    if os.name != "nt" or _job is not None:
        return _job
    try:
        import ctypes
        from ctypes import wintypes

        class BASIC(ctypes.Structure):
            _fields_ = [("PerProcessUserTimeLimit", ctypes.c_int64), ("PerJobUserTimeLimit", ctypes.c_int64), ("LimitFlags", wintypes.DWORD), ("MinimumWorkingSetSize", ctypes.c_size_t),
                        ("MaximumWorkingSetSize", ctypes.c_size_t), ("ActiveProcessLimit", wintypes.DWORD), ("Affinity", ctypes.c_size_t), ("PriorityClass", wintypes.DWORD), ("SchedulingClass", wintypes.DWORD)]

        class IO(ctypes.Structure):
            _fields_ = [(n, ctypes.c_uint64) for n in ("a", "b", "c", "d", "e", "f")]

        class EXT(ctypes.Structure):
            _fields_ = [("BasicLimitInformation", BASIC), ("IoInfo", IO), ("ProcessMemoryLimit", ctypes.c_size_t), ("JobMemoryLimit", ctypes.c_size_t), ("PeakProcessMemoryUsed", ctypes.c_size_t), ("PeakJobMemoryUsed", ctypes.c_size_t)]

        k32 = ctypes.windll.kernel32
        # handles are 64-bit: without these declarations ctypes passes them as 32-bit ints and every call silently fails
        k32.CreateJobObjectW.restype = ctypes.c_void_p
        k32.GetCurrentProcess.restype = ctypes.c_void_p
        k32.SetInformationJobObject.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
        k32.AssignProcessToJobObject.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        job = k32.CreateJobObjectW(None, None)
        info = EXT()
        info.BasicLimitInformation.LimitFlags = 0x2000          # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        ok_set = k32.SetInformationJobObject(job, 9, ctypes.byref(info), ctypes.sizeof(info))
        ok_assign = k32.AssignProcessToJobObject(job, k32.GetCurrentProcess())      # children started from now on belong to the job too
        _job = job
        try:
            os.makedirs(LOGS, exist_ok=True)
            open(os.path.join(LOGS, "job.log"), "w").write(f"job={job} set={ok_set} assign={ok_assign} lasterror={ctypes.GetLastError()}" + chr(10))
        except OSError:
            pass
    except Exception:
        _job = None
    return _job


def say(text=""):
    print(text, flush=True)


def stop_all():
    for p in children:
        try:
            if p.poll() is None:
                if os.name == "nt":
                    subprocess.run(["taskkill", "/F", "/T", "/PID", str(p.pid)], capture_output=True)
                else:
                    p.terminate()
        except Exception:
            pass


def die(message):
    say()
    say("PriceHound could not start:")
    say("  " + message)
    say()
    try:
        input("Press Enter to close this window...")
    except EOFError:
        pass
    sys.exit(1)


def find_python():
    for cmd in (["py", "-3.12"], ["py", "-3.11"], ["py", "-3.10"], ["py", "-3"], ["python"], ["python3"]):
        exe = shutil.which(cmd[0])
        if not exe:
            continue
        try:
            out = subprocess.run(cmd + ["-c", "import sys;print(sys.version_info[0],sys.version_info[1])"], capture_output=True, text=True, timeout=20)
            major, minor = [int(x) for x in out.stdout.split()[:2]]
            if major == 3 and 10 <= minor <= 13:
                return cmd
        except Exception:
            continue
    return None


def run(cmd, cwd, log_name, env=None, check=True):
    os.makedirs(LOGS, exist_ok=True)
    with open(os.path.join(LOGS, log_name), "ab") as log:
        proc = subprocess.run(cmd, cwd=cwd, env=env, stdout=log, stderr=subprocess.STDOUT)
    if check and proc.returncode != 0:
        die(f"a setup step failed ({' '.join(cmd[:3])} ...). Details are in {os.path.join(LOGS, log_name)}")


def wait_for(url, seconds, what):
    end = time.time() + seconds
    while time.time() < end:
        try:
            with urllib.request.urlopen(url, timeout=3) as r:
                if r.status < 500:
                    return True
        except Exception:
            time.sleep(1.5)
    say(f"  ({what} did not answer in time; see {LOGS})")
    return False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--ports", nargs=2, type=int, metavar=("BACKEND", "APP"), default=[8010, 3010])
    ap.add_argument("--no-browser", action="store_true")
    ap.add_argument("--setup-only", action="store_true")
    args = ap.parse_args()
    api_port, app_port = args.ports

    say("=" * 64)
    say("  PriceHound")
    say("=" * 64)
    if not os.path.isdir(BACKEND) or not os.path.isdir(FRONTEND):
        die("the 'backend' and 'frontend' folders must be next to this program. Unzip the whole folder first.")

    py = find_python()
    if not py:
        die("Python 3.10 - 3.12 is not installed (or not on PATH). Install it once from https://www.python.org/downloads/ (tick 'Add python.exe to PATH'), then start again.")
    npm = shutil.which("npm") or shutil.which("npm.cmd")
    node = shutil.which("node")
    if not npm or not node:
        die("Node.js is not installed. Install the LTS version once from https://nodejs.org/ , then start again.")

    vpy = os.path.join(VENV, "Scripts", "python.exe") if os.name == "nt" else os.path.join(VENV, "bin", "python")
    ready_backend = os.path.join(RUNTIME, "backend.ready")
    if not os.path.exists(vpy):
        say("[1/3] Preparing Python (first start only)...")
        run(py + ["-m", "venv", VENV], HOME, "setup.log")
    if not os.path.exists(ready_backend):
        say("[1/3] Installing the Python packages (first start only, a few minutes)...")
        run([vpy, "-m", "pip", "install", "-q", "--upgrade", "pip"], BACKEND, "pip.log", check=False)
        run([vpy, "-m", "pip", "install", "--no-deps", "-r", "requirements.txt"], BACKEND, "pip.log")      # the list is an exact freeze of a working install: install it as it is, no resolver
        open(ready_backend, "w").write("ok")

    env_front = dict(os.environ, NEXT_PUBLIC_API_URL=f"http://127.0.0.1:{api_port}/api/v1", NEXT_TELEMETRY_DISABLED="1")
    ready_front = os.path.join(RUNTIME, f"frontend-{api_port}.ready")
    if not os.path.isdir(os.path.join(FRONTEND, "node_modules")):
        say("[2/3] Installing the app's packages (first start only, a few minutes)...")
        run([npm, "install", "--no-audit", "--no-fund"], FRONTEND, "npm.log")
    if not os.path.exists(ready_front):
        say("[2/3] Building the app (first start only, a few minutes)...")
        run([npm, "run", "build"], FRONTEND, "build.log", env=env_front)
        open(ready_front, "w").write("ok")
    if args.setup_only:
        say("Setup finished.")
        return

    say("[3/3] Starting PriceHound...")
    _make_job()      # from here on, closing this window ends everything it started
    os.makedirs(DATA, exist_ok=True)
    os.makedirs(LOGS, exist_ok=True)
    env_back = dict(
        os.environ,
        PRICEHOUND_DATA_DIR=DATA,
        ALLOWED_ORIGINS=f"http://localhost:{app_port}",
        GEMINI_API_KEY="",
        ENABLE_BROWSER_FALLBACK="false",       # light mode: no browser downloads, much less memory
        PYTHONUTF8="1",
    )
    back_log = open(os.path.join(LOGS, "backend.log"), "ab")
    front_log = open(os.path.join(LOGS, "app.log"), "ab")
    children.append(subprocess.Popen([vpy, "-X", "utf8", "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", str(api_port)], cwd=BACKEND, env=env_back, stdout=back_log, stderr=subprocess.STDOUT, creationflags=CREATE_NO_WINDOW))
    children.append(subprocess.Popen([npm, "run", "start", "--", "-p", str(app_port)], cwd=FRONTEND, env=env_front, stdout=front_log, stderr=subprocess.STDOUT, creationflags=CREATE_NO_WINDOW))

    ok_back = wait_for(f"http://127.0.0.1:{api_port}/health", 120, "the backend")
    ok_front = wait_for(f"http://localhost:{app_port}/", 120, "the app")
    if not (ok_back and ok_front):
        die(f"it did not start. Please send the files in {LOGS} to the person who gave you this.")
    url = f"http://localhost:{app_port}"
    say()
    say(f"PriceHound is running:  {url}")
    say("Leave this window open while you use it. Close it (or press Ctrl+C) to stop.")
    if not args.no_browser:
        webbrowser.open(url)
    try:
        while all(p.poll() is None for p in children):
            time.sleep(2)
        say("A part of PriceHound stopped unexpectedly. Details are in " + LOGS)
    except KeyboardInterrupt:
        pass
    finally:
        stop_all()


if __name__ == "__main__":
    try:
        main()
    finally:
        stop_all()
