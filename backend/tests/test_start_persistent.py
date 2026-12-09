"""`start-persistent.sh all`: both processes, signals forwarded, a dead one fails the start."""

import os
import signal
import subprocess
import time
from pathlib import Path

import pytest

SCRIPT = Path(__file__).parents[1] / "scripts" / "start-persistent.sh"
pytestmark = pytest.mark.skipif(os.name == "nt", reason="POSIX signals are required")


def start(tmp_path: Path, worker: str, api: str, mode: str = "fake") -> subprocess.Popen[str]:
    for name, body in (("python", worker), ("uvicorn", api)):
        fake = tmp_path / name
        # The SOC demo seed runs in the foreground before both processes start;
        # here it is a quick step that succeeds and is not counted as a call.
        seed = 'case "$*" in *scripts.seed_soc_demo*) exit 0;; esac\n' if name == "python" else ""
        fake.write_text(f'#!/bin/sh\n{seed}echo "{name} $*" >> "{tmp_path}/calls"\n{body}\n')
        fake.chmod(0o755)
    env = {
        "PATH": f"{tmp_path}:{os.environ['PATH']}",
        "DATABASE_URL": "postgresql://fixture/db",
        "BCC_REDIS_URL": "redis://fixture",
        "BCC_INTEGRATIONS_TELEGRAM_MODE": mode,
    }
    return subprocess.Popen(["sh", str(SCRIPT), "all"], env=env, text=True)


FOREVER = (
    'trap "echo stopped-$$ >> $(dirname "$0")/calls; exit 0" TERM\nwhile :; do sleep 0.1; done'
)


def wait_for(tmp_path: Path, count: int) -> str:
    for _ in range(100):
        text = (tmp_path / "calls").read_text() if (tmp_path / "calls").exists() else ""
        if len(text.splitlines()) >= count:
            return text
        time.sleep(0.1)
    raise AssertionError("processes did not start")


def test_termination_reaches_both(tmp_path: Path) -> None:
    run = start(tmp_path, FOREVER, FOREVER, mode="test")
    assert "app.integrations.telegram.hosted" in wait_for(tmp_path, 2)
    time.sleep(0.3)
    run.send_signal(signal.SIGTERM)
    assert run.wait(timeout=20) == 0
    assert (tmp_path / "calls").read_text().count("stopped-") == 2


@pytest.mark.parametrize("dead", ["worker", "api"])
def test_a_dead_process_fails_the_start(tmp_path: Path, dead: str) -> None:
    run = start(
        tmp_path,
        "exit 0" if dead == "worker" else FOREVER,
        "exit 0" if dead == "api" else FOREVER,
    )
    assert run.wait(timeout=20) == 1
