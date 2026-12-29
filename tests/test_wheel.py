"""The built wheel, installed with no checkout on the path (A1): `toki check` is in it, and
so are the config it runs under by default, the instruction texts (A6) and the skills.

The wheel is installed with `--no-deps` into a fresh environment, which borrows this
environment's other packages through a `.pth` file. Nothing is resolved or downloaded, so
the model packages are never fetched; a `.pth` line adds a directory without reading that
directory's own `.pth` files, so the checkout's editable install does not come along.
"""

import os
import shutil
import subprocess
import sys
import sysconfig
from pathlib import Path

import pytest

from toki.adapters import files

CHECKOUT = Path(__file__).resolve().parents[1]


@pytest.fixture(scope="module")
def installed(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """The `bin` directory of a fresh environment holding the built wheel."""
    uv = shutil.which("uv")
    if uv is None:
        pytest.skip("needs uv to build the wheel")
    tmp = tmp_path_factory.mktemp("wheel")
    assert CHECKOUT not in tmp.parents
    _run([uv, "build", "--wheel", "--out-dir", str(tmp / "dist"), str(CHECKOUT)], tmp)
    (wheel,) = (tmp / "dist").glob("toki_check-*.whl")
    venv = tmp / "venv"
    _run([sys.executable, "-m", "venv", "--without-pip", str(venv)], tmp)
    python = venv / "bin" / "python"
    _run([uv, "pip", "install", "--offline", "--no-deps", "--python", str(python), str(wheel)], tmp)
    (site,) = (venv / "lib").glob("python*/site-packages")
    (site / "borrowed.pth").write_text(sysconfig.get_paths()["purelib"] + "\n")
    return venv / "bin"


def _run(cmd: list[str], cwd: Path) -> str:
    env = {k: v for k, v in os.environ.items() if k not in ("PYTHONPATH", "VIRTUAL_ENV")}
    done = subprocess.run(cmd, cwd=cwd, env=env, capture_output=True, text=True, check=False)
    assert done.returncode == 0, done.stderr
    return done.stdout


def test_the_installed_package_is_the_wheel_not_the_checkout(
    installed: Path, tmp_path: Path
) -> None:
    code = "import sys, toki; print(toki.__file__); print(*sys.path, sep='\\n')"
    where, *path = _run([str(installed / "python"), "-c", code], tmp_path).splitlines()
    assert installed.parent in Path(where).parents
    assert not any(Path(p) in (CHECKOUT, CHECKOUT / "src") for p in path if p)


def test_check_is_a_command_of_the_installed_tool(installed: Path, tmp_path: Path) -> None:
    out = _run([str(installed / "toki"), "check", "--help"], tmp_path)
    assert "--commits" in out and "--main" in out and "--wait" in out and "-C PATH" in out


@pytest.mark.parametrize(
    ("extra", "text"), [([], "instructions.md"), (["--decide"], "deciding.md")]
)
def test_the_installed_tool_prints_its_instruction_texts(
    installed: Path, tmp_path: Path, extra: list[str], text: str
) -> None:
    out = _run([str(installed / "toki"), "instructions", *extra], tmp_path)
    assert out == (CHECKOUT / "src" / "toki" / text).read_text(encoding="utf-8")


@pytest.mark.parametrize(
    ("skill", "text"), [("CHECK_SKILL_FILE", "skill.md"), ("TOKI_SKILL_FILE", "toki_skill.md")]
)
def test_the_installed_package_holds_the_skills(
    installed: Path, tmp_path: Path, skill: str, text: str
) -> None:
    """ADR-0045 d1: the skills `toki setup` writes ship in the wheel."""
    code = f"from toki.adapters import files; print(files.skill_text(files.{skill}), end='')"
    out = _run([str(installed / "python"), "-c", code], tmp_path)
    assert out == (CHECKOUT / "src" / "toki" / text).read_text(encoding="utf-8")


def test_the_installed_history_finds_its_default_config(installed: Path, tmp_path: Path) -> None:
    """`toki history` loads the default config from the wheel's own files: `v6`, or `v6-cpu`
    where this environment holds the CPU-only torch, which the installed toki borrows."""
    repo = tmp_path / "repo"
    repo.mkdir()
    _run(["git", "init", "-q", str(repo)], tmp_path)
    home = tmp_path / "home"
    out = _run([str(installed / "toki"), "history", "-C", str(repo), "--home", str(home)], tmp_path)
    default = files.CPU_CONFIG if files.torch_is_cpu_only() else files.DEFAULT_CONFIG
    assert out.startswith(f"toki history: config {default}, ")
    assert "runs: 0 " in out and not home.exists()
