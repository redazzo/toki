"""A repository's own `.toki/config.toml` (A6; ADR-0039, decision 6): found without
`--config`, set on a shipped config with `extends`, its overrides recorded, and a bad one
refused with the file, the key and what is accepted."""

from pathlib import Path

import pytest
from fixtures import GitFixture

from toki import cli, commands
from toki.adapters import files
from toki.model import (
    OVERRIDABLE_KEYS,
    ConfigError,
    config_from_mapping,
    config_to_mapping,
    overrides_id,
    resolve_config,
)


@pytest.fixture
def repo(tmp_path: Path) -> GitFixture:
    fx = GitFixture(tmp_path / "repo")
    fx.write("src/a.ts", "export const a = 1;\n")
    fx.commit("base")
    return fx


def own_config(fx: GitFixture, text: str) -> Path:
    fx.write(".toki/config.toml", text)
    return fx.root / ".toki" / "config.toml"


def config_of(*argv: str) -> files.LoadedConfig:
    args = cli._parse([*argv, "check"])
    return cli._config_of(args.config, cli._repo_root(args.repo))


def config_file(tmp_path: Path, text: str, name: str = "config.toml") -> Path:
    path = tmp_path / name
    path.write_text(text, encoding="utf-8")
    return path


def test_the_repository_config_is_found_without_config_and_applied(repo: GitFixture) -> None:
    path = own_config(repo, 'extends = "v2"\nsource_roots = ["lib", "packages"]\n')
    (repo.root / "src" / "deep").mkdir()
    loaded = config_of("-C", str(repo.root / "src" / "deep"))  # from below the top too
    v2 = files.read_config("v2").config
    assert loaded.source == str(path)
    assert loaded.config.version == "v2" and loaded.config.source_roots == ("lib", "packages")
    assert loaded.config.embedding_model == v2.embedding_model
    assert loaded.overrides == {"source_roots": ["lib", "packages"]}
    # --config wins over the repository's file.
    chosen = config_of("-C", str(repo.root), "--config", "v1")
    assert (chosen.config.version, chosen.overrides) == ("v1", {})


def test_overrides_are_only_the_values_that_differ_and_their_id_ignores_order(
    tmp_path: Path,
) -> None:
    path = config_file(tmp_path, 'extends = "v2"\nsource_roots = ["src"]\ntime_budget_s = 1800\n')
    assert files.read_config_file(path).overrides == {}  # both are v2's own values
    assert overrides_id({}) is None
    a = {"time_budget_s": 60.0, "source_roots": ["lib"]}
    assert overrides_id(a) == overrides_id(dict(reversed(a.items())))
    assert overrides_id(a) != overrides_id({**a, "time_budget_s": 61.0})


def test_every_overridable_key_is_accepted_without_a_version(tmp_path: Path) -> None:
    path = config_file(
        tmp_path,
        'extends = "v2"\nsource_roots = ["lib"]\ntime_budget_s = 60\n',
    )
    loaded = files.read_config_file(path)
    assert set(loaded.overrides) == set(OVERRIDABLE_KEYS)
    assert loaded.overrides["time_budget_s"] == 60.0  # spelled as the config spells it


def test_judge_keys_are_ignored_and_named_whatever_the_file_extends(tmp_path: Path) -> None:
    """ADR-0035, decision 11 (A6): toki has no judge, so a file's judge keys are ignored, even
    ones that would need a version of their own, on top of any shipped config or in a whole
    file; the shipped configs that still set them load without them."""
    text = 'extends = "v6"\njudge_backend = "api"\nprompt_version = "p7"\nsource_roots = ["lib"]\n'
    loaded = files.read_config_file(config_file(tmp_path, text))
    assert loaded.ignored == ("judge_backend", "prompt_version")
    assert (
        loaded.config
        == files.read_config_file(
            config_file(tmp_path, 'extends = "v6"\nsource_roots = ["lib"]\n', "plain.toml")
        ).config
    )
    assert loaded.overrides == {"source_roots": ["lib"]}
    old = files.read_config_file(config_file(tmp_path, 'extends = "v2"\njudge_backend = "api"\n'))
    assert old.ignored == ("judge_backend",) and old.config == files.load_shipped_config("v2")
    assert old.overrides == {}
    whole = 'version = "mine"\nprompt_version = "p4"\nalignment_threshold = 0.0\n'
    mine = files.read_config_file(config_file(tmp_path, whole, "whole.toml"))
    assert mine.ignored == ("alignment_threshold", "prompt_version")
    assert mine.config == config_from_mapping({"version": "mine"})
    shipped = files.read_config("v5")
    assert "judge_backend" in shipped.ignored and shipped.config.version == "v5"


def test_ignored_judge_keys_give_one_warning(
    repo: GitFixture, capsys: pytest.CaptureFixture[str]
) -> None:
    own_config(repo, 'extends = "v6"\nsweep_judge_budget = 7\n')
    loaded = config_of("-C", str(repo.root))
    said = commands.ignored_keys_warning(loaded)
    assert (
        said is not None
        and "sweep_judge_budget, which toki no longer uses" in said
        and "delete the line" in said
    )
    assert commands.ignored_keys_warning(config_of("-C", str(repo.root), "--config", "v6")) is None
    v5 = commands.ignored_keys_warning(config_of("-C", str(repo.root), "--config", "v5"))
    assert v5 is not None and v5.startswith("shipped config v5 sets ") and "delete" not in v5
    assert cli.main(["history", "-C", str(repo.root), "--home", str(repo.root.parent / "h")]) == 0
    err = capsys.readouterr().err
    assert err.count("warning:") == 1 and f"toki history: warning: {said}" in err


def test_a_key_that_can_change_an_index_needs_a_version_of_its_own(tmp_path: Path) -> None:
    path = config_file(tmp_path, 'extends = "v2"\ntop_k = 5\n')
    with pytest.raises(ConfigError) as e:
        files.read_config_file(path)
    message = str(e.value)
    assert message.startswith(f"{path}: top_k: ")
    assert "version of its own" in message and ", ".join(OVERRIDABLE_KEYS) in message
    path = config_file(tmp_path, 'extends = "v2"\nversion = "v2-shop"\ntop_k = 5\n')
    loaded = files.read_config_file(path)
    assert (loaded.config.version, loaded.config.top_k, loaded.overrides) == ("v2-shop", 5, {})


def test_the_embedding_instruction_needs_a_version_of_its_own(tmp_path: Path) -> None:
    """It changes every vector, so it is no override (A5)."""
    assert "embedding_instruction" not in OVERRIDABLE_KEYS
    path = config_file(tmp_path, 'extends = "v3"\nembedding_instruction = "Find copies."\n')
    with pytest.raises(ConfigError, match=f"^{path}: embedding_instruction: .*version of its own"):
        files.read_config_file(path)
    path = config_file(
        tmp_path, 'extends = "v3"\nversion = "v3-mine"\nembedding_instruction = "Find copies."\n'
    )
    loaded = files.read_config_file(path)
    assert (loaded.config.embedding_instruction, loaded.overrides) == ("Find copies.", {})


def test_a_shipped_version_is_refused_in_a_file_that_extends(tmp_path: Path) -> None:
    path = config_file(tmp_path, 'extends = "v2"\nversion = "v1"\ntop_k = 5\n')
    with pytest.raises(ConfigError, match=f"^{path}: version: 'v1' is a shipped config's"):
        files.read_config_file(path)


def test_a_shipped_version_is_refused_without_extends_unless_the_config_is_that_one() -> None:
    """ADR-0039 d6: a config that takes v2's version with other values would reuse v2's builds,
    and transform. An exact copy of v2 is v2."""
    v2 = config_from_mapping({"version": "v2", "top_k": 4})
    shipped = {"v2": v2}
    whole = config_to_mapping(v2)
    assert resolve_config(whole, shipped) == (v2, {})
    assert resolve_config({"version": "v2", "top_k": 4}, shipped) == (v2, {})
    with pytest.raises(ConfigError, match=r"^version: 'v2' is a shipped config's version, and"):
        resolve_config(whole | {"top_k": 9}, shipped)
    mine = config_from_mapping(whole | {"version": "mine", "top_k": 9})
    assert resolve_config(whole | {"version": "mine", "top_k": 9}, shipped) == (mine, {})


def test_a_file_with_a_shipped_version_and_other_values_is_refused_naming_the_file(
    repo: GitFixture, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    """The repository's own file and one `--config` names alike; `load_config` (experiments)
    reads any version still."""
    text = 'version = "v2"\ntop_k = 9\n'
    said = "version: 'v2' is a shipped config's version, and this file's values differ"
    path = own_config(repo, text)  # the repository's own file
    with pytest.raises(ConfigError, match=f"^{path}: {said}"):
        config_of("-C", str(repo.root))
    other = config_file(tmp_path, text)  # a file --config names
    assert cli.main(["index", "-C", str(repo.root), "--config", str(other)]) == 2
    err = capsys.readouterr().err
    assert f"toki index: bad config: {other}: {said}" in err
    assert 'set extends = "v2"' in err and "a version of its own" in err
    assert files.load_config(other).top_k == 9


_SHIPPED = ", ".join(files.shipped_config_versions())


@pytest.mark.parametrize(
    ("text", "said"),
    [
        ('extends = "v9"\n', f"extends: no shipped config named 'v9'; shipped: {_SHIPPED}"),
        ("extends = 2\n", f"extends: 2 is not a shipped config's name; shipped: {_SHIPPED}"),
        ('extends = "v2"\nsorce_roots = []\n', "did you mean source_roots for sorce_roots?"),
        ('extends = "v2"\ncolour = 1\n', "the keys accepted are version, min_statements"),
        ('extends = "v2"\nmodule_map = "web"\n', "module_map: 'web' is not one of fallback,"),
        ('version = "mine"\ncolour = 1\n', "unknown config keys: colour"),
        ("extends = [\n", "is not valid TOML"),
    ],
)
def test_a_bad_config_file_names_the_file_the_key_and_what_is_accepted(
    tmp_path: Path, text: str, said: str
) -> None:
    path = config_file(tmp_path, text)
    with pytest.raises(ConfigError) as e:
        files.read_config_file(path)
    assert str(e.value).startswith(str(path)) and said in str(e.value)


def test_a_config_file_that_is_not_utf8_names_the_byte(tmp_path: Path) -> None:
    path = tmp_path / "config.toml"
    path.write_bytes(b'extends = "v2"\n\xff\n')
    with pytest.raises(ConfigError) as e:
        files.read_config_file(path)
    assert str(e.value) == f"cannot read {path}: not UTF-8 text at byte 16"


def test_a_bad_repository_config_exits_2_and_fails_a_check_open(
    repo: GitFixture, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = own_config(repo, 'extends = "v2"\ntop_k = 5\n')
    where = ["-C", str(repo.root), "--home", str(tmp_path / "home")]
    assert cli.main(["index", *where]) == 2
    assert f"toki index: bad config: {path}: top_k: " in capsys.readouterr().err
    assert cli.main(["check", *where]) == 0
    out = capsys.readouterr().out
    assert out.startswith("toki check: failed while reading the config")
    assert f"\n  {path}: top_k: " in out


@pytest.mark.parametrize(
    ("table", "said"),
    [
        ('repository = "main"\n', "repository must be a table: a line [repository]"),
        ('[repository]\nmain = ""\n', 'main under [repository] must name a branch, such as "main"'),
        ('[repository]\nbranch = "x"\n', "unknown keys in [repository]: branch"),
    ],
)
def test_a_bad_repository_table_is_refused_and_no_main_is_read(
    repo: GitFixture, table: str, said: str
) -> None:
    path = own_config(repo, f'extends = "v2"\n{table}')
    with pytest.raises(ConfigError) as e:
        files.read_config_file(path)
    assert said in str(e.value)
    assert files.repository_main(repo.root) is None


def test_the_repository_table_names_the_main_branch_and_is_no_part_of_the_config(
    repo: GitFixture,
) -> None:
    own_config(repo, 'extends = "v2"\n[repository]\nmain = "trunk"\n')
    assert files.repository_main(repo.root) == "trunk"
    assert files.repository_config(repo.root).overrides == {}  # type: ignore[union-attr]
