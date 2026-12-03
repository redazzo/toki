"""Hash proof's judge test: `p1` against `p1` told what an equal hash proved, paired, on
`fragments-real-v1`'s proven copies.

    uv run python -m experiments.hash_proof_judge --out DIR
        [--judge --part PART [--limit N] [--calls N] | --summary --part PART]

Every run first collects, on the CPU: per target, each `duplication` case's plant patch at
the synthetic base, looked up by `hash_proof`'s run arm (runs of 4 statements, both spans at
`FLOOR` named nodes or more, a match the diff replaces left out). A case is proven when a
right hit is there; its item is the pair of the two functions the best right hit sits in, and
its proof the lines those hits cover, `verbatim` or `renamed`, and the identifiers and
literals that differ. `DIR/items.json` holds them, and a later run must collect the same.
Then:

- no flag: prints the counts;
- `--judge`: judges PART's items (the first N with `--limit`), `--calls` calls a pair and
  arm, resumable from `DIR/calls-PART.json` (an attempt is written before it starts); prints
  progress only, never a verdict;
- `--summary`: the paired comparison and the rule in `DIR/summary-PART.json`.

Every arm is one `experiments/llm.py` call with `p1`'s system text, `config/v1.toml`'s model
and effort, and the package judge's schema and answer checks; only the request differs
(`ARMS`). Public targets only (ADR-0014). The rule:
`logs/2026-12-03-judge-prompt-hash-proof.md`.
"""

import argparse
import json
import math
import sys
from collections import Counter
from collections.abc import Callable, Iterable, Mapping, Sequence
from pathlib import Path
from typing import Any

from experiments import floor_search as fs
from experiments import fragment_cases as fc
from experiments import hash_proof as hp
from experiments import sweep_judge as sj
from experiments.common import config_arg
from experiments.llm import Ask, LlmError, make_ask
from experiments.prompt_check import UsageLimitError, majority
from experiments.prompt_set import unit_doc, unit_from
from experiments.runner import commit_patch, is_right, scratch_clone
from experiments.target import REPO_ROOT, TARGETS
from yotadiff.adapters.claude_judge import (
    parse_judgement,
    request_text,
    response_schema,
    system_prompt,
)
from yotadiff.adapters.files import write_json
from yotadiff.model import JUDGE_VERDICTS, AdapterError, Config, Pair, Scores, Unit, Verdict
from yotadiff.pipeline import make_parser, make_repo, parse_at
from yotadiff.stages.map_units import map_units

FLOOR = 20  # named nodes both spans of a proof reach: every run S1 found (`hash_proof`)
CALLS = 3  # calls a pair and arm; the majority decides (D4)
MISSING = Verdict.EXTRACT_SHARED.value  # what a call with no answer counts as for harm
SLACK = 1.25  # the attempt budget over the planned calls, failed ones included
DIFFERS_SHOWN = 12  # identifier and literal pairs a renamed proof names, at most
SHOWN_CHARS = 40  # characters of one token a proof shows
Z95, Z975 = 1.959964, 2.241403  # 95%, and 97.5% for one of two arms (reported only)
S1 = REPO_ROOT / "experiments/logs/runs/2026-12-03-fragment-hash-proof-yield"
Doc = dict[str, Any]

# --- The request templates (D3; hashed in the log before the held-out run) ----------------

# Said of every proven copy. The first draft said only "size alone is no reason to answer
# intentional"; on the development dry run the judge still set short copies aside as tiny,
# or as saving little, so the size sentence names those readings and points to the verdict's
# own definition.
SIZE = (
    "Whether the copy is worth acting on is still yours to decide, but its size is no reason "
    "to answer intentional: a short copy, or one that a helper would shorten by only a few "
    "lines, is still a copy. Answer intentional only for a design reason, as that verdict's "
    "definition describes."
)
TOLD_VERBATIM = (
    "Proven copy: lines {new} of the new unit and lines {match} of the match unit are "
    "identical token for token (comments and layout aside); an equal hash of their tokens "
    "shows it. This is a fact about the code, not a similarity score. " + SIZE
)
TOLD_RENAMED = (
    "Proven copy: lines {new} of the new unit and lines {match} of the match unit are "
    "identical after identifiers and literals are abstracted; an equal hash of their "
    "normalised tokens shows it. They have the same statements in the same order, and differ "
    "only in these identifiers and literals (new -> match): {differs}. Whether the code does "
    "the same thing with those names and values is yours to judge. " + SIZE
)
STRICT_VERBATIM = " Because the lines are identical, not_similar is not allowed for this pair."
TEMPLATES = {"told_verbatim": TOLD_VERBATIM, "told_renamed": TOLD_RENAMED,
             "strict_verbatim": STRICT_VERBATIM}  # fmt: skip

# p1; p1 told, `not_similar` allowed; p1 told, `not_similar` ruled out for a verbatim copy
# (D8). On a renamed copy the two told arms send the same request, so `told_strict` takes
# `told`'s calls there (`source`).
ARMS = ("p1", "told", "told_strict")
TOLD_ARMS = ARMS[1:]


# --- Collecting the proven copies ---------------------------------------------------------


def lines(a: int, b: int) -> str:
    return f"{a}-{b}"


def shown(text: str) -> str:
    return text if len(text) <= SHOWN_CHARS else text[: SHOWN_CHARS - 3] + "..."


def differs(new: Unit, match: Unit) -> list[list[str]]:
    """The token pairs that differ between two runs of equal hash, in order, each once."""
    out: list[list[str]] = []
    for a, b in zip(new.tokens, match.tokens, strict=True):
        if a.text != b.text and [a.text, b.text] not in out:
            out.append([a.text, b.text])
    return out


def proof_of(hits: Sequence[hp.Hit]) -> tuple[str, str, Doc]:
    """The function pair of the best hit (most nodes, then place) and the proof its aligned
    hits give: the lines they cover on each side, the form, and what differs."""
    best = max(hits, key=lambda h: (h.new.nodes, h.new.where, h.match.where))
    shift = best.new.unit.lines.start - best.match.unit.lines.start
    mine = [h for h in hits if (h.new.function, h.match.function)
            == (best.new.function, best.match.function)
            and h.new.unit.lines.start - h.match.unit.lines.start == shift]  # fmt: skip
    pairs: list[list[str]] = []
    for h in sorted(mine, key=lambda h: h.new.unit.lines.start):
        pairs += [d for d in differs(h.new.unit, h.match.unit) if d not in pairs]
    proof: Doc = {
        "form": "verbatim" if all(h.new.raw == h.match.raw for h in mine) else "renamed",
        "new_lines": [min(h.new.unit.lines.start for h in mine),
                      max(h.new.unit.lines.end for h in mine)],
        "match_lines": [min(h.match.unit.lines.start for h in mine),
                        max(h.match.unit.lines.end for h in mine)],
        "nodes": best.new.nodes, "differs": pairs,
    }  # fmt: skip
    return best.new.function, best.match.function, proof


def s1_reached(name: str) -> dict[str, Doc]:
    """S1's plant readings of `name`, per case: whether each arm and floor reached it."""
    doc = json.loads((S1 / f"{name}.json").read_text(encoding="utf-8"))
    return {r["id"]: r["plant"] for r in doc["cases"]}


def collect(name: str, config: Config) -> tuple[list[Doc], list[str]]:
    """`name`'s proven duplications as items, and the ids of those not proven."""
    target = TARGETS[name]
    doc, cases = hp.real_cases(name)
    s1 = s1_reached(name)
    dropped = hp.drops(name)
    parser = make_parser()
    items: list[Doc] = []
    unproven: list[str] = []
    with scratch_clone(target) as root:
        repo = make_repo(root)
        base = fs.make_base(root, doc, fc.OUT / name)
        units = parse_at(repo, parser, config, base)[1]
        index = hp.index_of({"run": hp.spans(units, config)["run"]})
        indexed = {u.id: u for u in units}
        for raw, plant, text, _, _ in cases:
            if raw["kind"] != "duplication":
                continue
            head = commit_patch(root, base, text, plant.id)
            diff = map_units(repo, parser, base, head)
            spans = {"run": hp.spans(diff.units, config)["run"]}
            right = [h for h in hp.hits(index, spans, diff.excluded)
                     if not h.excluded and min(h.new.nodes, h.match.nodes) >= FLOOR
                     and is_right(plant, h.new.unit.ref, h.match.unit.ref)]  # fmt: skip
            reached = s1[plant.id]
            if bool(right) != reached["run"][str(FLOOR)]["reached"]:
                raise RuntimeError(f"{plant.id}: other hits than S1's run")
            if not right:
                unproven.append(plant.id)
                continue
            new_f, match_f, proof = proof_of(right)
            new = next(u for u in diff.units if u.id == new_f)
            items.append({
                "id": plant.id, "target": name, "part": raw["part"], "worth": raw["worth"],
                "form": raw["form"], "drop": plant.id in dropped,
                "unit20": reached["unit"]["20"]["reached"],
                "run30": reached["run"]["30"]["reached"],
                "proof": proof, "new": unit_doc(new), "match": unit_doc(indexed[match_f]),
            })  # fmt: skip
            print(f"{name} {plant.id} collected", file=sys.stderr)
    return items, unproven


# --- The requests --------------------------------------------------------------------------


def proof_line(item: Doc, strict: bool) -> str:
    """The told arms' proof line for `item` (D3), the strict one with D8's sentence."""
    p = item["proof"]
    where = {"new": lines(*p["new_lines"]), "match": lines(*p["match_lines"])}
    if p["form"] == "verbatim":
        return TOLD_VERBATIM.format(**where) + (STRICT_VERBATIM if strict else "")
    named = [f"`{shown(a)}` -> `{shown(b)}`" for a, b in p["differs"][:DIFFERS_SHOWN]]
    more = len(p["differs"]) - DIFFERS_SHOWN
    listed = ", ".join(named) + (f", and {more} more" if more > 0 else "")
    return TOLD_RENAMED.format(**where, differs=listed)


def request(item: Doc, arm: str) -> tuple[str, frozenset[Verdict], bool]:
    """The request text, allowed verdicts and whether ranges are asked, for `item` and `arm`.
    `p1` is the package's request as stage 7 sends it under v1 (ranges asked). A told arm
    asks no ranges (A7), and puts its proof line before the units."""
    pair = pair_of(item)
    if arm == "p1":
        return request_text(pair, JUDGE_VERDICTS, True), JUDGE_VERDICTS, True
    strict = arm == "told_strict" and item["proof"]["form"] == "verbatim"
    verdicts = JUDGE_VERDICTS - {Verdict.NOT_SIMILAR} if strict else JUDGE_VERDICTS
    allowed, ranges, units = request_text(pair, verdicts, False).split("\n\n", 2)
    return "\n\n".join([allowed, ranges, proof_line(item, strict), units]), verdicts, False


def pair_of(item: Doc) -> Pair:
    return Pair(unit_from(item["new"]), unit_from(item["match"]), Scores(0.0))


def source(item: Doc, arm: str) -> str:
    """The arm whose calls stand for `arm` on `item`: `told` for `told_strict` on a renamed
    copy, where both send the same request."""
    renamed = item["proof"]["form"] == "renamed"
    return "told" if arm == "told_strict" and renamed else arm


def key(item_id: str, arm: str, n: int) -> str:
    return f"{item_id}#{arm}#{n}"


def job(item: Doc, arm: str, n: int, ask: Ask, model: str) -> sj.Job:
    """One call of `arm` on `item`; an answer from another model than `model` is an error."""
    text, verdicts, ranges = request(item, arm)
    system = system_prompt("p1")
    k = key(str(item["id"]), arm, n)

    def attempt() -> Doc:
        out: Doc = {"pair": k, "item": item["id"], "arm": arm, "n": n, "verdict": None,
                    "confidence": None, "reasoning": None, "proposed_change": None,
                    "model": None, "error": None}  # fmt: skip
        try:
            answer = ask(system, text, response_schema(verdicts))
            j = parse_judgement(answer.data, verdicts, ranges, "hash_proof_judge")
        except (LlmError, AdapterError) as e:
            return out | {"error": str(e)}
        if not answer.model.startswith(model):
            return out | {"error": f"asked for {model}, answered by {answer.model}"}
        return out | {"verdict": j.verdict.value, "confidence": j.confidence.value,
                      "reasoning": j.reasoning, "proposed_change": j.proposed_change,
                      "model": answer.model}  # fmt: skip

    return sj.Job(k, attempt)


def own_arms(item: Doc) -> list[str]:
    """The arms that make their own calls on `item`."""
    return [a for a in ARMS if source(item, a) == a]


def jobs(items: Sequence[Doc], calls: int, ask: Ask, model: str) -> list[list[sj.Job]]:
    """Per item, its calls: every arm's own, call 1 of every item before call 2 of any."""
    out = []
    for n in range(1, calls + 1):
        for item in items:
            out.append([job(item, a, n, ask, model) for a in own_arms(item)])
    return out


# --- The comparison ------------------------------------------------------------------------


def wilson_raw(k: int, n: int, z: float) -> tuple[float, float]:
    """The Wilson score interval of `k` / `n`, unrounded (`fragment_retrieval.wilson` rounds)."""
    p, d = k / n, 1 + z * z / n
    mid = (p + z * z / (2 * n)) / d
    half = z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return mid - half, mid + half


def paired_interval(both: int, only_a: int, only_b: int, neither: int,
                    z: float = Z95) -> list[float] | None:  # fmt: skip
    """Newcombe's (1998) method 10 score interval for the difference of two paired
    proportions, A's minus B's; None when there is no pair."""
    n = both + only_a + only_b + neither
    if n == 0:
        return None
    pa, pb = (both + only_a) / n, (both + only_b) / n
    la, ua = wilson_raw(both + only_a, n, z)
    lb, ub = wilson_raw(both + only_b, n, z)
    margins = (both + only_a) * (only_b + neither) * (both + only_b) * (only_a + neither)
    phi = (both * neither - only_a * only_b) / math.sqrt(margins) if margins else 0.0
    d = pa - pb
    low = d - math.sqrt(max((pa - la) ** 2 - 2 * phi * (pa - la) * (ub - pb) + (ub - pb) ** 2, 0))
    high = d + math.sqrt(max((ua - pa) ** 2 - 2 * phi * (ua - pa) * (pb - lb) + (pb - lb) ** 2, 0))
    return [round(low, 4), round(high, 4)]


def verdicts_of(items: Sequence[Doc], calls: Iterable[Doc],
                n_calls: int) -> dict[str, dict[str, list[str | None]]]:  # fmt: skip
    """Per item and arm, its `n_calls` answers in call order, None where a call has none."""
    got = {(c["item"], c["arm"], c["n"]): c["verdict"] for c in calls if c["verdict"] is not None}
    out: dict[str, dict[str, list[str | None]]] = {}
    for item in items:
        i = str(item["id"])
        out[i] = {a: [got.get((i, source(item, a), n)) for n in range(1, n_calls + 1)]
                  for a in ARMS}  # fmt: skip
    return out


Flagged = Mapping[str, Mapping[str, bool]]  # item -> arm -> actionable by majority


def compare(items: Sequence[Doc], benefit: Flagged, harm: Flagged, arm: str) -> Doc:
    """`arm` against `p1` on `items`: worth pairs actionable under each by `benefit`, not-worth
    pairs by `harm`; for each, the paired table (`both`, `only_told`, `only_p1`, `neither`)
    and its 95% and 97.5% intervals for the told arm's share minus `p1`'s."""
    out: Doc = {}
    for label, worth, flagged in (("worth", True, benefit), ("not_worth", False, harm)):
        ids = [str(i["id"]) for i in items if i["worth"] is worth]
        t = [flagged[i][arm] for i in ids]
        p = [flagged[i]["p1"] for i in ids]
        table = {"both": sum(a and b for a, b in zip(t, p, strict=True)),
                 "only_told": sum(a and not b for a, b in zip(t, p, strict=True)),
                 "only_p1": sum(b and not a for a, b in zip(t, p, strict=True)),
                 "neither": sum(not a and not b for a, b in zip(t, p, strict=True))}  # fmt: skip
        cells = (table["both"], table["only_told"], table["only_p1"], table["neither"])
        out[label] = {"n": len(ids), "told": sum(t), "p1": sum(p), **table,
                      "interval95": paired_interval(*cells, z=Z95),
                      "interval975": paired_interval(*cells, z=Z975)}  # fmt: skip
    return out


def ruling(c: Mapping[str, Doc]) -> str:
    """D4's paired rule for one told arm: `pass`, `inconclusive` or `fail`."""
    w, nw = c["worth"], c["not_worth"]
    more = int(w["told"]) > int(w["p1"])
    harm = int(nw["told"]) - int(nw["p1"]) <= 1
    interval = w["interval95"]
    if not (more and harm):
        return "fail"
    return "pass" if interval is not None and interval[0] > 0 else "inconclusive"


def rule(by_arm: Mapping[str, Mapping[str, Doc]]) -> Doc:
    """D4 applied to both told arms (D8): the outcome is `pass` when an arm passes, else
    `inconclusive` when an arm is, else `fail`. Of the passing arms the pick has the most worth
    pairs actionable less not-worth pairs actionable; a tie goes to `told_strict`, the
    backlog's form."""
    rulings = {a: ruling(by_arm[a]) for a in TOLD_ARMS}
    passing = [a for a in TOLD_ARMS if rulings[a] == "pass"]

    def net(a: str) -> tuple[int, bool]:
        c = by_arm[a]
        return int(c["worth"]["told"]) - int(c["not_worth"]["told"]), a == "told_strict"

    outcome = "pass" if passing else ("inconclusive" if "inconclusive" in rulings.values()
                                       else "fail")  # fmt: skip
    return {"rulings": rulings, "outcome": outcome,
            "arm": max(passing, key=net) if passing else None}  # fmt: skip


SLICES: dict[str, Callable[[Doc], bool]] = {
    "all": lambda i: True,
    "drops": lambda i: bool(i["drop"]),  # the spec-F4 drops: what runs add over cosine (D6)
    "unit20": lambda i: bool(i["unit20"]),  # the whole-unit slice (D6)
    "run30": lambda i: bool(i["run30"]),  # what the chosen floor would hand on
    "verbatim": lambda i: i["proof"]["form"] == "verbatim",
    "renamed": lambda i: i["proof"]["form"] == "renamed",
}


def summarise(items: Sequence[Doc], calls: Sequence[Doc],
              n_calls: int = CALLS) -> Doc:  # fmt: skip
    """The rule on every item, each slice's comparisons, and per arm the call-level verdicts
    and the pairs with a call short. A call with no answer counts as not actionable on a
    worth pair (`benefit`) and as actionable on a not-worth pair (`harm`), in every arm."""
    answers = verdicts_of(items, calls, n_calls)
    flagged = {i: {a: majority(v) for a, v in arms.items()} for i, arms in answers.items()}
    harm = {i: {a: majority([MISSING if x is None else x for x in v]) for a, v in arms.items()}
            for i, arms in answers.items()}  # fmt: skip
    slices: Doc = {}
    for name, keep in SLICES.items():
        mine = [i for i in items if keep(i)]
        slices[name] = {a: compare(mine, flagged, harm, a) for a in TOLD_ARMS}
    return {
        "rule": rule(slices["all"]), "slices": slices,
        "verdicts": {a: dict(sorted(Counter(v for arms in answers.values() for v in arms[a]
                                            if v is not None).items())) for a in ARMS},
        "short": {a: sorted(i for i, arms in answers.items() if None in arms[a]) for a in ARMS},
        "attempts": len(calls), "failed": sum(c["verdict"] is None for c in calls),
        "pairs": {i: {a: flagged[i][a] for a in ARMS} for i in answers},
    }  # fmt: skip


# --- Main ----------------------------------------------------------------------------------


def main(argv: Sequence[str] | None = None) -> int:
    a = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    a.add_argument("--out", type=Path, required=True)
    a.add_argument("--part", choices=("held_out", "development"), default="held_out")
    a.add_argument("--limit", type=int, help="judge only the part's first N items")
    a.add_argument("--calls", type=int, default=CALLS)
    g = a.add_mutually_exclusive_group()
    g.add_argument("--judge", action="store_true")
    g.add_argument("--summary", action="store_true")
    args = a.parse_args(argv)
    v1 = config_arg(REPO_ROOT / "config/v1.toml")
    out: Path = args.out
    items_path = out / "items.json"
    calls_path = out / f"calls-{args.part}.json"
    if args.summary:
        items = [i for i in json.loads(items_path.read_text())["items"]
                 if i["part"] == args.part][: args.limit]  # fmt: skip
        calls = json.loads(calls_path.read_text())
        result = summarise(items, calls, args.calls)
        write_json(out / f"summary-{args.part}.json", result)
        print(json.dumps(result["rule"]))
        return 0
    fs.check_manifest()
    items, unproven = [], []
    for name in fc.DEFAULT_TARGETS:
        got, missed = collect(name, v1)
        items += got
        unproven += missed
    record = {"config": v1.version, "floor": FLOOR, "items": items, "unproven": unproven}
    out.mkdir(parents=True, exist_ok=True)
    if items_path.exists() and json.loads(items_path.read_text()) != json.loads(json.dumps(record)):
        sys.exit(f"{items_path} holds other items")
    write_json(items_path, record)
    chosen = [i for i in items if i["part"] == args.part][: args.limit]
    if args.judge:
        ask, model = make_ask(v1.judge_backend, v1.judge_model, v1.judge_effort)
        planned = jobs(chosen, args.calls, ask, model)
        budget = math.ceil(SLACK * sum(len(j) for j in planned))
        try:
            sj.run_layer(args.part, planned, sj.Calls(calls_path), budget)
        except UsageLimitError as e:
            sys.exit(f"stopped on a usage limit, run again to go on: {e}")
        return 0
    counts = Counter((i["part"], i["worth"], i["proof"]["form"]) for i in items)
    print(json.dumps({"items": len(items), "unproven": unproven,
                      "by_part_worth_form": {"/".join(map(str, k)): n
                                             for k, n in sorted(counts.items(), key=str)},
                      "calls_planned": args.calls * sum(len(own_arms(i)) for i in chosen)},
                     indent=1))  # fmt: skip
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
