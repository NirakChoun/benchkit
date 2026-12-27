import sys
from pathlib import Path

import pytest

from benchkit.cli import main


def test_run_then_report(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    program = tmp_path / "prog.py"
    program.write_text(
        "import sys\nprint('time_ns', int(sys.argv[2]) * (1 + (sys.argv[1] == 'a')))"
    )
    file = tmp_path / "demo.toml"
    file.write_text(
        f'name = "demo"\ncommand = ["{sys.executable}", "{program}", "{{v}}", "{{n}}"]\n'
        'repeats = 2\nwarmups = 0\n[sweep]\nv = ["a", "b"]\nn = [10, 20]\n'
    )

    out = tmp_path / "out"
    assert main(["run", str(file), "--out", str(out)]) == 0
    assert main(["report", str(out), "--baseline", "v=a"]) == 0
    assert "speedup" in capsys.readouterr().out
    assert (out / "times.png").exists() and (out / "summary.csv").exists()

    assert main(["run", str(file), "--out", str(out)]) == 2
    assert "already exists" in capsys.readouterr().err


def test_a_bad_file_is_explained(capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["run", "nothing.toml"]) == 2
    assert "can't read nothing.toml" in capsys.readouterr().err


def test_report_works_when_every_run_failed(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    file = tmp_path / "demo.toml"
    file.write_text('name = "demo"\ncommand = ["./missing", "{n}"]\n[sweep]\nn = [1, 2]\n')
    out = tmp_path / "out"
    assert main(["run", str(file), "--out", str(out)]) == 0
    assert main(["report", str(out)]) == 0
    assert "every run failed" in capsys.readouterr().out
    assert not (out / "times.png").exists()
