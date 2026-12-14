#!/usr/bin/env bash
# Timestamp an action during a long USB capture, so each action can be matched to its packets.
# Usage (from WSL, while tools/wsl_capture.sh runs):  tools/mark.sh "port 1 fans to 30%"
# Writes to captures/<session>-marks.txt (session = $SESSION or "fan-session").
# The first mark also records the Windows clock, so any WSL/Windows clock offset can be corrected.
set -euo pipefail
REPO=$(cd "$(dirname "$0")/.." && pwd)
out="$REPO/captures/${SESSION:-fan-session}-marks.txt"
if [ ! -s "$out" ]; then
  win=$(powershell.exe -NoProfile -Command "[DateTimeOffset]::Now.ToUnixTimeMilliseconds()" 2>/dev/null | tr -d '\r' || true)
  echo "# epoch_seconds  local_time  action   (windows clock at start, ms: ${win:-unknown}; wsl: $(date +%s%3N))" > "$out"
fi
printf '%s  %s  %s\n' "$(date +%s.%3N)" "$(date +%H:%M:%S.%3N)" "${*:-mark}" | tee -a "$out"
