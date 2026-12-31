# Prepare your laptop

*26D025 Cloud and High Performance Computing · BSE · covers classes 1 to 4 (13 Jan to 3 Feb 2027)*

<small>MSc. Miguel Francisco Burneo · mifra.burneo@bse.eu</small>

**Do this at home before the first class on Wednesday 13 January. Hand in your proof line by Sunday 10 January, 23:59.**

In class your laptop is the lab: we run things on it and measure them. Installing all of this takes most of an hour, and we would rather not spend the first class watching progress bars.

**Time:** about 45 minutes, most of it waiting for downloads, plus one restart on Windows. Already set up: about 10 minutes.
**Disk:** keep **20 GB free**. The course itself uses about 10 GB of it.
**Cost:** nothing. No step asks for a bank card. If a page asks for one, stop.
**Experience needed:** none.

## Words we use

| Word | Meaning |
|---|---|
| Terminal | A window where you type a command and the computer answers in text |
| Command | One line you type in the terminal, then press Enter |
| git | A tool that downloads files and keeps their history |
| uv | A tool that runs Python programs. You do not need to install Python yourself |
| Docker | A tool that runs programs in closed boxes called containers |
| Image | The package a container starts from. You download it once |
| WSL2 | A small real Linux that runs inside Windows |
| Proof line | One line of text that describes your setup. You hand it in |

Copy each command exactly. Paste it in the terminal and press Enter. Then compare what you see with **You should see**. Nothing in this guide can damage your laptop in a way that is hard to undo.

## Already have Docker, git and uv?

Do not reinstall anything. Open your terminal (on Windows, the **Ubuntu** window) and run:

```bash
uv tool install bse-hpc-run
bse-hpc-run doctor
```

If no line says FAIL, do Part E (accounts), Part F (downloads) and Part G (hand in).
If a command is not found or a line says FAIL, follow the part for your computer.

## Find your part

| Your computer | Do |
|---|---|
| Windows 10 or 11 | Part A, then E, F, G |
| Mac with Apple chip (M1 or newer) | Part B, then E, F, G |
| Mac with Intel chip | Part B for Intel Macs, then E, F, G |
| Linux | Part C, then E, F, G |
| Docker is blocked, or your employer manages the laptop and says no | Part D |

Not sure about your Mac? Apple menu, then **About This Mac**. It says **Chip: Apple M...** or **Processor: ... Intel ...**.

You also need: a charger, your administrator password, a personal email address, and a good internet connection.

---

## Part A: Windows 10 or 11

You will work inside **Ubuntu**, a Linux that runs inside Windows (WSL2). Docker runs through **Docker Desktop**. We recommend it because one installer gives you everything and connects it to Ubuntu. Do not also install Docker by hand inside Ubuntu.

You need Windows 11 version 23H2 or newer, or Windows 10 version 22H2. To check, press **Win + R**, type `winver`, press Enter.

### A1. Check virtualization (1 minute)

Press **Ctrl + Shift + Esc**. Click **Performance**, then **CPU**.

**You should see:** `Virtualization: Enabled`. If it says Disabled, see problem 1 below first.

### A2. Install Ubuntu (10 minutes, one restart)

Click Start, type `powershell`, right-click **Windows PowerShell**, choose **Run as administrator**. Run:

```powershell
wsl --install -d Ubuntu
```

Restart the laptop when it asks. After the restart, open **Ubuntu** from the Start menu. It asks for a new username and password.

**You should see:** `Enter new UNIX username:`, and at the end a line like `yourname@LAPTOP:~$`.

Use a short lowercase username. **Nothing appears while you type the password.** That is normal. Write the password down.

From now on, "the terminal" means this **Ubuntu** window.

### A3. Install Docker Desktop (10 minutes)

1. Download the [Docker Desktop installer](https://desktop.docker.com/win/main/amd64/Docker%20Desktop%20Installer.exe) and run it. If it asks, keep **Use WSL 2** ticked. (ARM laptop, for example Snapdragon: use the Arm download at [docs.docker.com](https://docs.docker.com/desktop/setup/install/windows-install/).)
2. Start Docker Desktop and accept the agreement. You do not need to sign in. It is free for education.
3. Open **Settings**, **Resources**, **WSL Integration**. Switch on **Ubuntu**. Click **Apply**.

Then, in Ubuntu:

```bash
docker run hello-world
```

**You should see:** `Hello from Docker!`

### A4. git and two small tools (2 minutes)

In Ubuntu:

```bash
sudo apt update && sudo apt install -y git curl libgomp1
git config --global user.name "Your Name"
git config --global user.email "you@example.com"
```

Use your own name and your personal email. `sudo` means "as administrator" and asks for your Ubuntu password.

**You should see:** the install ends with no line starting `E:`. The two `git config` lines print nothing.

### A5. Install VS Code, the editor (5 minutes)

1. Download and run [VS Code](https://code.visualstudio.com/download). Keep **Add to PATH** ticked.
2. In VS Code, open Extensions (the four squares on the left), search `WSL`, install **WSL** by Microsoft.

Keep your course files inside Ubuntu, not in `C:\Users`. Files on the Windows side are slow to reach and spoil our timings.

### A6. uv (2 minutes)

In Ubuntu:

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
source $HOME/.local/bin/env
uv --version
```

**You should see:** the last line prints `uv` and a version number.

**Now do Parts E, F and G.**

### If something goes wrong on Windows

1. **Virtualization is Disabled, or the install fails with error `0x80370102`.** Switch it on in the BIOS, the settings screen before Windows starts. Search "your laptop model enable virtualization". The setting is called VT-x, Virtualization Technology, SVM or AMD-V.
2. **`docker: command not found` in Ubuntu, or Docker never finishes starting.** Check that Docker Desktop is running and that WSL Integration is on for Ubuntu (A3, step 3). Then run `wsl --update` in PowerShell and restart the laptop.
3. **`wsl --install` only shows help text, or stays at 0.0%.** Run `wsl --install --web-download -d Ubuntu` in PowerShell as administrator, then restart.

---

## Part B: Mac with Apple chip

Docker runs through **Docker Desktop**. We recommend it because the course commands are written for it, and it is free for education. Docker Desktop supports the current macOS and the two before it.

**A very good alternative: OrbStack.** [OrbStack](https://orbstack.dev) does the same job on a Mac, starts faster and uses less memory and battery. It is free for personal use, and the `docker` commands are the same. Install one or the other, not both. If you choose OrbStack, install it in place of step B3 and read "OrbStack" wherever this guide says "Docker Desktop". Its memory setting is under **Settings**, **System**.

### B1. git (up to 10 minutes)

Press **Cmd + Space**, type `Terminal`, press Enter. Run:

```bash
git --version
```

If macOS offers to install the Command Line Tools, click **Install**, wait, and run it again. Then:

```bash
git config --global user.name "Your Name"
git config --global user.email "you@example.com"
```

**You should see:** `git version 2...` from the first command.

### B2. uv (2 minutes)

```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
source $HOME/.local/bin/env
uv --version
```

**You should see:** `uv` and a version number.

### B3. Docker Desktop (10 minutes)

1. Download [Docker.dmg for Apple chip](https://desktop.docker.com/mac/main/arm64/Docker.dmg). Open it and drag **Docker** into **Applications**.
2. Open Docker from Applications. Accept the agreement. You do not need to sign in.
3. Wait until the whale icon in the menu bar stops moving.
4. In Docker Desktop, **Settings**, **Resources**: give it at least **4 GB** of memory.

```bash
docker run hello-world
```

**You should see:** `Hello from Docker!` and `(arm64v8)` in the text below it.

### B4. VS Code, the editor (5 minutes)

Download [VS Code](https://code.visualstudio.com/download) and drag it into Applications. Open it, press **Cmd + Shift + P**, and run **Shell Command: Install 'code' command in PATH**.

**Now do Parts E, F and G.**

### If something goes wrong on a Mac with Apple chip

1. **`command not found: docker` or `uv`.** Close the terminal and open a new one. For Docker, also check that Docker Desktop is running.
2. **Docker Desktop starts and never finishes.** Quit it from the whale menu and open it again from Applications, not from the `.dmg` window. Still stuck: restart the Mac.
3. **`no matching manifest for linux/arm64/v8`.** That image is made for Intel only. Add `--platform linux/amd64` after `docker run`.

---

## Part B for Intel Macs

Do **B1, B2 and B4** exactly as above. For Docker, do this instead of B3:

1. Download [Docker.dmg for Intel chip](https://desktop.docker.com/mac/main/amd64/Docker.dmg). Open it and drag **Docker** into **Applications**.
2. Open Docker from Applications. Accept the agreement. You do not need to sign in.
3. Wait until the whale icon in the menu bar stops moving.
4. In Docker Desktop, **Settings**, **Resources**: give it at least **4 GB** of memory.

```bash
docker run hello-world
```

**You should see:** `Hello from Docker!` and `(amd64)` in the text below it.

**Now do Parts E, F and G.**

### If something goes wrong on a Mac with Intel chip

1. **Docker says your macOS is too old.** Update macOS if your Mac allows it. If not, go to Part D.
2. **Docker says "incompatible CPU" or does not open.** You probably downloaded the Apple chip file. Delete it and use the Intel link above.
3. **`command not found: docker` or `uv`.** Close the terminal and open a new one, and check that Docker Desktop is running.

---

## Part C: Linux

If Linux is already your everyday system, you probably do not need this part. You may not need half the course either, but please come anyway.

These commands are for Ubuntu. On Linux we use **Docker Engine**, which is smaller than Docker Desktop and runs containers directly on your system.

### C1. git and uv (3 minutes)

```bash
sudo apt update && sudo apt install -y git curl libgomp1
git config --global user.name "Your Name"
git config --global user.email "you@example.com"
curl -LsSf https://astral.sh/uv/install.sh | sh
source $HOME/.local/bin/env
uv --version
```

**You should see:** the last line prints `uv` and a version number.

### C2. Docker Engine (5 minutes)

```bash
sudo apt update
sudo apt install -y ca-certificates curl
sudo install -m 0755 -d /etc/apt/keyrings
sudo curl -fsSL https://download.docker.com/linux/ubuntu/gpg -o /etc/apt/keyrings/docker.asc
sudo chmod a+r /etc/apt/keyrings/docker.asc

sudo tee /etc/apt/sources.list.d/docker.sources <<EOF
Types: deb
URIs: https://download.docker.com/linux/ubuntu
Suites: $(. /etc/os-release && echo "${UBUNTU_CODENAME:-$VERSION_CODENAME}")
Components: stable
Architectures: $(dpkg --print-architecture)
Signed-By: /etc/apt/keyrings/docker.asc
EOF

sudo apt update
sudo apt install -y docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
```

On **Debian**, write `debian` instead of `ubuntu` in the two web addresses. Other Linux: follow [docs.docker.com/engine/install](https://docs.docker.com/engine/install/).

Now let your user run Docker without `sudo`:

```bash
sudo groupadd -f docker
sudo usermod -aG docker $USER
```

**Log out and log in again**, open a terminal and run:

```bash
docker run hello-world
```

**You should see:** `Hello from Docker!`

Being in the `docker` group gives full control of the machine. That is fine on your own laptop.

### C3. VS Code, the editor (5 minutes)

Download and install it. If a screen asks to add the Microsoft repository, either answer is fine:

```bash
curl -L -o /tmp/code.deb "https://go.microsoft.com/fwlink/?LinkID=760868"
sudo apt install -y /tmp/code.deb
```

**Now do Parts E, F and G.**

### If something goes wrong on Linux

1. **`permission denied ... /var/run/docker.sock`.** You have not logged out and in since the `usermod` line. Do that, or restart.
2. **`Cannot connect to the Docker daemon`.** Docker is not running: `sudo systemctl start docker`.
3. **No `sudo` rights.** You cannot install Docker. Go to Part D.

---

## Part D: GitHub Codespaces, if your laptop cannot do it

A Codespace is a Linux computer at GitHub that you use in your web browser. You install nothing.

1. Create your GitHub account (Part E) and turn on two-factor authentication.
2. Open <https://github.com/BSE-Cloud-HPC-AI/labs> and check that you are **signed in** (your picture is at the top right). Signed out, GitHub hides Codespaces.
3. Click the green **Code** button. It shows two tabs, **Local** and **Codespaces**. Click **Codespaces**, then **Create codespace on main**. A **2-core** machine is enough.
4. Wait a few minutes. Then open **Terminal**, **New Terminal**.
5. Run:

```bash
docker run hello-world
uv tool install ./harness
bse-hpc-run doctor
```

If it says `uv: command not found`, run the two `uv` install lines from C1 first.

**You should see:** `Hello from Docker!`, then the self-check. Hand in its last line (Part G). It says `(codespaces)`, so we know.

**Cost:** free GitHub accounts have a monthly limit (120 core hours, about 60 hours on a 2-core machine). Without a payment method it stops at the limit and charges nothing. Optional: GitHub's free [student pack](https://github.com/education/students) raises the limit to 180 core hours. You apply with your BSE email, and approval can take a few days. **Stop your Codespace when you finish:** <https://github.com/codespaces>, three dots, **Stop codespace**.

**If something goes wrong:** (1) the **Code** button shows only **Clone**, with no **Codespaces** tab: you are not signed in, or you have not confirmed your email; (2) `docker` fails in the first minutes: wait, then try again.

Come to class with your laptop anyway. You work in the browser.

---

## Part E: two accounts

Use a **personal** email, not a work or school one.

### E1. GitHub (needed for class 1, 5 minutes)

Create a free account at <https://github.com/signup> and confirm the email. Turn on two-factor authentication. Note your username.

### E2. Google and BigQuery (needed for class 4, 10 minutes)

BigQuery is Google's database for very large tables. We use its free "sandbox", with no card. Use a **personal Google account** (Gmail). A school account may block it.

1. Open <https://console.cloud.google.com/bigquery> and sign in.
2. Read and accept the terms. Create a project with any name.
3. You should see the word **Sandbox** on the page. If it asks for a card or offers a free trial, **stop**. Do not click **Upgrade** or **Start free**.
4. Type `SELECT 1` in the editor and press **Run**.

**You should see:** a result with one row.

Create no other accounts. For the cloud classes later we will send you an invitation.

---

## Part F: download the course files (do this at home)

Room Wi-Fi is slow when the whole class downloads at once. In your terminal (Ubuntu on Windows), with Docker running:

### F1. Required now (5 minutes)

```bash
git clone https://github.com/BSE-Cloud-HPC-AI/labs ~/labs
cd ~/labs/labs/l1
./lab.sh warm
```

**You should see:** after one to three minutes, a line starting `RESULT word=practice` and a line with the total time.

In class, if the lab guide says `git clone` and the folder already exists, run `cd ~/labs && git pull` instead.

### F2. For classes 2, 3 and 4 (15 minutes, best done now)

You can also do each block the week before its class. We will remind you.

Class 2 (20 January), containers:

```bash
docker pull python:3.12.16-bookworm
docker pull python:3.12.16-slim-bookworm
docker pull postgres:16.15-alpine
docker pull wagoodman/dive:v0.13.1
```

**You should see:** each command ends with `Status: Downloaded newer image for ...`.

Class 3 (27 January), Python libraries:

```bash
cd ~/labs/labs/l3
uv run --python 3.12 job.py info
```

**You should see:** a line ending in `available ... GiB`.

Class 4 (3 February), Spark (about 800 MB to download):

```bash
cd ~/labs/labs/l4
mkdir -p l4-data
./lab.sh pull
docker info --format '{{.MemTotal}}'
```

**You should see:** `lab: image ready.` Then a number of at least `4000000000`. That is the memory Docker can use, in bytes.

### If something goes wrong with the downloads

1. **A download stops or times out.** Run the same command again. It continues from where it stopped.
2. **`no space left on device`.** Free disk space (empty Downloads and the Trash), then run it again.
3. **The memory number is smaller than 4000000000.** Mac: Docker Desktop, **Settings**, **Resources**, raise memory. Windows: in PowerShell run `notepad "$env:USERPROFILE\.wslconfig"`, write `[wsl2]` on one line and `memory=5GB` on the next, save, then run `wsl --shutdown` and start Docker Desktop again. If your laptop has 8 GB or less and you cannot reach the number, tell us in class 1.

---

## Part G: self-check, and what to hand in

### G1. Run the self-check

In your terminal (Ubuntu on Windows), with Docker running:

```bash
cd ~
uv tool install bse-hpc-run
bse-hpc-run doctor
```

`bse-hpc-run` is the course's small measuring tool. **You should see** something like this (your machine will differ):

```
Checks
  PASS  git installed          git version 2.43.0
  PASS  git knows who you are  Your Name <you@example.com>
  PASS  uv installed           uv 0.14.0
  PASS  docker installed       Docker version 29.10.2
  PASS  docker is running      engine 29.10.2, x86_64, 7.6 GiB visible to Docker
  PASS  free disk space        42.0 GiB free here (needs 10, 20 is comfortable)

RESULT: 6 of 6 PASS

Paste this line into the Google Classroom assignment:
HPC-PROOF v1 | PASS | 2027-01-05T18:00Z | your-laptop | Ubuntu 24.04 LTS (wsl) x86_64 | 8 cores, 7.6 GiB RAM | docker 29.10.2 | 42.0 GiB free | bse-hpc-run 0.3.1 | code XXXX-XXXX
```

- **All PASS:** you are done.
- **WARN on disk:** you have 10 to 20 GB free. That is allowed. Free some space when you can.
- **FAIL:** no proof line appears. Read the text under `Fix for`, do that one thing, and run `bse-hpc-run doctor` again.

On Windows and Mac, the RAM number is what Linux or Docker was given. It can be smaller than your laptop's RAM. That is normal.

**If something goes wrong:** (1) `bse-hpc-run: command not found`: run `uv tool update-shell`, then open a new terminal; (2) `docker is running` says FAIL: start Docker Desktop (on Linux, `sudo systemctl start docker`); (3) it says this is plain Windows: you are in PowerShell, open **Ubuntu**.

### G2. Hand it in

**Where:** the school's **Google Classroom** for 26D025 (use your BSE email), in the question called **Setup proof**. Paste both lines below as your answer.

**By when:** Sunday 10 January 2027, 23:59.

**What:**

1. The last line of `bse-hpc-run doctor`, pasted as **text**. Not a photo. Do not change it: the code at the end stops matching.
2. Your GitHub username, on the next line.

---

## Stuck?

1. Read the message. Do the one thing it says. Open a new terminal and try again.
2. Ask an AI assistant. That is not cheating, it is how this gets solved at work. Paste the whole error, say which computer you have (Windows with Ubuntu, Mac with Apple chip, Mac with Intel, Linux), and ask for one step at a time. Do not let it talk you into turning off security features.
3. Ask a classmate.

If your laptop still fails on Sunday 10 January, use Codespaces (Part D) and hand in the proof line from there. Nobody loses marks for that. Bring the laptop to class 1 anyway, with its charger and the error text, and we look at it together after class.
