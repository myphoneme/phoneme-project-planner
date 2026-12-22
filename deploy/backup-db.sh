#!/usr/bin/env bash
# Copies the planner database with a date in the name. Run by hand or from cron:
#   0 2 * * *  /srv/phoneme-project-planner/deploy/backup-db.sh
# EDIT the two paths. Keeps the newest 14 copies.
set -Eeuo pipefail
DB_FILE="/var/lib/phoneme-planner/planner.db"
BACKUP_DIR="/var/backups/phoneme-planner"
mkdir -p "$BACKUP_DIR"
OUT="$BACKUP_DIR/planner.db.$(date +%Y%m%d-%H%M%S)"
if command -v sqlite3 >/dev/null 2>&1; then sqlite3 "$DB_FILE" ".backup '$OUT'"; else cp "$DB_FILE" "$OUT"; fi
ls -1t "$BACKUP_DIR"/planner.db.* | tail -n +15 | while read -r old; do rm -f "$old"; done
echo "Backup saved to $OUT"
