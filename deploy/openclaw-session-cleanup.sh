#!/usr/bin/env bash
# Deletes finished ig-editor OpenClaw sessions. Each analysis call leaves a stateless
# session (including image data) in the gateway's store; letting them accumulate on
# the Pi's SD card slows every gateway write.
set -euo pipefail

agent=${1:-ig-editor}
min_age_ms=${2:-300000}

keys=$(openclaw sessions list --agent "$agent" --json --limit all 2>/dev/null |
    python3 -c '
import json, sys
min_age = int(sys.argv[1])
data = json.load(sys.stdin)
for s in data.get("sessions", []):
    if s.get("status") != "running" and s.get("ageMs", 0) >= min_age:
        print(s["key"])
' "$min_age_ms")

sessions_dir="$HOME/.openclaw/agents/$agent/sessions"
if [[ -d "$sessions_dir" ]]; then
    find "$sessions_dir" -maxdepth 1 -type f -name '*.deleted.*' -mmin +60 -delete
fi

if [[ -z "$keys" ]]; then
    exit 0
fi
mapfile -t key_list <<< "$keys"
for ((i = 0; i < ${#key_list[@]}; i += 50)); do
    openclaw sessions delete --agent "$agent" --yes "${key_list[@]:i:50}" >/dev/null 2>&1
done
echo "Deleted ${#key_list[@]} $agent sessions"
