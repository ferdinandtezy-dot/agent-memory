import os
import sys, sqlite3
sys.path.insert(0, os.environ.get("HERMES_AGENT_DIR", os.path.expanduser("~/.hermes/hermes-agent")))
from agent.agent_init_memory_provider import resolve_memory_provider

DB = os.path.join(os.environ.get("AGENT_MEMORY_DIR", os.path.expanduser("~/agent-memory/data")), "memory.db")
p = resolve_memory_provider("agentmemory")
p.initialize("s", hermes_home=os.environ.get("HERMES_HOME", os.path.expanduser("~/.hermes")))

print("=== 1. baca lewat provider (FTS5 path) ===")
r = p._search("provider agentmemory sqlite")
print("  _search    :", (r[:180] + "...") if r else "KOSONG")

p._cache = ""
blk, seq = p._search_versioned("provider agentmemory sqlite")
print("  versioned  :", repr(blk[:150]) if blk else "KOSONG")
print("  seq        :", seq)

print()
print("=== 2. end-to-end: tulis -> FTS trigger -> baca ===")
print("  _write ->", p._write("FAKTA-UJI: sample fact for the recall test.", "global", 4)[:90])

c = sqlite3.connect(DB)
hit = c.execute("SELECT rowid FROM memories_fts WHERE memories_fts MATCH ?", ('"FAKTA-UJI"',)).fetchall()
print("  FTS match FAKTA-UJI:", hit)
c.close()

p._cache = ""
blk, seq = p._search_versioned('"FAKTA-UJI" 9Router farm')
print("  recall     :", repr(blk[:250]) if blk else "KOSONG  <-- kalau KOSONG, trigger FTS mati")

print()
print("=== 3. prefetch penuh (jalur sesungguhnya) ===")
p._cache = ""
p._recall("FAKTA-UJI 9Router farm")
out = p.prefetch("FAKTA-UJI 9Router farm")
print("  prefetch   :", repr(out[:250]) if out else "KOSONG")

c = sqlite3.connect(DB)
c.execute("DELETE FROM memories WHERE content LIKE 'FAKTA-UJI%'")
c.execute("DELETE FROM memories WHERE content LIKE 'TES-TRIGGER-FTS%'")
c.commit()
print()
print("  baris sisa :", c.execute("SELECT COUNT(*) FROM memories").fetchone()[0])
c.close()