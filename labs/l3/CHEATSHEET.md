# Cheat sheet 3: make it fast on the machine you have

*Keep this page. 26D025 · session 3.*

## Measure first, in this order

| I want to know | Use |
|---|---|
| how long it took, and how many cores it really used | `bse-hpc-run -- cmd`: wall seconds, CPU seconds, **cores busy = CPU / wall** |
| the same, ad hoc | `time cmd` (`real` = wall, `user` + `sys` = CPU); Linux: `/usr/bin/time -v cmd` adds peak memory |
| which function eats the time | `python -m cProfile -s cumtime script.py \| head -20` |
| which line, while it runs | `py-spy top --pid PID`, `py-spy record -o out.svg -- python script.py` (Linux needs no root as the parent; macOS asks for `sudo`) |
| who holds the memory | `tracemalloc`, or peak memory from `bse-hpc-run` |
| a small piece, many repeats | `python -m timeit "..."`, or `%timeit` in a notebook |

**Wall versus CPU.** CPU well below wall: the program was **waiting** (disk, network, another process). CPU about equal to wall: one core, working. CPU several times wall: several cores working. A run of 0.2 s mostly times `import` and start-up, not your algorithm. Repeat, take the median, and distrust differences under 20 %.

## Why a loop is slow, and what to do about it

A Python loop pays per row: look up the type, find the right `+`, make a result object, update counters. **Vectorised** code (numpy, pandas, Polars) pays that once per column, then runs a compiled loop over raw numbers. **Columnar engines** (Polars, DuckDB) also read only the columns they need, never build the big intermediate arrays, and use all cores. The **GIL** lets one thread run Python code at a time, so threads do not speed up a Python loop; **processes** do (each has its own interpreter), at the price of start-up and copying.

## Amdahl in one formula

`S = 1 / (f + (1 - f) / N)`: **f** is the share that stays serial, **N** the cores, **S** the speedup. From a measurement: `f = (1/S - 1/N) / (1 - 1/N)`. Ceiling with any number of cores: `1/f`.

**Worked number (ours):** 1 worker 2.57 s, 6 workers 0.97 s. S = 2.57 / 0.97 = 2.65. f = (0.377 - 0.167) / 0.833 = **0.25**. Ceiling 1/0.25 = **4**. With 12 cores: S = 1 / (0.25 + 0.75/12) = 3.2. Doubling the cores from 6 to 12 bought 0.5 more (2.7 to 3.2).

**The memory wall.** All cores share one memory. A pass that does little arithmetic per byte (add up a column) is limited by how fast bytes arrive, not by how many cores wait for them. Extra cores show as "busy" and change nothing.

## When to reach for what

| Situation | Reach for |
|---|---|
| it is slow and you do not know why | profile before changing anything |
| a loop over rows | a vectorised or SQL form of the same job |
| table in a file, group-by or filter | **DuckDB** or **Polars**, on Parquet if you can |
| small table, many small steps, you know pandas | pandas; do not rewrite what is fast enough |
| pure-Python work that cannot be vectorised | processes (`multiprocessing`), only if each task runs seconds |
| waiting on the network or disk | threads or `asyncio` (the GIL is released while waiting) |
| data bigger than memory | DuckDB or Polars streaming, or read in chunks |
| after all this, still too slow | a bigger or more machines: last, and measure the ceiling `1/f` first |

## Three numbers to know about your machine

1. **Python loop:** ______ s. **DuckDB:** ______ s. Ratio: ______.
2. **Your f** (parallel 1 against parallel N): ______. Ceiling: ______.
3. **Parallel numpy, 1 worker against N:** ______ s and ______ s. Cores busy: ______ and ______.

## Mentioned, not taught

- **Parquet:** a columnar, compressed file format; reads only the columns you ask for, and keeps types.
- **Lazy evaluation:** Polars builds a plan first and runs it once, so it can skip work.
- **JIT, Numba, Cython:** compile the hot loop; a different route to the same speed.
- **Threads, `asyncio`:** for waiting, not for arithmetic, in Python.
- **SIMD:** one instruction on several numbers at once; why numpy's inner loop is fast.
- **Cache and memory bandwidth:** the CPU's small fast memory, and the width of the road to RAM.
- **Free-threaded Python:** a build without the GIL (3.13 and later); optional, not the default.
- **Gustafson's law:** with a bigger problem, the serial share shrinks; the other half of the Amdahl story.
- **COST (McSherry et al., 2015):** how many cores before a system beats one good thread.
