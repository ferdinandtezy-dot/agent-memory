#!/usr/bin/env bash
# Bukti race: 3 ronde x 8 proses init bersamaan atas DB dengan trigger dihapus.
set -u
PY=/root/.hermes/installs/8a4017c4cabfe15f/environments/d6315067b19444c7ac7f1e30a7278adf/venv/bin/python3
export AGENT_MEMORY_DIR=/root/agent-memory/data AGENT_NAME=hermes
S=/root/.hermes/profiles/agentpintar/cache/scratch/race_worker.py
DB=/root/agent-memory/data/memory.db

echo "=== BUKTI RACE: 8 proses init bersamaan, trigger dihapus dulu ==="
echo
for r in 1 2 3; do
  echo "--- ronde $r (8 worker) ---"
  for i in 0 1 2 3 4 5 6 7; do
    "$PY" "$S" "$i" 8 &
  done
  wait
  n=$("$PY" -c "
import sqlite3
c=sqlite3.connect('$DB')
print(c.execute(\"SELECT COUNT(*) FROM sqlite_master WHERE type='trigger' AND name LIKE '_amseq%'\").fetchone()[0])
")
  echo "  -> trigger _amseq: jumlah = $n  (harus 3)"
  echo
done

echo "=== kontrol: BEGIN IMMEDIATE benar-benar menahan, bukan crash ==="
"$PY" -c "
import sqlite3, time, threading
DB='$DB'
def hold(tag):
    c=sqlite3.connect(DB, timeout=5.0, isolation_level=None)
    c.execute('BEGIN IMMEDIATE'); print('  '+tag+': dapat lock'); time.sleep(1.2)
    c.execute('COMMIT'); c.close(); print('  '+tag+': lepas lock')
def wait(tag):
    time.sleep(0.2)
    c=sqlite3.connect(DB, timeout=5.0, isolation_level=None)
    t0=time.time(); c.execute('BEGIN IMMEDIATE')
    print('  '+tag+': dapat lock setelah %.2fs (BLOK, bukan crash)' % (time.time()-t0))
    c.execute('COMMIT'); c.close()
ts=[threading.Thread(target=hold,args=('A',)), threading.Thread(target=wait,args=('B',))]
[t.start() for t in ts]; [t.join() for t in ts]
"

echo
echo "=== verifikasi counter tetap benar setelah semua race ==="
"$PY" -c "
import sqlite3
c=sqlite3.connect('$DB')
v0=c.execute('SELECT v FROM _amseq').fetchone()[0]
c.execute(\"INSERT INTO memories (type,content,project,agent_id,tags,importance,created_at,updated_at) VALUES('semantic','RACE-OK','global','x','',3,'2026','2026')\")
c.commit()
v1=c.execute('SELECT v FROM _amseq').fetchone()[0]
print('  v sebelum=%d sesudah=%d -> %s' % (v0,v1,'NAIK (LOLOS)' if v1>v0 else 'BEKU (GAGAL)'))
c.execute(\"DELETE FROM memories WHERE content='RACE-OK'\"); c.commit()
print('  baris bersih:', c.execute('SELECT COUNT(*) FROM memories').fetchone()[0])
c.close()
"
