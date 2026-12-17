#!/bin/sh
# Restore a backup made by backup.sh. Replaces the data in the running install.
# Usage: infrastructure/docker/restore.sh <brewing-....dump> [brewing-...-media.tar]
set -eu
cd "$(dirname "$0")/../.."
[ $# -ge 1 ] || { echo "Usage: $0 <backup.dump> [media.tar]" >&2; exit 1; }
db="$1"
media="${2:-}"
[ -f "$db" ] || { echo "No such file: $db" >&2; exit 1; }

printf 'Restore replaces the data in this install. Type RESTORE to continue: '
read -r answer
[ "$answer" = "RESTORE" ] || { echo "Restore cancelled."; exit 1; }

docker compose exec -T db sh -c 'pg_restore -U "$POSTGRES_USER" -d "$POSTGRES_DB" --clean --if-exists --no-owner' < "$db"
if [ -n "$media" ]; then
  docker compose exec -T api sh -c 'mkdir -p /var/lib/brewing/media && tar -C /var/lib/brewing/media -xf -' < "$media"
fi
docker compose restart api
echo "Restore complete."
