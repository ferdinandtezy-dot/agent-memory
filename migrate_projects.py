#!/usr/bin/env python3
"""
One-shot migration: re-point legacy memories to the correct project namespace.

The original test data was written with project='agent.<name>' and
agent_id='<name>'.  With the orchestrator model the *project* should be the
real work namespace (e.g. 'hermes', 'opencode'), while agent_id stays as the
authoring agent.  This script maps:

    agent.opencode -> opencode   (agent_id stays 'opencode')
    agent.hermes   -> hermes     (agent_id stays 'hermes')

Idempotent: rows already migrated (project has no 'agent.' prefix) are left
untouched.  Writes a timestamped backup of the DB first.

Usage:
    python3 migrate_projects.py [--dir ~/agent-memory/data] [--dry-run]
"""
from __future__ import annotations

import argparse
import os
import shutil
import sqlite3
from datetime import datetime
from pathlib import Path


def migrate(db_path: Path, dry_run: bool = False) -> int:
    if not db_path.exists():
        raise SystemExit(f"DB not found: {db_path}")

    print(f"DB: {db_path}")
    rows = sqlite3.connect(db_path).execute(
        "SELECT id, project, agent_id FROM memories "
        "WHERE project LIKE 'agent.%'"
    ).fetchall()

    print(f"Legacy rows to migrate: {len(rows)}")
    for rid, proj, aid in rows:
        new_proj = proj[len("agent."):]
        print(f"  [{rid}] project {proj!r} -> {new_proj!r}  (agent_id={aid!r})")

    if dry_run:
        print("DRY-RUN — no changes written.")
        return len(rows)

    if not rows:
        print("Nothing to do.")
        return 0

    backup = db_path.with_suffix(
        f".db.bak-{datetime.now().strftime('%Y%m%d-%H%M%S')}"
    )
    shutil.copy2(db_path, backup)
    print(f"Backup: {backup}")

    conn = sqlite3.connect(db_path)
    conn.execute(
        "UPDATE memories SET project = substr(project, 7) "
        "WHERE project LIKE 'agent.%'"
    )
    conn.commit()
    n = conn.execute("SELECT changes()").fetchone()[0]
    conn.close()
    print(f"Migrated {n} rows.")
    return n


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", default=os.environ.get("AGENT_MEMORY_DIR") or os.path.expanduser("~/agent-memory/data"))
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    migrate(Path(a.dir) / "memory.db", a.dry_run)
