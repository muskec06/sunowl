# Single image; processes run as CLI subcommands (D-019).
FROM python:3.12-slim AS base
COPY --from=ghcr.io/astral-sh/uv:0.5 /uv /usr/local/bin/uv
WORKDIR /app
COPY pyproject.toml uv.lock .python-version ./
RUN uv sync --frozen --no-dev --no-install-project
COPY sunowl ./sunowl
RUN uv sync --frozen --no-dev
ENTRYPOINT ["uv", "run", "--no-sync", "sunowl"]

FROM base AS test
RUN uv sync --frozen
COPY tests ./tests
CMD ["uv", "run", "--no-sync", "pytest", "-q", "-m", "not slow"]
