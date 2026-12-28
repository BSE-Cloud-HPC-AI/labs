# Shell survival kit

*20 minutes. Work in the same terminal as the lab: the Ubuntu window on Windows, Terminal on Mac, any terminal on Linux. Each task ends with a check. When the check passes, move on.*

A **shell** is the program that reads what you type and runs it. The one you have is called bash (on newer Macs, zsh, which behaves the same for everything here). You type a command, press Enter, and read the answer.

> **Remember:** Press **Tab** to finish a name for you, **Up arrow** to bring back the last command, **Ctrl+C** to stop whatever is running, and **Ctrl+L** to clear the screen. To copy text out of a terminal on Linux and WSL use **Ctrl+Shift+C** (paste: Ctrl+Shift+V); on a Mac, Cmd+C and Cmd+V.

## 1. Navigate

Your shell is always standing in a folder. Find out which one, and walk.

```bash
pwd
cd ~/labs/labs/l1
pwd
cd ..
pwd
cd -
```
`pwd` prints where you are. `cd` changes folder. `..` is the folder above, `~` is your home, `cd -` goes back to where you just were.

**Check:** the last `pwd` ends in `labs/l1`. If `cd` says `No such file or directory`, you have not cloned the labs yet (lab Part 0, step 3).

## 2. Look

```bash
ls
ls -l
ls -la
cat SHELL_KIT.md | head -5
less ml_pipeline.py
```
`ls` lists, `-l` adds sizes and dates, `-a` shows hidden files (names starting with a dot). `head -5` shows the first five lines of whatever you pipe into it; the `|` (pipe) sends one command's output into the next. In `less`, arrows scroll and `q` quits.

**Check:** you can say how many bytes `box.sh` has (the number before its date in `ls -l`) and what the first line of `ml_pipeline.py` says.

## 3. Find

```bash
grep -n "pair" ml_pipeline.py | head
grep -rn "Peak" . | head -3
find ~/labs -name "*.py"
wc -l ml_pipeline.py
```
`grep` finds lines containing a word. `-n` adds line numbers, `-r` searches all files below a folder. `find` finds files by name. `wc -l` counts lines.

**Check:** you know the line number where `--pair-n` is defined, and how many lines `ml_pipeline.py` has.

## 4. Run in the background

A command normally holds the terminal until it ends. Put an `&` after it and it runs in the **background**, and you get your prompt back.

```bash
sleep 300 &
jobs
sleep 301 &
ps aux | grep "sleep 30"
```
`jobs` lists what you started from this terminal. `ps aux` lists every process on the machine; the first number is its **PID**, the process ID.

**Check:** `jobs` shows two jobs, and the `ps` output shows two `sleep` lines with different PIDs. Write one PID down.

## 5. Stop

```bash
kill %1
jobs
kill <the other PID>
jobs
```
`kill` sends a polite stop request (a signal). `%1` means "job number 1". Use the PID you wrote down for the other. For something that ignores the polite one there is `kill -9 PID`, which cannot be refused. It is what the operating system's memory killer uses.

**Check:** `jobs` ends up empty or says `Terminated` for both. If a job says `Running` still, `kill -9 %2`.

## 6. Keep alive after you close the terminal

Closing a terminal normally stops everything you started in it. A **terminal multiplexer** keeps a session alive on the machine, and you can come back to it. Which one is installed:

| Where | `screen` | `tmux` |
|---|---|---|
| macOS | yes, preinstalled | not preinstalled |
| Ubuntu on WSL2 | normally yes | normally not preinstalled |

So we use **screen** here. Check with `command -v screen`. If it prints nothing: `sudo apt install -y screen` (Ubuntu), and on a Mac install nothing, it is there. In a Codespace, use `tmux` if `screen` is missing.

```bash
screen -S demo
sleep 600
```
Press **Ctrl+A**, then **D** (detach). You are back in your normal shell. The sleep keeps running inside "demo".
```bash
screen -ls
screen -r demo
```
Press Ctrl+C to stop the sleep, then type `exit` to close the session.

**Check:** `screen -ls` listed `demo` as `Detached` while you were outside, and `screen -r demo` brought the sleep back. (For the curious: close the whole terminal while detached, open a new one, `screen -r demo` still works.)

## 7. Read what is running

```bash
htop
```
No `htop` (a Mac has none)? Type `top` instead, or use the box if you built it: `./box.sh shell`, then `htop`. At the top of `htop`, one bar per core, then **Mem** and **Swp** (swap). Below, the five columns that matter are **VIRT**, **RES**, **S**, **CPU%** and **MEM%**; the cheat sheet explains them. Press `q` to leave `htop` (and `exit` to leave the box, if you are in it; its prompt says `I have no name!`, which is normal).

**Check:** you can point to how many cores htop draws bars for, and it matches the `nproc` you saw in the lab.

---

## Stretch tasks (you already know this? do these)

**A. The log reader.** In `~/labs`, using only `grep`, `cut`, `sort` and `|` (no Python), print the `wall_seconds` of every record in `hpc-runs.jsonl` from your lab runs, one per line, sorted from the slowest. Hint: `grep -o '"wall_seconds": [0-9.]*'` finds them, `cut -d' ' -f2` keeps the number, `sort -rn` orders it. Check: your slowest run is on top.

**B. Make a shortcut.** Add an alias to your shell's startup file so that `lab` takes you straight to `~/labs/labs/l1`. Hint: `echo "alias lab='cd ~/labs/labs/l1'" >> ~/.bashrc` (`~/.zshrc` on a Mac), open a new terminal, type `lab`. Check: `pwd` shows the folder. Say what a wrong `>` instead of `>>` would have done.

**C. Survive a hangup.** Start `./lab.sh run medium` inside `screen` (you need the class word and `./lab.sh plan` from the lab), detach, close your terminal window completely, open a new one, reattach, and read the result. Check: the run finished and `./lab.sh table` has the line, though you never watched it. Then explain why the same run with only `&` and no `screen` would have died on closing the window (or not: test it, and tell us what you found).
