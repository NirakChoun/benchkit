from pathlib import Path

import pandas as pd
import pytest

from benchkit.report import add_speedup, plot_times, summarize


def rows(*data: tuple[str, int, str, float | None]) -> pd.DataFrame:
    return pd.DataFrame(data, columns=["version", "n", "status", "time_ns"])


RAW = rows(
    ("slow", 8, "ok", 100),
    ("slow", 8, "ok", 110),
    ("slow", 8, "ok", 900),  # an unlucky run
    ("fast", 8, "ok", 50),
    ("fast", 8, "timeout", None),
    ("fast", 9, "exit code 1", None),
)


def test_one_outlier_does_not_move_the_median() -> None:
    table = summarize(RAW, ["version", "n"]).set_index(["version", "n"])
    assert table.loc[("slow", 8), "median_ns"] == 110
    assert table.loc[("slow", 8), "min_ns"] == 100


def test_failures_are_visible() -> None:
    table = summarize(RAW, ["version", "n"]).set_index(["version", "n"])
    assert table.loc[("fast", 8), "runs"] == 1
    assert table.loc[("fast", 8), "failed"] == 1
    assert table.loc[("fast", 9), "runs"] == 0  # everything failed, and it's still here


def test_speedup_compares_equal_sizes() -> None:
    table = add_speedup(summarize(RAW, ["version", "n"]), "version", "slow")
    fast = table[(table["version"] == "fast") & (table["n"] == 8)]
    assert fast["speedup"].iloc[0] == pytest.approx(2.2)
    with pytest.raises(ValueError, match="no version called 'typo'"):
        add_speedup(table, "version", "typo")


def test_plot_is_written(tmp_path: Path) -> None:
    table = summarize(RAW, ["version", "n"])
    plot_times(table, "n", "version", {"name": "demo"}, tmp_path / "times.png")
    assert (tmp_path / "times.png").stat().st_size > 1000
