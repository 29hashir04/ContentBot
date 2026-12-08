"""Free neural text-to-speech via edge-tts (with offline fallback)."""
from __future__ import annotations

import asyncio
import logging
import subprocess
from pathlib import Path

from .util import write_json
from .video_tools import FF

log = logging.getLogger("contentbot")


async def _edge_tts_one(text: str, voice: str, rate: str, pitch: str, mp3_out: Path, vtt_out: Path) -> None:
    import edge_tts

    comm = edge_tts.Communicate(text=text, voice=voice, rate=rate, pitch=pitch)
    submaker = edge_tts.SubMaker()
    mp3_out.parent.mkdir(parents=True, exist_ok=True)
    with open(mp3_out, "wb") as audio_fh:
        async for chunk in comm.stream():
            if chunk["type"] == "audio":
                audio_fh.write(chunk["data"])
            elif chunk["type"] in ("WordBoundary", "SentenceBoundary"):
                submaker.feed(chunk)
    vtt_out.write_text(submaker.get_srt(), encoding="utf-8")


def _synthesize_one(
    text: str,
    voice: str,
    rate: str,
    pitch: str,
    mp3_out: Path,
    srt_out: Path,
    ff: FF,
    fallback_seconds: float,
    attempts: int = 4,
) -> None:
    clean = (text or "").strip()
    if not clean:
        ff.make_silence(mp3_out, fallback_seconds)
        srt_out.write_text("", encoding="utf-8")
        return
    import time
    for attempt in range(1, attempts + 1):
        try:
            asyncio.run(_edge_tts_one(clean, voice, rate, pitch, mp3_out, srt_out))
            if mp3_out.exists() and mp3_out.stat().st_size > 1000:
                return
        except Exception as exc:
            log.warning("edge-tts failed for %s (attempt %d/%d): %s", mp3_out.name, attempt, attempts, exc)
            if attempt < attempts:
                time.sleep(3 * attempt)

    # Fallback: espeak-ng if installed; never silently produce dead air for spoken lines
    try:
        wav_tmp = mp3_out.with_suffix(".wav")
        subprocess.run(["espeak-ng", "-w", str(wav_tmp), clean], check=True,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        ff.to_mp3(wav_tmp, mp3_out)
        wav_tmp.unlink(missing_ok=True)
        srt_out.write_text("", encoding="utf-8")
        return
    except Exception:
        pass

    raise RuntimeError(
        f"TTS failed for {mp3_out.name} after {attempts} attempts (edge-tts unreachable and espeak-ng unavailable). "
        "Refusing to substitute silence."
    )


def synthesize_segments(cfg: dict, story: dict, segments: list[dict], audio_dir: Path) -> dict:
    """Synthesize voiceover MP3 + SRT for each segment and write manifest.json."""
    ff = FF(cfg)
    audio_dir.mkdir(parents=True, exist_ok=True)
    vcfg = cfg.get("voice", {})
    voice_name = story.get("voice") or vcfg.get("default_voice", "en-US-AndrewNeural")
    rate = vcfg.get("rate", "+5%")
    pitch = vcfg.get("pitch", "+0Hz")

    entries: list[dict] = []
    cursor = 0.0
    pad_after = 0.45

    for seg in segments:
        sid = int(seg["id"])
        mp3 = audio_dir / f"seg{sid:02d}.mp3"
        srt = audio_dir / f"seg{sid:02d}.srt"
        target_s = float(seg.get("target_seconds", 10))
        if not (mp3.exists() and mp3.stat().st_size > 1000):
            _synthesize_one(seg.get("spoken_text", ""), voice_name, rate, pitch, mp3, srt, ff, target_s)
        dur = round(ff.duration(mp3), 3)
        seg_dur = round(max(dur + pad_after, min(target_s, dur + 1.5)), 3)
        entries.append({
            "id": sid,
            "beat": seg.get("beat", f"Beat {sid}"),
            "spoken_text": seg.get("spoken_text", ""),
            "on_screen_text": seg.get("on_screen_text", ""),
            "audio_file": mp3.name,
            "srt_file": srt.name if srt.exists() else None,
            "audio_duration": dur,
            "start_seconds": round(cursor, 3),
            "end_seconds": round(cursor + seg_dur, 3),
            "segment_duration": seg_dur,
        })
        cursor += seg_dur

    manifest = {
        "voice": voice_name,
        "total_duration": round(cursor, 3),
        "segments": entries,
    }
    write_json(audio_dir / "manifest.json", manifest)
    log.info("Voiceover ready: %d segment(s), total %.1fs (%s)", len(entries), cursor, voice_name)
    return manifest
