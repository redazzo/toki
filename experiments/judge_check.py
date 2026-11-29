"""Judge-model check (D5, D40): a judge model against the run's own on a small pair sample.

    uv run python -m experiments.judge_check OUT_DIR [--models claude-sonnet-5-5,claude-opus-5-5]

For the sampled cases (`--sample 30 --seed 20261121`, as the judged runs) of reimpl-v1,
reimpl-v2 and partial-v1, a retrieval run of `e1-original-none` (`captured_run`) lists every
pair search handed the judge, and each pair's logged verdict is read from that config's
judged store (`verdict_key`). `select` draws a stratified sample of those pairs, and every
model in `--models` classifies each one afresh through the CLI judge, with the prompt,
verdict set and effort of the config. Re-judging the run's own model alongside measures how
far a fresh call moves from the logged one, so a model difference can be read against it.

It needs the embedding model and the judged data directories under `.cache/experiments/`,
which are not committed, and sends public target code only (ADR-0003, ADR-0007).

Writes `pairs.json` (one row per selected pair: dataset, case, stratum, right, cosine, the
logged verdict and confidence, and each model's) and `summary.json` (`summarise`) to OUT_DIR.
"""

import argparse
import random
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from experiments.common import SEED, config_arg, existing_store, stored_verdict
from experiments.e2_verdicts import A_CONFIG as CONFIG
from experiments.e2_verdicts import ACTIONABLE, DATASETS, answer, captured_pairs, require_judged
from experiments.runner import (
    data_dir,
    is_right,
)
from yotadiff import pipeline
from yotadiff.adapters.files import write_json
from yotadiff.model import JUDGE_VERDICTS, AdapterError, Config, Judgement, Pair
from yotadiff.ports import Embedder, Judge

# The strata and how many pairs each draws (D40). `missed`: the right pair with the highest
# cosine in each case where the logged judge called no right pair actionable (every such
# case, so the count is a cap); `wrong_flagged`: wrong pairs it called actionable;
# `right_flagged` and `wrong_dismissed`: the two agreeing cells, drawn at random.
QUOTAS = {"missed": 15, "wrong_flagged": 20, "right_flagged": 13, "wrong_dismissed": 12}


@dataclass(frozen=True)
class Row:
    """One captured pair with what the run logged for it."""

    dataset: str
    case: str
    right: bool
    cosine: float
    logged: str | None
    logged_conf: str | None
    pair: Pair | None = None

    @property
    def flagged(self) -> bool:
        return self.logged in ACTIONABLE


def stratum(row: Row) -> str:
    """The cell of a row that is not `missed`: right or wrong, flagged or not."""
    return ("right_" if row.right else "wrong_") + ("flagged" if row.flagged else "dismissed")


def select(rows: Sequence[Row], seed: int) -> list[tuple[str, Row]]:
    """The stratified sample, each row with its stratum, in a stable order (see `QUOTAS`).

    Rows without a logged verdict are left out. A stratum with fewer rows than its quota
    gives them all; `missed` rows over its quota are drawn at random.
    """
    rng = random.Random(seed)
    judged = [r for r in rows if r.logged is not None]
    by_case: dict[tuple[str, str], list[Row]] = {}
    for r in judged:
        by_case.setdefault((r.dataset, r.case), []).append(r)
    missed = []
    for mine in by_case.values():
        right = [r for r in mine if r.right]
        if right and not any(r.flagged for r in right):
            missed.append(max(right, key=lambda r: r.cosine))
    if len(missed) > QUOTAS["missed"]:  # over quota: a random draw, not dataset order
        missed = rng.sample(missed, QUOTAS["missed"])
    out = [("missed", r) for r in missed]
    taken = {id(r) for r in missed}
    for name in ("wrong_flagged", "right_flagged", "wrong_dismissed"):
        pool = [r for r in judged if stratum(r) == name and id(r) not in taken]
        k = min(QUOTAS[name], len(pool))
        out += [(name, r) for r in rng.sample(pool, k)]
    return out


def summarise(rows: Sequence[Mapping[str, Any]], models: Sequence[str]) -> dict[str, Any]:
    """Per stratum and per model (`logged` too): pairs and how many were called actionable;
    per model: agreement with the logged verdict (verdict, and actionable or not), and on
    the selected pairs the flags, right flags and precision. Precision here is over a
    stratified sample, so it compares models; it does not estimate a run's precision."""
    names = ["logged", *models]
    strata: dict[str, dict[str, Any]] = {}
    for r in rows:
        s = strata.setdefault(r["stratum"], {"pairs": 0} | {m: 0 for m in names})
        s["pairs"] += 1
        for m in names:
            s[m] += r[m] in ACTIONABLE
    per_model: dict[str, dict[str, Any]] = {}
    for m in names:
        answered = [r for r in rows if r[m] is not None]
        flags = [r for r in answered if r[m] in ACTIONABLE]
        right = sum(r["right"] for r in flags)
        per_model[m] = {
            "answered": len(answered),
            "same_verdict": sum(r[m] == r["logged"] for r in answered),
            "same_actionable": sum(
                (r[m] in ACTIONABLE) == (r["logged"] in ACTIONABLE) for r in answered
            ),
            "flags": len(flags),
            "right_flags": right,
            "precision": right / len(flags) if flags else None,
        }
    return {"strata": strata, "models": per_model}


def _ask(judge: Judge, pair: Pair) -> Judgement | None:
    try:
        return judge.classify(pair, JUDGE_VERDICTS, want_ranges=True)
    except AdapterError as e:  # one failed call (refusal included) is recorded, not fatal
        print(f"  failed: {e}")
        return None


def judge_rows(
    selected: Sequence[tuple[str, Row]], judges: Mapping[str, Judge]
) -> list[dict[str, Any]]:
    """`pairs.json`'s rows: each selected pair with every judge's fresh verdict."""
    out = []
    for i, (name, r) in enumerate(selected, 1):
        assert r.pair is not None
        row: dict[str, Any] = {
            "dataset": r.dataset,
            "case": r.case,
            "stratum": name,
            "right": r.right,
            "new": r.pair.new.symbol,
            "match": r.pair.match.symbol,
            "level": r.pair.new.level.value,
            "cosine": r.cosine,
            "logged": r.logged,
            "logged_conf": r.logged_conf,
        }
        for model, judge in judges.items():
            j = _ask(judge, r.pair)
            row[model], row[f"{model}_conf"] = answer(j)
            row[f"{model}_reasoning"] = j.reasoning if j else None
        print(f"{i}/{len(selected)} {name} {r.case} " + " ".join(
            str(row[m]) for m in judges))  # fmt: skip
        out.append(row)
    return out


def captured_rows(
    name: str, config: Config, embedder: Embedder, sample_n: int, seed: int
) -> list[Row]:
    """Every pair search handed the judge on the sampled cases of `name`, with its logged
    verdict under `config`."""
    full, captured = captured_pairs(name, config, embedder, sample_n, seed)
    rows = []
    with existing_store(data_dir(full, config)) as store:
        for case, pair in captured:
            cached = stored_verdict(store, pair.verdict_key, config)
            logged, logged_conf = answer(cached)
            rows.append(
                Row(
                    dataset=name,
                    case=case.id,
                    right=is_right(case, pair.new.ref, pair.match.ref),
                    cosine=pair.scores.embedding_cosine,
                    logged=logged,
                    logged_conf=logged_conf,
                    pair=pair,
                )
            )
    require_judged(name, [r.logged for r in rows])
    return rows


def main(argv: Sequence[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("out_dir", type=Path)
    p.add_argument("--models", default="claude-sonnet-5-5,claude-opus-5-5")
    p.add_argument("--sample", type=int, default=30)
    p.add_argument("--seed", type=int, default=SEED)
    args = p.parse_args(argv)
    models = args.models.split(",")
    config = config_arg(CONFIG)
    embedder = pipeline.make_embedder(config)
    rows = [
        r
        for name in DATASETS
        for r in captured_rows(name, config, embedder, args.sample, args.seed)
    ]
    selected = select(rows, args.seed)
    judges = {m: pipeline.make_judge(replace(config, judge_model=m)) for m in models}
    out = judge_rows(selected, judges)
    write_json(args.out_dir / "pairs.json", out)
    summary = {"config": config.version, "seed": args.seed, "quotas": QUOTAS}
    write_json(args.out_dir / "summary.json", summary | summarise(out, models))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
