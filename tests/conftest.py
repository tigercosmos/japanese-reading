"""Keep standalone test runs inside the same budget as the application."""
import os
import pytest


def pytest_configure(config):
    if os.getenv("HIYORI_BUDGET") != str(os.getpgrp()):
        raise pytest.UsageError("請用 make test 或 .venv/bin/python scripts/budget.py .venv/bin/python -m pytest 啟動測試")
