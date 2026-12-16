#!/usr/bin/env bash
# What the run folder keeps of one caller rerun session (2026-12-14): <arm>-r<run>-<case>.json
# (final report, turns, cost, model, duration, wall time, from the raw output) and, for arms A
# and Ap, <arm>-r<run>-<case>-findings.json (the saved run in the session's home: run.json,
# findings.json and answers.json; public code only). The raw outputs and homes stay outside
# this tree, and the home directory's path is written `~` in both, as the facts-caller trial's
# files have it. A home with more than one saved run is named, and its latest run kept.
# Usage: collect.sh <A|N|Ap> <run> <case>
set -euo pipefail
arm="$1"; run="$2"; c="$3"
here="$(cd "$(dirname "$0")/.." && pwd)"
fr7="$HOME/Projects/trials-fr7"; name="$arm-r$run-$c"
tilde='walk(if type == "string" then (split($h) | join("~")) else . end)'
jq --arg h "$HOME" --argjson wall "$(cat "$fr7/raw/$name.wall")" \
  "{num_turns, total_cost_usd, is_error, result, model: (.modelUsage // {} | keys),
    duration_ms, wall_s: \$wall} | $tilde" "$fr7/raw/$name.raw.json" > "$here/$name.json"
[ "$arm" = N ] && exit 0
mapfile -t runs < <(find "$fr7/homes/$name" -mindepth 3 -maxdepth 3 -type d -path '*/runs/*' | sort)
[ ${#runs[@]} -gt 0 ] || { echo "$name: no saved run in its home" >&2; exit 1; }
[ ${#runs[@]} -gt 1 ] && echo "$name: ${#runs[@]} saved runs; keeping the latest" >&2
last="${runs[-1]}"
jq -n --arg h "$HOME" --slurpfile r "$last/run.json" --slurpfile f "$last/findings.json" \
  --slurpfile a "$last/answers.json" "{run: \$r[0], findings: \$f[0], answers: \$a[0]} | $tilde" \
  > "$here/$name-findings.json"
