#!/usr/bin/env bash
# One sweep of the sweep usefulness entry (2026-12-15): toki v0.6.1 (TOKI_BIN, the bin directory
# the caller rerun installed it into) sweeps ~/Projects/trials-sw/sweep/<case> (make-clones.sh) at
# the case's commit, under the case's config from this run folder, in a fresh home of its own,
# ~/Projects/trials-sw/homes/sweep-<case>-r<run>, so every run builds the commit's index itself.
# One sweep at a time (one GPU). The raw report, stdout and stderr go to ~/Projects/trials-sw/raw/;
# the run folder keeps the report gzipped as sweep-<case>-r<run>.json.gz and stderr as
# sweep-<case>-r<run>.stderr, the home directory written `~` in both, and one line per run in
# sweep-times.tsv: case, run, exit code, wall seconds, and whether the clone was left as found.
# Usage: TOKI_BIN=<dir> run-sweep.sh <case> <run>
set -uo pipefail
c="$1"; run="$2"
here="$(cd "$(dirname "$0")/.." && pwd)"
sw="$HOME/Projects/trials-sw"; name="sweep-$c-r$run"
clone="$sw/sweep/$c"; home="$sw/homes/$name"; raw="$sw/raw"
toki="${TOKI_BIN:?TOKI_BIN names the bin directory of v0.6.1}/toki"
read -r sha config < <(jq -r --arg c "$c" '.targets[] | select(.case == $c) | "\(.commit) \(.config)"' \
  "$here/ground-truth.json")
[ -n "${sha:-}" ] || { echo "unknown case $c" >&2; exit 2; }
[ "$("$toki" --version)" = "toki 0.6.1" ] || { echo "$toki is not 0.6.1" >&2; exit 1; }
[ -d "$clone" ] || { echo "$clone missing: run make-clones.sh sweep first" >&2; exit 1; }
[ -e "$home" ] && { echo "$home exists: each sweep starts from a fresh home" >&2; exit 1; }
[ "$(git -C "$clone" rev-parse HEAD)" = "$sha" ] || { echo "$clone is not at $sha" >&2; exit 1; }
mkdir -p "$raw"

state() {
  local idx; idx="$(mktemp)"; rm -f "$idx"
  GIT_INDEX_FILE="$idx" git -C "$clone" read-tree HEAD
  GIT_INDEX_FILE="$idx" git -C "$clone" add -A
  echo "$(git -C "$clone" rev-parse HEAD) $(GIT_INDEX_FILE="$idx" git -C "$clone" write-tree)"
  rm -f "$idx"
}
before="$(state)"
start=$(date +%s)
"$toki" -C "$clone" sweep --home "$home" --config "$here/$config" --rev "$sha" --json \
  --out "$raw/$name.json" > "$raw/$name.stdout" 2> "$raw/$name.stderr" < /dev/null
rc=$?
wall=$(( $(date +%s) - start ))
after="$(state)"
[ "$before" = "$after" ] && left=as-found || left=CHANGED

tilde='walk(if type == "string" then (split($h) | join("~")) else . end)'
if [ -s "$raw/$name.json" ]; then
  jq --arg h "$HOME" "$tilde" "$raw/$name.json" | gzip -n > "$here/$name.json.gz"
fi
sed "s|$HOME|~|g" "$raw/$name.stderr" > "$here/$name.stderr"
printf '%s\t%s\t%s\t%s\t%s\n' "$c" "$run" "$rc" "$wall" "$left" >> "$here/sweep-times.tsv"
echo "$name exit $rc wall ${wall}s, clone $left"
