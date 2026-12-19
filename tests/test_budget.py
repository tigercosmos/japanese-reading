import os
import signal
import sys
from contextlib import ExitStack

import pytest
from scripts import budget


def test_project_limits():
    cores, memory = budget.limits()
    assert cores * budget.SLOTS <= os.cpu_count() * 0.5
    assert memory * budget.SLOTS <= 9 * 1024**3


def test_slot_limit(tmp_path, monkeypatch):
    monkeypatch.setattr(budget, "ROOT", tmp_path)
    with ExitStack() as locks:
        for _ in range(budget.SLOTS):
            locks.enter_context(budget.reserve())
        with pytest.raises(SystemExit):
            budget.reserve()
    with budget.reserve():
        pass


@pytest.mark.parametrize("fault", ["monitor", "memory", "cpu"])
def test_limits_without_heavy_load(tmp_path, monkeypatch, fault):
    monkeypatch.setattr(budget, "ROOT", tmp_path)
    monkeypatch.delenv("HIYORI_BUDGET", raising=False)
    monkeypatch.setattr(budget, "INTERVAL", 0.01)
    monkeypatch.setattr(budget, "limits", lambda: (1.0, 1000))
    calls = []
    send = budget.stop

    def stop(pid, sig):
        calls.append(sig)
        send(pid, sig)

    def sample(group):
        if group == os.getpgrp():
            return 0, {}
        if fault == "monitor":
            raise RuntimeError("monitor stopped")
        if fault == "memory":
            return 1001, {"mock": 0}
        return 1, {"mock": 0.12}

    monkeypatch.setattr(budget, "sample", sample)
    monkeypatch.setattr(budget, "stop", stop)
    command = [sys.executable, "-c", "import time; time.sleep(0.16)"]
    if fault == "cpu":
        assert budget.manage(command) == 0
        assert calls[:2] == [signal.SIGSTOP, signal.SIGCONT]
    else:
        with pytest.raises(RuntimeError if fault == "monitor" else SystemExit):
            budget.manage(command)
    assert calls[-1] == signal.SIGKILL
