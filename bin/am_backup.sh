#!/bin/bash
# Daily am backup - SQLite-aware, never a plain cp.
# Order: WAL checkpoint -> .backup to a temp file -> quick_check -> atomic rename.
# Then two copies: a local copy outside the provider directory, and an optional
# off-host copy over SSH (set AM_OFFSITE). On failure the previous dump is left
# untouched and the error is written to the log.
#
# Configuration (environment, all optional):
#   AM_ROOT          default $HOME/agent-memory
#   AM_DB            default $AM_ROOT/data/memory.db
#   AM_BACKUP_DIR    default $AM_ROOT/backup
#   AM_BACKUP_COPY2  default $HOME/am-backup   (second local copy)
#   AM_BACKUP_LOG    default $AM_ROOT/data/am_backup.log
#   AM_OFFSITE       user@host:/path           (enables the off-host copy)
#   AM_OFFSITE_KEY   SSH private key for the off-host copy
set -uo pipefail

AM_ROOT="${AM_ROOT:-$HOME/agent-memory}"
DB="${AM_DB:-$AM_ROOT/data/memory.db}"
BKP="${AM_BACKUP_DIR:-$AM_ROOT/backup}"
LANT2="${AM_BACKUP_COPY2:-$HOME/am-backup}"
LOG="${AM_BACKUP_LOG:-$AM_ROOT/data/am_backup.log}"
OFF_DST="${AM_OFFSITE:-}"
OFF_KEY="${AM_OFFSITE_KEY:-}"
STAMP=$(date +%Y%m%d-%H%M%S)
TMP="$BKP/.tmp-$STAMP.db"
SSH_OPTS="-o BatchMode=yes -o StrictHostKeyChecking=no -o ConnectTimeout=10"
[ -n "$OFF_KEY" ] && SSH_OPTS="-i $OFF_KEY $SSH_OPTS"

mkdir -p "$BKP" "$(dirname "$LOG")"
echo "[$STAMP] start" >> "$LOG"

sqlite3 "$DB" "PRAGMA wal_checkpoint(TRUNCATE);" >> "$LOG" 2>&1 || FAIL=1
[ "${FAIL:-0}" -eq 0 ] || { echo "[$STAMP] FAILED checkpoint exit=$FAIL" >> "$LOG"; exit 1; }

sqlite3 "$DB" ".backup '$TMP'" >> "$LOG" 2>&1 || FAIL=2
[ "${FAIL:-0}" -eq 0 ] || { echo "[$STAMP] FAILED .backup exit=$FAIL" >> "$LOG"; rm -f "$TMP"; exit 2; }

QC=$(sqlite3 "$TMP" "PRAGMA quick_check;" 2>&1)
CNT=$(sqlite3 "$TMP" "SELECT COUNT(*) FROM memories;" 2>&1)
if [ "$QC" != "ok" ]; then
  echo "[$STAMP] FAILED quick_check dump='$QC' - previous dump intact, temp kept at $TMP" >> "$LOG"
  exit 3
fi

# Keep the last 7 days of rotation dumps only.
mv "$TMP" "$BKP/am-$STAMP.db"
find "$BKP" -maxdepth 1 -name 'am-*.db' -type f -mtime +7 -delete

# Second local copy, outside the provider directory.
mkdir -p "$LANT2"
cp -- "$BKP/am-$STAMP.db" "$LANT2/am-$STAMP.db"
find "$LANT2" -maxdepth 1 -name 'am-*.db' -type f -mtime +7 -delete
echo "[$STAMP] local2 ok=$LANT2/am-$STAMP.db" >> "$LOG"

# Off-host copy (optional). A failed transfer never deletes local dumps.
if [ -n "$OFF_DST" ]; then
  if scp $SSH_OPTS "$BKP/am-$STAMP.db" "$OFF_DST/am-$STAMP.db" >> "$LOG" 2>&1; then
    echo "[$STAMP] OFFSITE ok count=$CNT dst=$OFF_DST" >> "$LOG"
    # Prune remote copies older than 7 days and count the remainder.
    # A failure here is a warning only: the local dumps are already safe.
    REMOTE_HOST="${OFF_DST%%:*}"
    REMOTE_DIR="${OFF_DST#*:}"
    N=$(ssh $SSH_OPTS "$REMOTE_HOST" \
        "find '$REMOTE_DIR' -maxdepth 1 -name 'am-*.db' -type f -mtime +7 -delete; \
         find '$REMOTE_DIR' -maxdepth 1 -name 'am-*.db' -type f | wc -l" 2>>"$LOG")
    if [ -n "$N" ]; then
      echo "[$STAMP] offsite_files=$N prune=ok" >> "$LOG"
    else
      echo "[$STAMP] WARN remote prune failed (ssh/find) - offsite_files=unknown" >> "$LOG"
    fi
  else
    echo "[$STAMP] FAILED OFFSITE scp exit=$? - local dumps intact, count=$CNT" >> "$LOG"
    exit 4
  fi
fi

echo "[$STAMP] OK dump=am-$STAMP.db count=$CNT quick_check=$QC" >> "$LOG"
exit 0
