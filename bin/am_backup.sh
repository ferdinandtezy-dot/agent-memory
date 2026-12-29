#!/bin/bash
# am backup harian — SQLite-aware, no cp. Urutan: checkpoint -> .backup tmp -> quick_check tmp -> rename.
# Lalu 2 salinan: lokal /root/am-backup (lantai 2, luar direktori provider) + off-host VPS kedua via scp.
# Gagal = dump lama TIDAK disentuh, alarm ditulis ke log yang dibaca @agentpintar via `am`.
set -uo pipefail
DB=/root/agent-memory/data/memory.db
BKP=/root/agent-memory/backup
LANT2=/root/am-backup
LOG=/root/agent-memory/data/am_backup.log
STAMP=$(date +%Y%m%d-%H%M%S)
TMP="$BKP/.tmp-$STAMP.db"
# off-host: VPS kedua 94.237.73.249. KUNCI WAJIB hermes_app_phone dan USER WAJIB root —
# comot_deploy/id_ed25519 ditolak, ubuntu@ ditolak (kunci terdaftar di authorized_keys root).
OFF_KEY=/root/.ssh/hermes_app_phone
OFF_DST=root@94.237.73.249:/root/am-offsite
SSH_OPTS="-i $OFF_KEY -o BatchMode=yes -o StrictHostKeyChecking=no -o ConnectTimeout=10"

echo "[$STAMP] mulai" >> "$LOG"
sqlite3 "$DB" "PRAGMA wal_checkpoint(TRUNCATE);" >> "$LOG" 2>&1 || FAIL=1
[ "${FAIL:-0}" -eq 0 ] || { echo "[$STAMP] GAGAL checkpoint exit=$FAIL" >> "$LOG"; exit 1; }

sqlite3 "$DB" ".backup '$TMP'" >> "$LOG" 2>&1 || FAIL=2
[ "${FAIL:-0}" -eq 0 ] || { echo "[$STAMP] GAGAL .backup exit=$FAIL" >> "$LOG"; rm -f "$TMP"; exit 2; }

QC=$(sqlite3 "$TMP" "PRAGMA quick_check;" 2>&1)
CNT=$(sqlite3 "$TMP" "SELECT COUNT(*) FROM memories;" 2>&1)
if [ "$QC" != "ok" ]; then
  echo "[$STAMP] GAGAL quick_check dump='$QC' — dump lama UTUH, tmp disimpan di $TMP" >> "$LOG"
  exit 3
fi

# rotasi 7 hari (HANYA dump rotasi, bukan sampah insiden)
mv "$TMP" "$BKP/am-$STAMP.db"
find "$BKP" -maxdepth 1 -name 'am-*.db' -type f -mtime +7 -delete

# lantai 2: salinan lokal di luar /root/agent-memory
mkdir -p "$LANT2"
cp -- "$BKP/am-$STAMP.db" "$LANT2/am-$STAMP.db"
find "$LANT2" -maxdepth 1 -name 'am-*.db' -type f -mtime +7 -delete
echo "[$STAMP] LOKAL2 ok=$LANT2/am-$STAMP.db" >> "$LOG"

# lantai 3: off-host VPS kedua. Gagal scp TIDAK menghapus dump lokal.
if scp $SSH_OPTS "$BKP/am-$STAMP.db" "$OFF_DST/am-$STAMP.db" >> "$LOG" 2>&1; then
  echo "[$STAMP] OFFSITE ok count=$CNT key=hermes_app_phone dst=$OFF_DST" >> "$LOG"
  # prune remote H+7 + hitung sisa. Gagal = kuning (catat), JANGAN exit: dump lokal sudah aman.
  N=$(ssh $SSH_OPTS root@94.237.73.249 \
      "find /root/am-offsite -maxdepth 1 -name 'am-*.db' -type f -mtime +7 -delete; \
       find /root/am-offsite -maxdepth 1 -name 'am-*.db' -type f | wc -l" 2>>"$LOG")
  if [ -n "$N" ]; then
    echo "[$STAMP] offsite_files=$N prune=ok" >> "$LOG"
  else
    echo "[$STAMP] KUNING prune remote gagal (ssh/find) — offsite_files=tidak diketahui" >> "$LOG"
  fi
else
  echo "[$STAMP] GAGAL OFFSITE scp exit=$? — dump lokal & lantai2 UTUH, count=$CNT" >> "$LOG"
  exit 4
fi

echo "[$STAMP] OK dump=am-$STAMP.db count=$CNT quick_check=$QC" >> "$LOG"
exit 0
