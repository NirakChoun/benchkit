from pathlib import Path
from typing import Any

import pytest

from benchkit.config import ConfigError, load, parse

GOOD: dict[str, Any] = {
    "name": "demo",
    "command": ["./prog", "{version}", "{n}"],
    "sweep": {"version": ["a", "b"], "n": [1, 2, 3]},
}


def test_lists_every_combination() -> None:
    points = list(parse(GOOD).points())
    assert len(points) == 6
    assert points[0] == {"version": "a", "n": 1}
    assert len({tuple(p.values()) for p in points}) == 6


def test_fills_in_the_command() -> None:
    assert parse(GOOD).command_for({"version": "b", "n": 3}) == ["./prog", "b", "3"]


@pytest.mark.parametrize(
    ("change", "message"),
    [
        ({"repeat": 20}, "unknown setting: repeat"),
        ({"name": "../evil"}, "letters, digits"),
        ({"command": "./prog"}, "list of strings"),
        ({"sweep": {}}, "at least one parameter"),
        ({"sweep": {"version": ["a"], "n": []}}, "sweep.n"),
        ({"sweep": {"version": ["a"], "n": [1, 1]}}, "twice"),
        ({"sweep": {"version": ["a"]}}, "uses {n}"),
        ({"sweep": {"version": ["a"], "n": [1], "extra": [1]}}, "sweep.extra is never used"),
        ({"repeats": 0}, "repeats"),
        ({"repeats": True, "warmups": -1}, "warmups|repeats"),
        ({"repeats": 2.5}, "repeats must be a whole number"),
        ({"warmups": 0.5}, "warmups must be a whole number"),
        ({"seed": "x"}, "seed must be a whole number"),
        ({"timeout_s": 0}, "timeout_s"),
        ({"same_answer": "typo"}, "same_answer must be"),
        ({"same_answer": []}, "same_answer must be"),
        ({"timeout_s": float("nan")}, "timeout_s"),
        ({"command": ["./prog", "{version}", "{n"]}, "brace problem"),
        ({"command": ["./prog", "{version}", "{n}", "{}"]}, "empty braces"),
        ({"command": ["./prog", "{version}", "{n:zz}"]}, "can't fill in"),
        ({"sweep": {"version": ["a"], "n": [[1], [2]]}}, "text and numbers"),
        ({"sweep": {"version": ["a"], "n": [True]}}, "text and numbers"),
        ({"command": ["./prog", "{runs}"], "sweep": {"runs": [1]}}, "benchkit uses itself"),
    ],
)
def test_explains_mistakes(change: dict[str, Any], message: str) -> None:
    with pytest.raises(ConfigError, match=message):
        parse(GOOD | change)


def test_double_braces_are_plain_text() -> None:
    experiment = parse(GOOD | {"command": ["./prog", "{version}", "{n:04d}", "{{x}}"]})
    assert experiment.command_for({"version": "a", "n": 3}) == ["./prog", "a", "0003", "{x}"]


def test_explains_a_file_that_is_not_text(tmp_path: Path) -> None:
    file = tmp_path / "bad.toml"
    file.write_bytes(b'name = "\xff"')
    with pytest.raises(ConfigError, match="isn't valid TOML"):
        load(file)
