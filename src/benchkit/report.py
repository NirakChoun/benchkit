"""Summaries and plots. Reads only the saved files."""

import json
from pathlib import Path
from typing import Any

import matplotlib
import pandas as pd

matplotlib.use("Agg")  # draw to files, no window needed
import matplotlib.pyplot as plt  # noqa: E402


def load_raw(folder: Path) -> tuple[pd.DataFrame, dict[str, Any]]:
    meta: dict[str, Any] = json.loads((folder / "meta.json").read_text())
    # Text stays text: without this, pandas turns "1.10" into 1.1 and "NA" into nothing.
    text = {
        k: str for k, values in meta["sweep"].items() if any(isinstance(v, str) for v in values)
    }
    text["checksum"] = str
    raw = pd.read_csv(
        folder / "raw.csv", dtype=text, keep_default_na=False, na_values={"time_ns": [""]}
    )
    return raw, meta


def wrong_answers(raw: pd.DataFrame, meta: dict[str, Any]) -> list[str]:
    """Problems with the checksums, if the experiment asked for a comparison."""
    same = meta.get("same_answer")
    if same is None:
        return []
    good = raw[raw["status"] == "ok"]
    if (good["checksum"] == "").any():
        return ["same_answer is set, but some runs printed no checksum"]
    others = [key for key in meta["sweep"] if key != same]
    problems = []
    for values, rows in good.groupby(others) if others else [((), good)]:
        if rows["checksum"].nunique() > 1:
            where = ", ".join(f"{k}={v}" for k, v in zip(others, values, strict=True))
            answers = rows.groupby(same)["checksum"].unique()
            shown = "; ".join(f"{name}: {', '.join(found)}" for name, found in answers.items())
            problems.append(f"different answers{' at ' + where if where else ''} ({shown})")
    return problems


def summarize(raw: pd.DataFrame, keys: list[str]) -> pd.DataFrame:
    """One row per configuration. Failed runs are counted, never dropped in silence."""
    good = raw[raw["status"] == "ok"]
    times = good.groupby(keys)["time_ns"]
    table = pd.DataFrame(
        {
            "median_ns": times.median(),
            "min_ns": times.min(),
            "p95_ns": times.quantile(0.95),
            "runs": times.size(),
        }
    )

    failed = raw[raw["status"] != "ok"].groupby(keys).size()
    # The union keeps configurations where every single run failed.
    table = table.reindex(table.index.union(failed.index))
    table["runs"] = table["runs"].fillna(0).astype(int)
    table["failed"] = failed.reindex(table.index).fillna(0).astype(int)
    return table.reset_index()


def add_speedup(table: pd.DataFrame, key: str, baseline: str) -> pd.DataFrame:
    """Adds median time of the baseline divided by median time of this row."""
    others = [
        c
        for c in table.columns
        if c not in {key, "median_ns", "min_ns", "p95_ns", "runs", "failed"}
    ]
    # The baseline comes from the command line as text, but the column may hold numbers.
    is_base = table[key].astype(str) == baseline
    if not is_base.any():
        choices = ", ".join(dict.fromkeys(table[key].astype(str)))
        raise ValueError(f"no {key} called {baseline!r} in the data, choose from {choices}")

    base = table[is_base][[*others, "median_ns"]]
    merged = (
        table.merge(base, on=others, suffixes=("", "_base"), how="left")
        if others
        else table.assign(median_ns_base=base["median_ns"].iloc[0])
    )
    merged["speedup"] = merged["median_ns_base"] / merged["median_ns"]
    return merged.drop(columns="median_ns_base")


def plot_times(
    table: pd.DataFrame, x: str, line: str | None, meta: dict[str, Any], to: Path
) -> None:
    figure, axes = plt.subplots(figsize=(7, 4.5), layout="constrained")
    for label, rows in table.groupby(line) if line else [("time", table)]:
        rows = rows.sort_values(x)
        low = rows["median_ns"] - rows["min_ns"]
        high = rows["p95_ns"] - rows["median_ns"]
        axes.errorbar(
            rows[x], rows["median_ns"], yerr=[low, high], marker="o", capsize=3, label=str(label)
        )

    axes.set(xscale="log", yscale="log", xlabel=x, ylabel="time (ns)")
    axes.set_title(
        f"{meta['name']}: median, with bars from minimum to 95th percentile", fontsize=10
    )
    axes.grid(True, which="major", alpha=0.3)
    if line:
        axes.legend(title=line)
    figure.savefig(to, dpi=150)
    plt.close(figure)
