#!/usr/bin/env bash
# Run ContentBot by hand in this terminal. Accepts the same flags as run.py:
#   ./start_bot.sh --check | --status | --new-run | --approve ID | --reject ID | --retry ID | --auto-approve
cd "$(dirname "${BASH_SOURCE[0]}")" || exit 1
if [[ $# -eq 0 ]] && systemctl --user is-active --quiet contentbot.service 2>/dev/null; then
  echo "ContentBot is already running in the background (systemctl --user status contentbot)."
  echo "Follow it with: tail -f logs/bot.log"
  exit 0
fi
exec .venv/bin/python run.py "$@"
