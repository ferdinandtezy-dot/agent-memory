#!/usr/bin/env python3
"""Standalone core tests for memory.py - no Hermes provider required.

Run:  python3 test_core.py
Uses a temporary database directory; the real database is never touched.
"""
import os
import sqlite3
import sys
import tempfile
from pathlib import Path

TMP = tempfile.mkdtemp(prefix="am-core-")
os.environ["AGENT_MEMORY_DIR"] = TMP
sys.path.insert(0, str(Path(__file__).resolve().parent))

import memory as mem  # noqa: E402

passed = 0
failed = 0


def check(name: str, cond: bool, detail: str = "") -> None:
    global passed, failed
    if cond:
        passed += 1
        print(f"  PASS  {name}")
    else:
        failed += 1
        print(f"  FAIL  {name} {detail}")


def ids(rows) -> list:
    return [r["id"] for r in rows]


def main() -> int:
    conn = mem.get_connection()
    mem.init_db(conn)
    check("database created in AGENT_MEMORY_DIR", Path(TMP, "memory.db").exists())

    mid = mem.store(conn, "semantic", "The FTS index must stay in sync after deletes",
                    project="global", tags="fts,sync", importance=4)
    check("store returns an id", isinstance(mid, int) and mid > 0)

    rows = mem.search(conn, "FTS index sync")
    check("search finds the new memory", mid in ids(rows), f"got {ids(rows)}")

    row = conn.execute("SELECT tags, importance FROM memories WHERE id=?", (mid,)).fetchone()
    check("tags and importance round-trip", row["tags"] == "fts,sync" and row["importance"] == 4)

    mem.update(conn, mid, content="Updated: the trigram cache is rebuilt on write")
    check("update changes content", mid in ids(mem.search(conn, "trigram cache")))
    check("old content is gone from the index", mid not in ids(mem.search(conn, "stay in sync after deletes")))

    try:
        mem.store(conn, "not-a-type", "invalid")
        check("invalid type is rejected", False)
    except Exception:
        check("invalid type is rejected", True)

    mem.delete(conn, mid)
    check("delete removes from search", mid not in ids(mem.search(conn, "trigram cache")))

    n = conn.execute("SELECT COUNT(*) FROM memories").fetchone()[0]
    nf = conn.execute("SELECT COUNT(*) FROM memories_fts").fetchone()[0]
    check("FTS index and table agree", n == nf, f"memories={n} fts={nf}")
    qc = conn.execute("PRAGMA quick_check").fetchone()[0]
    check("quick_check ok", qc == "ok", qc)

    conn.close()
    print(f"\nRESULT: {passed} passed, {failed} failed  (db: {TMP})")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
