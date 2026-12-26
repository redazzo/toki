from importlib.metadata import version

import pytest

from toki import cli


def test_cli_runs_and_reports_its_version(capsys: pytest.CaptureFixture[str]) -> None:
    assert cli.main([]) == 0
    capsys.readouterr()  # the start guide
    with pytest.raises(SystemExit) as exc:
        cli.main(["--version"])
    assert exc.value.code == 0
    assert capsys.readouterr().out.strip() == f"toki {version('toki-check')}"
