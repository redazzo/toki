"""Judge-prompt check (D3, D10): prompt versions on the same pairs, several fresh calls each.

    uv run python -m experiments.prompt_check OUT_DIR [--prompts p1,p2]
    uv run python -m experiments.prompt_check OUT_DIR --set FILE [--parts held_out] ...

Without `--set`, two sets of partial-v1 pairs. `in_sample`: the `missed` and
`wrong_dismissed` pairs of `judge_check`'s sample (S18b), the ones the prompt was drafted
from. `held_out`: pairs of the partial-v1 cases outside `--sample 30 --seed 20261121`
(`held_out`). With `--set`, the pairs of a labelled sweep pair set (`prompt_set.py`), each in
the stratum `<part>_<kind>` (`held_out_right` and `held_out_wrong` feed D3's rule), only the
parts `--parts` names. Each prompt judges each pair `CALLS` times through the CLI judge, with
`src/toki/configs/v1.toml`'s model and effort and the prompt replaced. The partial-v1 sets are
public target code; a set of a private target needs ADR-0014 accepted, the set's repository cleared
under ADR-0007 (the judge is the package's adapter), `--repo`, and OUT_DIR outside this
repository and the target (ADR-0014, decision 4; `sweep.private_root` and `private_out`).

Each call is one `claude` process with no internal retry, so every attempt is recorded in
`calls.json` and counted against `CAP`; a failed call is asked again while the cap allows.
A failure that names a limit (usage or rate) stops the script; run it again to go on from
`calls.json`, into the same OUT_DIR only: `run.json` records the config and the set's SHA-256 (or
the sample and seed), and a run that differs from it, or an OUT_DIR with calls and no
`run.json`, stops. Writes `pairs.json` first, and
`summary.json` (`summarise`, with two prompts their `agreement` against the noise between one
prompt's repeated calls, and for a set the same per stratum and form, `by_form`) when every
call has an answer.
"""

import argparse
import hashlib
import json
import random
import sys
from collections import Counter
from collections.abc import Callable, Iterator, Mapping, Sequence
from dataclasses import replace
from itertools import combinations, product
from pathlib import Path
from typing import Any

from experiments.common import SEED, config_arg
from experiments.e2_verdicts import A_CONFIG, ACTIONABLE, DATASETS, captured_on
from experiments.judge_check import Row, captured_rows, select
from experiments.prompt_set import unit_from
from experiments.runner import Dataset, is_right, load_dataset, sample
from experiments.sweep import private_out, private_root
from toki import pipeline
from toki.adapters.claude_cli_judge import ClaudeCliJudge
from toki.adapters.files import write_json
from toki.model import JUDGE_VERDICTS, AdapterError, Config, JudgeRefusedError, Pair, Scores
from toki.ports import Embedder, Judge
from toki.stages.judge import check_ranges

CONFIG = Path("src/toki/configs/v1.toml")
CALLS = 3
CAP = 400
HELD_OUT = 20  # pairs of each kind in the held-out set
MIN_COSINE = 0.65


def held_out_cases(full: Dataset, n: int, seed: int) -> Dataset:
    """`full` without the cases of `runner.sample(full, n, seed)`."""
    ids = {c.id for c in sample(full, n, seed).cases}
    return replace(full, cases=tuple(c for c in full.cases if c.id not in ids))


def held_out_rows(ds: Dataset, config: Config, embedder: Embedder) -> list[Row]:
    """Every pair search hands the judge on `ds`'s cases."""
    return [
        Row(ds.name, c.id, is_right(c, p.new.ref, p.match.ref), p.scores.cosine,
            None, None, p)
        for c, p in captured_on(ds, config, embedder)
    ]  # fmt: skip


def select_held_out(ds: Dataset, rows: Sequence[Row], seed: int) -> list[tuple[str, Row]]:
    """`HELD_OUT` `right` and as many `wrong` pairs, drawn with `seed`.

    `right`: each case's highest-cosine right pair, if its new unit holds the whole planted
    region. `wrong`: pairs at or above `MIN_COSINE`, the highest 2 x `HELD_OUT` of them by
    cosine after keeping one per case (its highest), then drawn at random.
    """
    rng = random.Random(seed)
    planted = {c.id: c.planted for c in ds.cases}
    best_right: dict[str, Row] = {}
    best_wrong: dict[str, Row] = {}
    for r in rows:
        best = best_right if r.right else best_wrong
        if r.case not in best or r.cosine > best[r.case].cosine:
            best[r.case] = r
    right = []
    for r in best_right.values():
        region = planted[r.case]
        assert r.pair is not None
        if region is not None and r.pair.new.lines.contains(region.lines):
            right.append(r)
    wrong = sorted(
        (r for r in best_wrong.values() if r.cosine >= MIN_COSINE), key=lambda r: -r.cosine
    )[: 2 * HELD_OUT]
    out = [("held_out_right", r) for r in rng.sample(right, min(HELD_OUT, len(right)))]
    return out + [("held_out_wrong", r) for r in rng.sample(wrong, min(HELD_OUT, len(wrong)))]


def in_sample(embedder: Embedder, n: int, seed: int) -> list[tuple[str, Row]]:
    """S18b's `missed` and `wrong_dismissed` pairs, drawn again by `judge_check.select`."""
    config = config_arg(A_CONFIG)
    rows = [r for name in DATASETS for r in captured_rows(name, config, embedder, n, seed)]
    picked = select(rows, seed)
    return [(s, r) for s, r in picked if s in ("missed", "wrong_dismissed")]


def majority(answers: Sequence[str | None]) -> bool:
    """Whether more than half of `answers` are actionable (a missing one is not)."""
    return 2 * sum(a in ACTIONABLE for a in answers) > len(answers)


def summarise(
    pairs: Sequence[Mapping[str, Any]], calls: Sequence[Mapping[str, Any]], prompts: Sequence[str]
) -> dict[str, Any]:
    """Per stratum and prompt: pairs, actionable calls and majorities, calls with usable
    ranges among the actionable ones (`usable`), the pairs with more than one verdict, and
    `intentional` calls carrying ranges; and D3's rule on the held-out set (`passes`)."""
    answered = [c for c in calls if c["verdict"] is not None]
    out: dict[str, Any] = {"attempts": len(calls), "failed": len(calls) - len(answered)}
    strata: dict[str, dict[str, Any]] = {}
    by_id = {p["id"]: p for p in pairs}
    for stratum in dict.fromkeys(p["stratum"] for p in pairs):
        for prompt in prompts:
            mine = [c for c in answered if c["prompt"] == prompt
                    and by_id[c["pair"]]["stratum"] == stratum]  # fmt: skip
            verdicts: dict[str, list[str]] = {}
            for c in mine:
                verdicts.setdefault(c["pair"], []).append(c["verdict"])
            flagged = [c for c in mine if c["verdict"] in ACTIONABLE]
            strata.setdefault(stratum, {})[prompt] = {
                "pairs": len(verdicts),
                "calls": len(mine),
                "actionable_calls": len(flagged),
                "usable_ranges": sum(c["usable"] for c in flagged),
                "majority_actionable": sum(majority(v) for v in verdicts.values()),
                "unstable_pairs": sum(len(set(v)) > 1 for v in verdicts.values()),
                "unstable_actionable": sum(
                    len({a in ACTIONABLE for a in v}) > 1 for v in verdicts.values()
                ),
                "intentional_with_ranges": sum(
                    c["verdict"] == "intentional" and bool(c["ranges"]) for c in mine
                ),
                "verdicts": dict(sorted(Counter(c["verdict"] for c in mine).items())),
            }
    out["strata"] = strata
    if len(prompts) == 2:
        out["agreement"] = {
            "actionable": agreement(answered, prompts, lambda v: v in ACTIONABLE),
            "verdict": agreement(answered, prompts, lambda v: v),
        }
    if len(prompts) == 2 and {"held_out_right", "held_out_wrong"} <= strata.keys():
        out["passes"] = {
            by: _more(strata, prompts, by) for by in ("actionable_calls", "majority_actionable")
        }
    return out


def agreement(
    answered: Sequence[Mapping[str, Any]], prompts: Sequence[str], key: Callable[[str], object]
) -> dict[str, Any]:
    """How often two prompts' answered calls agree on `key` of their verdict, against how
    often one prompt's repeated calls do (the noise between fresh calls).

    `within`: per prompt, the share of each pair's call pairs under that prompt that agree,
    averaged over the pairs with two calls or more. `cross`: the share of each pair's
    (first prompt, second prompt) call pairs that agree, averaged over the pairs both prompts
    answered. `gap`: the mean of the two `within` less `cross`. `unanimous_flips`: the pairs
    whose calls all agree under each prompt, on different answers."""
    a, b = prompts
    keys: dict[str, dict[str, list[object]]] = {}
    for c in answered:
        keys.setdefault(c["pair"], {a: [], b: []})[c["prompt"]].append(key(c["verdict"]))

    def share(pairs_of_calls: Sequence[tuple[object, object]]) -> float:
        return sum(x == y for x, y in pairs_of_calls) / len(pairs_of_calls)

    within = {
        p: _mean([share(list(combinations(k[p], 2))) for k in keys.values() if len(k[p]) > 1])
        for p in prompts
    }
    both = [k for k in keys.values() if k[a] and k[b]]
    cross = _mean([share(list(product(k[a], k[b]))) for k in both])
    flips = sorted(
        pair for pair, k in keys.items()
        if len(set(k[a])) == 1 and len(set(k[b])) == 1 and k[a][0] != k[b][0]
    )  # fmt: skip
    return {
        "pairs": len(both),
        "within": within,
        "cross": cross,
        "gap": round((within[a] + within[b]) / 2 - cross, 6),
        "unanimous_flips": flips,
    }


def _mean(xs: Sequence[float]) -> float:
    return round(sum(xs) / len(xs), 6) if xs else 0.0


def _more(strata: Mapping[str, Any], prompts: Sequence[str], by: str) -> bool:
    """D3's rule for prompt 2 against prompt 1 by the count `by`: more right pairs, and no
    more wrong ones."""
    a, b = (strata["held_out_right"][p][by] for p in prompts)
    x, y = (strata["held_out_wrong"][p][by] for p in prompts)
    return bool(b > a and y <= x)


class CapReachedError(Exception):
    """`CAP` attempts were made and some calls have no answer, so there is no summary."""


class UsageLimitError(Exception):
    """The CLI reported a usage limit; the call record is written."""


def _jobs(
    pairs: Sequence[Mapping[str, Any]], prompts: Sequence[str]
) -> Iterator[tuple[str, int, str]]:
    """(pair id, call number, prompt), call by call so both prompts run side by side."""
    for n in range(1, CALLS + 1):
        for p in pairs:
            for prompt in prompts:
                yield p["id"], n, prompt


def run_calls(
    pairs: Sequence[Mapping[str, Any]],
    by_id: Mapping[str, Row],
    judges: Mapping[str, Judge],
    path: Path,
) -> list[dict[str, Any]]:
    """Fills in `path` (`calls.json`): one answered call per job, at most `CAP` attempts in
    all, resumed from what `path` holds."""
    calls: list[dict[str, Any]] = json.loads(path.read_text()) if path.exists() else []
    answered = {(c["pair"], c["n"], c["prompt"]) for c in calls if c["verdict"] is not None}
    for pair_id, n, prompt in _jobs(pairs, list(judges)):
        while (pair_id, n, prompt) not in answered and len(calls) < CAP:
            row = _ask(judges[prompt], by_id[pair_id], pair_id, n, prompt)
            calls.append(row)
            write_json(path, calls)
            if row["verdict"] is not None:
                answered.add((pair_id, n, prompt))
            elif "limit" in row["error"].lower():
                raise UsageLimitError(row["error"])
        print(f"{len(calls)} {pair_id} {n} {prompt} {calls[-1]['verdict']}", flush=True)
    missing = sum(job not in answered for job in _jobs(pairs, list(judges)))
    if missing:
        raise CapReachedError(f"{missing} calls unanswered after {len(calls)} attempts")
    return calls


def _ask(judge: Judge, row: Row, pair_id: str, n: int, prompt: str) -> dict[str, Any]:
    out: dict[str, Any] = {"pair": pair_id, "n": n, "prompt": prompt, "verdict": None,
        "confidence": None, "reasoning": None, "proposed_change": None, "ranges": [],
        "usable": False, "error": None}  # fmt: skip
    assert row.pair is not None
    try:
        j = judge.classify(row.pair, JUDGE_VERDICTS, want_ranges=True)
    except (AdapterError, JudgeRefusedError) as e:
        return out | {"error": str(e)}
    return out | {
        "verdict": j.verdict.value,
        "confidence": j.confidence.value,
        "reasoning": j.reasoning,
        "proposed_change": j.proposed_change,
        "ranges": [[r.new.start, r.new.end, r.match.start, r.match.end]
                   for r in j.matched_ranges],
        "usable": bool(j.matched_ranges)
        and check_ranges(j, row.pair.new, row.pair.match) is None,
    }  # fmt: skip


def pair_row(stratum: str, i: int, r: Row) -> dict[str, Any]:
    """`pairs.json`'s row for one selected pair."""
    assert r.pair is not None
    return {
        "id": f"{stratum}-{i:02d}",
        "stratum": stratum,
        "dataset": r.dataset,
        "case": r.case,
        "right": r.right,
        "cosine": r.cosine,
        "new": r.pair.new.symbol,
        "match": r.pair.match.symbol,
        "level": r.pair.new.level.value,
        "new_lines": [r.pair.new.lines.start, r.pair.new.lines.end],
        "match_lines": [r.pair.match.lines.start, r.pair.match.lines.end],
        "logged": r.logged,
    }


def set_pairs(
    doc: Mapping[str, Any], parts: Sequence[str]
) -> tuple[list[dict[str, Any]], dict[str, Row]]:
    """`pairs.json`'s rows and the judged pairs of a `prompt_set` set, in the named parts.
    The judge sees no scores, so a pair's cosine is 0."""
    rows: list[dict[str, Any]] = []
    by_id: dict[str, Row] = {}
    for p in doc["pairs"]:
        if p["part"] not in parts:
            continue
        pair = Pair(unit_from(p["new"]), unit_from(p["match"]), Scores(0.0))
        rows.append({k: v for k, v in p.items() if k not in ("new", "match")}
                    | {"stratum": f"{p['part']}_{p['kind']}", "new": pair.new.id,
                       "match": pair.match.id})  # fmt: skip
        by_id[p["id"]] = Row(doc["target"]["name"], p["source"], p["worth"], 0.0, None, None, pair)
    return rows, by_id


def by_form(
    pairs: Sequence[Mapping[str, Any]], calls: Sequence[Mapping[str, Any]], prompts: Sequence[str]
) -> dict[str, Any]:
    """`summarise`'s strata again, for the pairs with a `form`, per `<stratum>/<form>`."""
    formed = [dict(p) | {"stratum": f"{p['stratum']}/{p['form']}"} for p in pairs if p.get("form")]
    ids = {p["id"] for p in formed}
    picked = [c for c in calls if c["pair"] in ids]
    strata: dict[str, Any] = summarise(formed, picked, prompts)["strata"]
    return strata


def main(argv: Sequence[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("out_dir", type=Path)
    p.add_argument("--prompts", default="p1,p2")
    p.add_argument("--sample", type=int, default=30)
    p.add_argument("--seed", type=int, default=SEED)
    p.add_argument("--set", type=Path, dest="pair_set", help="a prompt_set.py pair set")
    p.add_argument("--parts", default="held_out,development", help="the set's parts to judge")
    p.add_argument("--repo", type=Path, help="a private set's local repository")
    args = p.parse_args(argv)
    prompts = args.prompts.split(",")
    v1 = config_arg(CONFIG)
    out = args.out_dir
    # What a pair id means: the run that `calls.json` resumes. Parts, cap and prompts may
    # change between runs into one OUT_DIR; the set (or sample and seed) may not.
    run: dict[str, Any] = {"config": v1.version}
    if args.pair_set:
        raw = args.pair_set.read_bytes()
        doc = json.loads(raw)
        if doc["target"].get("private"):
            out = private_out(
                "prompt_check", private_root("prompt_check", args.repo, sends=True), out
            )
        run["set_sha256"] = hashlib.sha256(raw).hexdigest()
    else:
        run |= {"sample": args.sample, "seed": args.seed}
    # Ids repeat across sets, so calls resume only into the run that made them. Checked
    # before the embedder loads; a calls.json with no run.json predates the check.
    run_path = out / "run.json"
    if run_path.exists() and json.loads(run_path.read_text()) != run:
        sys.exit(f"prompt_check: {run_path} records another run")
    if not run_path.exists() and (out / "calls.json").exists():
        sys.exit(f"prompt_check: {out} holds calls of an unrecorded run")
    summary = run | {"calls_per_pair": CALLS, "cap": CAP}
    if args.pair_set:
        summary["parts"] = args.parts
    if args.pair_set:
        numbered, by_id = set_pairs(doc, args.parts.split(","))
    else:
        a_config = config_arg(A_CONFIG)
        embedder = pipeline.make_embedder(a_config)
        full = load_dataset(Path("experiments/datasets/partial-v1/dataset.json"))
        ds = held_out_cases(full, args.sample, args.seed)
        selected = in_sample(embedder, args.sample, args.seed) + select_held_out(
            ds, held_out_rows(ds, a_config, embedder), args.seed
        )
        numbered = [pair_row(s, i, r) for i, (s, r) in enumerate(selected, 1)]
        by_id = {row["id"]: r for row, (_, r) in zip(numbered, selected, strict=True)}
    out.mkdir(parents=True, exist_ok=True)
    write_json(run_path, run)
    # No retries: every attempt is one counted process (module docstring).
    judges = {q: ClaudeCliJudge(v1.judge_model, v1.judge_effort, q, retries=0) for q in prompts}
    write_json(out / "pairs.json", numbered)
    calls = run_calls(numbered, by_id, judges, out / "calls.json")
    summary |= summarise(numbered, calls, prompts)
    if args.pair_set:
        summary["by_form"] = by_form(numbered, calls, prompts)
    write_json(out / "summary.json", summary)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
