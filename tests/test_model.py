import dataclasses
import json

import pytest

from yotadiff.model import (
    UNIT_LEVELS,
    AdapterError,
    Change,
    Confidence,
    Config,
    ConfigError,
    Delivery,
    FileDiff,
    Finding,
    Hunk,
    JudgeRefusedError,
    Level,
    LineRange,
    MatchedRange,
    RangeSource,
    Representation,
    Scope,
    Scores,
    StageError,
    TransformKind,
    Unit,
    Verdict,
    code_fingerprint,
    config_from_mapping,
    config_to_mapping,
    merge_ranges,
    module_of,
    overlaps_any,
    pair_fingerprint,
)
from yotadiff.model.config import _FIELD_KINDS
from yotadiff.model.findings import ACTIONABLE_VERDICTS, JUDGE_VERDICTS

# --- ranges ----------------------------------------------------------------------------


def test_line_range_rejects_bad_bounds() -> None:
    with pytest.raises(ValueError):
        LineRange(0, 3)
    with pytest.raises(ValueError):
        LineRange(5, 4)


def test_line_range_length_overlap_and_containment() -> None:
    r = LineRange(10, 20)
    assert len(r) == 11
    assert r.overlaps(LineRange(20, 25))
    assert not r.overlaps(LineRange(21, 25))
    assert r.contains(LineRange(12, 20))
    assert not r.contains(LineRange(9, 12))


def test_overlaps_any() -> None:
    changed = (LineRange(3, 4), LineRange(30, 31))
    assert overlaps_any(LineRange(1, 3), changed)
    assert not overlaps_any(LineRange(5, 29), changed)
    assert not overlaps_any(LineRange(1, 1), ())


def test_merge_ranges_joins_overlapping_and_touching() -> None:
    merged = merge_ranges([LineRange(9, 9), LineRange(4, 6), LineRange(1, 3), LineRange(5, 7)])
    assert merged == (LineRange(1, 7), LineRange(9, 9))
    assert merge_ranges([]) == ()


# --- fingerprints ----------------------------------------------------------------------


def test_code_fingerprint_ignores_whitespace_only() -> None:
    a = code_fingerprint("for (ID1 of ID2) {\n  ID3(ID1);\n}")
    assert a == code_fingerprint("for (ID1 of ID2) { ID3(ID1); }")
    assert a != code_fingerprint("for (ID1 of ID2) { ID4(ID1); }")


def test_pair_fingerprint_is_order_free() -> None:
    a, b = code_fingerprint("x"), code_fingerprint("y")
    assert pair_fingerprint(a, b) == pair_fingerprint(b, a)
    assert pair_fingerprint(a, b) != pair_fingerprint(a, a)


# --- units and diffs -------------------------------------------------------------------


def _unit(**kw: object) -> Unit:
    base: dict[str, object] = {
        "file": "src/a.ts",
        "symbol": "f",
        "level": Level.FUNCTION,
        "lines": LineRange(1, 5),
        "code": "function f() {}",
    }
    base.update(kw)
    return Unit(**base)  # type: ignore[arg-type]


def test_unit_id_and_ref() -> None:
    u = _unit()
    assert u.id == "src/a.ts:f:function:1-5"
    assert u.ref.to_dict() == {
        "file": "src/a.ts",
        "symbol": "f",
        "lines": [1, 5],
        "level": "function",
    }


def test_unit_is_frozen_and_enriched_by_replace() -> None:
    u = _unit()
    with pytest.raises(dataclasses.FrozenInstanceError):
        u.code = "x"  # type: ignore[misc]
    v = dataclasses.replace(u, change=Change.MODIFIED, changed_lines=(LineRange(2, 2),))
    assert v.id == u.id
    assert v.change is Change.MODIFIED


def test_hunk_line_ranges() -> None:
    h = Hunk(old_start=10, old_count=0, new_start=11, new_count=3)
    assert h.old_lines is None
    assert h.new_lines == LineRange(11, 13)


def test_file_diff_kinds() -> None:
    assert FileDiff("a.ts", None).is_deleted
    assert FileDiff("a.ts", "b.ts").is_rename
    assert not FileDiff("a.ts", "a.ts").is_rename
    assert not FileDiff(None, "a.ts").is_rename


@pytest.mark.parametrize(
    ("path", "module"),
    [
        ("src/router/trie.ts", "router"),
        ("src/router/deep/x.ts", "router"),
        ("src/index.ts", ""),
        ("index.ts", ""),
        ("lib/x.ts", "lib"),
    ],
)
def test_module_of_fallback(path: str, module: str) -> None:
    assert module_of(path) == module


# --- verdicts and findings -------------------------------------------------------------


def test_verdict_sets() -> None:
    assert Verdict.REUSE_EXISTING.actionable
    assert not Verdict.INTENTIONAL.actionable
    assert Verdict.CONSOLIDATE_CLUSTER in ACTIONABLE_VERDICTS
    assert Verdict.CONSOLIDATE_CLUSTER not in JUDGE_VERDICTS
    assert len(JUDGE_VERDICTS) == 4


def test_finding_serialises_to_the_schema() -> None:
    f = Finding(
        finding_id="f-1",
        new_unit=_unit(file="src/import/rows.ts", symbol="parseRows", lines=LineRange(40, 72)).ref,
        match_unit=_unit(file="src/import/csv.ts", symbol="readTable", lines=LineRange(12, 58)).ref,
        matched_ranges=(MatchedRange(LineRange(44, 61), LineRange(18, 35)),),
        matched_ranges_source=RangeSource.JUDGE,
        scores=Scores(embedding_cosine=0.91),
        verdict=Verdict.EXTRACT_SHARED,
        confidence=Confidence.MEDIUM,
        proposed_change="Extract the loop.",
        reasoning="Same field-splitting loop.",
        scope=Scope.SAME_MODULE,
        public_api=False,
        delivery=Delivery.LOG,
        config_version="v0",
    )
    d = json.loads(json.dumps(f.to_dict()))
    assert d["matched_ranges"] == [{"new": [44, 61], "match": [18, 35]}]
    assert d["scores"] == {"embedding_cosine": 0.91, "alignment": None}
    windowed = dataclasses.replace(f, scores=Scores(0.4, window=0.8)).to_dict()["scores"]
    assert windowed == {"embedding_cosine": 0.4, "window": 0.8, "alignment": None}
    assert list(windowed) == ["embedding_cosine", "window", "alignment"]  # type: ignore[call-overload]
    assert d["matched_ranges_source"] == "judge"
    assert d["verdict"] == "extract_shared"
    assert d["new_unit"]["lines"] == [40, 72]


# --- config and errors -----------------------------------------------------------------


def test_config_defaults_are_valid_and_frozen() -> None:
    c = Config(version="v0")
    assert not c.alignment_enabled
    assert c.enabled_verdicts == frozenset()
    assert (c.judge_model, c.prompt_version, c.judge_effort) == (
        "claude-sonnet-5-5",
        "p1",
        "medium",
    )
    with pytest.raises(dataclasses.FrozenInstanceError):
        c.top_k = 3  # type: ignore[misc]


@pytest.mark.parametrize(
    "bad",
    [
        {"version": " "},
        {"min_statements": 0},
        {"top_k": 0},
        {"alignment_tau": 1.5},
        {"window_threshold": 1.5},
        {"window_threshold": -1.5},
        {"gap_open": -1.0},
        {"drift_threshold": 3.0},
        {"time_budget_s": 0.0},
        {"judge_effort": "extreme"},
        {"enabled_verdicts": frozenset({Verdict.INTENTIONAL})},
    ],
)
def test_config_rejects_bad_values(bad: dict[str, object]) -> None:
    kw: dict[str, object] = {"version": "v0", **bad}
    with pytest.raises(ConfigError):
        Config(**kw)  # type: ignore[arg-type]


def test_windows_are_off_by_default_and_read_from_a_mapping() -> None:
    c = Config("t")
    assert (c.windows_enabled, c.window_threshold) == (False, 0.75)
    on = config_from_mapping({"version": "t", "windows_enabled": True, "window_threshold": 1})
    assert on == Config("t", windows_enabled=True, window_threshold=1.0)
    with pytest.raises(ConfigError, match="windows_enabled"):
        config_from_mapping({"version": "t", "windows_enabled": 1})


def test_a_window_is_a_level_but_not_a_unit_level() -> None:
    assert set(Level) - set(UNIT_LEVELS) == {Level.WINDOW}


def test_config_from_mapping_reads_toml_values() -> None:
    c = config_from_mapping(
        {
            "version": "v9",
            "exclude_globs": ["**/gen/**"],
            "representation": "normalised",
            "transform": "none",
            "gap_open": 2,
            "enabled_verdicts": ["reuse_existing"],
            "alignment_enabled": True,
        }
    )
    assert c.exclude_globs == ("**/gen/**",)
    assert c.representation is Representation.NORMALISED
    assert c.transform is TransformKind.NONE
    assert c.gap_open == 2.0 and isinstance(c.gap_open, float)
    assert c.enabled_verdicts == frozenset({Verdict.REUSE_EXISTING})
    assert config_from_mapping({"version": "v0"}) == Config(version="v0")


def test_config_to_mapping_round_trips_through_json() -> None:
    c = Config(
        "v9",
        exclude_globs=("**/gen/**",),
        representation=Representation.NORMALISED,
        transform=TransformKind.NONE,
        enabled_verdicts=frozenset(ACTIONABLE_VERDICTS),
    )
    data = config_to_mapping(c)
    assert data["representation"] == "normalised" and data["exclude_globs"] == ["**/gen/**"]
    assert data["enabled_verdicts"] == sorted(v.value for v in ACTIONABLE_VERDICTS)
    assert config_from_mapping(json.loads(json.dumps(data))) == c


def test_config_from_mapping_knows_every_field() -> None:
    assert set(_FIELD_KINDS) == {f.name for f in dataclasses.fields(Config)}


@pytest.mark.parametrize(
    ("data", "message"),
    [
        ({}, "version is required"),
        ({"version": "v", "colour": 1}, "unknown config keys: colour"),
        ({"version": "v", "top_k": "10"}, "top_k: expected int"),
        ({"version": "v", "top_k": True}, "top_k: expected an integer"),
        ({"version": "v", "gap_open": "1"}, "gap_open: expected a number"),
        ({"version": "v", "exclude_globs": "a"}, "exclude_globs: expected a list"),
        ({"version": "v", "transform": "pca"}, "transform: 'pca' is not a valid"),
        ({"version": "v", "enabled_verdicts": ["intentional"]}, "only actionable"),
    ],
)
def test_config_from_mapping_rejects_bad_values(data: dict[str, object], message: str) -> None:
    with pytest.raises(ConfigError, match=message):
        config_from_mapping(data)


def test_stage_error_names_its_stage() -> None:
    e = StageError("embed", "model failed")
    assert e.stage == "embed"
    assert str(e) == "embed: model failed"


def test_a_judge_refusal_is_an_adapter_error() -> None:
    e = JudgeRefusedError("claude_judge", "model refused")
    assert isinstance(e, AdapterError)
    assert e.adapter == "claude_judge"
