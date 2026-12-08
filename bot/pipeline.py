"""The daily run, as a resumable state machine ($0 Antigravity-only edition).

research -> download -> analyze -> plan -> sample -> await_approval -> full -> done
State is saved after every step in work/<run_id>/state.json, so a shutdown or crash simply
resumes at the same step the next time the laptop starts.
"""
from __future__ import annotations

import logging
import time
from datetime import datetime
from pathlib import Path

from . import planner, producer, trends
from .analyze import analyze_references
from .util import (
    FINAL_DIR,
    REF_DIR,
    SAMPLE_DIR,
    STATE_DIR,
    WORK_DIR,
    notify_desktop,
    read_json,
    slugify,
    today_id,
    write_json,
)
from .video_tools import FF

log = logging.getLogger("contentbot")

STAGES = ["research", "download", "analyze", "plan", "sample", "await_approval", "full", "done"]
TERMINAL = {"done", "rejected", "failed"}


class Run:
    def __init__(self, run_id: str):
        self.id = run_id
        self.work = WORK_DIR / run_id
        self.ref = REF_DIR / run_id
        self.path = self.work / "state.json"
        self.s = read_json(self.path, {}) or {
            "run_id": run_id,
            "stage": "research",
            "created": datetime.now().isoformat(timespec="seconds"),
            "errors": [],
        }

    @property
    def stage(self) -> str:
        return self.s["stage"]

    def save(self) -> None:
        self.work.mkdir(parents=True, exist_ok=True)
        write_json(self.path, self.s)

    def advance(self, stage: str) -> None:
        log.info("[%s] %s -> %s", self.id, self.s["stage"], stage)
        self.s["stage"] = stage
        self.save()


def list_runs() -> list[Run]:
    if not WORK_DIR.exists():
        return []
    return [Run(p.name) for p in sorted(WORK_DIR.iterdir()) if (p / "state.json").exists()]


def new_run_id() -> str:
    base = today_id()
    rid, n = base, 2
    while (WORK_DIR / rid).exists():
        rid, n = f"{base}_{n}", n + 1
    return rid


class Pipeline:
    def __init__(self, cfg: dict):
        self.cfg = cfg
        self.ff = FF(cfg)

    def research(self, run: Run) -> None:
        cands = trends.find_candidates(self.cfg)
        if not cands:
            raise RuntimeError("No candidate videos found. Check hashtags, cookies, or add manual_urls.txt")
        write_json(run.work / "candidates.json", cands[:50])
        run.s["candidates"] = len(cands)
        run.advance("download")

    def download(self, run: Run) -> None:
        cands = read_json(run.work / "candidates.json", [])
        got = trends.download(self.cfg, cands, run.ref)
        if not got:
            raise RuntimeError("All downloads failed")
        run.s["references"] = [{"file": g["file"], "url": g["url"], "views": g["views"]} for g in got]
        run.advance("analyze")

    def analyze(self, run: Run) -> None:
        videos = read_json(run.ref / "metadata.json", [])
        done = analyze_references(self.cfg, run.ref, videos)
        if not done:
            raise RuntimeError("Could not analyze any reference video via Antigravity CLI")
        run.advance("plan")

    def plan(self, run: Run) -> None:
        story = planner.plan(self.cfg, run.id, run.work, run.ref)
        run.s["title"] = story["title"]
        run.s["slug"] = slugify(story.get("slug") or story["title"])
        run.s["character"] = story["character"].get("name", "")
        run.s["render_style"] = story.get("render_style", "motion-graphics")
        run.s["planner"] = "antigravity"
        run.advance("sample")

    def _story(self, run: Run) -> dict:
        return read_json(run.work / "story.json", {})

    def sample(self, run: Run) -> None:
        story = self._story(run)
        target = SAMPLE_DIR / f"{run.id}_{run.s['slug']}_sample.mp4"
        producer.produce_sample(self.cfg, run.id, run.work, story, target)
        run.s["sample_path"] = str(target)
        run.s["sample_seconds"] = round(self.ff.duration(target), 1)
        if self.cfg.get("auto_approve", False):
            run.advance("full")
        else:
            run.advance("await_approval")
            msg = (
                f"Sample ready ({run.s['sample_seconds']}s, style={run.s.get('render_style')}): {target}\n"
                f"Approve: ./start_bot.sh --approve {run.id}\n"
                f"Reject:  ./start_bot.sh --reject {run.id}"
            )
            log.info("[%s] %s", run.id, msg)
            print("\n" + msg + "\n")
            notify_desktop(f"ContentBot {run.id}: 10s sample ready", f"{story['title']}\n{target}")

    def full(self, run: Run) -> None:
        story = self._story(run)
        final = FINAL_DIR / f"{run.id}_{run.s['slug']}.mp4"
        producer.produce_full(self.cfg, run.id, run.work, story, final)
        caption = story.get("caption", "") + "\n\n" + " ".join(story.get("hashtags", []))
        final.with_suffix(".txt").write_text(caption.strip() + "\n", encoding="utf-8")
        run.s["final_path"] = str(final)
        run.s["final_seconds"] = round(self.ff.duration(final), 1)

        hist = read_json(STATE_DIR / "history.json", [])
        hist.append({
            "date": run.id,
            "title": story["title"],
            "character": story["character"].get("name"),
            "render_style": story.get("render_style"),
        })
        write_json(STATE_DIR / "history.json", hist)
        run.advance("done")
        msg = f"Final video ready ({run.s['final_seconds']}s): {final}"
        log.info("[%s] %s", run.id, msg)
        print("\n" + msg + "\n")
        notify_desktop(f"ContentBot {run.id}: Final video ready", f"{story['title']} ({run.s['final_seconds']}s)")

    def advance_run(self, run: Run) -> None:
        handlers = {
            "research": self.research,
            "download": self.download,
            "analyze": self.analyze,
            "plan": self.plan,
            "sample": self.sample,
            "full": self.full,
        }
        while run.stage in handlers:
            stage = run.stage
            try:
                handlers[stage](run)
            except Exception as exc:
                log.exception("[%s] stage %s failed", run.id, stage)
                run.s["errors"].append({
                    "stage": stage,
                    "error": str(exc)[:500],
                    "at": datetime.now().isoformat(timespec="seconds"),
                })
                fails = sum(1 for e in run.s["errors"] if e["stage"] == stage)
                if fails >= int(self.cfg.get("max_failures_per_stage", 3)):
                    run.advance("failed")
                    notify_desktop(f"ContentBot {run.id}: Failed at '{stage}'", str(exc)[:200])
                    return
                run.save()
                time.sleep(30)

    def main_loop(self, force_new: bool = False) -> None:
        runs = list_runs()
        for run in runs:
            if run.stage not in TERMINAL and run.stage != "await_approval":
                self.advance_run(run)

        today_exists = any(r.id.startswith(today_id()) for r in runs)
        if force_new or (self.cfg.get("auto_daily_run", True) and not today_exists):
            run = Run(new_run_id())
            run.save()
            self.advance_run(run)

        waiting = [r for r in list_runs() if r.stage == "await_approval"]
        for r in waiting:
            log.info(
                "[%s] Awaiting approval for '%s' (%s). Run: ./start_bot.sh --approve %s",
                r.id, r.s.get("title", ""), r.s.get("sample_path", ""), r.id,
            )
