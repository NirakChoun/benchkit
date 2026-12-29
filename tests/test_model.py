from pathlib import Path

import pandas as pd
import pytest

from benchkit.model import Machine, compare, matmul, matvec, predict_ns

SIMPLE = Machine("test", peak_gflops=10, bandwidth_gb_s=5, cache_kb=1, cache_bandwidth_gb_s=50)


def test_counts_by_hand() -> None:
    assert matmul(10).operations == 2000
    assert matmul(10).bytes_moved == 2400
    assert matvec(10).operations == 200


def test_the_larger_limit_wins() -> None:
    # 2 * 100^3 / 10 = 200000 ns of math, 240000 / 5 = 48000 ns of data
    assert predict_ns(matmul(100), SIMPLE) == (200_000, "compute")
    # 20000 / 10 = 2000 ns of math, 81600 / 5 = 16320 ns of data
    assert predict_ns(matvec(100), SIMPLE) == (16_320, "memory")


def test_small_problems_use_the_cache() -> None:
    time_ns, _ = predict_ns(matvec(10), SIMPLE)  # 960 bytes fit in 1 KB
    assert time_ns == pytest.approx(20)  # 200 / 10, because 960 / 50 = 19.2 is smaller


def test_compare_adds_the_gap() -> None:
    table = pd.DataFrame({"n": [100], "median_ns": [400_000.0]})
    assert compare(table, "matmul", SIMPLE)["times_slower"].iloc[0] == 2.0
    with pytest.raises(ValueError, match="choose from matmul, matvec"):
        compare(table, "conv", SIMPLE)
    with pytest.raises(ValueError, match="called 'n'"):
        compare(table.rename(columns={"n": "size"}), "matmul", SIMPLE)


def test_machine_files_are_checked(tmp_path: Path) -> None:
    file = tmp_path / "m.toml"
    file.write_text('name = "x"\npeak_gflop = 1')
    with pytest.raises(ValueError, match="must contain exactly"):
        Machine.load(file)
