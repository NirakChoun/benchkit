"""The experiment file: reading, checking, and listing its runs."""

import itertools
import string
import tomllib
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any

type Value = str | int | float
type Point = dict[str, Value]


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

    def points(self) -> Iterator[Point]:
        """Every combination of the sweep values."""
        for values in itertools.product(*self.sweep.values()):
            yield dict(zip(self.sweep.keys(), values, strict=True))

    def command_for(self, point: Point) -> list[str]:
        return [part.format(**point) for part in self.command]


def load(path: Path) -> Experiment:
    try:
        data = tomllib.loads(path.read_text())
    except OSError as e:
        raise ConfigError(f"can't read {path}: {e.strerror}") from e
    except tomllib.TOMLDecodeError as e:
        raise ConfigError(f"{path} isn't valid TOML: {e}") from e
    return parse(data)


def parse(data: dict[str, Any]) -> Experiment:
    known = {"name", "command", "sweep", "repeats", "warmups", "timeout_s", "seed"}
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
        if not isinstance(values, list) or not values:
            raise ConfigError(f"sweep.{key} must be a list with at least one value")
        if len(set(values)) != len(values):
            raise ConfigError(f"sweep.{key} contains a value twice")

    used = {field for part in command for _, field, _, _ in string.Formatter().parse(part) if field}
    if missing := sorted(used - set(sweep)):
        raise ConfigError(f"the command uses {{{missing[0]}}}, but sweep doesn't define it")
    if unused := sorted(set(sweep) - used):
        raise ConfigError(f"sweep.{unused[0]} is never used in the command")

    for key, smallest in (("repeats", 1), ("warmups", 0), ("timeout_s", 0)):
        value = data.get(key, 1)
        if isinstance(value, bool) or not isinstance(value, int | float) or value < smallest:
            raise ConfigError(f"{key} must be a number of at least {smallest}")

    return Experiment(
        name=name,
        command=tuple(command),
        sweep={k: tuple(v) for k, v in sweep.items()},
        **{k: data[k] for k in ("repeats", "warmups", "timeout_s", "seed") if k in data},
    )
