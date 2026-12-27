"""`install.sh`: which `uv tool install` it would run for each answer, by `--dry-run`."""

import os
import platform
import subprocess
from pathlib import Path

import pytest

SCRIPT = Path(__file__).resolve().parent.parent / "install.sh"
INSTALL = "uv tool install --reinstall-package toki-check"
CPU_INDEX = "--index https://download.pytorch.org/whl/cpu"
LOCAL = "toki-check[local] @ git+https://github.com/redazzo/toki"
REMOTE = "toki-check @ git+https://github.com/redazzo/toki"

linux = pytest.mark.skipif(platform.system() != "Linux", reason="torch has two builds on Linux")
no_card = pytest.mark.skipif(
    Path("/proc/driver/nvidia/version").exists(), reason="this machine has an NVIDIA driver"
)


def _run(*args: str, path: Path | None = None, **env: str) -> subprocess.CompletedProcess[str]:
    """The script with `--dry-run` and only `path` (else nothing but the system's tools) on
    the PATH, so the machine's own `nvidia-smi` and `uv` are not seen. Its output is
    captured, so it has no terminal to ask on."""
    base = "/usr/bin:/bin"
    full = {"PATH": f"{path}:{base}" if path else base, **env}
    return subprocess.run(
        ["sh", str(SCRIPT), "--dry-run", *args], capture_output=True, text=True, env=full
    )


def _command(result: subprocess.CompletedProcess[str]) -> str:
    assert result.returncode == 0, result.stderr
    return result.stdout.strip().splitlines()[-1]


def _nvidia_smi(folder: Path, exit_code: int) -> Path:
    tool = folder / "nvidia-smi"
    tool.write_text(f"#!/bin/sh\nexit {exit_code}\n")
    tool.chmod(0o755)
    return folder


def test_remote_installs_the_package_without_the_local_extra() -> None:
    assert _command(_run("--remote")) == f"Running: {INSTALL} {REMOTE}"


@linux
def test_local_with_cpu_names_torchs_cpu_index() -> None:
    assert _command(_run("--local", "--cpu")) == (
        f"Running: {INSTALL} --reinstall-package torch {CPU_INDEX} {LOCAL}"
    )


def test_local_with_gpu_takes_torchs_default_build() -> None:
    assert (
        _command(_run("--local", "--gpu"))
        == f"Running: {INSTALL} --reinstall-package torch {LOCAL}"
    )


@linux
def test_a_working_nvidia_smi_means_the_cuda_build(tmp_path: Path) -> None:
    result = _run("--local", path=_nvidia_smi(tmp_path, 0))
    assert "Found an NVIDIA card" in result.stdout
    assert CPU_INDEX not in _command(result)


@linux
@no_card
def test_a_failing_nvidia_smi_means_the_cpu_build(tmp_path: Path) -> None:
    result = _run("--local", path=_nvidia_smi(tmp_path, 9))
    assert "Found no NVIDIA card" in result.stdout
    assert CPU_INDEX in _command(result)


def test_with_no_terminal_and_no_answer_it_installs_for_local_models_and_says_so() -> None:
    result = _run()
    assert "No terminal to ask on" in result.stdout
    assert LOCAL in _command(result)


def _uv_with_a_toki(folder: Path, *, torch: bool) -> Path:
    """A PATH folder whose `uv tool dir` names a tool directory that holds a toki."""
    packages = folder / "tools" / "toki-check" / "lib" / "python3.12" / "site-packages"
    (packages / "torch" if torch else packages).mkdir(parents=True)
    tool = folder / "uv"
    tool.write_text(f"#!/bin/sh\necho {folder / 'tools'}\n")
    tool.chmod(0o755)
    return folder


@pytest.mark.parametrize(("torch", "requirement"), [(False, REMOTE), (True, LOCAL)])
def test_with_no_terminal_an_upgrade_keeps_what_was_installed(
    tmp_path: Path, torch: bool, requirement: str
) -> None:
    result = _run(path=_uv_with_a_toki(tmp_path, torch=torch))
    assert "keeping the" in result.stdout
    assert requirement in _command(result)


def test_the_environment_answers_and_an_option_wins_over_it() -> None:
    assert REMOTE in _command(_run(TOKI_MODELS="remote"))
    assert LOCAL in _command(_run("--local", "--gpu", TOKI_MODELS="remote", TOKI_TORCH="cpu"))


def test_a_ref_is_installed_in_place_of_the_main_branch() -> None:
    assert _command(_run("--remote", "--ref", "v0.12.0")).endswith(f"{REMOTE}@v0.12.0")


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
    args: list[str], env: dict[str, str], said: str
) -> None:
    result = _run(*args, **env)
    assert result.returncode == 2
    assert said in result.stderr
    assert "Running:" not in result.stdout


def test_the_script_is_executable() -> None:
    assert os.access(SCRIPT, os.X_OK)
