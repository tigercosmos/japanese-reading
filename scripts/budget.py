"""Run project commands in an isolated, monitored process group on macOS."""

import fcntl
import os
from pathlib import Path
import signal
import subprocess
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
SLOTS = 3
INTERVAL = 0.25
THREADS = (
    "OMP_NUM_THREADS",
    "OPENBLAS_NUM_THREADS",
    "VECLIB_MAXIMUM_THREADS",
    "MKL_NUM_THREADS",
    "NUMEXPR_NUM_THREADS",
    "RAYON_NUM_THREADS",
    "UV_THREADPOOL_SIZE",
    "GOMAXPROCS",
    "UV_CONCURRENT_BUILDS",
    "UV_CONCURRENT_DOWNLOADS",
    "UV_CONCURRENT_INSTALLS",
)


def limits():
    memory = int(subprocess.check_output(["/usr/sbin/sysctl", "-n", "hw.memsize"]))
    cores = os.cpu_count()
    if not cores or not memory:
        raise RuntimeError("無法確認本機資源，已停止")
    return min(1.0, cores * 0.1), min(3 * 1024**3, memory // 10)


def reserve():
    folder = ROOT / ".cache" / "budget"
    folder.mkdir(parents=True, exist_ok=True)
    for i in range(SLOTS):
        lock = (folder / str(i)).open("a+")
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            lock.close()
            continue
        return lock
    raise SystemExit("專案已達執行上限，拒絕新增工作")


DETACHED = set()


def sample(group):
    rows = subprocess.check_output(
        ["/bin/ps", "-axo", "pgid=,pid=,ppid=,rss=,time="], text=True, timeout=3
    )
    memory, times = 0, {}
    table = {}
    children = {}
    todo = []
    for row in rows.splitlines():
        pgid, pid, parent, rss, clock = row.split()
        pid = int(pid)
        table[pid] = (int(pgid), int(rss), clock)
        children.setdefault(int(parent), []).append(pid)
        if int(pgid) == group:
            todo.append(pid)
    detached = set()
    while todo:
        pid = todo.pop()
        if pid in times:
            continue
        pgid, rss, clock = table[pid]
        if pgid != group:
            detached.add(pid)
        memory += rss * 1024
        sec = 0.0
        for unit in clock.split(":"):
            sec = sec * 60 + float(unit)
        times[pid] = sec
        todo.extend(children.get(pid, ()))
    if group != os.getpgrp():
        DETACHED.clear()
        DETACHED.update(detached)
    return memory, times


def stop(group, sig):
    for pid in DETACHED:
        try:
            os.kill(pid, sig)
        except ProcessLookupError:
            pass
    try:
        os.killpg(group, sig)
    except ProcessLookupError:
        pass


def manage(command):
    if os.getenv("HIYORI_BUDGET") == str(os.getpgrp()):
        os.execvp(command[0], command)
    cores, memory = limits()
    sample(os.getpgrp())
    with reserve():
        env = dict(os.environ, **dict.fromkeys(THREADS, "1"))
        env.update(
            NODE_OPTIONS="--max-old-space-size=768 --v8-pool-size=1",
            TOKENIZERS_PARALLELISM="false",
            npm_config_jobs="1",
            MAKEFLAGS="-j1",
        )

        def prepare():
            os.setsid()
            os.nice(10)

        # The shell records its own process group for nested Make / npm / Python commands.
        child = subprocess.Popen(
            ["/bin/sh", "-c", 'export HIYORI_BUDGET=$$; exec "$@"', "budget", *command],
            env=env,
            preexec_fn=prepare,
        )

        def shutdown(signum, frame):
            raise SystemExit(128 + signum)

        previous = {}
        start = time.monotonic()
        try:
            for sig in (signal.SIGTERM, signal.SIGHUP, signal.SIGINT):
                signal.signal(sig, shutdown)
            while child.poll() is None:
                try:
                    return child.wait(timeout=INTERVAL)
                except subprocess.TimeoutExpired:
                    pass
                rss, now = sample(child.pid)
                if not now and child.poll() is None:
                    raise SystemExit("無法監測程序，已停止工作")
                if rss > memory or len(now) > 24:
                    raise SystemExit("已超過專案記憶體或程序上限，停止工作")
                used = sum(max(0, t - previous.get(pid, 0)) for pid, t in now.items())
                delay = used / cores - (time.monotonic() - start)
                previous = now
                if delay > 0:
                    stop(child.pid, signal.SIGSTOP)
                    time.sleep(delay)
                    stop(child.pid, signal.SIGCONT)
                start = time.monotonic()
            return child.returncode
        finally:
            stop(child.pid, signal.SIGKILL)
            child.wait()


def guard():
    if os.getenv("HIYORI_BUDGET") != str(os.getpgrp()):
        raise SystemExit(manage([sys.executable, *sys.orig_argv[1:]]))


if __name__ == "__main__":
    if len(sys.argv) < 2:
        raise SystemExit("需要指定專案指令")
    raise SystemExit(manage(sys.argv[1:]))
