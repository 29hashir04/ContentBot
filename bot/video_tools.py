"""ffmpeg / ffprobe helpers."""
from __future__ import annotations

import json
import subprocess
from pathlib import Path

from .util import IS_WINDOWS, find_exe

_NO_WINDOW = 0x08000000 if IS_WINDOWS else 0


class FF:
    def __init__(self, cfg: dict):
        self.ffmpeg = find_exe("ffmpeg", cfg.get("ffmpeg_path"))
        self.ffprobe = find_exe("ffprobe", cfg.get("ffprobe_path"))
        if not self.ffmpeg or not self.ffprobe:
            raise RuntimeError("ffmpeg/ffprobe not found. Run: sudo apt install ffmpeg")

    def _run(self, args: list[str]) -> str:
        res = subprocess.run(args, capture_output=True, text=True, creationflags=_NO_WINDOW)
        if res.returncode != 0:
            raise RuntimeError(f"{Path(args[0]).name} failed: {res.stderr[-800:]}")
        return res.stdout

    def duration(self, path: Path) -> float:
        out = self._run([self.ffprobe, "-v", "error", "-show_entries", "format=duration",
                         "-of", "json", str(path)])
        return float(json.loads(out)["format"]["duration"])

    def has_audio(self, path: Path) -> bool:
        out = self._run([self.ffprobe, "-v", "error", "-select_streams", "a",
                         "-show_entries", "stream=index", "-of", "json", str(path)])
        return bool(json.loads(out).get("streams"))

    def has_video(self, path: Path) -> bool:
        out = self._run([self.ffprobe, "-v", "error", "-select_streams", "v",
                         "-show_entries", "stream=index", "-of", "json", str(path)])
        return bool(json.loads(out).get("streams"))

    def make_silence(self, out: Path, seconds: float) -> Path:
        out.parent.mkdir(parents=True, exist_ok=True)
        self._run([self.ffmpeg, "-y", "-f", "lavfi", "-i", "anullsrc=r=44100:cl=stereo",
                   "-t", f"{max(seconds, 0.5):.2f}", "-c:a", "libmp3lame", "-b:a", "128k", str(out)])
        return out

    def to_mp3(self, src: Path, out: Path) -> Path:
        out.parent.mkdir(parents=True, exist_ok=True)
        self._run([self.ffmpeg, "-y", "-i", str(src), "-c:a", "libmp3lame", "-b:a", "160k", str(out)])
        return out

    def sample_frames(self, video: Path, out_dir: Path, count: int = 6) -> list[Path]:
        out_dir.mkdir(parents=True, exist_ok=True)
        dur = max(self.duration(video), 1.0)
        frames = []
        for i in range(count):
            t = dur * (i + 0.5) / count
            out = out_dir / f"{video.stem}_{i + 1:02d}.jpg"
            self._run([self.ffmpeg, "-y", "-ss", f"{t:.2f}", "-i", str(video), "-frames:v", "1",
                       "-vf", "scale=540:-2", "-q:v", "3", str(out)])
            frames.append(out)
        return frames

    def normalize_final(
        self,
        src: Path,
        out: Path,
        width: int = 1080,
        height: int = 1920,
        fps: int = 30,
        max_seconds: float | None = None,
    ) -> Path:
        """Ensure consistent 9:16 H.264/AAC MP4 with -14 LUFS loudness and faststart."""
        out.parent.mkdir(parents=True, exist_ok=True)
        vf = (
            f"scale={width}:{height}:force_original_aspect_ratio=decrease,"
            f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,setsar=1,fps={fps},format=yuv420p"
        )
        args = [self.ffmpeg, "-y", "-i", str(src)]
        if max_seconds is not None:
            args += ["-t", f"{max_seconds:.2f}"]
        if self.has_audio(src):
            args += [
                "-vf", vf,
                "-af", "loudnorm=I=-14:TP=-1.5:LRA=11",
                "-c:v", "libx264", "-preset", "medium", "-crf", "18",
                "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-ac", "2",
                "-movflags", "+faststart", str(out),
            ]
        else:
            dur = max_seconds or self.duration(src)
            args += [
                "-f", "lavfi", "-t", f"{dur:.2f}", "-i", "anullsrc=r=48000:cl=stereo",
                "-map", "0:v:0", "-map", "1:a:0",
                "-vf", vf,
                "-c:v", "libx264", "-preset", "medium", "-crf", "18",
                "-c:a", "aac", "-b:a", "192k",
                "-movflags", "+faststart", str(out),
            ]
        self._run(args)
        return out
