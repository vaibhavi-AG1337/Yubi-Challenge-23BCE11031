# syntax=docker/dockerfile:1
# Reproducible image: base images pinned by digest, Python deps installed from uv.lock
# (exact versions + hashes, --frozen fails if the lockfile and pyproject disagree).
# CPU only -- no GPU, no network access needed at runtime.

FROM ghcr.io/astral-sh/uv:0.13.13@sha256:b22461f453ec935bce4a4c3f81f6a0b108868936a28d19ba268187a561bb27af AS uv

FROM python:3.12-slim-bookworm@sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64

COPY --from=uv /uv /usr/local/bin/uv

ENV UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_PYTHON_DOWNLOADS=never \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_NO_CACHE=1 \
    PATH=/opt/venv/bin:$PATH \
    PYTHONHASHSEED=0 \
    PYTHONDONTWRITEBYTECODE=1 \
    OMP_NUM_THREADS=4 \
    MPLBACKEND=Agg \
    MPLCONFIGDIR=/tmp/matplotlib

WORKDIR /app

# 1) dependencies only (cached layer, rebuilt only when the lockfile changes)
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --frozen --no-install-project --group dev --no-group lint

# 2) the project itself
COPY src ./src
RUN uv sync --frozen --group dev --no-group lint

COPY tests ./tests
COPY data ./data
COPY SUBMISSION.md ./

# Default: generate-if-missing -> value the sample book -> next-trade backtest -> quote.
# Mount ./out to collect predictions.csv, metrics.json and report.html.
ENTRYPOINT ["illiquid"]
CMD ["demo", "--data", "data/sample", "--out", "out"]
