"""Production engine: free TTS voiceover + Antigravity CLI code-rendered MP4."""
from __future__ import annotations

import json
import logging
from pathlib import Path

from .agy_runner import run_agy
from .qa import verify_render
from .util import ROOT
from .video_tools import FF
from .voice import synthesize_segments

log = logging.getLogger("contentbot")


def _mp4_valid(ff: FF, path: Path, min_duration: float) -> bool:
    try:
        if not path.exists() or path.stat().st_size < 50_000:
            return False
        if not ff.has_video(path):
            return False
        return ff.duration(path) >= min_duration
    except Exception:
        return False


def _run_produce(
    cfg: dict,
    run_id: str,
    workdir: Path,
    story: dict,
    segments: list[dict],
    mode: str,
    raw_out: Path,
) -> Path:
    ff = FF(cfg)
    audio_dir = workdir / "audio"
    manifest = synthesize_segments(cfg, story, segments, audio_dir)

    vcfg = cfg.get("video", {})
    width = int(vcfg.get("width", 1080))
    height = int(vcfg.get("height", 1920))
    fps = int(vcfg.get("fps", 30))
    total_dur = float(manifest["total_duration"])
    min_dur = max(4.0, total_dur * 0.7) if mode == "sample" else max(15.0, total_dur * 0.75)

    if mode == "sample":
        mode_title = "10-Second Sample"
        mode_desc = "Render ONLY Segment 1 as a standalone 10s preview with hook + mini cliffhanger."
        seg_range = "Segment 1 only"
        extra = (
            "Structure `project/` cleanly so that if the owner approves this sample, we can easily "
            "extend the exact same visual rig, style, and character to all remaining segments."
        )
        brief_name = "PRODUCE_SAMPLE.md"
        log_name = "produce_sample_agy.log"
    else:
        mode_title = "Full Short Video"
        mode_desc = "Extend the approved sample in `project/` to render ALL segments into the complete short."
        seg_range = f"All {len(segments)} segments (1 through {len(segments)})"
        extra = (
            "Reuse and extend the existing visual rig, style, and character in `project/` from the "
            "approved sample so the full video matches the sample's look seamlessly."
        )
        brief_name = "PRODUCE_FULL.md"
        log_name = "produce_full_agy.log"

    template = (ROOT / "prompts" / "produce_template.md").read_text(encoding="utf-8")
    brief_text = template.format(
        mode_title=mode_title,
        run_id=run_id,
        work_dir=str(workdir),
        render_style=story.get("render_style", "motion-graphics"),
        mode=mode,
        mode_description=mode_desc,
        output_mp4=str(raw_out),
        width=width,
        height=height,
        fps=fps,
        segment_range=seg_range,
        target_duration=round(total_dur, 1),
        min_duration=round(min_dur, 1),
        extra_instructions=extra,
    )
    (workdir / brief_name).write_text(brief_text, encoding="utf-8")

    prompt = (
        f"Read {brief_name} in the current folder and complete every task in it. "
        f"Build/update the code-rendered video in project/ and render the verified MP4 to {raw_out.name}, then stop."
    )
    timeout = float(cfg["antigravity"].get("produce_timeout_minutes", 35))
    ok = run_agy(
        cfg,
        workdir=workdir,
        prompt=prompt,
        log_name=log_name,
        timeout_minutes=timeout,
        check_ready=lambda: _mp4_valid(ff, raw_out, min_dur),
        settle_seconds=15,
    )
    if not ok:
        raise RuntimeError(
            f"Antigravity production ({mode}) did not produce a valid MP4 at {raw_out}. "
            f"Check {workdir / log_name}"
        )
    return raw_out


def produce_sample(cfg: dict, run_id: str, workdir: Path, story: dict, final_sample_path: Path) -> Path:
    ff = FF(cfg)
    raw = workdir / "sample_render.mp4"
    _run_produce(cfg, run_id, workdir, story, [story["segments"][0]], "sample", raw)
    vcfg = cfg.get("video", {})
    max_s = float(vcfg.get("sample_seconds", 10)) + 2.0
    ff.normalize_final(
        raw,
        final_sample_path,
        width=int(vcfg.get("width", 1080)),
        height=int(vcfg.get("height", 1920)),
        fps=int(vcfg.get("fps", 30)),
        max_seconds=max_s,
    )
    manifest = json.loads((workdir / "audio" / "manifest.json").read_text(encoding="utf-8"))
    verify_render(cfg, final_sample_path, workdir, manifest, "sample")
    return final_sample_path


def produce_full(cfg: dict, run_id: str, workdir: Path, story: dict, final_video_path: Path) -> Path:
    ff = FF(cfg)
    raw = workdir / "final_render.mp4"
    _run_produce(cfg, run_id, workdir, story, story["segments"], "full", raw)
    vcfg = cfg.get("video", {})
    ff.normalize_final(
        raw,
        final_video_path,
        width=int(vcfg.get("width", 1080)),
        height=int(vcfg.get("height", 1920)),
        fps=int(vcfg.get("fps", 30)),
    )
    manifest = json.loads((workdir / "audio" / "manifest.json").read_text(encoding="utf-8"))
    verify_render(cfg, final_video_path, workdir, manifest, "full")
    return final_video_path
