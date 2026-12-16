#!/usr/bin/env bash
# Make the sweep usefulness entry's clones (2026-12-15), outside this tree, under
# ~/Projects/trials-sw/: one per swept commit for the sweeps (sweep/<case>), and one per arm and
# case for X4 (x4/<S|N>/<case>), so no session sees another's clone. Each is cloned from a full
# clone (~/Projects/trials/<repo> for hono and redis-py; TOKI_REPO, default this repository, for
# toki), with `main` at the case's commit (ground-truth.json), no remote, tags, other refs or
# reflog and its unreachable objects pruned, so no commit newer than the swept one is left.
# Arm S's clone then gets the run-1 sweep report of its commit as toki-sweep.json at its root,
# listed in .git/info/exclude so the working tree stays clean; arm N's gets nothing.
# Usage: make-clones.sh sweep [case...]        (cases default to E1 E2 E3 E4 K1 K2 L1 L2)
#        make-clones.sh x4 <S|N> [case...]     (cases default to E1 E2 E3 E4 K1 K2)
set -euo pipefail
what="$1"; shift
arm=""
case "$what" in
  sweep) ;;
  x4) arm="$1"; shift; case "$arm" in S|N) ;; *) echo "arm must be S or N" >&2; exit 2 ;; esac ;;
  *) echo "usage: make-clones.sh sweep|x4 ..." >&2; exit 2 ;;
esac
here="$(cd "$(dirname "$0")/.." && pwd)"
toki_repo="${TOKI_REPO:-$(git -C "$here" rev-parse --show-toplevel)}"
sw="$HOME/Projects/trials-sw"; full="$HOME/Projects/trials"
cases=("$@")
if [ ${#cases[@]} -eq 0 ]; then
  if [ "$what" = sweep ]; then cases=(E1 E2 E3 E4 K1 K2 L1 L2); else cases=(E1 E2 E3 E4 K1 K2); fi
fi

for c in "${cases[@]}"; do
  read -r repo sha < <(jq -r --arg c "$c" '.targets[] | select(.case == $c) | "\(.repo) \(.commit)"' \
    "$here/ground-truth.json") || true
  [ -n "${sha:-}" ] || { echo "unknown case $c" >&2; exit 2; }
  if [ "$repo" = toki ]; then src="$toki_repo"; else src="$full/$repo"; fi
  if [ "$what" = sweep ]; then dst="$sw/sweep/$c"; else dst="$sw/x4/$arm/$c"; fi
  [ -e "$dst" ] && { echo "$dst exists; not touched" >&2; exit 1; }
  mkdir -p "$(dirname "$dst")"
  git clone --quiet --no-hardlinks "$src" "$dst"
  cd "$dst"
  git checkout --quiet -B main "$sha"
  git remote remove origin
  git tag -l | xargs -r git tag -d > /dev/null
  git for-each-ref --format='%(refname)' | { grep -v '^refs/heads/main$' || true; } | xargs -r -n1 git update-ref -d
  git reflog expire --expire=now --all
  git gc --quiet --prune=now
  [ "$(git rev-list --all --count)" = "$(git rev-list --count "$sha")" ] \
    || { echo "$c: a commit other than $sha's history is reachable" >&2; exit 1; }
  [ -z "$(git status --porcelain)" ] || { echo "$c: the working tree is not clean" >&2; exit 1; }
  if [ "$arm" = S ]; then
    report="$here/sweep-$c-r1.json.gz"
    [ -f "$report" ] || { echo "$report missing: run the sweeps first" >&2; exit 1; }
    gzip -dc "$report" > toki-sweep.json
    echo "toki-sweep.json" >> .git/info/exclude
    [ -z "$(git status --porcelain)" ] || { echo "$c: the report shows in git status" >&2; exit 1; }
  fi
  echo "$what${arm:+ $arm} $c: $dst ($(git log --oneline -1))"
  cd - > /dev/null
done
