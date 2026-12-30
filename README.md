# benchkit

Runs reproducible benchmarks from one config file, and compares the results with a simple model of the machine.

![Matmul times on an Apple M2 Pro](docs/matmul-m2-pro.png)

Measured on one Apple M2 Pro: two versions of matrix multiplication, median of 7 runs.

I built it from a guided project to practice Python tooling, benchmarking and performance modeling.

## Quick Start

You need [uv](https://docs.astral.sh/uv/) and a C compiler for the example.

```sh
uv sync
mkdir -p build
cc -O2 examples/matmul.c -o build/matmul

uv run benchkit run examples/matmul.toml
uv run benchkit report results/matmul --baseline version=naive
uv run benchkit predict examples/machine.toml matmul results/matmul
```

`examples/machine.toml` describes my machine. Change its numbers to yours before you use `predict`.

## The Config File

```toml
name = "matmul"
command = ["./build/matmul", "{version}", "{n}"]
repeats = 7
same_answer = "version"

[sweep]
version = ["naive", "ikj", "blocked"]
n = [64, 128, 256, 512, 1024]
```

| Setting | Default | What it does |
| --- | --- | --- |
| `name` | required | Names the results folder: `results/<name>` |
| `command` | required | The program and its arguments. `{n}` is replaced by a value from the sweep |
| `sweep` | required | The values to try. Every combination is run |
| `repeats` | 5 | Counted runs per combination |
| `warmups` | 1 | Runs per combination that are thrown away first |
| `timeout_s` | 60 | Seconds before a run is stopped and recorded as failed |
| `seed` | 0 | Fixes the shuffled order of the runs, so it can be repeated |
| `same_answer` | off | A sweep parameter that must not change the checksum. If it does, benchkit says where and exits with 1 |

An unknown setting is an error, so a typo can't silently change an experiment.

## Make a Program Measurable

The program times itself and prints one line:

```text
time_ns 12345
```

It can also print `checksum 678`, a number made from its result. With `same_answer = "version"`, benchkit checks that every version gives the same checksum, so a fast but wrong version gets caught.

## What's Inside

| File | What it does |
| --- | --- |
| `src/benchkit/config.py` | Reads and checks the config file |
| `src/benchkit/runner.py` | Runs the programs in shuffled order, and records failures and machine details |
| `src/benchkit/report.py` | Summarizes and plots the raw data |
| `src/benchkit/model.py` | Estimates run times from peak speed, bandwidth and cache size |
| `src/benchkit/cli.py` | The `run`, `report` and `predict` commands |

## Results

- **Machine:** Apple M2 Pro, macOS 26.5.2
- **Compiler:** Apple clang 17.0.0, `-O2`
- **Runs:** 7 per combination after 1 warm-up, none failed

| n | Naive (Measured) | Blocked (Measured) | Speedup | Model (Estimated) | Blocked / model |
| ---: | ---: | ---: | ---: | ---: | ---: |
| 64 | 0.133 ms | 0.030 ms | 4.4x | 0.009 ms | 3.2x |
| 128 | 1.46 ms | 0.244 ms | 6.0x | 0.075 ms | 3.3x |
| 256 | 14.5 ms | 1.92 ms | 7.6x | 0.599 ms | 3.2x |
| 512 | 138 ms | 17.9 ms | 7.7x | 4.79 ms | 3.7x |
| 1024 | 2238 ms | 154 ms | 14.5x | 38.3 ms | 4.0x |

- **The model is a best case, not a forecast.** It assumes the core reaches its estimated peak of 56 GFLOP/s, and I ran it after measuring.
- **Blocked** stays 3 to 4 times slower than the model at every size.
- **Naive** goes from 14 times slower at n = 64 to 58 times slower at n = 1024. The model counts operations and bytes, but not the order in which memory is read, so it gives both versions the same time.
- **The speedup isn't only from blocking.** The blocked version also changes the loop order, and this data doesn't separate the two. The example now has a third version, `ikj`, with the new loop order and no blocks. Naive to `ikj` shows the effect of the order, and `ikj` to blocked shows the effect of the blocks.

The bandwidth numbers in `examples/machine.toml` are measured, the cache size is reported by macOS, and the peak speed is estimated.

The raw data behind this table is in [`docs/matmul-m2-pro`](docs/matmul-m2-pro). It was recorded before the example had `ikj` and before benchkit saved checksums, and the example has since switched from the wall clock to a monotonic clock. `git_dirty` is true because the example was committed right after the run.

## Testing

```sh
uv run ruff check .
uv run mypy src tests
uv run pytest
```

GitHub Actions runs the checks on every pull request.

## Limits

- It can't pin a program to a core, so the operating system can move it during a run.
- The model only knows two kernels: `matmul` and `matvec`.
- The model ignores latency and vectorization.
- The results above come from one machine.

## License

MIT
