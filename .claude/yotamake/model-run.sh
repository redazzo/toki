#!/usr/bin/env bash
# Run a model with the pin and the spend cap a project names, and fail when the run is not
# what it should be. Sourced by the harness scripts that start paid runs; does nothing alone.
#
# Harness-owned: the installer refreshes it.
#
# The script that sources it works from the repository root, checks for `claude` and `node`,
# and has set:
#   me    its name, which starts each message here
#   die   a function that prints a message and exits 1
# It calls work_folder before its first run, which makes the folder for the prompts and results
# and sees to it that a script that is stopped takes its run with it.
#
# Every run has a cap, and one that failed, hit its cap or used another model never passes
# for a good one (ADR-0022, item 16).

# fact <key>: its one-word value in project.conf, or nothing (ADR-0008).
fact() {
    awk -v k="$1" '{ sub(/#.*/, "") } $1 == k && NF == 2 { print $2; exit }' \
        .claude/yotamake/project.conf 2>/dev/null
}

# main_branches: the main branch, or the names it may have, in the order scripts/check has:
# main-branch in project.conf, else the "Main branch" line in CLAUDE.md, else main and master.
main_branches() {
    local m
    m=$(fact main-branch) || true
    [[ -n "$m" ]] ||
        m=$(sed -n 's/^[-*][[:space:]]*\*\*Main branch:\*\*[[:space:]]*`\([^`]*\)`.*/\1/p' CLAUDE.md 2>/dev/null | head -n1) || true
    if [[ -n "$m" ]]; then echo "$m"; else printf '%s\n' main master; fi
}

# model_pin <prefix> <default cap>: set model, effort, budget and budget_key from the keys
# <prefix>-model, <prefix>-effort and <prefix>-budget. Returns 1 when no model is named, so
# nothing may run. Dies on an effort or a cap it cannot use.
model_pin() {
    local number='^[0-9]*[.]?[0-9]+$' line
    model=$(fact "$1-model")
    effort=$(fact "$1-effort")
    [[ -n "$model" && "$model" != none ]] || return 1
    case "$effort" in
        low | medium | high | xhigh | max) ;;
        *) die "$1-effort in .claude/yotamake/project.conf is '${effort}'; use low, medium, high, xhigh or max" ;;
    esac
    # The whole line, not fact: a cap written wrong must not count as one that is missing.
    budget_key=$1-budget
    line=$(awk -v k="$budget_key" '{ sub(/#.*/, "") } $1 == k { $1 = "set"; print; exit }' \
        .claude/yotamake/project.conf)
    budget=$2
    if [[ -n "$line" ]]; then
        budget=${line#set}
        budget=${budget# }
        [[ "$budget" =~ $number && "$budget" == *[1-9]* ]] ||
            die "$budget_key in .claude/yotamake/project.conf is '${budget}'; use a positive number of dollars, without the \$"
    fi
}

# The run gets a process group of its own, run_pid, so that all it started can be stopped with it.
run_pid="" run_in=""
end_run() {
    local i
    [[ -n "$run_pid" ]] || return 0
    if kill -TERM -- "-$run_pid" 2>/dev/null; then
        for i in 1 2 3 4 5 6 7 8 9 10 11 12 13 14 15 16 17 18 19 20 21 22 23 24 25; do
            kill -0 -- "-$run_pid" 2>/dev/null || break
            sleep 0.2
        done
        kill -KILL -- "-$run_pid" 2>/dev/null || true
    fi
    run_pid=""
}
clean_up() {
    trap '' INT TERM HUP
    end_run
    [[ -n "$tmp" ]] || return 0
    rm -rf "$tmp" 2>/dev/null && return 0
    # A read-only folder, such as Go's module cache, stops rm. Only folders are changed: a
    # file here may be a hard link to one outside.
    find "$tmp" -type d -exec chmod u+rwx {} \; 2>/dev/null || true
    rm -rf "$tmp" || echo "$me: could not remove $tmp; remove it by hand" >&2
}

# work_folder <what a stop means>: make tmp, a new folder that is removed when the script ends. A
# script that is stopped first ends its run, says so with these words, and exits 130.
work_folder() {
    tmp="" stop_means=$1
    trap clean_up EXIT
    trap 'echo "$me: stopped; $stop_means" >&2; exit 130' INT TERM HUP
    tmp=$(mktemp -d) || die "cannot make a temporary folder"
    tmp=$(cd "$tmp" && pwd -P)
}

# model_run <name> <claude argument>...: run claude -p on $tmp/<name>.prompt with the pin, the
# cap and the arguments given, such as the tool lists. It works in the folder run_in, when the
# script has set it. Leaves the raw output in $tmp/<name>.json, the text in $tmp/<name>.txt and
# what goes to stderr in $tmp/<name>.err. With --json-schema among the arguments,
# it leaves the object in $tmp/<name>.object.json, and a run that returns none fails.
# Returns 1, with the reason on stderr, when the run failed, hit its cap, gave no result or
# used a model other than the pin. Claude Code checks the cap between turns, so a run can end
# a little over it.
model_run() {
    local name=$1 status=0 good=1 object=""
    shift
    [[ " $* " != *" --json-schema "* ]] || object=$tmp/$name.object.json
    # In the background, since a signal reaches this script only while it waits.
    set -m
    (
        cd "${run_in:-.}" &&
            exec claude -p --model "$model" --effort "$effort" --max-budget-usd "$budget" \
                --output-format json --no-session-persistence "$@"
    ) < "$tmp/$name.prompt" > "$tmp/$name.json" 2> "$tmp/$name.err" &
    run_pid=$!
    set +m
    wait "$run_pid" || status=$?
    end_run
    node -e '
        const fs = require("fs");
        const [me, name, model, budget, key, status, file, out, object] = process.argv.slice(1);
        const fail = (why) => { console.error(`${me}: the ${name} run ${why}`); process.exit(1); };
        const dollars = (n) => (typeof n === "number" ? `$${n.toFixed(2)}` : "cost unknown");
        let r;
        try { r = JSON.parse(fs.readFileSync(file, "utf8")); }
        catch { fail(`gave no result (exit ${status})`); }
        if (r.subtype === "error_max_budget_usd") {
            fail(`hit its cap of $${budget} (cost: ${dollars(r.total_cost_usd)}) before it was done. To allow more, raise ${key} in .claude/yotamake/project.conf and the cap on its CLAUDE.md line.`);
        }
        if (r.is_error || r.subtype !== "success" || status !== "0") {
            fail(`failed (exit ${status}, ${r.subtype}): ${String(r.result || "").slice(0, 500)}`);
        }
        const models = Object.keys(r.modelUsage || {});
        if (!models.length || models.some((m) => m !== model)) {
            fail(`used ${models.join(", ") || "no model it reported"}, not only the pin ${model}. Pin the full model ID, as these names show it, not an alias.`);
        }
        if (object) {
            if (!r.structured_output || typeof r.structured_output !== "object") fail("returned no structured output");
            fs.writeFileSync(object, JSON.stringify(r.structured_output));
        }
        fs.writeFileSync(out, String(r.result || "").trim());
        console.log(`${me}: ${name} run done, ${model}, ${dollars(r.total_cost_usd)}`);
    ' "$me" "$name" "$model" "$budget" "$budget_key" "$status" \
        "$tmp/$name.json" "$tmp/$name.txt" "$object" 2>> "$tmp/$name.err" || good=""
    cat "$tmp/$name.err" >&2
    [[ -n "$good" ]]
}
