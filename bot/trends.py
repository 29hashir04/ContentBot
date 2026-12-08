"""Find viral short videos by hashtag and download the top ones into ref/<run>/."""
from __future__ import annotations

import logging
from datetime import datetime, timedelta
from pathlib import Path

import yt_dlp

from .util import ROOT, STATE_DIR, find_exe, read_json, write_json

log = logging.getLogger("contentbot")
SEEN_FILE = STATE_DIR / "seen_videos.json"


def _base_opts(cfg: dict) -> dict:
    opts = {"quiet": True, "no_warnings": True, "ignoreerrors": True, "noprogress": True}
    browser = cfg["research"].get("cookies_from_browser")
    if browser:
        opts["cookiesfrombrowser"] = (browser,)
    ffmpeg = find_exe("ffmpeg", cfg.get("ffmpeg_path"))
    if ffmpeg:
        opts["ffmpeg_location"] = str(Path(ffmpeg).parent)
    return opts


def _sources(cfg: dict) -> list[tuple[str, str]]:
    r = cfg["research"]
    per = int(r.get("results_per_hashtag", 25))
    out: list[tuple[str, str]] = []
    for tag in r["hashtags"]:
        tag = tag.lstrip("#").strip()
        if not tag:
            continue
        if "tiktok" in r["platforms"]:
            out.append(("tiktok", f"https://www.tiktok.com/tag/{tag}"))
        if "youtube_shorts" in r["platforms"]:
            out.append(("youtube_shorts", f"ytsearch{per}:#{tag} #shorts"))
    manual = ROOT / "manual_urls.txt"
    if manual.exists():
        for line in manual.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line and not line.startswith("#"):
                out.append(("manual", line))
    return out


def _flatten(info: dict | None) -> list[dict]:
    if not info:
        return []
    if info.get("_type") in ("playlist", "multi_video") or "entries" in info:
        return [e for e in (info.get("entries") or []) if e]
    return [info]


def _upload_dt(e: dict) -> datetime | None:
    ts = e.get("timestamp")
    if ts:
        return datetime.fromtimestamp(ts)
    d = e.get("upload_date")
    if d:
        try:
            return datetime.strptime(d, "%Y%m%d")
        except ValueError:
            return None
    return None


def find_candidates(cfg: dict) -> list[dict]:
    r = cfg["research"]
    per = int(r.get("results_per_hashtag", 25))
    max_age = timedelta(days=int(r.get("max_age_days", 14)))
    max_dur = int(r.get("max_duration_seconds", 90))
    seen = set(read_json(SEEN_FILE, []))
    pool: dict[str, dict] = {}

    for platform, src in _sources(cfg):
        opts = _base_opts(cfg) | {"skip_download": True, "playlistend": per,
                                  "extract_flat": "in_playlist"}
        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                entries = _flatten(ydl.extract_info(src, download=False))
        except Exception as exc:  # extractor broke, blocked, etc.
            log.warning("Search failed for %s: %s", src, exc)
            continue
        log.info("%s -> %d results", src, len(entries))
        for e in entries:
            url = e.get("webpage_url") or e.get("url") or ""
            if not url.startswith(("http://", "https://")) and platform == "youtube_shorts" and e.get("id"):
                url = f"https://www.youtube.com/shorts/{e['id']}"
            if not url or url in seen:
                continue
            dur = e.get("duration")
            if dur and dur > max_dur:
                continue
            dt = _upload_dt(e)
            if dt and datetime.now() - dt > max_age:
                continue
            pool[url] = {
                "url": url,
                "platform": platform,
                "id": e.get("id"),
                "title": e.get("title") or e.get("description") or "",
                "uploader": e.get("uploader") or e.get("channel") or "",
                "views": int(e.get("view_count") or 0),
                "likes": int(e.get("like_count") or 0),
                "duration": dur,
                "source": src,
                "manual": platform == "manual",
            }

    ranked = sorted(pool.values(), key=lambda c: (c["manual"], c["views"], c["likes"]), reverse=True)
    return ranked


def download(cfg: dict, candidates: list[dict], dest: Path) -> list[dict]:
    dest.mkdir(parents=True, exist_ok=True)
    want = int(cfg["research"].get("download_count", 3))
    seen = read_json(SEEN_FILE, [])
    got: list[dict] = []
    opts = _base_opts(cfg) | {
        "outtmpl": str(dest / "%(extractor_key)s_%(id)s.%(ext)s"),
        "format": "bv*[height<=1080][ext=mp4]+ba[ext=m4a]/b[ext=mp4]/bv*+ba/b",
        "merge_output_format": "mp4",
        "writeinfojson": False,
    }
    for cand in candidates:
        if len(got) >= want:
            break
        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(cand["url"], download=True)
                if not info:
                    raise RuntimeError("no info returned")
                path = Path(ydl.prepare_filename(info)).with_suffix(".mp4")
                if not path.exists():
                    matches = list(dest.glob(f"*_{info.get('id')}.*"))
                    path = matches[0] if matches else path
            if not path.exists():
                raise RuntimeError("file missing after download")
            cand = cand | {
                "file": path.name,
                "title": info.get("title") or cand["title"],
                "views": int(info.get("view_count") or cand["views"]),
                "duration": info.get("duration") or cand["duration"],
                "description": (info.get("description") or "")[:1000],
                "tags": info.get("tags") or [],
            }
            got.append(cand)
            seen.append(cand["url"])
            log.info("Downloaded %s (%s views)", path.name, f"{cand['views']:,}")
        except Exception as exc:
            log.warning("Download failed for %s: %s", cand["url"], exc)
    write_json(SEEN_FILE, seen[-2000:])
    write_json(dest / "metadata.json", got)
    return got
