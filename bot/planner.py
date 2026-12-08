"""Creative planning: Antigravity CLI (`agy`) writes style_guide.md, character.md, and story.json."""
from __future__ import annotations

import json
import logging
import shutil
from pathlib import Path

from .agy_runner import run_agy
from .util import ROOT, STATE_DIR, read_json

log = logging.getLogger("contentbot")

AGY_PROMPT = (
    "Read BRIEF.md in the current folder and complete every task in it. "
    "Write style_guide.md, character.md and story.json in the current folder exactly as "
    "specified, then stop."
)


def build_brief(cfg: dict, run_id: str, workdir: Path, ref_dir: Path) -> Path:
    inputs = workdir / "inputs"
    (inputs / "analysis").mkdir(parents=True, exist_ok=True)
    (inputs / "frames").mkdir(parents=True, exist_ok=True)
    for md in (ref_dir / "analysis").glob("*.md"):
        shutil.copy2(md, inputs / "analysis" / md.name)
    for jpg in (ref_dir / "frames").glob("*.jpg"):
        shutil.copy2(jpg, inputs / "frames" / jpg.name)

    history = read_json(STATE_DIR / "history.json", [])
    lines = ["# Previous stories (do not repeat)", ""]
    for h in history[-60:]:
        lines.append(f"- {h.get('date')}: {h.get('title')} (character: {h.get('character')}, style: {h.get('render_style', 'n/a')})")
    if not history:
        lines.append("- none yet")
    (inputs / "history.md").write_text("\n".join(lines), encoding="utf-8")

    template = (ROOT / "prompts" / "brief_template.md").read_text(encoding="utf-8")
    story = cfg["story"]
    seg_count = int(story.get("segments", 6))
    seg_secs = int(story.get("segment_seconds", 10))
    allowed = story.get("allowed_styles", ["threejs-blocky", "stickman-svg", "motion-graphics"])
    default_voice = cfg.get("voice", {}).get("default_voice", "en-US-AndrewNeural")

    brief = template.format(
        run_id=run_id,
        niche=story.get("niche", "funny animated shorts"),
        allowed_styles=", ".join(allowed),
        total_seconds=seg_count * seg_secs,
        segments=seg_count,
        segment_seconds=seg_secs,
        default_voice=default_voice,
    )
    path = workdir / "BRIEF.md"
    path.write_text(brief, encoding="utf-8")
    return path


def validate_story(story: dict, segments_expected: int, default_voice: str = "en-US-AndrewNeural") -> dict:
    if not isinstance(story, dict):
        raise ValueError("story.json is not an object")
    for key in ("title", "character", "segments"):
        if key not in story:
            raise ValueError(f"story.json missing '{key}'")
    segs = story["segments"]
    if not isinstance(segs, list) or len(segs) < 2:
        raise ValueError("story.json needs at least 2 segments")
    if len(segs) != segments_expected:
        log.warning("story has %d segments, expected %d; using what was written", len(segs), segments_expected)
    for i, s in enumerate(segs):
        s["id"] = i + 1
        if not s.get("spoken_text") and not s.get("visual_direction"):
            raise ValueError(f"segment {i + 1} needs spoken_text and visual_direction")
        s.setdefault("beat", f"Beat {i + 1}")
        s.setdefault("target_seconds", 10)
        s.setdefault("spoken_text", "")
        s.setdefault("on_screen_text", "")
        s.setdefault("visual_direction", "")
        s.setdefault("sfx", [])
    story.setdefault("render_style", "motion-graphics")
    story.setdefault("voice", default_voice)
    story.setdefault("slug", story["title"])
    story.setdefault("caption", story["title"])
    story.setdefault("hashtags", [])
    return story


def _outputs_ok(workdir: Path, segments_expected: int) -> bool:
    try:
        for name in ("style_guide.md", "character.md"):
            if (workdir / name).stat().st_size < 200:
                return False
        story = json.loads((workdir / "story.json").read_text(encoding="utf-8"))
        validate_story(story, segments_expected)
        return True
    except Exception:
        return False


def plan(cfg: dict, run_id: str, workdir: Path, ref_dir: Path) -> dict:
    build_brief(cfg, run_id, workdir, ref_dir)
    seg_count = int(cfg["story"].get("segments", 6))
    timeout = float(cfg["antigravity"].get("plan_timeout_minutes", 20))

    ok = run_agy(
        cfg,
        workdir=workdir,
        prompt=AGY_PROMPT,
        log_name="plan_agy.log",
        timeout_minutes=timeout,
        check_ready=lambda: _outputs_ok(workdir, seg_count),
        settle_seconds=15,
    )
    if not ok:
        raise RuntimeError(
            "Antigravity planning did not produce valid style_guide.md, character.md, and story.json. "
            f"Check {workdir / 'plan_agy.log'}"
        )

    default_voice = cfg.get("voice", {}).get("default_voice", "en-US-AndrewNeural")
    story = json.loads((workdir / "story.json").read_text(encoding="utf-8"))
    story = validate_story(story, seg_count, default_voice=default_voice)
    story["_planner"] = "antigravity"
    (workdir / "story.json").write_text(json.dumps(story, indent=2, ensure_ascii=False), encoding="utf-8")
    shutil.copy2(workdir / "style_guide.md", ref_dir / "style_guide.md")
    return story
