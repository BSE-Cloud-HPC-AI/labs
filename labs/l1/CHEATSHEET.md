# Cheat sheet 1: the machine and the shell

*Keep this page. 26D025 · session 1.*

## Commands

| I want to | Type |
|---|---|
| know where I am / go somewhere | `pwd` / `cd folder`, `cd ..`, `cd ~`, `cd -` |
| list files (sizes, hidden) | `ls -la` |
| read a file / the top / page through it | `cat f` / `head -5 f` / `less f` (`q` quits) |
| find text inside files | `grep -rn "word" .` |
| find a file by name | `find . -name "*.py"` |
| count lines | `wc -l f` |
| chain commands | `a \| b` sends the output of a into b |
| run in the background / list / stop | `cmd &` / `jobs` / `kill %1` or `kill PID` |
| stop what is running in front | Ctrl+C |
| a process that will not stop | `kill -9 PID` |
| see processes | `htop` (`q` quits), `ps aux` |
| keep a job alive after closing the terminal | `screen -S name`, detach Ctrl+A then D, `screen -ls`, `screen -r name` |
| cores, memory | `nproc`, `free -m` (on a Mac: `sysctl hw.ncpu hw.memsize`) |
| run and log a command | `bse-hpc-run --note "what" -- command` |
| check the log is untouched | `bse-hpc-run verify` |

## Reading htop: five columns

| Column | Means | Careful |
|---|---|---|
| **VIRT** | address space the program asked for | a promise, not memory. Ignore it for sizing |
| **RES** | memory really in RAM now | this is the number. Several processes share some of it |
| **S** | state: R running, S sleeping, D waiting for disk, Z finished and not yet collected | a lot of D means the disk is the bottleneck |
| **CPU%** | share of one core. 400% = four cores busy | an 8-core job can show 800% |
| **MEM%** | RES as a share of total RAM | |

At the top: the memory bar is mostly **cache** (files kept in RAM, handed back on demand). A full bar is not trouble. Read **available**, not **free**, in `free -m`.

## Three numbers to know about your machine

1. **Cores:** `nproc`. Yours: ______
2. **RAM the program can really use** (`./lab.sh plan` prints it; on Windows it is what WSL2 was given, not the laptop's RAM): ______
3. **Your wall in L1:** the largest `--rows` that finished on your machine before the watchdog stopped a run: ______ rows, at ______ seconds per million rows.

## Mentioned, not taught

- **Process:** a running program, with its own memory and ID.
- **Kernel:** the core of the operating system; the only thing allowed to touch hardware.
- **Thread:** one stream of work inside a process; a core runs one at a time.
- **Page:** the 4 KiB block the kernel moves memory in.
- **Swap:** disk used as slow overflow for memory.
- **Swap knee, thrashing:** the sharp slowdown when data no longer fits in RAM and the machine mostly moves pages.
- **Page cache:** files kept in spare RAM so the second read is fast.
- **OOM killer:** the kernel kills a program when memory runs out. Exit code 137 is 128 plus signal 9.
- **Container / cgroup:** a process with walls; the memory wall is a cgroup limit (session 2).
- **Working set:** the memory a program keeps touching.
- **Amdahl's law:** the part that cannot be parallel limits the speedup (session 3).
- **GIL:** Python runs one thread of Python code at a time (session 3).
- **Hyperthreading:** one physical core presenting as two logical ones; not twice the speed.
