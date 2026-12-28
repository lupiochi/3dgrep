"""Every child process of the v2.1 benchmark on a laptop goes through `run` here:

    one at a time    a lock file held while a child lives, whatever thread pool asks for it
    nice -n 15       so the machine stays usable
    watched          the resident memory of the child's process group is read with
                     `ps -o rss= -g` every quarter of a second and the group is killed at 14 GiB
    measured         wall time around the process and the `ru_maxrss` that `wait4` reports for
                     it (the figure `/usr/bin/time -l` prints as "maximum resident set size")
    frozen           nothing runs unless src/ and package.blood are the files of
                     bench/v21_freeze.json, written after `blood check`, `blood lint`,
                     `blood test` and `blood test --seeds 0:200` passed on them

`install(module, ...)` puts `run` in place of the `run` of the older runner modules.
"""

import fcntl
import hashlib
import json
import os
import signal
import subprocess
import sys
import tempfile
import threading
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
OUTSIDE = os.path.join(os.path.dirname(ROOT), "corpora")       # no links inside the package
SCRATCH = os.path.join(OUTSIDE, "scratch")
LOCK = os.path.join(OUTSIDE, "one_process.lock")
FREEZE = os.path.join(HERE, "v21_freeze.json")
RSS_KILL = 14 * 2 ** 30
POLL_S = 0.25
NICE = ["/usr/bin/nice", "-n", "15"]
RSS_UNIT = 1 if sys.platform == "darwin" else 1024
KILLED = []          # every child the watchdog stopped: (command, why)


def source_hashes():
    out = {}
    for folder, _, names in os.walk(os.path.join(ROOT, "src")):
        for name in names:
            path = os.path.join(folder, name)
            with open(path, "rb") as handle:
                out[os.path.relpath(path, ROOT)] = hashlib.sha256(handle.read()).hexdigest()
    with open(os.path.join(ROOT, "package.blood"), "rb") as handle:
        out["package.blood"] = hashlib.sha256(handle.read()).hexdigest()
    return dict(sorted(out.items()))


def frozen_or_exit():
    """The sources are the frozen ones, or nothing is run."""
    if not os.path.exists(FREEZE):
        sys.exit("no bench/v21_freeze.json: the sources are not frozen, nothing is run")
    with open(FREEZE) as handle:
        freeze = json.load(handle)
    now = source_hashes()
    if now != freeze["files"]:
        changed = sorted(set(now.items()) ^ set(freeze["files"].items()))
        sys.exit("the sources differ from bench/v21_freeze.json (" + ", ".join(sorted({p for p, _ in changed})[:5])
                 + "): run the gates again before any benchmark")
    return freeze


def group_rss(pgid):
    done = subprocess.run(["/bin/ps", "-o", "rss=", "-g", str(pgid)], capture_output=True, text=True)
    return 1024 * sum(int(x) for x in done.stdout.split() if x.isdigit())


def run(cmd, env=None, cwd=ROOT, time_limit=None, rss_limit=None):
    """Runs `cmd` to its end, as the older runners' `run` does, under the rules above."""
    full = dict(os.environ)
    full.update(env or {})
    limit = min(rss_limit or RSS_KILL, RSS_KILL)
    os.makedirs(OUTSIDE, exist_ok=True)
    with open(LOCK, "w") as lock, tempfile.TemporaryFile() as out, tempfile.TemporaryFile() as err:
        fcntl.flock(lock, fcntl.LOCK_EX)
        started = time.perf_counter()
        child = subprocess.Popen(NICE + list(cmd), cwd=cwd, env=full, stdin=subprocess.DEVNULL, stdout=out,
                                 stderr=err, start_new_session=True)
        over = threading.Event()
        state = {"stopped": None, "seen": 0}

        def watch():
            while not over.wait(POLL_S):
                rss = group_rss(child.pid)
                state["seen"] = max(state["seen"], rss)
                elapsed = time.perf_counter() - started
                why = None
                if rss > limit:
                    why = f"stopped at {rss / 2 ** 30:.1f} GiB of resident memory after {elapsed:.0f} s (limit {limit / 2 ** 30:.0f} GiB)"
                elif time_limit and elapsed > time_limit:
                    why = f"stopped after {elapsed:.0f} s (limit {time_limit:.0f} s)"
                if why and not over.is_set():
                    state["stopped"] = why
                    try:
                        os.killpg(child.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                    return

        watcher = threading.Thread(target=watch, daemon=True)
        watcher.start()
        _, status, usage = os.wait4(child.pid, 0)
        wall = time.perf_counter() - started
        over.set()
        watcher.join()
        child.returncode = os.waitstatus_to_exitcode(status)
        out.seek(0)
        err.seek(0)
        text = err.read().decode("utf-8", "replace")
        if state["stopped"]:
            KILLED.append((" ".join(cmd[:3]), state["stopped"]))
            text = state["stopped"] + "\n" + text
            print("guard: " + state["stopped"] + ": " + " ".join(cmd[:4]), file=sys.stderr, flush=True)
        return {"code": child.returncode, "wall_s": wall, "peak_rss": usage.ru_maxrss * RSS_UNIT,
                "stdout": out.read().decode("utf-8", "replace"), "stderr": text,
                "stopped": state["stopped"], "seen_rss": state["seen"]}


def install(module, name="run", shape="env"):
    """`module.name = run`, in the shape that module calls it with: "env" `(cmd, env, cwd)`,
    "cwd" `(cmd, cwd)`, "watched" `(cmd, env, rss_limit, time_limit)`."""
    if shape == "cwd":
        setattr(module, name, lambda cmd, cwd=ROOT: run(cmd, None, cwd))
    elif shape == "watched":
        setattr(module, name, lambda cmd, env=None, rss_limit=None, time_limit=None:
                run(cmd, env, ROOT, time_limit, rss_limit))
    else:
        setattr(module, name, lambda cmd, env=None, cwd=ROOT: run(cmd, env, cwd))
