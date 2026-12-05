"""The home and its lock (ADR-0021 decision 2; ADR-0022 decisions 7 and 8)."""

import subprocess
import sys
import textwrap
import threading
import time
from pathlib import Path

import pytest

from toki.adapters import home
from toki.adapters.sqlite_store import SqliteStore
from toki.model import BuildKey


@pytest.fixture
def no_env(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> Path:
    """No `TOKI_HOME` or `XDG_DATA_HOME`, and a home directory of the test's own."""
    monkeypatch.delenv("TOKI_HOME", raising=False)
    monkeypatch.delenv("XDG_DATA_HOME", raising=False)
    monkeypatch.setenv("HOME", str(tmp_path / "user"))
    return tmp_path / "user"


def test_the_default_home_is_toki_home_then_xdg_then_local_share(
    no_env: Path, monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    assert home.default_home() == no_env / ".local/share/toki"
    monkeypatch.setenv("XDG_DATA_HOME", "relative/data")  # the XDG spec says to ignore it
    assert home.default_home() == no_env / ".local/share/toki"
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "data"))
    assert home.default_home() == tmp_path / "data/toki"
    monkeypatch.setenv("TOKI_HOME", "")  # empty counts as unset
    assert home.default_home() == tmp_path / "data/toki"
    monkeypatch.setenv("TOKI_HOME", str(tmp_path / "mine"))
    assert home.default_home() == tmp_path / "mine"


def test_home_for_takes_the_flag_first(no_env: Path, tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    assert home.home_for(None, repo) == (no_env / ".local/share/toki").resolve()
    assert home.home_for(tmp_path / "h", repo) == (tmp_path / "h").resolve()


@pytest.mark.parametrize("where", [".", "deep/inside"])
def test_a_home_inside_the_repository_checked_is_refused(tmp_path: Path, where: str) -> None:
    repo = tmp_path / "repo"
    with pytest.raises(home.StepError) as e:
        home.home_for(repo / where, repo)
    assert e.value.stage == "home" and "inside the repository checked" in str(e.value)


def test_a_home_inside_tokis_checkout_is_refused(tmp_path: Path) -> None:
    checkout = home._toki_checkout()
    if checkout is None:
        pytest.skip("toki runs from an installed copy, which has no checkout to protect")
    with pytest.raises(home.StepError) as e:
        home.home_for(checkout / "data", tmp_path / "repo")
    assert "inside toki's checkout" in str(e.value)


def test_a_home_inside_another_working_tree_is_allowed(tmp_path: Path) -> None:
    """Some people keep their home directory as a working tree of their dotfiles."""
    dotfiles = tmp_path / "user"
    (dotfiles / ".git").mkdir(parents=True)
    chosen = dotfiles / ".local/share/toki"
    assert home.home_for(chosen, dotfiles / "code/repo") == chosen.resolve()


def test_key_lock_differs_per_commit_and_key(tmp_path: Path) -> None:
    key = BuildKey("v2", "hf:model@rev", 1)
    one = home.key_lock(tmp_path, "abc", key)
    assert one.parent == tmp_path / "locks" and one == home.key_lock(tmp_path, "abc", key)
    others = {
        home.key_lock(tmp_path, "abd", key),
        home.key_lock(tmp_path, "abc", BuildKey("v1", "hf:model@rev", 1)),
        home.key_lock(tmp_path, "abc", BuildKey("v2", "hf:other@rev", 1)),
        home.key_lock(tmp_path, "abc", BuildKey("v2", "hf:model@rev", 2)),
    }
    assert one not in others and len(others) == 4


def _later(target: object) -> threading.Thread:
    thread = threading.Thread(target=target)  # type: ignore[arg-type]
    thread.start()
    return thread


def test_shared_holders_run_side_by_side(tmp_path: Path, fast_poll: None) -> None:
    lock = tmp_path / "lock"
    inside = threading.Barrier(2, timeout=5)

    def user() -> None:
        with home.locked(lock, 5, shared=True):
            inside.wait()  # breaks, failing the test, unless both hold it at once

    threads = [_later(user), _later(user)]
    for t in threads:
        t.join(10)
    assert not inside.broken and not any(t.is_alive() for t in threads)


@pytest.mark.parametrize(
    ("first_shared", "second_shared"), [(True, False), (False, True), (False, False)]
)
def test_exclusive_and_shared_wait_for_each_other(
    tmp_path: Path, fast_poll: None, first_shared: bool, second_shared: bool
) -> None:
    """Exclusive beside shared, or a second run beside the first: the second one waits."""
    lock = tmp_path / "lock"
    order: list[str] = []
    started = threading.Event()

    def second() -> None:
        with home.locked(lock, 5, started.set, shared=second_shared):
            order.append("second")

    with home.locked(lock, 5, shared=first_shared):
        thread = _later(second)
        assert started.wait(5)  # the second one is waiting, not inside
        order.append("first")
    thread.join(5)
    assert not thread.is_alive() and order == ["first", "second"]


def test_a_queue_of_healthy_runs_does_not_time_out(tmp_path: Path, fast_poll: None) -> None:
    """Three runs of 0.4 s each, a 0.6 s limit: the last waits 0.8 s, but no run is stuck."""
    lock = tmp_path / "lock"
    errors: list[Exception] = []

    def run() -> None:
        try:
            with home.locked(lock, 0.6):
                time.sleep(0.4)
        except Exception as e:
            errors.append(e)

    threads = [_later(run) for _ in range(3)]
    for t in threads:
        t.join(10)
    assert not any(t.is_alive() for t in threads) and errors == []


@pytest.mark.parametrize("shared", [True, False])
def test_try_locked_is_false_while_another_holds_it(tmp_path: Path, shared: bool) -> None:
    lock = tmp_path / "lock"
    with home.locked(lock, 5, shared=shared), home.try_locked(lock) as free:
        assert not free


def test_try_locked_is_true_when_free_and_holds_it_meanwhile(
    tmp_path: Path, fast_poll: None
) -> None:
    lock = tmp_path / "lock"
    with home.try_locked(lock) as free:
        assert free
        with pytest.raises(home.StepError) as e, home.locked(lock, 0.1, shared=True):
            pass
        assert e.value.stage == "lock"
    with home.locked(lock, 0.1):  # let go at the end
        pass


_WRITER = textwrap.dedent(
    """
    import sys
    from toki.adapters.sqlite_store import SqliteStore
    from toki.model import Confidence, Judgement, Verdict
    name, path = sys.argv[1], sys.argv[2]
    judgement = Judgement(Verdict.NOT_SIMILAR, Confidence.LOW, "", "r")
    with SqliteStore(path) as store:
        for n in range(200):
            store.put_verdict(f"{name}-{n}", "v", judgement)
    """
)


def test_two_processes_open_and_write_one_new_store_at_once(tmp_path: Path) -> None:
    """Two checks of one repository write verdicts side by side: the store is safe for it
    (WAL, transactions that begin with their write, and a wait for SQLite's write lock)."""
    path = tmp_path / "data/store.sqlite"
    procs = [
        subprocess.Popen(
            [sys.executable, "-c", _WRITER, name, str(path)], stderr=subprocess.PIPE, text=True
        )
        for name in ("a", "b")
    ]
    for p in procs:
        _, err = p.communicate(timeout=60)
        assert p.returncode == 0, err
    with SqliteStore(path) as store:
        assert all(store.get_verdict(f"{n}-199", "v") for n in ("a", "b"))
