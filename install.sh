#!/usr/bin/env bash
# ContentBot ($0 Antigravity-only) installer for Ubuntu 22.04 / 24.04 / 26.04 (GNOME desktop)
#
#   ./install.sh                    start automatically every time you log in
#   ./install.sh --nightly 02:00    also run every night at 02:00, waking the laptop from sleep
#   ./install.sh --no-service       install only, no autostart
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
NIGHTLY=""
SERVICE=1
while [[ $# -gt 0 ]]; do
  case "$1" in
    --nightly) NIGHTLY="${2:?give a time like 02:00}"; shift 2 ;;
    --no-service) SERVICE=0; shift ;;
    -h|--help) sed -n 2,7p "$0"; exit 0 ;;
    *) echo "Unknown option: $1"; exit 1 ;;
  esac
done
if [[ -n "$NIGHTLY" && ! "$NIGHTLY" =~ ^([01][0-9]|2[0-3]):[0-5][0-9]$ ]]; then
  echo "--nightly needs HH:MM (24h), e.g. 02:00"; exit 1
fi
cd "$ROOT"
say() { printf '\n\033[1;36m==> %s\033[0m\n' "$*"; }

say "Checking system packages"
if ! command -v ffmpeg >/dev/null 2>&1 || ! python3 -m venv --help >/dev/null 2>&1; then
  sudo apt-get update -qq
  sudo apt-get install -y python3 python3-venv python3-pip ffmpeg curl
else
  echo "python3, python3-venv, and ffmpeg already installed."
fi

say "Creating Python environment"
[[ -x .venv/bin/python ]] || python3 -m venv .venv
.venv/bin/python -m pip install -q --upgrade pip
.venv/bin/python -m pip install -q --upgrade -r requirements.txt
echo "Python packages installed (yt-dlp, edge-tts)."

say "Checking Antigravity CLI"
if command -v agy >/dev/null 2>&1 || [[ -x "$HOME/.local/bin/agy" ]]; then
  echo "agy found."
else
  read -r -p "agy not found. Install Antigravity CLI now? [Y/n] " ans
  if [[ ! "$ans" =~ ^[Nn] ]]; then
    curl -fsSL https://antigravity.google/cli/install.sh | bash
    echo "Now open a NEW terminal, run 'agy' once and sign in with your Google account."
  else
    echo "Warning: ContentBot requires agy to run."
  fi
fi

say "Config & folders"
[[ -f config.json ]] || cp config.example.json config.json
mkdir -p ref 10sSample "Daily Posting Videos" work state logs
chmod +x start_bot.sh uninstall.sh

if [[ "$SERVICE" == 1 ]]; then
  say "Setting up autostart (systemd user service)"
  UNIT_DIR="$HOME/.config/systemd/user"
  mkdir -p "$UNIT_DIR"
  cat > "$UNIT_DIR/contentbot.service" <<EOF
[Unit]
Description=ContentBot - $0 daily viral-trend video generator (Antigravity)
After=graphical-session.target

[Service]
Type=simple
WorkingDirectory=$ROOT
Environment=PATH=$HOME/.local/bin:/usr/local/bin:/usr/bin:/bin:/snap/bin
Environment=PYTHONUNBUFFERED=1
ExecStartPre=/bin/sleep 60
ExecStart="$ROOT/.venv/bin/python" "$ROOT/run.py"
Nice=5
TimeoutStopSec=30

[Install]
WantedBy=default.target
EOF

  if [[ -n "$NIGHTLY" ]]; then
    cat > "$UNIT_DIR/contentbot.timer" <<EOF
[Unit]
Description=Run ContentBot every night at $NIGHTLY

[Timer]
OnCalendar=*-*-* $NIGHTLY:00
Persistent=true
Unit=contentbot.service

[Install]
WantedBy=timers.target
EOF
    WAKE_AT="$(date -d "$NIGHTLY 3 minutes ago" +%H:%M)"
    say "Creating wake-from-sleep timer at $WAKE_AT (needs sudo)"
    sudo tee /etc/systemd/system/contentbot-wake.service >/dev/null <<EOF
[Unit]
Description=Wake the computer for ContentBot

[Service]
Type=oneshot
ExecStart=/bin/true
EOF
    sudo tee /etc/systemd/system/contentbot-wake.timer >/dev/null <<EOF
[Unit]
Description=Wake the computer for ContentBot at $WAKE_AT

[Timer]
OnCalendar=*-*-* $WAKE_AT:00
WakeSystem=true
Persistent=false

[Install]
WantedBy=timers.target
EOF
    sudo systemctl daemon-reload
    sudo systemctl enable --now contentbot-wake.timer
  fi

  systemctl --user daemon-reload
  systemctl --user enable contentbot.service
  [[ -n "$NIGHTLY" ]] && systemctl --user enable --now contentbot.timer
  echo "Autostart enabled: runs every time you log in${NIGHTLY:+ and every night at $NIGHTLY}."
fi

say "Done. Next steps"
echo "  1. ./start_bot.sh --check          (verify agy, ffmpeg, node, chrome, yt-dlp, edge-tts)"
echo "  2. ./start_bot.sh                  (run today's pipeline up to the 10s sample)"
echo "  3. ./start_bot.sh --approve <id>   (render the full ~60s video after reviewing the sample)"
echo "  Logs: tail -f logs/bot.log"
