#!/usr/bin/env bash
# What the run folder keeps of one X4 session of the sweep usefulness entry (2026-12-15), as the
# caller rerun's collect.sh: x4-<arm>-<case>.json, the final report, turns, cost, model,
# duration and wall time from the raw output, the home directory written `~`. The raw outputs
# and clones stay outside this tree.
# Usage: collect-x4.sh <S|N> <case>
set -euo pipefail
arm="$1"; c="$2"
here="$(cd "$(dirname "$0")/.." && pwd)"
raw="$HOME/Projects/trials-sw/raw"; name="x4-$arm-$c"
tilde='walk(if type == "string" then (split($h) | join("~")) else . end)'
jq --arg h "$HOME" --argjson wall "$(cat "$raw/$name.wall")" \
  "{num_turns, total_cost_usd, is_error, result, model: (.modelUsage // {} | keys),
    duration_ms, wall_s: \$wall} | $tilde" "$raw/$name.raw.json" > "$here/$name.json"
