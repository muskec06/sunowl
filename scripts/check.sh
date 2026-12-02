#!/usr/bin/env bash
# Fast gate: ruff + pyright + fast tests. Full logs in /tmp/check-*.log; prints only summaries/errors.
set -u
cd "$(dirname "$0")/.."
export UV_SYSTEM_CERTS=1; unset UV_NATIVE_TLS
rc=0
uv run ruff check --quiet --output-format concise >/tmp/check-ruff.log 2>&1 || { rc=1; head -20 /tmp/check-ruff.log; }
uv run ruff format --check -q . >>/tmp/check-ruff.log 2>&1 || { rc=1; echo "ruff format: needs formatting"; }
uv run pyright >/tmp/check-pyright.log 2>&1 || { rc=1; grep -E "error|warning" /tmp/check-pyright.log | head -20; }
tail -1 /tmp/check-pyright.log
uv run pytest -q -m "not slow" -p no:cacheprovider >/tmp/check-pytest.log 2>&1 || { rc=1; grep -E "^(FAILED|ERROR)|Error" /tmp/check-pytest.log | head -20; }
tail -1 /tmp/check-pytest.log
[ $rc -eq 0 ] && echo "check: OK" || echo "check: FAIL"
exit $rc
