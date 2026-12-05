#!/usr/bin/env bash
# Installs a weekday 8:00 launchd job that runs scripts/daily.py. Remove with: launchctl unload ~/Library/LaunchAgents/com.networkpilot.daily.plist
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
PLIST="$HOME/Library/LaunchAgents/com.networkpilot.daily.plist"
mkdir -p "$HOME/Library/LaunchAgents" "$ROOT/data/logs"
DAYS=""
for d in 1 2 3 4 5; do
  DAYS="$DAYS<dict><key>Weekday</key><integer>$d</integer><key>Hour</key><integer>8</integer><key>Minute</key><integer>0</integer></dict>"
done
cat > "$PLIST" <<PLISTEOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>com.networkpilot.daily</string>
  <key>ProgramArguments</key><array>
    <string>$ROOT/backend/.venv/bin/python</string><string>$ROOT/backend/scripts/daily.py</string>
  </array>
  <key>WorkingDirectory</key><string>$ROOT/backend</string>
  <key>StartCalendarInterval</key><array>$DAYS</array>
  <key>StandardOutPath</key><string>$ROOT/data/logs/daily.out</string>
  <key>StandardErrorPath</key><string>$ROOT/data/logs/daily.err</string>
</dict></plist>
PLISTEOF
launchctl unload "$PLIST" 2>/dev/null || true
launchctl load "$PLIST"
echo "Installed. Runs weekdays at 8:00 (or when your Mac wakes). Test now: backend/.venv/bin/python backend/scripts/daily.py --drafts 2"
