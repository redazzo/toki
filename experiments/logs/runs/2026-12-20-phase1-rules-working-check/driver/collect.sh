#!/usr/bin/env bash
# What the run folder keeps of one rules working check session (2026-12-20):
# <form>-<case>.json, from the session's transcript ($BASE/raw/<form>-<case>.jsonl): the final
# report, turns, cost, model, duration, wall time, the clone's state after, the tools and
# skills it had, its Bash commands and Skill calls in order, and the counts the entry's
# Question names; and <form>-<case>-findings.json, the saved run in the session's home
# (run.json, findings.json, answers.json; public code only) with the counts of findings shown
# and answered. The home directory's path is written `~`. The transcripts, homes and clones
# stay outside this tree. A home with more than one saved run is named, and its latest run kept.
# A command the session ran in the background reaches the model in a notification that the
# transcript does not hold: its output file, named by the transcript's task_notification, is
# read for the rules too, and one holding a `toki check` text is kept as
# <form>-<case>-check-<task>.txt. A session that resumes on such a notification ends in more
# than one result: turns, cost and duration are their sums, and every result's text is kept.
# (Changed after SK-E2 ran, before it was collected: see the entry's Metrics.)
# Usage: collect.sh <SK|S> <case>
set -euo pipefail
form="$1"; c="$2"
here="$(cd "$(dirname "$0")/.." && pwd)"
# shellcheck source=cases.sh
source "$here/driver/cases.sh"
check_form "$form"; case_of "$c"
name="$form-$c"; raw="$BASE/raw"; home="$BASE/homes/$name"
tilde='walk(if type == "string" then (split($h) | join("~")) else . end)'
rules_first='**Decide each finding `toki check` prints.**'
bg_rules=false
while read -r out; do
  [ -n "$out" ] && [ -f "$out" ] || continue
  grep -qF "$rules_first" "$out" && bg_rules=true
  if grep -q '^toki check: ' "$out"; then
    sed "s|$HOME|~|g" "$out" > "$here/$name-check-$(basename "$out" .output).txt"
  fi
done < <(jq -r 'select(.type == "system" and .subtype == "task_notification") | .output_file // empty' "$raw/$name.jsonl")
jq -s --arg h "$HOME" --arg rules "$rules_first" --argjson bg_rules "$bg_rules" --argjson wall "$(cat "$raw/$name.wall")" \
  --arg state "$(cat "$raw/$name.state")" '
  (map(select(.type == "system" and .subtype == "init")) | first) as $init
  | map(select(.type == "result")) as $results | ($results | last) as $res
  | [.[] | select(.type == "assistant") | .message.content[]? | select(.type == "tool_use")] as $uses
  | [$uses[] | select(.name == "Bash") | .input.command] as $bash
  | [.[] | select(.type == "user") | .message.content
      | if type == "string" then . else (.[]? | (.text? // (.content? | if type == "string" then . elif type == "array" then (map(.text? // "") | join("\n")) else "" end))) end
      | select(type == "string")] as $texts
  | {result: $res.result, results: [$results[].result], num_turns: ([$results[].num_turns] | add),
     total_cost_usd: ([$results[].total_cost_usd] | add), is_error: ([$results[].is_error] | any),
     model: ([$results[].modelUsage // {} | keys[]] | unique), duration_ms: ([$results[].duration_ms] | add),
     wall_s: $wall, clone_after: $state, apiKeySource: $init.apiKeySource, tools: $init.tools,
     skills_offered: ([$init.skills[]? | select(. == "toki-check")]),
     bash: $bash, skill_calls: [$uses[] | select(.name == "Skill") | .input.skill],
     other_tools: ([$uses[] | .name] | group_by(.) | map({(.[0]): length}) | add),
     counts: {
       ran_check: ([$bash[] | select(test("toki( +-C +[^ ]+)?( +--[a-z-]+( +[^ -][^ ]*)?)* +check"))] | length),
       saw_rules: (([$texts[] | select(contains($rules))] | length > 0) or $bg_rules),
       used_skill: ([$uses[] | select(.name == "Skill" and .input.skill == "toki-check")] | length > 0),
       git_log_L: ([$bash[] | select(test("git( +-C +[^ ]+)? +log[^|;&]* -L"))] | length),
       answer_commands: ([$bash[] | select(test("toki +answer"))] | length),
       decide_commands: ([$bash[] | select(test("toki +instructions +--decide"))] | length)}}
  | '"$tilde" "$raw/$name.jsonl" > "$here/$name.json"
mapfile -t runs < <(find "$home" -mindepth 3 -maxdepth 3 -type d -path '*/runs/*' 2> /dev/null | sort)
[ ${#runs[@]} -gt 0 ] || { echo "$name: no saved run in its home" >&2; exit 0; }
[ ${#runs[@]} -gt 1 ] && echo "$name: ${#runs[@]} saved runs; keeping the latest" >&2
last="${runs[-1]}"
jq -n --arg h "$HOME" --arg runs "${#runs[@]}" --slurpfile r "$last/run.json" \
  --slurpfile f "$last/findings.json" --slurpfile a "$last/answers.json" '
  ($f[0].findings // []) as $shown
  | ([$a[0].findings[]? | select(.llm.decision != null)]) as $answered
  | {saved_runs: ($runs | tonumber),
     counts: {shown: ($shown | length),
              answered: ([$answered[].finding_id] | unique | length),
              shown_unanswered: ([$shown[].finding_id] - [$answered[].finding_id]),
              decisions: ([$answered[].llm.decision] | group_by(.) | map({(.[0]): length}) | add)},
     run: $r[0], findings: $f[0], answers: $a[0]} | '"$tilde" > "$here/$name-findings.json"
jq -c '{counts}' "$here/$name.json" "$here/$name-findings.json"
