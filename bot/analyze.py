"""Turn each reference video into still frames + an Antigravity-written breakdown.

No Gemini API key required: ffmpeg extracts frames, and Antigravity CLI (`agy`)
inspects the frames and metadata to write Markdown breakdowns into ref/<run>/analysis/.
"""
from __future__ import annotations

import logging
from pathlib import Path

from .agy_runner import run_agy
from .video_tools import FF

log = logging.getLogger("contentbot")

ANALYZE_PROMPT = (
    "Read ANALYZE_BRIEF.md in the current folder and complete every task in it. "
    "Inspect the extracted frame images listed in the brief and write one Markdown "
    "breakdown file per reference video inside analysis/, then stop."
)


def _build_analyze_brief(ref_dir: Path, items: list[dict]) -> Path:
    lines = [
        "# REFERENCE ANALYSIS BRIEF",
        "",
        "You are a short-form video analyst. Work ONLY inside this folder.",
        "Do not ask questions. For each reference video below, inspect its extracted frame images",
        "(using your file-reading tool on the `.jpg` files) and metadata, then write a Markdown",
        "breakdown to the exact output path listed.",
        "",
        "Each breakdown MUST include:",
        "- Header with the video title, platform, views, duration, and URL",
        "1. One-line summary",
        "2. Hook (first 0-3 seconds): what grabs attention, exact visual/text technique",
        "3. Structure & pacing: beat-by-beat progression across the frames, energy, shot density",
        "4. Visual style: 3D/2D/stickman/motion graphics/live action, framing, palette, lighting, text overlays",
        "5. Characters (describe as generic archetypes only, e.g. 'small anxious hero', never names or exact designs)",
        "6. Humor / emotion mechanics: setup, escalation, payoff, twist",
        "7. Audio / caption cues inferred from framing and on-screen text",
        "8. Retention tricks: loops, cliffhangers, pattern interrupts, captions",
        "9. Why it likely went viral (3-5 bullets)",
        "10. Transferable lessons (generic techniques reusable in an ORIGINAL code-rendered short)",
        "",
        "## Reference videos to analyze",
        "",
    ]
    for item in items:
        v = item["video"]
        frames = [f"frames/{p.name}" for p in item["frames"]]
        lines += [
            f"### {item['stem']}",
            f"- Output file: `analysis/{item['stem']}.md`",
            f"- Title: {v.get('title', '')[:160]}",
            f"- Platform: {v.get('platform')} | Views: {v.get('views', 0):,} | Duration: {v.get('duration')}s",
            f"- URL: {v.get('url')}",
            f"- Description: {(v.get('description') or '')[:400]}",
            f"- Frames to inspect: {', '.join(frames)}",
            "",
        ]
    lines.append("When every listed `analysis/*.md` file is written (at least 400 bytes each), stop.")
    brief_path = ref_dir / "ANALYZE_BRIEF.md"
    brief_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return brief_path


def analyze_references(cfg: dict, ref_dir: Path, videos: list[dict]) -> list[Path]:
    ff = FF(cfg)
    out_dir = ref_dir / "analysis"
    frames_dir = ref_dir / "frames"
    out_dir.mkdir(parents=True, exist_ok=True)
    frames_dir.mkdir(parents=True, exist_ok=True)

    count = int(cfg["analysis"].get("frames_per_video", 6))
    pending: list[dict] = []
    expected_targets: list[Path] = []

    for v in videos:
        path = ref_dir / v["file"]
        if not path.exists():
            continue
        target = out_dir / f"{path.stem}.md"
        expected_targets.append(target)
        frames = sorted(frames_dir.glob(f"{path.stem}_*.jpg"))
        if len(frames) < count:
            frames = ff.sample_frames(path, frames_dir, count=count)
        if not (target.exists() and target.stat().st_size > 200):
            pending.append({"video": v, "stem": path.stem, "frames": frames, "target": target})

    if pending:
        _build_analyze_brief(ref_dir, pending)

        def all_ready() -> bool:
            return all(item["target"].exists() and item["target"].stat().st_size > 300 for item in pending)

        timeout = float(cfg["antigravity"].get("analyze_timeout_minutes", 15))
        run_agy(
            cfg,
            workdir=ref_dir,
            prompt=ANALYZE_PROMPT,
            log_name="analyze_agy.log",
            timeout_minutes=timeout,
            check_ready=all_ready,
            settle_seconds=10,
        )

    written = [p for p in expected_targets if p.exists() and p.stat().st_size > 200]
    log.info("Analyzed %d/%d reference videos via Antigravity CLI", len(written), len(expected_targets))
    return written
