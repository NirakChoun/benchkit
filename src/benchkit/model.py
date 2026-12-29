"""An analytical model: how long should this take on that machine?

The results are ESTIMATED. The model knows two limits, arithmetic and data movement,
and assumes that both can overlap perfectly.
"""

import tomllib
from collections.abc import Callable
from dataclasses import dataclass, fields
from pathlib import Path

import pandas as pd


@dataclass(frozen=True)
class Machine:
    name: str
    peak_gflops: float
    bandwidth_gb_s: float
    cache_kb: float
    cache_bandwidth_gb_s: float

    @staticmethod
    def load(path: Path) -> "Machine":
        data = tomllib.loads(path.read_text())
        wanted = {f.name for f in fields(Machine)}
        if set(data) != wanted:
            raise ValueError(f"{path} must contain exactly: {', '.join(sorted(wanted))}")
        machine = Machine(**data)
        numbers = (machine.peak_gflops, machine.bandwidth_gb_s, machine.cache_bandwidth_gb_s)
        if min(numbers) <= 0:
            raise ValueError("speeds must be positive")
        return machine


@dataclass(frozen=True)
class Work:
    operations: float
    bytes_moved: float
    working_set: float  # bytes that must fit in the cache to use its bandwidth


def matmul(n: int) -> Work:
    data = 3 * 8 * n**2
    return Work(operations=2 * n**3, bytes_moved=data, working_set=data)


def matvec(n: int) -> Work:
    data = 8 * n**2 + 2 * 8 * n
    return Work(operations=2 * n**2, bytes_moved=data, working_set=data)


KERNELS: dict[str, Callable[[int], Work]] = {"matmul": matmul, "matvec": matvec}


def predict_ns(work: Work, machine: Machine) -> tuple[float, str]:
    """The time in ns, and which limit decided it."""
    in_cache = work.working_set <= machine.cache_kb * 1024
    bandwidth = machine.cache_bandwidth_gb_s if in_cache else machine.bandwidth_gb_s
    compute = work.operations / machine.peak_gflops  # GFLOP/s is operations per ns
    data = work.bytes_moved / bandwidth  # GB/s is bytes per ns
    return (compute, "compute") if compute >= data else (data, "memory")


def compare(table: pd.DataFrame, kernel: str, machine: Machine, size: str = "n") -> pd.DataFrame:
    """Adds the prediction, its limit, and measured / predicted."""
    if kernel not in KERNELS:
        raise ValueError(f"no kernel called {kernel!r}, choose from {', '.join(KERNELS)}")
    if size not in table:
        raise ValueError(f"the model needs a sweep parameter called {size!r}")
    predictions = [predict_ns(KERNELS[kernel](int(n)), machine) for n in table[size]]
    result = table.copy()
    result["predicted_ns"] = [p[0] for p in predictions]
    result["limit"] = [p[1] for p in predictions]
    result["times_slower"] = result["median_ns"] / result["predicted_ns"]
    return result
