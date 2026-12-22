#!/usr/bin/env bash
# Fast gate: ruff + pyright + fast tests + web, in parallel. Full logs in /tmp/check-*.log; prints only summaries/errors.
set -u
cd "$(dirname "$0")/.."
export UV_SYSTEM_CERTS=1; unset UV_NATIVE_TLS
rc=0
uv run ruff check --quiet --output-format concise >/tmp/check-ruff.log 2>&1 || { rc=1; head -20 /tmp/check-ruff.log; }
uv run ruff format --check -q . >>/tmp/check-ruff.log 2>&1 || { rc=1; echo "ruff format: needs formatting"; }
uv run pyright >/tmp/check-pyright.log 2>&1 & pyright=$!
# Every test has its own database and free ports: split the files over three processes, largest first.
SHARDS=3; shards=()
for i in $(seq 0 $((SHARDS - 1))); do
  ls -S tests/test_*.py | awk -v n=$SHARDS -v i="$i" 'NR % n == i' \
    | xargs uv run pytest -q -m "not slow" -p no:cacheprovider >/tmp/check-pytest-$i.log 2>&1 & shards+=($!)
done
web=
if [ -d apps/web/node_modules ]; then  # web: tsc + vitest (build only in CI)
  (cd apps/web && pnpm exec tsc -b && pnpm exec vitest run) >/tmp/check-web.log 2>&1 & web=$!
fi
wait $pyright || { rc=1; grep -E "error|warning" /tmp/check-pyright.log | head -20; }
tail -1 /tmp/check-pyright.log
for i in "${!shards[@]}"; do
  wait "${shards[$i]}" || { rc=1; grep -E "^(FAILED|ERROR)|Error" /tmp/check-pytest-$i.log | head -20; }
  tail -1 /tmp/check-pytest-$i.log
done
if [ -n "$web" ]; then
  wait $web || { rc=1; grep -E "error TS|FAIL|AssertionError|Error:" /tmp/check-web.log | head -20; }
  grep -E "Tests +[0-9]" /tmp/check-web.log | tail -1
fi
[ $rc -eq 0 ] && echo "check: OK" || echo "check: FAIL"
exit $rc
