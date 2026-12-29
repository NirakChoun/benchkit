import csv
import json
import sys
from pathlib import Path

import pytest

from benchkit.config import parse
from benchkit.runner import run, run_once

FAKE = """
import sys, time
kind = sys.argv[1]
if kind == "good": print("hello"); print("time_ns 125")
if kind == "crash": sys.exit(3)
if kind == "silent": pass
if kind == "garbage": print("time_ns fast")
if kind == "hang": time.sleep(60)
if kind == "binary": sys.stdout.buffer.write(b"\\xff\\xfe\\ntime_ns 125\\n")
"""


@pytest.mark.parametrize(
    ("kind", "expected"),
    [
        ("good", ("ok", 125.0)),
        ("crash", ("exit code 3", None)),
        ("silent", ("no time_ns line", None)),
        ("garbage", ("bad output", None)),
        ("hang", ("timeout", None)),
        ("binary", ("ok", 125.0)),
    ],
)
def test_every_kind_of_failure(kind: str, expected: tuple[str, float | None]) -> None:
    timeout = 1.0 if kind == "hang" else 30.0
    assert run_once([sys.executable, "-c", FAKE, kind], timeout)[:2] == expected


def test_a_missing_program_is_a_result() -> None:
    result = run_once(["./does-not-exist"], 1)
    assert result.status.startswith("can't start") and result.time_ns is None


def test_failures_are_kept(tmp_path: Path) -> None:
    fake = tmp_path / "fake.py"
    fake.write_text(FAKE)
    experiment = parse(
        {
            "name": "demo",
            "command": [sys.executable, str(fake), "{kind}"],
            "repeats": 2,
            "warmups": 0,
            "sweep": {"kind": ["good", "crash"]},
        }
    )

    raw = run(experiment, tmp_path / "out", say=lambda _: None)
    rows = list(csv.DictReader(raw.open()))
    assert len(rows) == 4
    assert sorted(r["status"] for r in rows) == ["exit code 3"] * 2 + ["ok"] * 2
    meta = json.loads((tmp_path / "out" / "meta.json").read_text())
    assert meta["repeats"] == 2 and meta["timeout_s"] == 60

    with pytest.raises(FileExistsError):
        run(experiment, tmp_path / "out")
