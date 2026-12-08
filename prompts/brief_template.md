# CREATIVE BRIEF: daily $0 code-rendered short video (run {run_id})

You are the creative director for an automated short-form video channel. Work only inside
this folder. Read everything in `inputs/`, then write the three output files described below.
Do not ask questions. Nobody is watching, so make every decision yourself.

## Inputs
- `inputs/analysis/*.md`: breakdowns of today's viral reference videos (hook, pacing, style, audio, why they went viral).
- `inputs/frames/*.jpg`: still frames from those reference videos. Inspect them to understand the visual trend.
- `inputs/history.md`: titles and characters from previous days. Never repeat them.
- Channel niche / notes from the owner: {niche}

## Adaptive visual style (IMPORTANT)
This channel renders videos **100% in code** (zero paid AI video APIs) using **HyperFrames / HTML+SVG / Three.js + FFmpeg**.
Choose the single best `render_style` from `{allowed_styles}` that fits today's viral trend and story:
- `"threejs-blocky"`: Stylized low-poly / chunky blocky 3D characters and environments rendered in Three.js (great for funny skits, chases, slapstick, game-like worlds).
- `"stickman-svg"`: Expressive jointed SVG stick-figure characters with bold backgrounds, rules/day counters, and survival/POV/contrast storytelling.
- `"motion-graphics"`: High-energy 2D vector scenes, kinetic typography, animated cards/charts/icons, and punchy visual explainers.

Pick ONE style and commit to it fully in `style_guide.md`, `character.md`, and `story.json`.

## The hard rule: be original
Learn the abstract techniques (hook timing, pacing, joke structure, camera energy, visual rhythm)
but NEVER copy:
- any reference character, its design, outfit, colors, face, name or catchphrase
- any reference storyline, joke, dialogue line, song, sound or on-screen text
- any brand, game name, logo, real person, celebrity, or copyrighted character
  (never write "Roblox", "Minecraft", etc.)
Keep content safe for a general audience (no gore, sexual content, real-world hate, or dangerous stunts).

## Output 1: `style_guide.md`
Our channel's own style guide for today, derived from the trend:
- Chosen `render_style` and why it fits today's references
- Hook formula (first 0-2 seconds)
- Pacing & shot rhythm
- Exact visual look: hex color palette (background, primary, accent, text), typography, lighting/shading, camera moves
- Audio plan: narrator/character voice energy, SFX hits, subtle procedural/ambient music feel
- Caption style (bold, safe-zone positioned for 9:16 TikTok/Shorts/Reels)
- 5 "do / don't" rules
- Short section: "What we borrowed vs. what we changed"

## Output 2: `character.md`
One ORIGINAL main character (plus at most one side character, or a visual host/mascot if using `motion-graphics`):
- Name, personality, voice tone
- **Visual design**: exact shapes, proportions, hex colors, signature prop/feature, and 4 key expressions/poses that can be cleanly built in code (Three.js geometry or SVG parts).

## Output 3: `story.json` (valid JSON, UTF-8, no comments)
A ~{total_seconds}-second English short in exactly {segments} segments (~{segment_seconds} seconds each).
Segment 1 is the **10-second SAMPLE** the owner will review first. It MUST work on its own:
- Immediate visual + verbal hook in the first 2 seconds
- Ends on a mini cliffhanger that makes you want to watch the rest

For each segment:
- `spoken_text`: punchy English narration or dialogue (15 to 26 words per ~10s segment so it fits cleanly at natural speaking speed). Plain spoken words only (no stage directions inside `spoken_text`).
- `on_screen_text`: short, high-impact title/overlay text (2-6 words) that reinforces the hook or beat.
- `visual_direction`: concrete, code-implementable scene staging, camera movement, character poses/animations, props, and transitions for that beat.
- `sfx`: 1-3 short sound effect cues (e.g. `"whoosh"`, `"pop"`, `"vine_boom"`, `"alarm"`, `"ding"`).
- `target_seconds`: {segment_seconds}

Schema:
```json
{{
  "title": "short catchy title",
  "slug": "kebab-case-title",
  "logline": "one sentence",
  "render_style": "threejs-blocky | stickman-svg | motion-graphics",
  "voice": "{default_voice}",
  "character": {{
    "name": "...",
    "visual_description": "concise code-friendly visual spec with hex colors",
    "voice": "...",
    "personality": "..."
  }},
  "world": "one sentence about the setting and palette",
  "segments": [
    {{
      "id": 1,
      "beat": "short beat label",
      "target_seconds": {segment_seconds},
      "spoken_text": "Spoken line for TTS...",
      "on_screen_text": "SHORT HOOK TEXT",
      "visual_direction": "Detailed animation/camera/character staging for code renderer...",
      "sfx": ["whoosh", "pop"]
    }}
  ],
  "caption": "post caption with a hook and call to action",
  "hashtags": ["#shorts", "#animation"]
}}
```

When all three files (`style_guide.md`, `character.md`, `story.json`) are written and `story.json` is valid JSON with exactly {segments} segments, stop.
