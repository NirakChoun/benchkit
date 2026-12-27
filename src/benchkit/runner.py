"""Runs an experiment and saves raw results plus everything needed to repeat it."""

import csv
import json
import platform
import random
import subprocess
from collections.abc import Callable
from datetime import UTC, datetime
from pathlib import Path

from benchkit.config import Experiment, Point


def run_once(command: list[str], timeout_s: float) -> tuple[str, float | None]:
    """Returns (status, time in ns). The time is None unless the status is "ok"."""
    try:
        done = subprocess.run(
            command, capture_output=True, encoding="utf-8", errors="replace", timeout=timeout_s
        )
    except subprocess.TimeoutExpired:
        return "timeout", None
    except OSError as e:
        return f"can't start: {e.strerror}", None
    if done.returncode != 0:
        return f"exit code {done.returncode}", None
    return parse_time(done.stdout)


def parse_time(output: str) -> tuple[str, float | None]:
    """Looks for a line like `time_ns 12345`."""
    for line in output.splitlines():
        match line.split():
            case ["time_ns", text]:
                try:
                    value = float(text)
                except ValueError:
                    return "bad output", None
                return ("ok", value) if 0 < value < float("inf") else ("bad output", None)
    return "no time_ns line", None


def run(experiment: Experiment, folder: Path, say: Callable[[str], None] = print) -> Path:
    """Runs everything and returns the path of the raw data."""
    folder.mkdir(parents=True, exist_ok=False)
    points = list(experiment.points())
    (folder / "meta.json").write_text(json.dumps(metadata(experiment), indent=2))

    for point in points:
        for _ in range(experiment.warmups):
            run_once(experiment.command_for(point), experiment.timeout_s)

    plan: list[tuple[int, Point]] = [
        (repeat, point) for repeat in range(experiment.repeats) for point in points
    ]
    random.Random(experiment.seed).shuffle(plan)

    raw = folder / "raw.csv"
    failures = 0
    with raw.open("w", newline="") as file:
        writer = csv.writer(file)
        writer.writerow([*experiment.sweep, "repeat", "status", "time_ns"])
        for repeat, point in plan:
            status, time_ns = run_once(experiment.command_for(point), experiment.timeout_s)
            failures += status != "ok"
            writer.writerow([*point.values(), repeat, status, "" if time_ns is None else time_ns])
            file.flush()  # keep what we have, even if someone presses Ctrl-C
    say(f"{len(plan)} runs, {failures} failed, saved in {raw}")
    return raw


def metadata(experiment: Experiment) -> dict[str, object]:
    return {
        "name": experiment.name,
        "command": list(experiment.command),
        "sweep": {k: list(v) for k, v in experiment.sweep.items()},
        "repeats": experiment.repeats,
        "warmups": experiment.warmups,
        "timeout_s": experiment.timeout_s,
        "seed": experiment.seed,
        "date": datetime.now(UTC).isoformat(timespec="seconds"),
        "machine": platform.machine(),
        "cpu": cpu_name(),
        "os": platform.platform(),
        "compiler": first_line(["cc", "--version"]),
        "git_commit": first_line(["git", "rev-parse", "HEAD"]),
        "git_dirty": bool(first_line(["git", "status", "--porcelain"])),
    }


def cpu_name() -> str:
    if platform.system() == "Darwin":
        return first_line(["sysctl", "-n", "machdep.cpu.brand_string"])
    try:
        for line in Path("/proc/cpuinfo").read_text().splitlines():
            if line.startswith("model name"):
                return line.split(":", 1)[1].strip()
    except OSError:
        pass
    return platform.processor()


def first_line(command: list[str]) -> str:
    """The first line that a command prints, or "" if it doesn't work here."""
    try:
        done = subprocess.run(command, capture_output=True, text=True, timeout=10)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return done.stdout.partition("\n")[0] if done.returncode == 0 else ""
