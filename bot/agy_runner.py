"""Shared runner for Antigravity CLI (`agy -p`) inside a pseudo-terminal."""
from __future__ import annotations

import logging
import os
import subprocess
import time
from pathlib import Path
from typing import Callable

from .util import IS_WINDOWS, find_exe

log = logging.getLogger("contentbot")


def _spawn_in_pty(cmd: list[str], workdir: Path, log_path: Path):
    """Run agy attached to a pseudo-terminal so it works reliably even under systemd."""
    import fcntl
    import struct
    import termios
    import threading

    master, slave = os.openpty()
    fcntl.ioctl(slave, termios.TIOCSWINSZ, struct.pack("HHHH", 50, 200, 0, 0))
    env = dict(os.environ, TERM=os.environ.get("TERM") or "xterm-256color", COLUMNS="200", LINES="50")
    proc = subprocess.Popen(
        cmd,
        cwd=str(workdir),
        stdin=slave,
        stdout=slave,
        stderr=slave,
        env=env,
        start_new_session=True,
        close_fds=True,
    )
    os.close(slave)

    def pump():
        log_path.parent.mkdir(parents=True, exist_ok=True)
        with open(log_path, "ab") as fh:
            while True:
                try:
                    data = os.read(master, 4096)
                except OSError:
                    break
                if not data:
                    break
                fh.write(data)
                fh.flush()

    threading.Thread(target=pump, daemon=True).start()
    return proc, master


def _stop(proc: subprocess.Popen, hard: bool = False) -> None:
    if proc.poll() is not None:
        return
    try:
        if IS_WINDOWS:
            proc.kill() if hard else proc.terminate()
        else:
            import signal
            os.killpg(proc.pid, signal.SIGKILL if hard else signal.SIGTERM)
    except (ProcessLookupError, PermissionError):
        pass


def run_agy(
    cfg: dict,
    workdir: Path,
    prompt: str,
    log_name: str,
    timeout_minutes: float = 20.0,
    check_ready: Callable[[], bool] | None = None,
    settle_seconds: int = 15,
) -> bool:
    """Run `agy -p <prompt>` in `workdir`, logging PTY output to `workdir / log_name`."""
    acfg = cfg["antigravity"]
    agy = find_exe("agy", acfg.get("path"))
    if not agy:
        raise RuntimeError(
            "Antigravity CLI (`agy`) not found. Install it with: "
            "curl -fsSL https://antigravity.google/cli/install.sh | bash"
        )

    cmd = [agy, "-p", prompt, *acfg.get("extra_args", [])]
    if acfg.get("model"):
        cmd += ["--model", acfg["model"]]

    log_path = workdir / log_name
    timeout = float(timeout_minutes) * 60.0
    log.info("Running Antigravity CLI (%s): %s", log_name, " ".join(f'"{c}"' if " " in c else c for c in cmd))

    if IS_WINDOWS:
        proc = subprocess.Popen(cmd, cwd=str(workdir), creationflags=subprocess.CREATE_NEW_CONSOLE)
        pty_master = None
    else:
        proc, pty_master = _spawn_in_pty(cmd, workdir, log_path)

    start = time.time()
    while time.time() - start < timeout:
        if proc.poll() is not None:
            break
        if check_ready and check_ready():
            time.sleep(settle_seconds)
            _stop(proc)
            break
        time.sleep(8)
    else:
        log.warning("agy (%s) timed out after %.0f min", log_name, timeout_minutes)
        _stop(proc)

    try:
        proc.wait(timeout=30)
    except subprocess.TimeoutExpired:
        _stop(proc, hard=True)
        proc.wait(timeout=10)

    if pty_master is not None:
        try:
            os.close(pty_master)
        except OSError:
            pass

    ok = check_ready() if check_ready else (proc.returncode == 0)
    log.info("agy (%s) finished (exit=%s, ready=%s)", log_name, proc.poll(), ok)
    return bool(ok)
