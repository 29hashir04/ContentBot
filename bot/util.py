"""Shared helpers: config, logging, paths, locking, keep-awake, desktop notifications."""
from __future__ import annotations

import json
import logging
import os
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

REF_DIR = ROOT / "ref"
SAMPLE_DIR = ROOT / "10sSample"
FINAL_DIR = ROOT / "Daily Posting Videos"
WORK_DIR = ROOT / "work"
STATE_DIR = ROOT / "state"
LOG_DIR = ROOT / "logs"

IS_WINDOWS = os.name == "nt"


def ensure_dirs() -> None:
    for d in (REF_DIR, SAMPLE_DIR, FINAL_DIR, WORK_DIR, STATE_DIR, LOG_DIR):
        d.mkdir(parents=True, exist_ok=True)


def load_config() -> dict:
    cfg_path = ROOT / "config.json"
    if not cfg_path.exists():
        cfg_path = ROOT / "config.example.json"
    return json.loads(cfg_path.read_text(encoding="utf-8"))


def setup_logging() -> logging.Logger:
    ensure_dirs()
    log = logging.getLogger("contentbot")
    if log.handlers:
        return log
    log.setLevel(logging.INFO)
    fmt = logging.Formatter("%(asctime)s  %(levelname)-7s %(message)s", "%Y-%m-%d %H:%M:%S")
    fh = logging.FileHandler(LOG_DIR / "bot.log", encoding="utf-8")
    fh.setFormatter(fmt)
    log.addHandler(fh)
    if sys.stdout and sys.stdout.isatty():
        sh = logging.StreamHandler(sys.stdout)
        sh.setFormatter(fmt)
        log.addHandler(sh)
    return log


def today_id() -> str:
    return datetime.now().strftime("%Y-%m-%d")


def find_exe(name: str, configured: str | None = None) -> str | None:
    """Find an executable on PATH, in config, or in standard install locations."""
    if configured and Path(configured).exists():
        return configured
    found = shutil.which(name)
    if found:
        return found
    if IS_WINDOWS:
        local = Path(os.environ.get("LOCALAPPDATA", ""))
        candidates = [
            local / "agy" / "bin" / f"{name}.exe",
            local / "Microsoft" / "WinGet" / "Links" / f"{name}.exe",
        ]
    else:
        home = Path.home()
        candidates = [
            home / ".local" / "bin" / name,
            Path("/usr/local/bin") / name,
            Path("/usr/bin") / name,
            Path("/snap/bin") / name,
        ]
    for c in candidates:
        if c.exists() and os.access(c, os.X_OK):
            return str(c)
    return None


def notify_desktop(title: str, body: str) -> None:
    """Best-effort Ubuntu desktop notification via notify-send."""
    exe = shutil.which("notify-send")
    if not exe:
        return
    try:
        subprocess.run([exe, title, body], check=False, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    except OSError:
        pass


class SingleInstance:
    """Exclusive file lock so two copies of the bot never run at once."""

    def __init__(self, path: Path):
        self.path = path
        self.fh = None

    def acquire(self) -> bool:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.fh = open(self.path, "a+")
        try:
            if IS_WINDOWS:
                import msvcrt
                self.fh.seek(0)
                msvcrt.locking(self.fh.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl
                fcntl.flock(self.fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            return True
        except OSError:
            return False


_inhibitors: list = []


def keep_awake(on: bool = True) -> None:
    """Stop the laptop from auto-suspending while the bot works (screen can still turn off)."""
    if IS_WINDOWS:
        import ctypes
        ES_CONTINUOUS, ES_SYSTEM_REQUIRED = 0x80000000, 0x00000001
        flags = ES_CONTINUOUS | (ES_SYSTEM_REQUIRED if on else 0)
        ctypes.windll.kernel32.SetThreadExecutionState(flags)
        return
    log = logging.getLogger("contentbot")
    if not on:
        for p in _inhibitors:
            try:
                p.terminate()
            except Exception:
                pass
        _inhibitors.clear()
        return
    commands = [
        ["gnome-session-inhibit", "--inhibit", "suspend:idle", "--reason", "ContentBot is rendering",
         "sleep", "infinity"],
        ["systemd-inhibit", "--what=sleep:idle", "--who=ContentBot", "--why=Rendering video",
         "--mode=block", "sleep", "infinity"],
    ]
    for cmd in commands:
        if not shutil.which(cmd[0]):
            continue
        try:
            p = subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                                 stderr=subprocess.DEVNULL)
            _inhibitors.append(p)
        except OSError as exc:
            log.debug("inhibitor %s failed: %s", cmd[0], exc)
    import time
    time.sleep(1)
    alive = [p for p in _inhibitors if p.poll() is None]
    if not alive:
        log.warning("Could not block sleep; keep the laptop plugged in and awake during runs")


def slugify(text: str, maxlen: int = 40) -> str:
    out = "".join(c.lower() if c.isalnum() else "-" for c in text)
    while "--" in out:
        out = out.replace("--", "-")
    return out.strip("-")[:maxlen] or "story"


def read_json(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def write_json(path: Path, data) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)
