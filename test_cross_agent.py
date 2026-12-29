#!/usr/bin/env python3
"""
Cross-agent isolation test.

Verifies three things against a throwaway DB:

  1. ISOLATION  — a memory agent 'one' writes to its own namespace is NOT
                  visible to agent 'two' (proves private namespaces hold).
  2. SHARED     — a memory written with --project global by 'one' IS visible
                  to 'two' (proves the shared slot works).
  3. ORCHESTRATE— the orchestrator sees everything.

Detection note: `memory search` ALWAYS echoes the query in its banner line
("Search: '<query>'"), so `'SECRET' in stdout` is a false positive even when
nothing matched.  A hit is only a hit when the result block is non-empty —
we key off the literal 'no results found' marker instead.

Run with a clean env; AGENT_MEMORY_DIR is set per-subprocess.
"""
from __future__ import annotations

import os
import subprocess
import sys
import tempfile
from pathlib import Path

MEM = Path(__file__).parent / "memory.py"

NO_RESULTS = "no results found"


def run(agent: str, *args: str, dbdir: str) -> subprocess.CompletedProcess:
    env = {
        **os.environ,
        "AGENT_MEMORY_DIR": dbdir,
        "AGENT_NAME": agent,
    }
    return subprocess.run(
        [sys.executable, str(MEM), *args],
        env=env, capture_output=True, text=True,
    )


def has_hit(stdout: str) -> bool:
    """True only when search/list actually returned rows.

    The query banner is always printed, so we must NOT look for the needle.
    Empty results print the 'no results found' marker; a non-empty block
    never contains it.
    """
    return NO_RESULTS not in stdout


def main() -> int:
    tmp = tempfile.mkdtemp(prefix="memtest-")
    print(f"Test DB dir: {tmp}\n")

    # ── 1. agent 'one' writes a PRIVATE memory ────────────────────────────
    r = run("one", "store", "--type", "semantic",
            "--content", "RAHASIA-ONE: hanya agent one yang boleh lihat ini",
            "--project", "one", "--importance", "4", dbdir=tmp)
    print("[1] agent 'one' STORE (private) -> returncode", r.returncode)
    print(r.stdout.strip())

    # ── 2. agent 'one' writes a GLOBAL (shared) memory ────────────────────
    r = run("one", "store", "--type", "semantic",
            "--content", "GLOBAL-SHARED: semua agent boleh lihat ini",
            "--project", "global", "--importance", "3", dbdir=tmp)
    print("\n[2] agent 'one' STORE (global) -> returncode", r.returncode)
    print(r.stdout.strip())

    # ── 3. agent 'two' writes its own PRIVATE memory ──────────────────────
    r = run("two", "store", "--type", "semantic",
            "--content", "RAHASIA-TWO: hanya agent two yang boleh lihat ini",
            "--project", "two", "--importance", "4", dbdir=tmp)
    print("\n[3] agent 'two' STORE (private) -> returncode", r.returncode)
    print(r.stdout.strip())

    # ── 4. CROSS-READ: 'two' searches for 'one' secret -> must miss ───────
    r = run("two", "search", "--query", "RAHASIA-ONE", dbdir=tmp)
    print("\n[4] agent 'two' SEARCH 'RAHASIA-ONE' -> returncode", r.returncode)
    print(r.stdout.strip())
    leak = has_hit(r.stdout)
    print(f"    >>> LEAK? {'YES — ISOLATION BROKEN' if leak else 'NO — hidden, good'}")

    # ── 5. SHARED: 'two' sees the GLOBAL memory written by 'one' ──────────
    r = run("two", "search", "--query", "GLOBAL-SHARED", dbdir=tmp)
    print("\n[5] agent 'two' SEARCH 'GLOBAL-SHARED' -> returncode", r.returncode)
    print(r.stdout.strip())
    sees_global = has_hit(r.stdout)
    print(f"    >>> shared visible to 'two'? "
          f"{'YES — correct' if sees_global else 'NO — WRONG (global dead)'}")

    # ── 5b. prove it round-trips in both directions ───────────────────────
    r = run("two", "store", "--type", "semantic",
            "--content", "GLOBAL-FROM-TWO: balasan dari agent two",
            "--project", "global", "--importance", "3", dbdir=tmp)
    print("\n[5b] agent 'two' STORE (global) -> returncode", r.returncode)
    print(r.stdout.strip())
    r = run("one", "search", "--query", "GLOBAL-FROM-TWO", dbdir=tmp)
    print("     agent 'one' SEARCH 'GLOBAL-FROM-TWO' -> returncode", r.returncode)
    print(r.stdout.strip())
    reverse_ok = has_hit(r.stdout)
    print(f"    >>> reverse direction? "
          f"{'YES — correct' if reverse_ok else 'NO — WRONG'}")

    # ── 6. '--project all' escape hatch must NOT widen a regular agent ────
    r = run("two", "list", "--project", "all", dbdir=tmp)
    print("\n[6] agent 'two' LIST --project all -> returncode", r.returncode)
    print(r.stdout.strip())
    all_leak = "RAHASIA-ONE" in r.stdout
    print(f"    >>> all-scope leak of 'one' secret? "
          f"{'YES — BROKEN' if all_leak else 'NO — scoped, good'}")

    # ── 7. orchestrator sees EVERYTHING ──────────────────────────────────
    r = run("orchestrator", "list", dbdir=tmp)
    print("\n[7] orchestrator LIST -> returncode", r.returncode)
    print(r.stdout.strip())
    orch_all = ("RAHASIA-ONE" in r.stdout and "RAHASIA-TWO" in r.stdout
                and "GLOBAL-SHARED" in r.stdout)
    print(f"    >>> sees all 3? {'YES — correct' if orch_all else 'NO — WRONG'}")

    print("\n" + "=" * 60)
    ok = (not leak) and sees_global and reverse_ok and (not all_leak) and orch_all
    print("RESULT:", "PASS — isolation + shared global verified" if ok
          else "FAIL — see checks above")
    print("=" * 60)
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
