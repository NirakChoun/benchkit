"""The experiment file: reading, checking, and listing its runs."""

import itertools
import math
import string
import tomllib
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

type Value = str | int | float
type Point = dict[str, Value]

# Names of the columns that benchkit adds to its tables.
RESERVED = {
    "repeat", "status", "time_ns", "checksum", "median_ns", "min_ns", "p95_ns", "runs", "failed",
    "speedup", "median_ns_base", "predicted_ns", "limit", "times_slower",
}  # fmt: skip


class ConfigError(Exception):
    """The experiment file has a mistake. The message says which."""


@dataclass(frozen=True)
class Experiment:
    name: str
    command: tuple[str, ...]
    sweep: dict[str, tuple[Value, ...]]
    repeats: int = 5
    warmups: int = 1
    timeout_s: float = 60.0
    seed: int = 0
    same_answer: str | None = None  # the parameter that must not change the checksum

    def points(self) -> Iterator[Point]:
        """Every combination of the sweep values."""
        for values in itertools.product(*self.sweep.values()):
            yield dict(zip(self.sweep.keys(), values, strict=True))

    def command_for(self, point: Point) -> list[str]:
        return [part.format(**point) for part in self.command]


def load(path: Path) -> Experiment:
    try:
        data = tomllib.loads(path.read_text(encoding="utf-8"))
    except OSError as e:
        raise ConfigError(f"can't read {path}: {e.strerror}") from e
    except (tomllib.TOMLDecodeError, UnicodeDecodeError) as e:
        raise ConfigError(f"{path} isn't valid TOML: {e}") from e
    return parse(data)


def parse(data: dict[str, Any]) -> Experiment:
    known = {"name", "command", "sweep", "repeats", "warmups", "timeout_s", "seed", "same_answer"}
    if unknown := sorted(set(data) - known):
        raise ConfigError(f"unknown setting: {', '.join(unknown)}")
    for key in ("name", "command", "sweep"):
        if key not in data:
            raise ConfigError(f"missing setting: {key}")

    name = data["name"]
    if not isinstance(name, str) or not name or not all(c.isalnum() or c in "-_" for c in name):
        raise ConfigError("name may only contain letters, digits, - and _")

    command = data["command"]
    if not isinstance(command, list) or not command or not all(isinstance(c, str) for c in command):
        raise ConfigError('command must be a list of strings, such as ["./prog", "{n}"]')

    sweep = data["sweep"]
    if not isinstance(sweep, dict) or not sweep:
        raise ConfigError("sweep needs at least one parameter")
    for key, values in sweep.items():
        if key in RESERVED:
            raise ConfigError(f"sweep.{key} is a name that benchkit uses itself, pick another")
        if not isinstance(values, list) or not values:
            raise ConfigError(f"sweep.{key} must be a list with at least one value")
        if not all(is_value(v) for v in values):
            raise ConfigError(f"sweep.{key} may only contain text and numbers")
        if len(set(values)) != len(values):
            raise ConfigError(f"sweep.{key} contains a value twice")

    used = names_in(command)
    if missing := sorted(used - set(sweep)):
        raise ConfigError(f"the command uses {{{missing[0]}}}, but sweep doesn't define it")
    if unused := sorted(set(sweep) - used):
        raise ConfigError(f"sweep.{unused[0]} is never used in the command")

    for key, smallest in (("repeats", 1), ("warmups", 0)):
        value = data.get(key, 1)
        if type(value) is not int or value < smallest:
            raise ConfigError(f"{key} must be a whole number of at least {smallest}")
    if type(data.get("seed", 0)) is not int:
        raise ConfigError("seed must be a whole number")
    if "same_answer" in data and data["same_answer"] not in list(sweep):
        raise ConfigError("same_answer must be the name of a sweep parameter")
    timeout = data.get("timeout_s", 1)
    if type(timeout) not in (int, float) or not 0 < timeout < math.inf:
        raise ConfigError("timeout_s must be a number larger than 0")

    experiment = Experiment(
        name=name,
        command=tuple(command),
        sweep={k: tuple(v) for k, v in sweep.items()},
        **{
            k: data[k]
            for k in ("repeats", "warmups", "timeout_s", "seed", "same_answer")
            if k in data
        },
    )
    # Fill in every command now, so a bad format can't stop the experiment halfway.
    for point in experiment.points():
        try:
            experiment.command_for(point)
        except ValueError as e:
            raise ConfigError(f"can't fill in the command: {e}") from e
    return experiment


def is_value(value: object) -> bool:
    """Text or a finite number. True and False are numbers in Python, but not here."""
    if isinstance(value, bool):
        return False
    return isinstance(value, str) or (isinstance(value, int | float) and math.isfinite(value))


def names_in(command: list[str]) -> set[str]:
    """Every name used in braces, such as n in "{n}"."""
    names: set[str] = set()
    for part in command:
        try:
            fields = [field for _, field, _, _ in string.Formatter().parse(part)]
        except ValueError as e:
            raise ConfigError(f"command part {part!r} has a brace problem: {e}") from e
        if "" in fields:
            raise ConfigError(f"command part {part!r} has empty braces, write a name inside")
        names.update(field for field in fields if field)
    return names
