#!/usr/bin/env bash
# Restore a nightly backup over the live database (REL-5).
#
#   scripts/restore_backup.sh data/prod/backups/dailygamebot-2027-01-05.sqlite3 [prod|test]
#
# The current database is kept beside it as *.before-restore-<timestamp>.
set -euo pipefail

backup="${1:?usage: $0 <backup file> [prod|test]}"
which="${2:-prod}"
case "$which" in
  prod) service=bot ;;
  test) service=bot-test ;;
  *) echo "second argument must be prod or test" >&2; exit 2 ;;
esac

cd "$(dirname "$0")/.."
db="data/$which/dailygamebot.sqlite3"
[ -f "$backup" ] || { echo "no such backup: $backup" >&2; exit 1; }

profile=()
[ "$which" = test ] && profile=(--profile test)

echo "Stopping $service..."
docker compose "${profile[@]}" stop "$service"

if [ -f "$db" ]; then
  keep="$db.before-restore-$(date +%Y%m%d-%H%M%S)"
  cp -p "$db" "$keep"
  echo "Kept the current database as $keep"
fi
rm -f "$db-wal" "$db-shm"
cp "$backup" "$db"

echo "Starting $service..."
docker compose "${profile[@]}" up -d "$service"
docker compose "${profile[@]}" exec "$service" python -m dailygamebot.tools check
docker compose "${profile[@]}" exec "$service" python -m dailygamebot.tools summary
