#!/usr/bin/env bash
# Arm Ap's lower-cut check (caller rerun, 2026-12-14), for an E case where arm A's toki showed
# no finding on the copies: toki v0.6.1 checks ~/Projects/trials-fr7/Ap/r<run>/<case> in the
# session's own fresh home (~/Projects/trials-fr7/homes/Ap-r<run>-<case>) under the case's
# config with only embedding_threshold lowered to <cut>, written to the run folder as
# config-<repo>-plant-<cut>.toml. Run it at 0.65, then down in steps of 0.05 to 0.40, until the
# copies' pair is among the findings; a cut that misses leaves a run in the home, so start that
# home again (remove it) before the next cut. The text goes to
# ~/Projects/trials-fr7/raw/planted-r<run>-<case>-full-<cut>.txt; it is cut down by hand to
# the copies' finding and the findings arm A's session of the same run was shown, the head's
# count changed to match, and saved as the run folder's planted-r<run>-<case>-check.txt.
# Usage: TOKI_BIN=<dir> plant-check.sh <run> <case> <cut>
set -euo pipefail
run="$1"; c="$2"; cut="$3"
here="$(cd "$(dirname "$0")/.." && pwd)"
fr7="$HOME/Projects/trials-fr7"
case "$c" in E1) repo=hono ;; E2|E3|E4) repo=redis-py ;; *) echo "Ap is for E cases" >&2; exit 2 ;; esac
home="$fr7/homes/Ap-r$run-$c"
[ -e "$home" ] && { echo "$home exists: plant into a fresh home" >&2; exit 1; }
config="$here/config-$repo-plant-$cut.toml"
{
  echo "# Arm Ap ($c): config-$repo.toml with only the cut lowered."
  sed -E "s/^version = \"(.*)\"$/version = \"\\1-cut$cut\"/" "$here/config-$repo.toml" \
    | sed "/^version = /a embedding_threshold = $cut"
} > "$config"
mkdir -p "$fr7/raw"
TOKI_HOME="$home" "${TOKI_BIN:?TOKI_BIN names the bin directory of v0.6.1}/toki" \
  -C "$fr7/Ap/r$run/$c" check --config "$config" \
  | tee "$fr7/raw/planted-r$run-$c-full-$cut.txt"
