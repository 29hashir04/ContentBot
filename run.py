"""ContentBot ($0 Antigravity-only edition): viral trend -> adaptive code-rendered short.

Usage (from the ContentBot folder; ./start_bot.sh passes the same flags):
    .venv/bin/python run.py     normal run (what the systemd service calls)
    python run.py --check       verify setup (agy, ffmpeg, node, chrome, yt-dlp, edge-tts)
    python run.py --status      list runs and their stage
    python run.py --new-run     force a new run even if one exists today
    python run.py --approve ID  approve a 10s sample and render the full video
    python run.py --reject ID   drop a run
    python run.py --retry ID    retry a failed run from the stage where it failed
    python run.py --auto-approve skip the sample pause and render the full video immediately
"""
from __future__ import annotations

import argparse
import sys

from bot.util import ROOT, SingleInstance, ensure_dirs, find_exe, keep_awake, load_config, setup_logging


def check(cfg: dict) -> int:
    ok = True

    def line(name: str, good, detail: str = "", required: bool = True) -> None:
        nonlocal ok
        if required:
            ok &= bool(good)
        tag = "OK" if good else ("!!" if required else "--")
        print(f"  [{tag}] {name}" + (f": {detail}" if detail else ""))

    print("ContentBot ($0 Antigravity-only) setup check\n")
    agy = find_exe("agy", cfg["antigravity"].get("path"))
    line("Antigravity CLI (agy)", agy, agy or "not found (required)")
    line("ffmpeg", find_exe("ffmpeg", cfg.get("ffmpeg_path")), find_exe("ffmpeg", cfg.get("ffmpeg_path")) or "missing")
    line("ffprobe", find_exe("ffprobe", cfg.get("ffprobe_path")), find_exe("ffprobe", cfg.get("ffprobe_path")) or "missing")
    node = find_exe("node")
    line("Node.js (node)", node, node or "missing (needed for HyperFrames / headless rendering)")
    npx = find_exe("npx")
    line("npx", npx, npx or "missing")
    chrome = find_exe("google-chrome") or find_exe("chromium") or find_exe("chromium-browser")
    line("Chrome / Chromium", chrome, chrome or "missing (needed for headless frame capture)")

    try:
        import yt_dlp  # noqa: F401
        line("yt-dlp", True)
    except ImportError:
        line("yt-dlp", False, "pip install yt-dlp")

    try:
        import edge_tts  # noqa: F401
        line("edge-tts (free neural voice)", True)
    except ImportError:
        line("edge-tts (free neural voice)", False, "pip install edge-tts")

    notify = find_exe("notify-send")
    line("Desktop notifications (notify-send)", notify, notify or "optional", required=False)

    print("\nAll good! Zero paid API keys required." if ok else "\nFix the items marked !! above.")
    return 0 if ok else 1


def main() -> int:
    ap = argparse.ArgumentParser(description="ContentBot ($0 Antigravity-only)")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--status", action="store_true")
    ap.add_argument("--new-run", action="store_true")
    ap.add_argument("--auto-approve", action="store_true")
    ap.add_argument("--approve")
    ap.add_argument("--reject")
    ap.add_argument("--retry")
    args = ap.parse_args()

    ensure_dirs()
    cfg = load_config()
    if args.auto_approve:
        cfg["auto_approve"] = True
    log = setup_logging()

    if args.check:
        return check(cfg)

    from bot.pipeline import Pipeline, Run, list_runs

    if args.status:
        runs = list_runs()
        if not runs:
            print("No runs yet. Start one with: ./start_bot.sh")
            return 0
        for r in runs:
            style = r.s.get("render_style", "-")
            extra = r.s.get("final_path") or r.s.get("sample_path") or ""
            print(f"{r.id:14} {r.stage:15} {style:16} {r.s.get('title', ''):36} {extra}")
        return 0

    lock = SingleInstance(ROOT / "state" / "bot.lock")
    if not lock.acquire():
        log.info("Another ContentBot is already running; exiting.")
        return 0

    for rid, stage in ((args.approve, "full"), (args.reject, "rejected")):
        if rid:
            r = Run(rid)
            if not r.path.exists():
                print(f"No run {rid}")
                return 1
            r.advance(stage)
            if stage == "rejected":
                print(f"Run {rid} marked as rejected.")
                return 0

    if args.retry:
        r = Run(args.retry)
        if not r.path.exists():
            print(f"No run {args.retry}")
            return 1
        if r.stage == "failed" and r.s["errors"]:
            last = r.s["errors"][-1]["stage"]
            r.s["errors"] = [e for e in r.s["errors"] if e["stage"] != last]
            r.advance(last)

    keep_awake(True)
    try:
        log.info("ContentBot started ($0 Antigravity-only mode)")
        Pipeline(cfg).main_loop(force_new=args.new_run)
        log.info("ContentBot finished")
    except Exception:
        log.exception("Fatal error")
        return 1
    finally:
        keep_awake(False)
    return 0


if __name__ == "__main__":
    sys.exit(main())
