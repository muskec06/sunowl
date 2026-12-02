#!/usr/bin/env bash
# SunOwl disaster recovery (Faz 9/06): restore a backup as the live database, then migrate and restart.
# The current database is kept as sunowl_before_<UTC stamp> until you drop it.
#
#   scripts/restore.sh backups/sunowl-20261202-023000.dump [--yes]
set -euo pipefail
cd "$(dirname "$0")/.."
DUMP="${1:-}" YES="${2:-}"
[ -n "$DUMP" ] && [ -f "$DUMP" ] || { echo "kullanım: scripts/restore.sh backups/<yedek>.dump [--yes]" >&2; exit 2; }
case "$(cd "$(dirname "$DUMP")" && pwd)" in
  "$PWD/backups") ;;
  *) echo "HATA: yedek backups/ klasöründe olmalı (konteynerde /backups)" >&2; exit 2 ;;
esac
dc() { docker compose --project-directory deploy -f deploy/docker-compose.yml "$@"; }
if [ "$YES" != "--yes" ]; then
  read -r -p "Canlı veritabanı $(basename "$DUMP") ile değiştirilecek. Devam? [e/H] " a
  [ "$a" = "e" ] || [ "$a" = "E" ] || exit 1
fi
SVCS="$(dc ps --services --status running | grep -vx db || true)"
echo "==> servisler durduruluyor"
dc --profile sim stop $(dc --profile sim config --services | grep -vx db) >/dev/null 2>&1 || true
dc up -d db >/dev/null
echo "==> geri yükleme"
dc run --rm -T migrate backup restore "/backups/$(basename "$DUMP")" --yes
echo "==> şema güncelleme ve başlatma"
dc run --rm -T migrate >/dev/null
# shellcheck disable=SC2086
[ -n "$SVCS" ] && dc --profile sim up -d $SVCS >/dev/null
echo "==> tamam"
