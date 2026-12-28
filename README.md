# 26D025 labs

Labs for Cloud and High Performance Computing (26D025) at the Barcelona School of Economics.

This repository holds the setup guide, the measuring tool and the labs for sessions 1 to 4. Later sessions are added during the course.

## Start here

1. Before the first class, follow [setup/SETUP.md](setup/SETUP.md).
2. Clone this repository: `git clone https://github.com/BSE-Cloud-HPC-AI/labs ~/labs`
3. In class, run `git pull` and open the folder of the day. Read its `LAB.md`.

## What is here

| Path | What |
|---|---|
| [setup/SETUP.md](setup/SETUP.md) | How to prepare your laptop |
| [harness/](harness/README.md) | `bse-hpc-run`, the measuring tool: it runs any command and logs what your machine did |
| [labs/l1/](labs/l1/LAB.md) | Session 1: your laptop's limits |
| [labs/l2/](labs/l2/LAB.md) | Session 2: shrink an image, fix a compose project |
| [labs/l3/](labs/l3/LAB.md) | Session 3: make a job fast on the machine you have |
| [labs/l4/](labs/l4/LAB.md) | Session 4: BigQuery and Spark |
| `.devcontainer/` | Codespaces settings, for a laptop that cannot run the labs |
| `.github/workflows/` | Tests of the measuring tool |

The measuring tool is MIT licensed: see [harness/LICENSE](harness/LICENSE).
