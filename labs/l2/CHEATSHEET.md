# Cheat sheet 2: containers

*Keep this page. 26D025 · session 2.*

## The picture
An **image** is a stack of read-only layers (one per `RUN`, `COPY`, `ADD`) plus a note saying what to run. A **container** is a process started from it, with walls: **namespaces** (what it can see), **cgroups** (how much it can use), and an **overlay** filesystem (the layers plus one thin writable layer on top). Same kernel as the host. It is not a small virtual machine.

## Commands

| I want to | Type |
|---|---|
| build / build from scratch | `docker build -t name dir` / add `--no-cache` |
| list images with sizes | `docker images` (use DISK USAGE; CONTENT SIZE is what travels) |
| see what made the size | `docker history name` |
| run, then throw away | `docker run --rm name` |
| a shell inside | `docker run --rm -it name bash` (or `sh`) |
| running / all containers | `docker ps` / `docker ps -a` |
| logs of a container | `docker logs name` |
| why it stopped | `docker inspect -f '{{.State.ExitCode}} {{.State.OOMKilled}}' name` |
| cap its memory | `docker run --memory 256m --memory-swap 256m ...` |
| start / stop a whole project | `docker compose up -d` / `docker compose down` |
| status, logs, resolved file | `docker compose ps -a` / `docker compose logs svc` / `docker compose config` |
| volumes | `docker volume ls`, and `Mounts` in `docker inspect` |
| remove what the lab made | `./lab.sh clean` |

## A Dockerfile in the right order

1. Small, pinned **base** (`python:3.12.16-slim-bookworm`, not `python:3.12`).
2. Copy **only the dependency list**, install it (`--no-cache-dir`).
3. Copy the **code and data last** (they change most).
4. `USER` something that is not root.
5. `.dockerignore` for everything the build does not need (`.git`, big data, `__pycache__`).

**Cache rule:** a step is reused only if its text, every step before it, and the files it copies are all unchanged. One changed step rebuilds everything after it.
**Layers only add:** `rm` in a later step hides a file, the earlier layer still ships it. Clean up in the same `RUN` that made the mess, or do not make it.

## Compose faults, by symptom

| You see | Look at |
|---|---|
| connection refused from the host | `ports:`, host side first: `"host:container"` |
| empty reply or reset on a published port | the container side of `ports:` is not where the app listens |
| `Name or service not known` | the service name is spelled differently from the `services:` key |
| `connection refused` to `127.0.0.1` inside a container | `localhost` is the container itself; use the service name |
| exits at start, fine the second time | started is not ready: healthcheck + `depends_on: condition: service_healthy` |
| exit 137, `OOMKilled=true`, no traceback | `mem_limit` below the working set (same wall as session 1) |
| rows gone after `down` and `up` | database data is not on a named volume at the right path |

Your project has four of these five kinds. At the checkpoint the instructor adds the fifth, and you find it with this table and the kit, no assistant. Read the symptom first, then the table, then change one thing.

## Three numbers to know about your image

1. **Size on disk** before and after: ______ and ______ (`docker images`).
2. **Cold and warm build** of the slim image: ______ s and ______ s.
3. **Compressed size** (CONTENT SIZE) / your link speed = the pull time a new machine pays: ______ s.

## Mentioned, not taught

- **Registry:** a server that stores images; `docker pull` downloads from it.
- **Digest:** the SHA-256 fingerprint of an image or layer; `image@sha256:...` pins it exactly.
- **Multi-stage build:** build in one stage, copy only the result into a clean last stage.
- **buildx:** builds one image for more than one processor type (arm64 and amd64).
- **BuildKit:** the modern build engine; it caches layers and can mount caches (`RUN --mount=type=cache`).
- **containerd, runc:** what Docker uses underneath to start the process.
- **Rootless, user namespaces:** make "root" in the container an ordinary user outside.
- **seccomp, capabilities:** limits on what system calls and root powers a container gets.
- **Kubernetes:** a scheduler for containers on many machines (not in this course).
- **Podman, Finch:** other tools that run the same images.
