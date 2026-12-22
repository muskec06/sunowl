#!/usr/bin/env bash
# Fast gate: ruff + pyright + fast tests + web, in parallel. Full logs in /tmp/check-*.log; prints only summaries/errors.
set -u
cd "$(dirname "$0")/.."
export UV_SYSTEM_CERTS=1; unset UV_NATIVE_TLS
rc=0
uv run ruff check --quiet --output-format concise >/tmp/check-ruff.log 2>&1 || { rc=1; head -20 /tmp/check-ruff.log; }
uv run ruff format --check -q . >>/tmp/check-ruff.log 2>&1 || { rc=1; echo "ruff format: needs formatting"; }
uv run pyright >/tmp/check-pyright.log 2>&1 & pyright=$!
uv run pytest -q -m "not slow" -p no:cacheprovider >/tmp/check-pytest.log 2>&1 & pytest=$!
web=
if [ -d apps/web/node_modules ]; then  # web: tsc + vitest (build only in CI)
  (cd apps/web && pnpm exec tsc -b && pnpm exec vitest run) >/tmp/check-web.log 2>&1 & web=$!
fi
wait $pyright || { rc=1; grep -E "error|warning" /tmp/check-pyright.log | head -20; }
tail -1 /tmp/check-pyright.log
wait $pytest || { rc=1; grep -E "^(FAILED|ERROR)|Error" /tmp/check-pytest.log | head -20; }
tail -1 /tmp/check-pytest.log
if [ -n "$web" ]; then
  wait $web || { rc=1; grep -E "error TS|FAIL|AssertionError|Error:" /tmp/check-web.log | head -20; }
  grep -E "Tests +[0-9]" /tmp/check-web.log | tail -1
fi
[ $rc -eq 0 ] && echo "check: OK" || echo "check: FAIL"
exit $rc
