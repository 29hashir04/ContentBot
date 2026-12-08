#!/usr/bin/env bash
# Removes the autostart service and timers. Your videos and settings stay in this folder.
systemctl --user disable --now contentbot.timer contentbot.service 2>/dev/null
rm -f "$HOME/.config/systemd/user/contentbot.service" "$HOME/.config/systemd/user/contentbot.timer"
systemctl --user daemon-reload
if [[ -f /etc/systemd/system/contentbot-wake.timer ]]; then
  sudo systemctl disable --now contentbot-wake.timer
  sudo rm -f /etc/systemd/system/contentbot-wake.timer /etc/systemd/system/contentbot-wake.service
  sudo systemctl daemon-reload
fi
echo "ContentBot autostart removed. Delete this folder to remove everything else."
