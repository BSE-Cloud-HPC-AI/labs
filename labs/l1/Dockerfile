# The "box" for L1: a small Linux with Python, the workload's libraries and bse-hpc-run baked in.
# Build once with ./box.sh build. The memory limit is NOT here; box.sh sets it at run time.
# "harness" is empty unless box.sh passes --build-context harness=<repo>/harness (then it is that folder).
FROM scratch AS harness

FROM python:3.12-slim
ARG HPC_RUN_SPEC=bse-hpc-run
ENV PYTHONUNBUFFERED=1 PIP_NO_CACHE_DIR=1 PIP_DISABLE_PIP_VERSION_CHECK=1
RUN apt-get update && apt-get install -y --no-install-recommends git htop procps \
    && rm -rf /var/lib/apt/lists/* \
    && git config --system safe.directory '*'
# xgboost goes in without its optional GPU libraries (about 300 MB we do not need; scipy is already there via scikit-learn)
RUN pip install numpy pandas scikit-learn psutil memory_profiler \
    && pip install --no-deps xgboost
# bse-hpc-run last, so changing it never reinstalls the libraries above: from the checkout's harness/ if given, else from HPC_RUN_SPEC
COPY --from=harness . /tmp/harness/
RUN if [ -f /tmp/harness/pyproject.toml ]; then pip install /tmp/harness; else pip install "${HPC_RUN_SPEC}"; fi \
    && rm -rf /tmp/harness
WORKDIR /work
