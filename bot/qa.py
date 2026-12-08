"""Automated pre-delivery QA gate for ContentBot renders.

Verifies video specs, per-segment audio presence (no dropped voiceover),
overall loudness, visual non-blank frames across every segment, and
audio-to-caption timing alignment against audio/manifest.json.
"""
from __future__ import annotations

import json
import logging
import re
import subprocess
from pathlib import Path

from .video_tools import FF

log = logging.getLogger("contentbot")


def _segment_mean_db(ff: FF, media: Path, start: float, dur: float) -> float:
    res = subprocess.run(
        [
            ff.ffmpeg, "-v", "info",
            "-ss", f"{start:.3f}", "-t", f"{max(dur, 0.5):.3f}",
            "-i", str(media),
            "-af", "volumedetect", "-f", "null", "-",
        ],
        capture_output=True, text=True,
    )
    m = re.search(r"mean_volume:\s*(-?\d+(?:\.\d+)?)\s*dB", res.stderr)
    return float(m.group(1)) if m else -91.0


def _frame_luma_mean(ff: FF, video: Path, timestamp: float) -> float:
    res = subprocess.run(
        [
            ff.ffmpeg, "-v", "info",
            "-ss", f"{timestamp:.3f}", "-i", str(video),
            "-frames:v", "1", "-vf", "signalstats,metadata=print:file=-",
            "-f", "null", "-",
        ],
        capture_output=True, text=True,
    )
    m = re.search(r"lavfi\.signalstats\.YAVG=(\d+(?:\.\d+)?)", res.stdout + res.stderr)
    return float(m.group(1)) if m else 0.0


def _check_html_caption_sync(project_dir: Path, manifest: dict) -> list[str]:
    issues: list[str] = []
    html_path = project_dir / "index.html"
    if not html_path.exists():
        return issues
    html = html_path.read_text(encoding="utf-8", errors="replace")

    # Check <audio id="vo-segXX" data-start="..." data-duration="...">
    for seg in manifest.get("segments", []):
        sid = seg["id"]
        m = re.search(
            rf'id="vo-seg{sid:02d}"[^>]*data-start="([^"]+)"[^>]*data-duration="([^"]+)"',
            html,
        )
        if m:
            s_val, d_val = float(m.group(1)), float(m.group(2))
            if abs(s_val - seg["start_seconds"]) > 0.25:
                issues.append(f"seg{sid:02d} audio data-start ({s_val}s) != manifest ({seg['start_seconds']}s)")
            if abs(d_val - seg["audio_duration"]) > 0.35:
                issues.append(f"seg{sid:02d} audio data-duration ({d_val}s) != manifest ({seg['audio_duration']}s)")

    # Check segmentScripts caption windows if present
    blocks = re.findall(r"start:\s*([0-9.]+),\s*\n\s*end:\s*([0-9.]+),", html)
    if blocks and len(blocks) == len(manifest.get("segments", [])):
        for seg, (cs, ce) in zip(manifest["segments"], blocks):
            cs_f, ce_f = float(cs), float(ce)
            exp_s = seg["start_seconds"]
            exp_e = seg["start_seconds"] + seg["audio_duration"]
            if abs(cs_f - exp_s) > 0.30:
                issues.append(f"seg{seg['id']:02d} caption start ({cs_f}s) drifts from VO start ({exp_s}s)")
            if abs(ce_f - exp_e) > 0.45:
                issues.append(f"seg{seg['id']:02d} caption end ({ce_f}s) drifts from VO end ({exp_e:.2f}s)")
    return issues


def verify_render(cfg: dict, video_path: Path, workdir: Path, manifest: dict, mode: str) -> dict:
    """Run full QA on a rendered video. Raises RuntimeError if any check fails."""
    ff = FF(cfg)
    issues: list[str] = []

    if not video_path.exists() or video_path.stat().st_size < 50_000:
        raise RuntimeError(f"QA failed: output video missing or too small ({video_path})")

    if not ff.has_video(video_path):
        issues.append("No video stream found")
    if not ff.has_audio(video_path):
        issues.append("No audio stream found")

    dur = ff.duration(video_path)
    expected_dur = float(manifest.get("total_duration", 10.0))
    if dur < max(4.0, expected_dur - 2.0):
        issues.append(f"Video too short: {dur:.2f}s vs manifest {expected_dur:.2f}s")

    # Per-segment audio presence & visual non-blank checks
    seg_reports = []
    for seg in manifest.get("segments", []):
        sid = seg["id"]
        s_start = float(seg["start_seconds"])
        a_dur = float(seg["audio_duration"])
        has_text = bool((seg.get("spoken_text") or "").strip())

        mean_db = _segment_mean_db(ff, video_path, s_start, a_dur)
        if has_text and mean_db < -42.0:
            issues.append(f"seg{sid:02d} ({s_start:.1f}-{s_start + a_dur:.1f}s) audio too quiet/silent ({mean_db:.1f} dB)")

        mid_t = min(dur - 0.2, s_start + max(0.5, a_dur * 0.5))
        luma = _frame_luma_mean(ff, video_path, max(0.2, mid_t))
        if luma < 10.0:
            issues.append(f"seg{sid:02d} frame at {mid_t:.1f}s looks black/blank (luma={luma:.1f})")

        seg_reports.append({"id": sid, "mean_db": round(mean_db, 1), "mid_luma": round(luma, 1)})

    # Caption & audio sync check against project/index.html
    issues.extend(_check_html_caption_sync(workdir / "project", manifest))

    report = {
        "mode": mode,
        "video": str(video_path),
        "duration": round(dur, 2),
        "segments": seg_reports,
        "issues": issues,
        "passed": len(issues) == 0,
    }
    (workdir / f"qa_{mode}.json").write_text(json.dumps(report, indent=2), encoding="utf-8")

    if issues:
        summary = "; ".join(issues)
        log.error("QA FAILED (%s): %s", mode, summary)
        raise RuntimeError(f"QA gate failed ({mode}): {summary}")

    log.info("QA PASSED (%s): %.1fs, %d segments verified (audio + visuals + caption sync)", mode, dur, len(seg_reports))
    return report
