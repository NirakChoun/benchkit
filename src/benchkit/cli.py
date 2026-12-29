"""The benchkit command."""

import argparse
import sys
from pathlib import Path

import pandas as pd

from benchkit import config, model, report, runner


def main(arguments: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="benchkit", description="Reproducible experiments.")
    commands = parser.add_subparsers(dest="action", required=True)

    run = commands.add_parser("run", help="run an experiment file")
    run.add_argument("config", type=Path)
    run.add_argument("--out", type=Path, help="results folder (default: results/<name>)")

    show = commands.add_parser("report", help="table and plot from saved results")
    show.add_argument("folder", type=Path)
    show.add_argument("--x", help="parameter for the x axis (default: the last one)")
    show.add_argument("--baseline", metavar="PARAMETER=VALUE", help="add a speedup column")

    guess = commands.add_parser("predict", help="compare results with the model")
    guess.add_argument("machine", type=Path)
    guess.add_argument("kernel", choices=sorted(model.KERNELS))
    guess.add_argument("folder", type=Path)

    options = parser.parse_args(arguments)
    if options.action == "predict":
        return predict(options)
    try:
        if options.action == "run":
            experiment = config.load(options.config)
            folder = options.out or Path("results") / experiment.name
            runner.run(experiment, folder)
        else:
            folder = options.folder
            make_report(folder, options.x, options.baseline)
        problems = report.wrong_answers(*report.load_raw(folder))
    except (config.ConfigError, FileNotFoundError, ValueError) as e:
        print(f"benchkit: {e}", file=sys.stderr)
        return 2
    except FileExistsError as e:
        print(f"benchkit: {e.filename} already exists, use --out", file=sys.stderr)
        return 2
    for problem in problems:
        print(f"benchkit: {problem}", file=sys.stderr)
    return 1 if problems else 0


def predict(options: argparse.Namespace) -> int:
    try:
        machine = model.Machine.load(options.machine)
        raw, meta = report.load_raw(options.folder)
        table = report.summarize(raw, list(meta["sweep"]))
        result = model.compare(table, options.kernel, machine)
    except (OSError, ValueError, TypeError) as e:
        print(f"benchkit: {e}", file=sys.stderr)
        return 2
    result = result.drop(columns=["min_ns", "p95_ns", "runs", "failed"])
    print(f"ESTIMATED for {machine.name}, MEASURED on {meta['cpu']}")
    print(result.to_string(index=False, float_format=lambda v: f"{v:.4g}"))
    return 0


def make_report(folder: Path, x: str | None, baseline: str | None) -> None:
    raw, meta = report.load_raw(folder)
    keys = list(meta["sweep"])
    x = x or keys[-1]
    if x not in keys:
        raise ValueError(f"no parameter called {x!r}, choose from {', '.join(keys)}")

    table = report.summarize(raw, keys)
    if baseline:
        key, _, value = baseline.partition("=")
        if key not in keys:
            raise ValueError(f"no parameter called {key!r}, choose from {', '.join(keys)}")
        table = report.add_speedup(table, key, value)

    table.to_csv(folder / "summary.csv", index=False)
    lines = [k for k in keys if k != x]
    if table["runs"].sum() == 0:
        print("every run failed, so there is no plot: see the status column in raw.csv")
    elif len(lines) <= 1 and pd.api.types.is_numeric_dtype(table[x]):
        report.plot_times(table, x, lines[0] if lines else None, meta, folder / "times.png")
    print(f"{meta['name']} on {meta['cpu']}, {meta['repeats']} runs each, {meta['date']}")
    print(table.to_string(index=False, float_format=lambda v: f"{v:.4g}"))
