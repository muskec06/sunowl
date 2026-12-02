#!/usr/bin/env bash
# Idempotent per-session setup for ephemeral dev containers (D-018).
# - uv sync (Python 3.12 + dev deps)
# - local PostgreSQL 16 (apt if missing), test DB/user
# - TimescaleDB attempt (optional; warn and continue)
# Short summary on stdout; details in /tmp/setup.log.
set -uo pipefail
cd "$(dirname "$0")/.."
LOG=/tmp/setup.log
: >"$LOG"
say() { echo "setup: $*"; }
SUDO=""; [ "$(id -u)" -ne 0 ] && command -v sudo >/dev/null && SUDO="sudo"

DB_USER="${SUNOWL_DB_USER:-sunowl}"
DB_PASS="${SUNOWL_DB_PASS:-sunowl}"
DB_NAME="${SUNOWL_DB_NAME:-sunowl_test}"

# 1) Python deps
if uv sync >>"$LOG" 2>&1; then say "uv sync ok"; else say "uv sync FAILED (see $LOG)"; exit 1; fi

# 2) PostgreSQL
if ! command -v pg_ctlcluster >/dev/null 2>&1; then
  say "installing postgresql (apt)"
  { $SUDO apt-get update -q && DEBIAN_FRONTEND=noninteractive $SUDO apt-get install -yq postgresql; } >>"$LOG" 2>&1 \
    || { say "postgresql install FAILED (see $LOG)"; exit 1; }
fi
PGVER="$(ls /usr/lib/postgresql 2>/dev/null | sort -n | tail -1)"
if ! pg_lsclusters -h 2>/dev/null | grep -q online; then
  pg_lsclusters -h 2>/dev/null | grep -q . || $SUDO pg_createcluster "$PGVER" main >>"$LOG" 2>&1
  $SUDO pg_ctlcluster "$PGVER" main start >>"$LOG" 2>&1 || $SUDO service postgresql start >>"$LOG" 2>&1
fi
if pg_lsclusters -h 2>/dev/null | grep -q online; then say "postgresql $PGVER online"; else say "postgresql NOT running (see $LOG)"; exit 1; fi

if [ "$(id -u)" -eq 0 ]; then
  psql_admin() { su postgres -c "psql -qtAX $(printf '%q ' "$@")" 2>>"$LOG"; }
else
  psql_admin() { sudo -u postgres psql -qtAX "$@" 2>>"$LOG"; }
fi
[ "$(psql_admin -c "select 1 from pg_roles where rolname='$DB_USER'")" = "1" ] \
  || psql_admin -c "create role $DB_USER login createdb password '$DB_PASS'" >>"$LOG"
[ "$(psql_admin -c "select 1 from pg_database where datname='$DB_NAME'")" = "1" ] \
  || psql_admin -c "create database $DB_NAME owner $DB_USER" >>"$LOG"
say "db $DB_NAME / user $DB_USER ready (localhost:5432)"

# 3) TimescaleDB (optional)
if psql_admin -d "$DB_NAME" -c "select 1 from pg_available_extensions where name='timescaledb'" | grep -q 1; then
  say "timescaledb available"
elif { $SUDO apt-get install -yq "timescaledb-2-postgresql-$PGVER"; } >>"$LOG" 2>&1; then
  say "timescaledb installed (needs shared_preload_libraries to enable)"
else
  say "WARN timescaledb not available; continuing with plain PostgreSQL (D-018)"
fi
# web (Faz 3+): pnpm deps; skipped when node/pnpm are missing
if [ -f apps/web/package.json ] && command -v pnpm >/dev/null 2>&1; then
  (cd apps/web && pnpm install --frozen-lockfile) >>"$LOG" 2>&1 && say "web deps ok" || say "WARN web deps failed (see $LOG)"
fi
say "done"
