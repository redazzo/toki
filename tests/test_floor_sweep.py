"""The sweep's counts under a config (`experiments/floor_sweep.py`): real git, FAISS and
SQLite and tree-sitter, a fake embedder."""

import json
from pathlib import Path

import pytest
from fakes import FakeEmbedder
from fixtures import GitFixture
from test_pipeline import SUM_PRICES

from experiments import floor_sweep
from yotadiff import pipeline

CONFIG = """
version = "t1"
embedding_model = "fake-bag-of-tokens"
prompt_version = "p1"
transform = "none"
sweep_judge_budget = 1
"""


def test_the_sweep_is_counted_within_the_budget_and_without_one(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    fx = GitFixture(tmp_path / "repo")
    for name in ("a", "b", "c"):  # three copies in three files: one group of two pairs
        fx.write(f"src/{name}/total.ts", SUM_PRICES.replace("sumPrices", f"sum{name}"))
    rev = fx.commit("base")
    config, data, out = tmp_path / "t1.toml", tmp_path / "data", tmp_path / "out.json"
    config.write_text(CONFIG)
    monkeypatch.setattr(pipeline, "make_embedder", lambda config: FakeEmbedder())
    args = ["--config", str(config), "--data", str(data), "--repo", str(fx.root), "--rev", rev]
    assert floor_sweep.main([*args, "--out", str(out)]) == 0
    doc = json.loads(out.read_text(encoding="utf-8"))
    assert doc["index"]["functions"] == 3 and not doc["index"]["reused"]
    assert doc["budget"]["queue"] == doc["unbounded"]["queue"] == 1
    assert doc["budget"]["calls"] == 0 and doc["budget"]["skipped_groups"] == 1
    assert doc["unbounded"]["calls"] == doc["unbounded"]["queued_pairs"] == 2
    # Neither run leaves a verdict in --data, so the next reading starts from an empty cache.
    assert floor_sweep.main([*args, "--out", str(out)]) == 0
    again = json.loads(out.read_text(encoding="utf-8"))
    assert again["index"]["reused"] and again["unbounded"]["calls"] == 2


def test_another_repository_keeps_its_files_out_of_this_tree(tmp_path: Path) -> None:
    config = tmp_path / "t1.toml"
    config.write_text(CONFIG)
    inside = floor_sweep.REPO_ROOT / ".cache/floor-sweep-test"
    base = ["--config", str(config), "--repo", str(tmp_path / "repo")]
    for args in (["--data", str(inside)], ["--data", str(tmp_path / "d"), "--out", str(inside)]):
        with pytest.raises(SystemExit, match="is inside"):
            floor_sweep.main([*base, *args])
    assert not inside.exists()
