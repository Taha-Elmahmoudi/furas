#!/bin/bash
# Furas: double-click to run. Choose the daily search or search any role now.
cd "$(dirname "$0")" || exit 1
PY=.venv/bin/python
finish() { echo; read -r -p "Press Enter to close..."; exit "${1:-0}"; }
[ -x "$PY" ] || { echo "ERROR: Furas/.venv is missing."; finish 1; }
# API keys live in ~/.zshrc
eval "$(grep -E '^export (ADZUNA_APP_ID|ADZUNA_APP_KEY|REED_API_KEY|CH_API_KEY)=' ~/.zshrc 2>/dev/null)"

echo "=============================="
echo "  FURAS: UK job search"
echo "=============================="
echo "1) Daily search (my profile)"
echo "2) Search a role now (any job: tech, professional or everyday)"
read -r -p "1 or 2 [1]: " MODE
if [ "$MODE" = "2" ]; then
    read -r -p "Which role? (e.g. SOC analyst, project manager, receptionist): " ROLE
    [ -z "$ROLE" ] && { echo "No role typed."; finish 1; }
    read -r -p "Town (leave blank = UK-wide for tech, near home for everyday roles): " WHERE
    ARGS=(--role "$ROLE")
    [ -n "$WHERE" ] && ARGS+=(--where "$WHERE")
else
    ARGS=()
fi
echo
"$PY" furas.py "${ARGS[@]}"
open output 2>/dev/null
finish 0
