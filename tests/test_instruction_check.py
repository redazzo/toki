"""The embedding instruction experiment: the wrapper (`experiments/instructed_embedder.py`) and
the scoring (`experiments/instruction_check.py`)."""

import json
import sqlite3
import subprocess
from pathlib import Path
from typing import Any

import numpy as np
import pytest
from fakes import FakeEmbedder
from fixtures import mr

from experiments import instruction_check as ic
from experiments.instructed_embedder import InstructedEmbedder, instructed
from experiments.runner import Case, Region
from experiments.sweep import Units
from experiments.target import REPO_ROOT
from toki.model import Change, Config, Level, LineRange, Pair, Proof, ProofForm, Scores, Unit
from toki.ports import Embedder
from toki.stages.embed import split

# --- the wrapper ---------------------------------------------------------------------------


class Recording(FakeEmbedder):
    def __init__(self, max_tokens: int = 512) -> None:
        super().__init__(max_tokens=max_tokens)
        self.seen: list[str] = []

    def embed(self, texts: Any) -> Any:
        self.seen += list(texts)
        return super().embed(texts)


def test_the_instruction_is_put_in_front_of_every_text_in_the_model_cards_format() -> None:
    inner = Recording()
    wrapped = InstructedEmbedder(inner, "find twins")

    wrapped.embed(["a b", "c"])

    assert inner.seen == ["Instruct: find twins\nQuery:a b", "Instruct: find twins\nQuery:c"]
    assert isinstance(wrapped, Embedder)
    assert wrapped.name == inner.name  # the pipeline checks it against the config's model


def test_the_identity_differs_from_the_inner_one_and_is_stable_per_instruction() -> None:
    inner = FakeEmbedder()

    one = InstructedEmbedder(inner, "find twins").identity

    assert one != inner.identity
    assert one == InstructedEmbedder(inner, "find twins").identity
    assert one != InstructedEmbedder(inner, "find cousins").identity


def test_a_text_that_fits_only_without_the_instruction_is_split_and_each_piece_instructed() -> None:
    inner = Recording(max_tokens=6)
    wrapped = InstructedEmbedder(inner, "find twins")  # 3 words of instruction
    text = "a b\nc d"  # 4 words: fits bare, not instructed (2 + 2 + 4 = 8 > 6)

    pieces = split(text, wrapped)
    wrapped.embed(pieces)

    assert pieces == ["a b\n", "c d"]
    assert inner.seen == [instructed("find twins", p) for p in pieces]
    assert all(inner.count_tokens(t) <= inner.max_tokens for t in inner.seen)


def test_embed_nodes_is_refused() -> None:
    with pytest.raises(NotImplementedError):
        InstructedEmbedder(FakeEmbedder(), "x").embed_nodes("a", [(0, 1)])


def test_an_arm_config_has_its_own_version_and_no_cut() -> None:
    config = ic.arm_config(Config(version="v3", embedding_threshold=0.65), "instructed")

    assert (config.version, config.embedding_threshold) == ("v3-e4-instructed", 0.0)


# --- a case's pairs ------------------------------------------------------------------------


def _unit(file: str, lines: tuple[int, int]) -> Unit:
    return Unit(
        file,
        f"f{lines[0]}",
        Level.FUNCTION,
        LineRange(*lines),
        "f()",
        change=Change.ADDED,
        changed_lines=(LineRange(*lines),),
    )


CASE = Case(
    "c1",
    "",
    Region("orig.ts", LineRange(10, 20)),
    Region("new.ts", LineRange(1, 5)),
    similarity=0.5,
)
NEW = _unit("new.ts", (1, 5))


def _pair(match: Unit, cosine: float, proven: bool = False) -> Pair:
    proof = Proof(ProofForm.VERBATIM, 1, mr((1, 5), (1, 5))) if proven else None
    return Pair(NEW, match, Scores(cosine, None), proof=proof)


def test_a_case_record_keeps_every_pair_as_cosine_proven_and_right() -> None:
    right, wrong = _unit("orig.ts", (12, 18)), _unit("other.ts", (1, 9))

    rec = ic.case_record(CASE, [_pair(wrong, 0.9), _pair(right, 0.7), _pair(right, 0.6)])

    assert rec == {
        "id": "c1",
        "band": "<0.6",
        "pairs": [[0.9, False, False], [0.7, False, True], [0.6, False, True]],
    }
    assert not ic.proof_hit(rec)
    assert ic.hit_cosine(rec) == pytest.approx(0.7)
    assert not ic.top_right(rec)  # the wrong pair ranks first


def test_a_proven_right_pair_ranks_first_and_is_a_hit_at_any_cut() -> None:
    right, wrong = _unit("orig.ts", (12, 18)), _unit("other.ts", (1, 9))

    rec = ic.case_record(CASE, [_pair(wrong, 0.9), _pair(right, 0.2, proven=True)])

    assert ic.proof_hit(rec)
    assert ic.hit_cosine(rec) is None
    assert ic.top_right(rec)
    assert ic.hit_at(rec, 1.0)


def test_a_case_with_no_pairs_is_no_hit() -> None:
    rec = ic.case_record(CASE, [])

    assert (ic.proof_hit(rec), ic.hit_cosine(rec), ic.top_right(rec)) == (False, None, False)
    assert not ic.hit_at(rec, 0.0)


# --- cuts and the rule ---------------------------------------------------------------------


def _case(cid: str, pairs: list[list[Any]], band: str | None = None) -> dict:
    return {"id": cid, "band": band, "pairs": pairs}


def test_a_cut_leaves_pairs_at_or_above_it_and_every_proven_one() -> None:
    cases = [_case("a", [[0.8, False, True], [0.4, False, False], [0.1, True, False]])]

    assert ic.left_at(cases, 0.5) == 2
    assert ic.left_at(cases, 0.0) == 3


def test_the_keeps_all_cut_is_the_highest_grid_cut_at_or_under_the_lowest_hit() -> None:
    assert ic.highest_cut([0.734, 0.9], 1.0) == 0.73
    assert ic.highest_cut([0.73, 0.9], 1.0) == 0.73
    assert ic.highest_cut([], 1.0) == 1.0


def test_the_near_all_cut_may_drop_the_lowest_hits() -> None:
    hits = [0.3] + [0.8] * 19  # dropping the one at 0.3 keeps 95%

    assert ic.highest_cut(hits, 0.95) == 0.8


def test_only_cosine_route_cases_set_the_cut() -> None:
    cases = [
        _case("a", [[0.2, True, True], [0.5, False, True]]),  # a proof hit
        _case("b", [[0.6, False, True]]),
        _case("c", [[0.9, False, False]]),  # no hit
    ]

    assert ic.cosine_route(cases) == [0.6]


def _arms(inst_v1_pairs: int, inst_hit: float = 0.8) -> dict[str, dict[str, list[dict]]]:
    """Both arms on the rule datasets: plain leaves 10 pairs on each at its cut (0.5);
    instructed leaves `inst_v1_pairs` on reimpl-v1 and 10 elsewhere at its cut (0.7)."""

    def ds(n_above: int, hit: float) -> list[dict]:
        pairs = [[hit, False, True]] + [[0.95, False, False]] * (n_above - 1)
        return [_case("x", [*pairs, [0.1, False, False]])]

    plain = {n: ds(10, 0.5) for n in ic.RULE_DATASETS}
    inst = {n: ds(10, inst_hit) for n in ic.RULE_DATASETS}
    inst["reimpl-v1"] = ds(inst_v1_pairs, inst_hit)
    return {"plain": plain, "instructed": inst}


def test_the_instruction_loses_when_one_reimpl_set_is_cut_by_less_than_a_fifth() -> None:
    out = ic.rule(_arms(inst_v1_pairs=8), {"plain": 0.5, "instructed": 0.7})

    assert out["checks"]["pairs_reimpl-v1"] == {"plain": 10, "instructed": 8, "passes": True}
    assert out["checks"]["pairs_reimpl-v2"]["passes"] is False  # 10 of 10
    assert out["checks"]["pairs_partial-toki-v1"]["passes"] is True  # no more
    assert out["instructed_wins"] is False


def test_the_rule_counts_a_hit_plain_has_at_cut_zero_that_the_instruction_loses() -> None:
    arms = _arms(inst_v1_pairs=8, inst_hit=0.6)

    out = ic.rule(arms, {"plain": 0.5, "instructed": 0.7})

    assert out["checks"]["no_hit_lost"]["lost"] == [f"{n}/x" for n in ic.RULE_DATASETS]


def test_the_instruction_wins_when_every_check_passes() -> None:
    arms = _arms(inst_v1_pairs=8)
    arms["instructed"]["reimpl-v2"] = arms["instructed"]["reimpl-v1"]

    out = ic.rule(arms, {"plain": 0.5, "instructed": 0.7})

    assert out["instructed_wins"] is True


def _captures(arms: dict[str, dict[str, list[dict]]]) -> list[dict]:
    return [
        {"arm": a, "dataset": {"name": n}, "cases": cs}
        for a, by in arms.items()
        for n, cs in by.items()
    ]


def test_score_sets_each_arms_cut_from_its_own_hits() -> None:
    out = ic.score(_captures(_arms(8)))

    assert out["cuts"]["plain"]["keeps_all"] == 0.5
    assert out["cuts"]["instructed"]["keeps_all"] == 0.8
    assert out["datasets"]["plain"]["reimpl-v1"]["at"]["keeps_all"]["pairs"] == 10
    assert "private" not in out


def test_the_private_side_is_read_at_each_arms_cut() -> None:
    private = {
        "arm": "plain",
        "labelled": {"all": {"auc": 0.7}},
        "grid": [{"cut": t, "total": int(t * 100)} for t in ic.GRID],
    }

    side = ic.private_side(ic.score(_captures(_arms(8))), [private])

    assert side["plain"]["cut"] == 0.5
    assert side["plain"]["pairs"]["total"] == 50


def _write_captures(tmp_path: Path) -> list[str]:
    files = []
    for i, cap in enumerate(_captures(_arms(8))):
        f = tmp_path / f"cap{i}.json"
        f.write_text(json.dumps(cap))
        files.append(str(f))
    return files


def test_score_refuses_to_write_the_private_side_inside_this_repository(tmp_path: Path) -> None:
    private = tmp_path / "private.json"
    private.write_text(json.dumps({"arm": "plain", "labelled": {}, "grid": []}))
    inside = REPO_ROOT / ".cache" / "side.json"
    subprocess.run(["git", "init", "-q", str(tmp_path / "repo")], check=True)

    with pytest.raises(SystemExit, match="inside"):
        ic.main(
            [
                *["score", *_write_captures(tmp_path)],
                "--out",
                str(tmp_path / "s.json"),
                "--private",
                str(private),
                "--repo",
                str(tmp_path / "repo"),
                "--private-out",
                str(inside),
            ]
        )
    assert not inside.exists()


def test_score_needs_the_repository_to_read_a_private_output(tmp_path: Path) -> None:
    private = tmp_path / "private.json"
    private.write_text("{}")

    with pytest.raises(SystemExit, match="--repo"):
        ic.main(
            [
                "score",
                *_write_captures(tmp_path),
                "--out",
                str(tmp_path / "s.json"),
                "--private",
                str(private),
            ]
        )


def test_score_refuses_a_missing_capture() -> None:
    caps = [c for c in _captures(_arms(8)) if c["dataset"]["name"] != "partial-v1"]

    with pytest.raises(ValueError, match="partial-v1"):
        ic.score(caps)


def test_dataset_metrics_count_hits_recall_at_1_in_the_low_band_and_auc() -> None:
    cases = [
        _case("a", [[0.7, False, True], [0.5, False, False]], band="<0.6"),
        _case("b", [[0.9, True, True], [0.8, False, False]]),
    ]

    out = ic.dataset_metrics(cases, {"keeps_all": 0.75})

    assert out["proof_hits"] == 1
    assert out["at"]["0"] == {"cut": 0.0, "pairs": 4, "hits": 2}
    assert out["at"]["keeps_all"] == {"cut": 0.75, "pairs": 2, "hits": 1}
    assert out["recall_at_1_low_band"] == {"n": 1, "right": 1}
    assert out["auc"] == pytest.approx(0.5)  # 0.7 against 0.5 and 0.8


# --- the private side reading --------------------------------------------------------------


def test_labelled_pairs_join_labels_with_keys_and_leave_out_file_pairs(tmp_path: Path) -> None:
    labels = {
        "copies": {"copies-01": {"worth": True, "reason": "r"}},
        "containers": {"containers-01": {"worth": False, "reason": "r"}},
    }
    keys = {
        "copies": {"copies-01": {"read": ["u1", "u2"]}},
        "containers": {"containers-01": {"read": ["f1", "f2"]}},
    }
    (tmp_path / "labels.json").write_text(json.dumps(labels))
    (tmp_path / "keys.json").write_text(json.dumps(keys))

    assert ic.labelled_pairs(tmp_path) == [ic.Labelled("copies", "u1", "u2", True)]


def test_labelled_auc_reports_counts_and_auc_per_layer() -> None:
    p, n, gone = (
        ic.Labelled("copies", "a", "b", True),
        ic.Labelled("copies", "c", "d", False),
        ic.Labelled("grey_band", "e", "f", False),
    )

    out = ic.labelled_auc([p, n, gone], {p: 0.9, n: 0.4})

    assert out["copies"] == {"pairs": 2, "scored": 2, "worth": 1, "auc": 1.0}
    assert out["grey_band"] == {"pairs": 1, "scored": 0, "worth": 0, "auc": None}
    assert out["all"]["pairs"] == 3


def test_old_code_reads_each_ids_code_read_only(tmp_path: Path) -> None:
    db = tmp_path / "store.sqlite"
    with sqlite3.connect(db) as c:
        c.execute("CREATE TABLE units (build TEXT, id TEXT, data TEXT)")
        c.execute("INSERT INTO units VALUES ('b', 'u1', ?)", (json.dumps({"code": "x()"}),))
        c.execute("INSERT INTO units VALUES ('b2', 'u1', ?)", (json.dumps({"code": "x()"}),))
        c.execute("INSERT INTO units VALUES ('b', 'u3', ?)", (json.dumps({"code": "y()"}),))

    assert ic.old_code(db, {"u1", "u2"}) == {"u1": "x()"}


def test_old_code_refuses_an_id_with_two_codes(tmp_path: Path) -> None:
    db = tmp_path / "store.sqlite"
    with sqlite3.connect(db) as c:
        c.execute("CREATE TABLE units (build TEXT, id TEXT, data TEXT)")
        c.execute("INSERT INTO units VALUES ('b', 'u1', ?)", (json.dumps({"code": "x()"}),))
        c.execute("INSERT INTO units VALUES ('b2', 'u1', ?)", (json.dumps({"code": "z()"}),))

    with pytest.raises(ValueError, match="two different codes"):
        ic.old_code(db, {"u1"})


def test_embed_codes_gives_each_code_the_mean_of_its_pieces_in_one_call() -> None:
    inner = Recording(max_tokens=2)

    out = ic.embed_codes({"u1": "a b\nc d", "u2": "e"}, inner)

    assert inner.seen == ["a b\n", "c d", "e"]
    np.testing.assert_allclose(out["u1"], inner.embed(["a b\n", "c d"]).mean(axis=0))
    assert set(out) == {"u1", "u2"}
    assert ic.embed_codes({}, inner) == {}


def test_the_grid_counts_the_pairs_the_sweeps_rule_would_judge_at_each_cut() -> None:
    units = [_unit(f"f{i}.ts", (1, 5)) for i in range(3)]
    vectors = {units[0].id: [1.0, 0.0], units[1].id: [0.8, 0.6], units[2].id: [0.0, 1.0]}

    grid = ic.judged_on_grid({Level.FUNCTION: Units.of(units, vectors)})

    by_cut = {g["cut"]: g for g in grid}
    assert by_cut[0.0]["total"] == 3  # 0.8, 0.6 and 0.0
    assert by_cut[0.6] == {"cut": 0.6, "function": 2, "total": 2}
    assert by_cut[0.81]["total"] == 0
