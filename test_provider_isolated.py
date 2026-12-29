"""Tes provider pada DB TERPISAH — jangan pernah sentuh otak bersama asli.

Pelajaran dari sesi ini: tes yang berani DROP TABLE pada memory.db asli
menghapus memori agent lain. Semua kasus destruktif di sini jalan di
salinan sekali-pakai di bawah TMPDIR.
"""
import os, shutil, sqlite3, sys, time, tempfile

sys.path.insert(0, os.environ.get("HERMES_AGENT_DIR", os.path.expanduser("~/.hermes/hermes-agent")))
from agent.agent_init_memory_provider import resolve_memory_provider

REAL = os.path.join(os.environ.get("AGENT_MEMORY_DIR", os.path.expanduser("~/agent-memory/data")), "memory.db")
TMP = tempfile.mkdtemp(prefix="amtest-")
TEST_DB = os.path.join(TMP, "memory.db")
shutil.copy(REAL, TEST_DB)

os.environ["AGENT_MEMORY_DIR"] = TMP
os.environ["AGENT_NAME"] = "hermes"

p = resolve_memory_provider("agentmemory")
p.initialize("s", hermes_home=os.environ.get("HERMES_HOME", os.path.expanduser("~/.hermes")))
assert str(p._db) == TEST_DB, f"BAHAYA: provider menunjuk DB lain: {p._db}"

ok = []
def chk(name, cond):
    ok.append(bool(cond))
    print(("  LOLOS " if cond else "  GAGAL ") + name)

def fresh():
    p._cache = ""
    p._recall("VPS Node 22 paket")

def write(sql, args=()):
    c = sqlite3.connect(TEST_DB); c.execute(sql, args); c.commit(); c.close()

print("DB uji (salinan):", TEST_DB)
print()
print("=== TES KLASIK ===")
fresh(); chk("A tanpa commit -> cache dipakai", bool(p.prefetch("VPS Node 22 paket")))
fresh(); write("INSERT INTO memories (type,content,project,agent_id,tags,importance,created_at,updated_at) VALUES('semantic','TX','global','x','',3,'2026','2026')")
chk("B INSERT -> cache dibatalkan", not p.prefetch("x"))
fresh(); write("UPDATE memories SET content='TY' WHERE content='TX'")
chk("C UPDATE -> cache dibatalkan", not p.prefetch("x"))
fresh(); write("DELETE FROM memories WHERE content='TY'")
chk("D DELETE -> cache dibatalkan", not p.prefetch("x"))
fresh(); chk("E prefetch #1 -> ADA (cache hidup lintas-panggilan)", bool(p.prefetch("VPS Node 22 paket")))
chk("F prefetch #2 -> kosong (sekali-pakai)", not p.prefetch("VPS Node 22 paket"))
fresh(); p._cache_at = time.monotonic() - 31
chk("G TTL >31s -> kosong", not p.prefetch("x"))

print()
print("=== LUBANG 1: trigger hilang saat tabel di-rebuild ===")
c = sqlite3.connect(TEST_DB); c.execute("DROP TABLE memories"); c.commit()
n = c.execute("SELECT COUNT(*) FROM sqlite_master WHERE type='trigger' AND name LIKE '_amseq%'").fetchone()[0]
c.execute("""CREATE TABLE memories (
    id INTEGER PRIMARY KEY AUTOINCREMENT, type TEXT NOT NULL, content TEXT NOT NULL,
    project TEXT DEFAULT 'global', agent_id TEXT, tags TEXT DEFAULT '', importance INTEGER DEFAULT 3,
    created_at TEXT, updated_at TEXT, access_count INTEGER DEFAULT 0, last_accessed TEXT)""")
c.commit(); c.close()
p.initialize("s", hermes_home=os.environ.get("HERMES_HOME", os.path.expanduser("~/.hermes")))
c = sqlite3.connect(TEST_DB)
back = c.execute("SELECT COUNT(*) FROM sqlite_master WHERE type='trigger' AND name LIKE '_amseq%'").fetchone()[0]
c.close()
chk("H trigger di-recreate otomatis saat init (=3)", back == 3)
p.initialize("s", hermes_home=os.environ.get("HERMES_HOME", os.path.expanduser("~/.hermes")))
v0 = p._data_version()
write("INSERT INTO memories (type,content,project,agent_id,tags,importance,created_at,updated_at) VALUES('semantic','POST-REBUILD','global','x','',3,'2026','2026')")
chk("H2 counter naik setelah rebuild", p._data_version() != v0)

print()
print("=== LUBANG 2: seq tak terbaca -> cache ditolak ===")
p._cache = "palsu"; p._cache_at = time.monotonic(); p._cache_seq = None
chk("I cache tanpa seq -> tidak disajikan", not p.prefetch("x"))

print()
print("=== RANTAI BACA: tulis -> FTS -> recall (bug snippet) ===")
p.initialize("s", hermes_home=os.environ.get("HERMES_HOME", os.path.expanduser("~/.hermes")))
p._write("ZEESHAN-QA: sample fact for the isolation test.", "global", 4)
p._cache = ""
blk, _ = p._search_versioned("ZEESHAN-QA 9Router farm")
chk("J recall FTS mengembalikan teks (bukan kosong)", "ZEESHAN-QA" in blk)
p._cache = ""
p._recall("ZEESHAN-QA 9Router farm")
chk("K prefetch jalur sesungguhnya", "ZEESHAN-QA" in p.prefetch("ZEESHAN-QA"))

print()
print("RINGKASAN: %d/%d LOLOS" % (sum(ok), len(ok)))
print()
print("=== bukti otak bersama TIDAK tersentuh ===")
c = sqlite3.connect(REAL)
print("  memories di DB asli:", c.execute("SELECT COUNT(*) FROM memories").fetchone()[0], "baris")
c.close()
shutil.rmtree(TMP, ignore_errors=True)
print("  (DB uji dihapus)")