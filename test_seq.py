import os, shutil, sys, tempfile, time, sqlite3 as s3
sys.path.insert(0, os.environ.get("HERMES_AGENT_DIR", os.path.expanduser("~/.hermes/hermes-agent")))
from agent.agent_init_memory_provider import resolve_memory_provider

REAL = os.path.join(os.environ.get("AGENT_MEMORY_DIR", os.path.expanduser("~/agent-memory/data")), "memory.db")
TMP = tempfile.mkdtemp(prefix="amseq-")
DB = os.path.join(TMP, "memory.db")
shutil.copy(REAL, DB)
os.environ["AGENT_MEMORY_DIR"] = TMP
p = resolve_memory_provider("agentmemory")
p.initialize("s", hermes_home=os.environ.get("HERMES_HOME", os.path.expanduser("~/.hermes")))
assert str(p._db) == DB, f"Refusing to run destructive test on {p._db}"

ok = []
def chk(name, cond):
    ok.append(bool(cond))
    print(("  LOLOS " if cond else "  GAGAL ") + name)

def fresh():
    p._cache = ""
    p._recall("deploy downgo kuning")

def write(sql, args=()):
    c = s3.connect(DB)
    c.execute(sql, args)
    c.commit()
    c.close()

print("=== TES KLASIK ===")
fresh(); chk("A tanpa commit -> cache dipakai", p.prefetch("x"))
fresh(); write("INSERT INTO memories (type,content,project,agent_id,tags,importance,created_at,updated_at) VALUES('semantic','TX','global','x','',3,'2026','2026')")
chk("B INSERT -> cache dibatalkan", not p.prefetch("x"))
fresh(); write("UPDATE memories SET content='TY' WHERE content='TX'")
chk("C UPDATE -> cache dibatalkan", not p.prefetch("x"))
fresh(); write("DELETE FROM memories WHERE content='TY'")
chk("D DELETE -> cache dibatalkan", not p.prefetch("x"))
fresh(); chk("E prefetch #1 -> ADA (cache hidup lintas-panggilan)", p.prefetch("x"))
chk("F prefetch #2 -> kosong (sekali-pakai)", not p.prefetch("x"))
fresh(); p._cache_at = time.monotonic() - 31
chk("G TTL >31s -> kosong", not p.prefetch("x"))

print()
print("=== LUBANG 1: trigger hilang, tabel di-rebuild (skenario nyata) ===")
c = s3.connect(DB); c.execute("DROP TABLE memories"); c.commit()
n = c.execute("SELECT COUNT(*) FROM sqlite_master WHERE type='trigger' AND name LIKE '_amseq%'").fetchone()[0]
# memory.py membangun kembali tabelnya (skema sama), TANPA trigger kita.
c.execute("""CREATE TABLE memories (
    id INTEGER PRIMARY KEY AUTOINCREMENT, type TEXT NOT NULL, content TEXT NOT NULL,
    project TEXT DEFAULT 'global', agent_id TEXT, tags TEXT, importance INTEGER DEFAULT 3,
    created_at TEXT, updated_at TEXT, access_count INTEGER DEFAULT 0, last_accessed TEXT)""")
c.commit(); c.close()
print("  setelah rebuild tanpa trigger, tersisa:", n)
p.initialize("s", hermes_home=os.environ.get("HERMES_HOME", os.path.expanduser("~/.hermes")))  # provider init -> harus recreate
c = s3.connect(DB)
back = c.execute("SELECT COUNT(*) FROM sqlite_master WHERE type='trigger' AND name LIKE '_amseq%'").fetchone()[0]
c.close()
chk("H trigger di-recreate otomatis saat init (=3)", back == 3)
print("  trigger sekarang:", back)
# dan counter-nya benar-benar berfungsi lagi
p.initialize("s", hermes_home=os.environ.get("HERMES_HOME", os.path.expanduser("~/.hermes")))
v0 = p._data_version()
c = s3.connect(DB); c.execute("INSERT INTO memories (type,content,project,agent_id,tags,importance,created_at,updated_at) VALUES('semantic','POST-REBUILD','global','x','',3,'2026','2026')"); c.commit(); c.close()
chk("H2 counter naik setelah rebuild", p._data_version() != v0)

print()
print("=== LUBANG 2: seq tak terbaca -> cache ditolak, bukan disajikan ===")
p.initialize("s", hermes_home=os.environ.get("HERMES_HOME", os.path.expanduser("~/.hermes")))
p._cache = "block palsu"; p._cache_at = time.monotonic(); p._cache_seq = None
chk("I cache tanpa seq -> tidak disajikan", not p.prefetch("x"))

print()
print("RINGKASAN: %d/%d LOLOS" % (sum(ok), len(ok)))
shutil.rmtree(TMP, ignore_errors=True)
