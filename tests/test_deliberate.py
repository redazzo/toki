"""The sweep's deliberate copies: the `.yotadiff/sweep.toml` adapter and the `deliberate`
stage (ADR-0015, decision 5; spec A6)."""

import pytest
from fakes import FakeRepo

from yotadiff.adapters.sweep_file import SWEEP_FILE_PATH, SweepFileError, read_deliberate_copies
from yotadiff.model import (
    AdapterError,
    CandidateGroup,
    DeliberateCopy,
    DeliberateCount,
    GroupLayer,
    Level,
    LineRange,
    Pair,
    Scores,
    Unit,
)
from yotadiff.stages.deliberate import deliberate

HONO = """
[[deliberate]]
paths = ["src/adapter/**", "adapters/*/src/**"]
reason = "the core adapters are kept until the next major; their packages succeed them"

[[deliberate]]
paths = ["src/a.ts", "src/b.ts"]
reason = "kept apart on purpose"
"""
ADAPTERS, AB = (
    DeliberateCopy(("src/adapter/**", "adapters/*/src/**"), "adapters"),
    DeliberateCopy(("src/a.ts", "src/b.ts"), "kept apart"),
)

# --- the file (adapter) ------------------------------------------------------------------


def _read(text: str | None) -> tuple[DeliberateCopy, ...]:
    files = {"src/x.ts": ""} if text is None else {SWEEP_FILE_PATH: text}
    return read_deliberate_copies(FakeRepo({"h": files}), "h")


def test_no_file_declares_nothing() -> None:
    assert _read(None) == ()
    assert _read("") == ()


def test_the_file_declares_entries_in_order() -> None:
    a, b = _read(HONO)
    assert a.paths == ("src/adapter/**", "adapters/*/src/**")
    assert a.reason.startswith("the core adapters")
    assert b.paths == ("src/a.ts", "src/b.ts")


@pytest.mark.parametrize(
    ("text", "message"),
    [
        ("deliberate = ", "not valid TOML"),
        ("extra = 1", "unknown keys in the file: extra"),
        ("deliberate = 1", "array of tables"),
        ("deliberate = [1]", "entry 1 must be a table"),
        ('[[deliberate]]\npaths = ["a/**", "b/**"]', "entry 1 needs a reason"),
        ('[[deliberate]]\npaths = ["a/**", "b/**"]\nreason = " "', "needs a reason"),
        ('[[deliberate]]\npaths = ["a/**", "b/**"]\nreason = "r"\nx = 1', "unknown keys"),
        ('[[deliberate]]\npaths = "a/**"\nreason = "r"', "list of strings"),
        ('[[deliberate]]\npaths = ["a/**"]\nreason = "r"', "two or more different"),
        ('[[deliberate]]\npaths = ["a/**", "a/**"]\nreason = "r"', "two or more different"),
        ('[[deliberate]]\npaths = ["a/**", "/b/**"]\nreason = "r"', "bad path glob"),
        ('[[deliberate]]\npaths = ["a/**", "a/../b"]\nreason = "r"', "bad path glob"),
        (
            '[[deliberate]]\npaths = ["a/**", "b/**"]\nreason = "r"\n'
            '[[deliberate]]\npaths = ["c"]\nreason = "r"',
            "entry 2: paths needs",
        ),
    ],
)
def test_a_malformed_file_raises_naming_it(text: str, message: str) -> None:
    with pytest.raises(SweepFileError, match=message) as e:
        _read(text)
    assert isinstance(e.value, AdapterError)
    assert SWEEP_FILE_PATH in str(e.value)


# --- the stage -----------------------------------------------------------------------------


def unit(file: str, symbol: str = "f") -> Unit:
    return Unit(file, symbol, Level.FUNCTION, LineRange(1, 9), "code", fingerprint="fp")


def group(
    centre: Unit, *others: tuple[Unit, float], layer: GroupLayer = GroupLayer.NEAR_COPIES
) -> CandidateGroup:
    members = tuple(sorted((centre, *(u for u, _ in others)), key=lambda u: u.id))
    pairs = tuple(Pair(u, centre, Scores(c)) for u, c in others)
    best = max(c for _, c in others)
    return CandidateGroup(layer, Level.FUNCTION, members, centre, pairs, 0, best)


CORE = unit("src/adapter/bun/serve.ts")
PKG = unit("adapters/bun/src/serve.ts")
PKG2 = unit("adapters/deno/src/serve.ts")
OTHER = unit("src/helper/serve.ts")


def test_a_group_of_declared_copies_only_is_dropped_and_counted() -> None:
    kept, counts = deliberate([group(CORE, (PKG, 0.97))], [ADAPTERS, AB])
    assert kept == ()
    assert [(c.entry, c.pairs, c.groups) for c in counts] == [(ADAPTERS, 1, 1), (AB, 0, 0)]


def test_only_the_declared_pair_leaves_a_group_with_its_member() -> None:
    g = group(CORE, (PKG, 0.97), (OTHER, 0.9))
    (kept,), (count,) = deliberate([g], [ADAPTERS])
    assert [p.new for p in kept.pairs] == [OTHER]
    assert kept.members == tuple(sorted((CORE, OTHER), key=lambda u: u.id))
    assert kept.centre == CORE
    assert kept.best_cosine == 0.9
    assert (count.pairs, count.groups) == (1, 0)


def test_two_files_matching_one_glob_are_not_a_declared_copy() -> None:
    g = group(PKG, (PKG2, 0.95))
    assert deliberate([g], [ADAPTERS]) == ((g,), (DeliberateCount(ADAPTERS, 0, 0),))


def test_without_entries_every_group_passes_unchanged() -> None:
    groups = [group(CORE, (PKG, 0.97)), group(OTHER, (PKG2, 0.9))]
    assert deliberate(groups, []) == (tuple(groups), ())


def test_a_pair_two_entries_cover_counts_for_the_first() -> None:
    wide = DeliberateCopy(("src/**", "adapters/**"), "wide")
    _, counts = deliberate([group(CORE, (PKG, 0.97))], [wide, ADAPTERS])
    assert [(c.pairs, c.groups) for c in counts] == [(1, 1), (0, 0)]


def test_the_queue_is_reordered_when_a_best_cosine_falls() -> None:
    first = group(CORE, (PKG, 0.99), (OTHER, 0.86))
    second = group(OTHER, (PKG2, 0.9))
    kept, _ = deliberate([first, second], [ADAPTERS])
    assert [g.centre for g in kept] == [OTHER, CORE]
