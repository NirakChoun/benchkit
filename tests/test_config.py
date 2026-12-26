from typing import Any

import pytest

from benchkit.config import ConfigError, parse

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
    ],
)
def test_explains_mistakes(change: dict[str, Any], message: str) -> None:
    with pytest.raises(ConfigError, match=message):
        parse(GOOD | change)
