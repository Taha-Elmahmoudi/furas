#!/bin/bash
# Turns on the daily Furas run at 07:00 (macOS). Double-click once.
# To turn it off later:  launchctl unload ~/Library/LaunchAgents/com.furas.daily.plist
#                        rm ~/Library/LaunchAgents/com.furas.daily.plist
cd "$(dirname "$0")" || exit 1
HERE="$(pwd)"
PLIST="$HOME/Library/LaunchAgents/com.furas.daily.plist"
mkdir -p "$HOME/Library/LaunchAgents" output

cat > run_daily.sh <<EOF
#!/bin/bash
cd "$HERE" || exit 1
eval "\$(grep -E '^export (ADZUNA_APP_ID|ADZUNA_APP_KEY|REED_API_KEY|CH_API_KEY)=' ~/.zshrc 2>/dev/null)"
.venv/bin/python furas.py >> output/furas.log 2>&1
EOF
chmod +x run_daily.sh

cat > "$PLIST" <<EOF
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0"><dict>
  <key>Label</key><string>com.furas.daily</string>
  <key>ProgramArguments</key><array><string>$HERE/run_daily.sh</string></array>
  <key>StartCalendarInterval</key><dict><key>Hour</key><integer>7</integer><key>Minute</key><integer>0</integer></dict>
  <key>StandardErrorPath</key><string>$HERE/output/furas.log</string>
</dict></plist>
EOF
launchctl unload "$PLIST" 2>/dev/null
launchctl load "$PLIST" && echo "Done: Furas will run every day at 07:00 (or when your Mac wakes after 07:00)."
echo "Log: $HERE/output/furas.log"
echo
read -r -p "Press Enter to close..."
