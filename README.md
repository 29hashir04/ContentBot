# ContentBot for Ubuntu ($0 Antigravity-Only Edition)

> **Live Interactive Workflow Showcase:** https://29hashir04.github.io/ContentBot/

**Zero paid API keys. Zero Gmail setup.** Antigravity CLI (`agy`) acts as both the **Creative Director** and the **Production Engine**, turning daily viral short-form trends into original **code-rendered 9:16 shorts**.

## How It Works
1. **Research & Download (`yt-dlp`):** Searches your hashtags on TikTok and YouTube Shorts (plus any links in `manual_urls.txt`), ranks recent clips by views, and downloads the top 3 into `ref/<date>/`.
2. **Analyze (`ffmpeg` + `agy`):** Extracts 6 frames per video and runs Antigravity to study them and write breakdowns in `ref/<date>/analysis/`.
3. **Plan (`agy`):** Antigravity picks the best code-rendered style for the trend (**adaptive**: `threejs-blocky`, `stickman-svg`, or `motion-graphics`) and writes `style_guide.md`, an original `character.md`, and a 6-segment `story.json`.
4. **Render 10s Sample (`edge-tts` + `agy` + HyperFrames/Chrome + `ffmpeg`):** Generates free neural voiceover for Segment 1, builds the video in code inside `work/<date>/project/`, renders the 10-second 1080×1920 sample to `10sSample/`, and pops up a desktop notification.
5. **Local CLI Approval:** Watch the sample in `10sSample/`, then run:
   - `./start_bot.sh --approve <run_id>` to render the full ~60s video into `Daily Posting Videos/` (with a `.txt` caption + hashtags file beside it).
   - `./start_bot.sh --reject <run_id>` to drop it.
   - Or pass `--auto-approve` (or set `"auto_approve": true` in `config.json`) to skip the pause.

Every step is saved in `work/<date>/state.json` so interrupted runs resume cleanly.

```
ContentBot/
  ref/2026-12-09/             downloaded references, metadata.json, frames/, analysis/, style_guide.md
  10sSample/                  2026-12-09_<title>_sample.mp4
  Daily Posting Videos/       2026-12-09_<title>.mp4 + .txt caption
  work/2026-12-09/            BRIEF.md, style_guide.md, character.md, story.json, audio/, project/, state.json
  logs/bot.log
```

## Cost
**$0/day.** Everything runs locally using `agy`, `yt-dlp`, `edge-tts`, Node.js/Chrome (HyperFrames / Three.js / SVG), and `ffmpeg`.

## Setup & Commands
```bash
./install.sh --no-service      # install .venv only (or omit --no-service for login autostart)
./start_bot.sh --check         # verify agy, ffmpeg, node, chrome, yt-dlp, edge-tts
./start_bot.sh                 # run today's pipeline (stops after 10s sample)
./start_bot.sh --status        # list all runs, styles, stages, and output paths
./start_bot.sh --approve ID    # render the full video for run ID
./start_bot.sh --reject ID     # discard run ID
./start_bot.sh --retry ID      # retry a failed run from its failed stage
./start_bot.sh --new-run       # start an extra run today
./start_bot.sh --auto-approve  # run end-to-end without pausing at the sample
```

## Tuning `config.json`
- `research.hashtags`: hashtags to search (put your best tags first).
- `research.cookies_from_browser`: set to `"chrome"` or `"firefox"` if TikTok blocks anonymous searches.
- `manual_urls.txt` (copy from `manual_urls.example.txt`): paste specific TikTok, Instagram, or Shorts URLs to analyze first.
- `story.style_mode` / `story.allowed_styles`: defaults to `"adaptive"` across `threejs-blocky`, `stickman-svg`, and `motion-graphics`.
- `story.segments`: `6` for ~60s, `3` for ~30s.
- `voice.default_voice`: any Microsoft Edge neural voice (e.g. `en-US-AndrewNeural`, `en-US-GuyNeural`, `en-US-AriaNeural`).
