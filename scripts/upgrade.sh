#!/usr/bin/env bash
# SunOwl upgrade (D-082): database backup -> new images -> schema migration -> restart. Run after updating the
# code (git pull / new release archive). A failed migration leaves the old services running; restore with
#   docker compose --project-directory deploy exec -T db pg_restore -U sunowl -d sunowl --clean < backups/<file>.dump
set -euo pipefail
cd "$(dirname "$0")/.."
ROOT="$PWD"
DEPLOY="$ROOT/deploy"
ENVF="$DEPLOY/.env"
[ -f "$ENVF" ] || { echo "HATA: deploy/.env yok; önce scripts/install.sh" >&2; exit 1; }
say() { printf '\033[1m==> %s\033[0m\n' "$*"; }
dc() { docker compose --project-directory "$DEPLOY" -f "$DEPLOY/docker-compose.yml" "$@"; }
set -a; . "$ENVF"; set +a
OLD="${SUNOWL_VERSION:-latest}"
NEW="$(git -C "$ROOT" describe --tags --always --dirty 2>/dev/null || echo latest)"
PROFILE=()
dc --profile sim ps --services --status running 2>/dev/null | grep -qx sim && PROFILE=(--profile sim)

mkdir -p "$ROOT/backups"
STAMP="$(date -u +%Y%m%d-%H%M%S)"
DUMP="$ROOT/backups/sunowl-$STAMP-$OLD.dump"
say "yedek: ${DUMP#"$ROOT"/}"
dc exec -T db pg_dump -U sunowl -d sunowl -Fc >"$DUMP"
[ -s "$DUMP" ] || { echo "HATA: yedek boş" >&2; exit 1; }

say "imajlar: $OLD -> $NEW"
export SUNOWL_VERSION="$NEW"
dc build >"$ROOT/backups/build-$STAMP.log" 2>&1 || { tail -30 "$ROOT/backups/build-$STAMP.log"; exit 1; }
say "şema yükseltme"
dc run --rm migrate
sed -i "s/^SUNOWL_VERSION=.*/SUNOWL_VERSION=$NEW/" "$ENVF"
say "servisler yeniden başlatılıyor"
dc "${PROFILE[@]}" up -d --remove-orphans >/dev/null
URL="https://${SUNOWL_DOMAIN}"
[ "${SUNOWL_HTTPS_PORT:-443}" != "443" ] && URL="$URL:${SUNOWL_HTTPS_PORT}"
for _ in $(seq 1 60); do curl -ksf "$URL/api/health" >/dev/null 2>&1 && break; sleep 2; done
curl -ksf "$URL/api/version" || { echo "HATA: API yanıt vermiyor" >&2; exit 1; }
echo
say "tamam ($NEW); eski yedekler backups/ altında (silinmez)"
