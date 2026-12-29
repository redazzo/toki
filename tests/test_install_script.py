"""`install.sh`: which `uv tool install` it would run for each answer, by `--dry-run`."""

import os
import platform
import pty
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "install.sh"
INSTALL = "uv tool install --reinstall-package toki-check"
LOCAL = "toki-check[local] @ git+https://github.com/redazzo/toki"
LOCAL_CPU = "toki-check[local-cpu] @ git+https://github.com/redazzo/toki"
REMOTE = "toki-check[hosted] @ git+https://github.com/redazzo/toki"

linux = pytest.mark.skipif(platform.system() != "Linux", reason="torch has two builds on Linux")
no_card = pytest.mark.skipif(
    Path("/proc/driver/nvidia/version").exists(), reason="this machine has an NVIDIA driver"
)


def _stub(folder: Path, name: str, script: str) -> None:
    tool = folder / name
    tool.write_text(f"#!/bin/sh\n{script}\n")
    tool.chmod(0o755)


@pytest.fixture
def tools(tmp_path: Path) -> Path:
    """A folder to go first on the PATH, with a `uv` and an `nvidia-smi` that fail, so no
    result depends on the machine's own: no toki is installed and no card answers."""
    _stub(tmp_path, "uv", "exit 1")
    _stub(tmp_path, "nvidia-smi", "exit 9")
    return tmp_path


def _run(tools: Path, *args: str, **env: str) -> subprocess.CompletedProcess[str]:
    """The script with `--dry-run` and `tools` first on the PATH. Its output is captured, so
    it has no terminal to ask on."""
    full = {"PATH": f"{tools}:/usr/bin:/bin", **env}
    return subprocess.run(
        ["sh", str(SCRIPT), "--dry-run", *args], capture_output=True, text=True, env=full
    )


def _command(result: subprocess.CompletedProcess[str]) -> str:
    assert result.returncode == 0, result.stderr
    return result.stdout.strip().splitlines()[-1]


def test_remote_installs_the_package_without_the_local_extra(tools: Path) -> None:
    assert _command(_run(tools, "--remote")) == f"Running: {INSTALL} {REMOTE}"


@linux
def test_local_with_cpu_takes_the_extra_with_torchs_cpu_build(tools: Path) -> None:
    assert _command(_run(tools, "--local", "--cpu")) == (
        f"Running: {INSTALL} --reinstall-package torch {LOCAL_CPU}"
    )


def _install(tools: Path, *args: str) -> str:
    """What the script prints when it runs for real with a `uv` that installs nothing and
    succeeds."""
    _stub(tools, "uv", "exit 0")
    env = {"PATH": f"{tools}:/usr/bin:/bin"}
    done = subprocess.run(["sh", str(SCRIPT), *args], capture_output=True, text=True, env=env)
    assert done.returncode == 0, done.stderr
    return done.stdout


@linux
def test_after_an_install_with_the_cpu_build_it_names_the_config_toki_then_uses(
    tools: Path,
) -> None:
    """ADR-0048, decision 5. Not before the install, which may fail, nor of a toki pinned to
    a tag, which may be older than the config (`--ref main` is no pin), nor of any other build."""
    said = "toki uses the config v6-cpu by default"
    assert said in _install(tools, "--local", "--cpu")
    assert said in _install(tools, "--local", "--cpu", "--ref", "main")
    assert said not in _install(tools, "--local", "--cpu", "--ref", "v0.11.0")
    assert said not in _install(tools, "--local", "--gpu")
    assert said not in _install(tools, "--remote")
    assert said not in _run(tools, "--local", "--cpu").stdout  # a dry run installs nothing


def test_local_with_gpu_takes_torchs_default_build(tools: Path) -> None:
    assert _command(_run(tools, "--local", "--gpu")) == (
        f"Running: {INSTALL} --reinstall-package torch {LOCAL}"
    )


@linux
def test_a_working_nvidia_smi_means_the_cuda_build(tools: Path) -> None:
    _stub(tools, "nvidia-smi", "exit 0")
    result = _run(tools, "--local")
    assert "Found an NVIDIA card" in result.stdout
    assert LOCAL in _command(result)


@linux
@no_card
def test_a_failing_nvidia_smi_means_the_cpu_build(tools: Path) -> None:
    result = _run(tools, "--local")
    assert "Found no NVIDIA card" in result.stdout
    assert LOCAL_CPU in _command(result)


def test_with_no_terminal_and_no_answer_it_installs_for_local_models_and_says_so(
    tools: Path,
) -> None:
    result = _run(tools)
    assert "No terminal to ask on: installing for local models" in result.stdout
    assert "toki-check[local" in _command(result)


def _answer_on_a_terminal(tools: Path, answer: str) -> str:
    """What the script prints when it is piped to `sh`, as from curl, on a terminal where a
    person types `answer`: its input is the pipe, so it must ask on the terminal itself."""
    pid, terminal = pty.fork()
    if pid == 0:
        piped = f'cat "{SCRIPT}" | sh -s -- --dry-run'
        os.execve("/bin/sh", ["sh", "-c", piped], {"PATH": f"{tools}:/usr/bin:/bin"})
    os.write(terminal, f"{answer}\n".encode())
    seen = b""
    while True:
        try:
            chunk = os.read(terminal, 4096)
        except OSError:  # the terminal closes when the script ends
            break
        if not chunk:
            break
        seen += chunk
    os.waitpid(pid, 0)
    os.close(terminal)
    return seen.decode()


@pytest.mark.parametrize(("answer", "requirement"), [("2", REMOTE), ("", "toki-check[local")])
def test_on_a_terminal_it_asks_and_an_empty_answer_is_local(
    tools: Path, answer: str, requirement: str
) -> None:
    seen = _answer_on_a_terminal(tools, answer)
    assert "Choose 1 or 2 [1]:" in seen
    assert requirement in seen.splitlines()[-1]


def test_on_a_terminal_the_default_is_what_was_installed(tools: Path) -> None:
    _install_a_toki(tools, "hosted")
    seen = _answer_on_a_terminal(tools, "")
    assert "Choose 1 or 2 [2]:" in seen
    assert REMOTE in seen.splitlines()[-1]


def _install_a_toki(
    tools: Path, extra: str | None, *, finished: bool = True, rev: str = ""
) -> None:
    """Makes `uv tool dir` name a tool directory that holds a toki installed with `extra`
    (or with none, as the plain command installs it), with uv's receipt when `finished`,
    pinned to `rev` as uv writes it."""
    folder = tools / "tools" / "toki-check"
    folder.mkdir(parents=True)
    extras = f' extras = ["{extra}"],' if extra else ""
    git = "https://github.com/redazzo/toki" + (f"?rev={rev}" if rev else "")
    if finished:
        (folder / "uv-receipt.toml").write_text(
            f'[tool]\nrequirements = [{{ name = "toki-check",{extras} git = "{git}" }}]\n'
        )
    _stub(tools, "uv", f"echo {tools / 'tools'}")


@pytest.mark.parametrize(("extra", "requirement"), [("hosted", REMOTE), ("local", LOCAL)])
def test_with_no_terminal_an_upgrade_keeps_what_was_installed(
    tools: Path, extra: str, requirement: str
) -> None:
    _install_a_toki(tools, extra)
    result = _run(tools)
    assert "keeping the" in result.stdout and "changes that" in result.stdout
    assert requirement in _command(result)


@pytest.mark.parametrize("finished", [True, False])
def test_a_toki_nobody_chose_hosted_models_for_is_not_kept_as_one(
    tools: Path, finished: bool
) -> None:
    """The plain command of older guides, or an install cut off before uv's receipt."""
    _install_a_toki(tools, None, finished=finished)
    result = _run(tools)
    assert "installing for local models" in result.stdout
    assert "toki-check[local" in _command(result)


@linux
@pytest.mark.parametrize(
    ("extra", "card", "requirement"),
    [("local", "exit 9", LOCAL), ("local-cpu", "exit 0", LOCAL_CPU)],
)
def test_an_upgrade_keeps_the_torch_build_whatever_card_it_sees(
    tools: Path, extra: str, card: str, requirement: str
) -> None:
    _install_a_toki(tools, extra)
    _stub(tools, "nvidia-smi", card)
    result = _run(tools)
    assert "Keeping the torch build" in result.stdout
    assert requirement in _command(result)


@linux
def test_an_option_changes_the_torch_build_of_an_install(tools: Path) -> None:
    _install_a_toki(tools, "local-cpu")
    assert LOCAL in _command(_run(tools, "--gpu"))


def test_the_environment_answers_and_an_option_wins_over_it(tools: Path) -> None:
    assert REMOTE in _command(_run(tools, TOKI_MODELS="remote"))
    both = _run(tools, "--local", "--gpu", TOKI_MODELS="remote", TOKI_TORCH="cpu")
    assert LOCAL in _command(both)


@pytest.mark.parametrize(("rev", "pin"), [("v0.12.0", "v0.12.0"), ("fix%2Fthing", "fix/thing")])
def test_an_upgrade_keeps_the_pin_of_the_install_and_a_ref_moves_it(
    tools: Path, rev: str, pin: str
) -> None:
    _install_a_toki(tools, "hosted", rev=rev)
    kept = _run(tools)
    assert f"Keeping the toki here on {pin}" in kept.stdout
    assert _command(kept).endswith(f"{REMOTE}@{pin}")
    assert _command(_run(tools, "--ref", "main")).endswith(f"{REMOTE}@main")


def test_a_toki_under_its_old_package_name_stops_the_script_with_the_step(tools: Path) -> None:
    old = tools / "tools" / "toki"
    old.mkdir(parents=True)
    (old / "uv-receipt.toml").write_text("[tool]\n")
    _stub(tools, "uv", f"echo {tools / 'tools'}")
    result = _run(tools, "--remote")
    assert result.returncode == 2
    assert "`uv tool uninstall toki`, then run this again" in result.stderr


def test_a_ref_is_installed_in_place_of_the_main_branch(tools: Path) -> None:
    assert _command(_run(tools, "--remote", "--ref", "v0.12.0")).endswith(f"{REMOTE}@v0.12.0")


@pytest.mark.parametrize(
    ("args", "env", "said"),
    [
        (["--bogus"], {}, "unknown option --bogus: run it with --help"),
        (["--ref"], {}, "--ref needs a tag, branch or commit: give one"),
        ([], {"TOKI_MODELS": "both"}, "TOKI_MODELS is 'both': set it to local or remote"),
        ([], {"TOKI_TORCH": "amd"}, "TOKI_TORCH is 'amd': set it to gpu or cpu"),
    ],
)
def test_a_wrong_answer_exits_2_and_says_the_step(
    tools: Path, args: list[str], env: dict[str, str], said: str
) -> None:
    result = _run(tools, *args, **env)
    assert result.returncode == 2
    assert said in result.stderr
    assert "Running:" not in result.stdout


def test_the_script_is_executable() -> None:
    assert os.access(SCRIPT, os.X_OK)
