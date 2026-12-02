# Single Python image; processes run as CLI subcommands (D-019). Web: static build served by Caddy (D-082).
FROM python:3.12-slim AS base
# Optional extra CA certificates (TLS-inspecting corporate proxy): deploy/certs/*.crt, trusted at build and run time
COPY deploy/certs/ /usr/local/share/ca-certificates/sunowl/
# PDF reports (WeasyPrint): Pango text layout + a font with Turkish glyphs. Backups: pg_dump/pg_restore of the
# server's major version (16, from the PostgreSQL apt repository; a newer client writes dumps 16 cannot restore)
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates postgresql-common \
    && update-ca-certificates && /usr/share/postgresql-common/pgdg/apt.postgresql.org.sh -y \
    && apt-get install -y --no-install-recommends libpango-1.0-0 libpangoft2-1.0-0 fonts-dejavu-core \
       postgresql-client-16 && rm -rf /var/lib/apt/lists/*
ENV PATH=/usr/lib/postgresql/16/bin:$PATH
ENV SSL_CERT_FILE=/etc/ssl/certs/ca-certificates.crt
COPY --from=ghcr.io/astral-sh/uv:0.5 /uv /usr/local/bin/uv
WORKDIR /app
ENV UV_LINK_MODE=copy
COPY pyproject.toml uv.lock .python-version ./
RUN uv sync --frozen --no-dev --no-install-project
COPY sunowl ./sunowl
RUN uv sync --frozen --no-dev
ARG SUNOWL_VERSION=dev
ENV SUNOWL_HOST=0.0.0.0 SUNOWL_IMAGE_VERSION=${SUNOWL_VERSION}
ENTRYPOINT ["uv", "run", "--no-sync", "sunowl"]

FROM base AS test
RUN uv sync --frozen
COPY tests ./tests
CMD ["uv", "run", "--no-sync", "pytest", "-q", "-m", "not slow"]

FROM node:22-slim AS webbuild
COPY deploy/certs/ /tmp/certs/
RUN cat /tmp/certs/*.crt > /tmp/extra-ca.pem 2>/dev/null || true
ENV NODE_EXTRA_CA_CERTS=/tmp/extra-ca.pem
RUN npm install -g pnpm@10.28.0
WORKDIR /web
COPY apps/web/package.json apps/web/pnpm-lock.yaml ./
RUN pnpm install --frozen-lockfile
COPY apps/web ./
RUN pnpm exec vite build

FROM caddy:2 AS web
COPY deploy/Caddyfile /etc/caddy/Caddyfile
COPY --from=webbuild /web/dist /srv
