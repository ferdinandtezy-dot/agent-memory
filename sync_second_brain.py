#!/usr/bin/env python3
"""
Two-way Second Brain (Obsidian Vault) bridge for Agent Memory ("am").

Features:
  - Exports all memories from SQLite memory.db to Markdown notes under
    <vault>/memories/<project>/<id>_<slug>.md with YAML frontmatter + #tags.
  - Generates automatic [[wikilinks]] ("## Related") between related notes so
    Obsidian Graph View & Backlinks work out of the box.
  - Builds Map of Content (MOC) index notes: 00_Home.md, MOC_Topics.md,
    MOC_Agents.md, and MOC_Recent.md.
  - Imports new user-created Markdown notes from <vault>/notes/ into memory.db
    (stamping `am_id` into frontmatter so they are never imported twice).

Usage:
  python3 sync_second_brain.py [--vault ~/second-brain] [--import-only | --export-only]
"""

from __future__ import annotations

import argparse
import os
import re
import sqlite3
import sys
from collections import defaultdict
from datetime import datetime, timezone
from pathlib import Path

AM_DIR = Path(__file__).resolve().parent
DEFAULT_DB = Path(os.environ.get("AGENT_MEMORY_DIR") or (AM_DIR / "data")) / "memory.db"
DEFAULT_VAULT = Path(os.environ.get("OBSIDIAN_VAULT") or os.path.expanduser("~/second-brain/Hermes"))

STOPWORDS = frozenset({
    "yang", "dan", "di", "ke", "dari", "ini", "itu", "ada", "apa", "aja",
    "tidak", "bukan", "jangan", "harus", "bisa", "mau", "untuk", "dengan",
    "atau", "kalau", "buat", "sudah", "belum", "akan", "pada", "oleh", "saat",
    "pakai", "lewat", "via", "jadi", "sama", "lain", "semua", "tiap", "hanya",
    "cuma", "baru", "lama", "the", "and", "for", "with", "that", "this",
    "from", "have", "has", "not", "you", "your", "are", "was", "were", "can",
    "into", "only", "when", "will", "then", "also", "more", "than", "each",
    "use", "used", "using", "http", "https", "www", "com", "root", "true",
    "false", "none", "null", "json", "file", "mode", "data",
})

def _load_topic_rules():
    """Topic categories used to group notes in the vault map.

    Override with AM_TOPIC_RULES (JSON) or a JSON file at
    $AM_TOPIC_RULES_FILE (default ~/.config/am/topic-rules.json).
    Format: [["Category name", ["keyword", ...]], ...]
    """
    import json

    raw = os.environ.get("AM_TOPIC_RULES")
    path = Path(os.environ.get("AM_TOPIC_RULES_FILE")
                or os.path.expanduser("~/.config/am/topic-rules.json"))
    if not raw and path.is_file():
        raw = path.read_text()
    if raw:
        try:
            data = json.loads(raw)
            return [(str(name), tuple(str(k).lower() for k in kws)) for name, kws in data]
        except Exception:
            pass
    return [
        ("Agents & Memory", ("agent", "memory", "mcp", "prompt", "model", "skill")),
        ("Web Apps & APIs", ("api", "web", "http", "nginx", "ssl", "database", "sqlite")),
        ("Infrastructure & Ops", ("server", "systemd", "cron", "ssh", "backup", "docker", "proxy")),
    ]


TOPIC_RULES = _load_topic_rules()


def _slug(content: str, max_len: int = 44) -> str:
    first = content.strip().splitlines()[0] if content.strip() else "memory"
    first = re.sub(r"^#+\s*", "", first)
    slug = re.sub(r"[^\w\s\-]", "", first).strip().replace(" ", "-").lower()
    slug = re.sub(r"-{2,}", "-", slug).strip("-")
    return (slug[:max_len].rstrip("-")) or "memory"


def _tokens(text: str) -> set[str]:
    words = re.findall(r"[a-zA-Z0-9_]{3,}", text.lower())
    return {w for w in words if w not in STOPWORDS and not w.isdigit()}


def _topic_for(text: str) -> str:
    low = text.lower()
    for title, kws in TOPIC_RULES:
        if any(k in low for k in kws):
            return title
    return "General & Notes"


def _short_title(content: str, max_len: int = 72) -> str:
    line = (content.strip().splitlines()[0] if content.strip() else "Untitled").strip()
    line = re.sub(r"^#+\s*", "", line)
    if len(line) > max_len:
        return line[: max_len - 1].rstrip() + "…"
    return line


def _safe_folder(project: str) -> str:
    return re.sub(r"[^\w\-\.]", "_", project or "global")


def _parse_frontmatter(text: str) -> tuple[dict[str, str], str]:
    if not text.startswith("---"):
        return {}, text
    parts = text.split("---", 2)
    if len(parts) < 3:
        return {}, text
    meta: dict[str, str] = {}
    for line in parts[1].strip().splitlines():
        if ":" not in line:
            continue
        k, v = line.split(":", 1)
        meta[k.strip()] = v.strip().strip("[]")
    return meta, parts[2].lstrip("\n")


def _stamp_frontmatter(text: str, am_id: int, project: str, mtype: str, importance: int) -> str:
    meta, body = _parse_frontmatter(text)
    now = datetime.now(timezone.utc).isoformat()
    fm = [
        "---",
        f"am_id: {am_id}",
        f"type: {meta.get('type', mtype)}",
        f"project: {meta.get('project', project)}",
        f"importance: {meta.get('importance', importance)}",
        f"synced: {now}",
        "---",
        "",
    ]
    return "\n".join(fm) + body


def import_from_vault(db_path: Path, vault_dir: Path) -> int:
    """Import new user notes from <vault>/notes/*.md into memory.db."""
    notes_dir = vault_dir / "notes"
    notes_dir.mkdir(parents=True, exist_ok=True)

    sys.path.insert(0, str(AM_DIR))
    import memory as mem  # noqa: WPS433

    # Temporarily disable ObsidianBridge during import so we don't duplicate into memories/ mid-loop;
    # export_vault runs right after to refresh wikilinks and MOCs cleanly.
    prev_active = mem.VAULT.is_active
    mem.VAULT.is_active = False
    imported = 0
    conn = sqlite3.connect(db_path, timeout=10.0)
    conn.row_factory = sqlite3.Row
    try:
        mem.init_db(conn)
        for md in sorted(notes_dir.rglob("*.md")):
            if md.name.startswith("."):
                continue
            raw = md.read_text(encoding="utf-8", errors="replace")
            meta, body = _parse_frontmatter(raw)
            clean_body = body.strip()
            if not clean_body:
                continue

            am_id_raw = meta.get("am_id") or meta.get("id")
            if am_id_raw and str(am_id_raw).isdigit():
                am_id = int(am_id_raw)
                existing = conn.execute("SELECT id, content FROM memories WHERE id = ?", (am_id,)).fetchone()
                if existing:
                    if existing["content"].strip() != clean_body:
                        conn.execute(
                            "UPDATE memories SET content = ?, updated_at = ? WHERE id = ?",
                            (clean_body, datetime.now(timezone.utc).isoformat(), am_id),
                        )
                        conn.commit()
                    continue

            mtype = meta.get("type", "semantic")
            if mtype not in ("episodic", "semantic", "procedural"):
                mtype = "semantic"
            project = meta.get("project", "global") or "global"
            tags = meta.get("tags", "obsidian")
            try:
                importance = max(1, min(5, int(meta.get("importance", 3))))
            except ValueError:
                importance = 3

            now = datetime.now(timezone.utc).isoformat()
            cur = conn.execute(
                """INSERT INTO memories
                   (type, content, project, agent_id, tags, importance, created_at, updated_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (mtype, clean_body, project, "obsidian", tags, importance, now, now),
            )
            new_id = cur.lastrowid
            conn.commit()
            md.write_text(_stamp_frontmatter(raw, new_id, project, mtype, importance), encoding="utf-8")
            imported += 1
    finally:
        conn.close()
        mem.VAULT.is_active = prev_active
    return imported


def export_vault(db_path: Path, vault_dir: Path) -> int:
    """Export all memories to Markdown with [[wikilinks]] and MOC indexes."""
    vault_dir.mkdir(parents=True, exist_ok=True)
    (vault_dir / "notes").mkdir(exist_ok=True)
    memories_root = vault_dir / "memories"
    memories_root.mkdir(exist_ok=True)

    conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True, timeout=5.0)
    conn.row_factory = sqlite3.Row
    try:
        rows = [dict(r) for r in conn.execute("SELECT * FROM memories ORDER BY id ASC").fetchall()]
    finally:
        conn.close()

    # Precompute note metadata, stems, and token sets for wikilink matching
    notes = []
    tok_map: dict[int, set[str]] = {}
    for r in rows:
        stem = f"{r['id']:04d}_{_slug(r['content'])}"
        folder = _safe_folder(r["project"])
        rel_link = f"memories/{folder}/{stem}"
        title = _short_title(r["content"])
        topic = _topic_for(f"{r['content']} {r.get('tags','')}")
        tok_map[r["id"]] = _tokens(f"{r['content']} {r.get('tags','')} {r.get('agent_id','')}")
        notes.append({**r, "stem": stem, "folder": folder, "rel_link": rel_link, "title": title, "topic": topic})

    by_id = {n["id"]: n for n in notes}

    # Compute top-4 related notes per note
    related_map: dict[int, list[dict]] = {}
    for n in notes:
        t1 = tok_map[n["id"]]
        scored = []
        for m in notes:
            if m["id"] == n["id"]:
                continue
            overlap = len(t1 & tok_map[m["id"]])
            if overlap >= 2:
                score = overlap + (1 if m["topic"] == n["topic"] else 0)
                scored.append((score, m["importance"], m["id"], m))
        scored.sort(key=lambda x: (x[0], x[1], x[2]), reverse=True)
        related_map[n["id"]] = [x[3] for x in scored[:4]]

    # Track active files so deleted/renamed notes in memories/ are cleaned up
    expected_paths: set[Path] = set()
    for n in notes:
        folder_path = memories_root / n["folder"]
        folder_path.mkdir(parents=True, exist_ok=True)
        note_path = folder_path / f"{n['stem']}.md"
        expected_paths.add(note_path)

        fm = [
            "---",
            f"id: {n['id']}",
            f"type: {n['type']}",
            f"project: {n['project']}",
            f"agent: {n.get('agent_id') or 'shared'}",
            f"topic: \"{n['topic']}\"",
            f"importance: {n['importance']}",
            f"created: {n['created_at']}",
            f"updated: {n['updated_at']}",
            "---",
        ]
        if n.get("tags"):
            fm.insert(5, f"tags: [{n['tags']}]")

        body_parts = [
            "\n".join(fm),
            "",
            n["content"].strip(),
        ]

        rels = related_map.get(n["id"], [])
        if rels:
            rel_lines = ["", "---", "## Related"]
            for rel in rels:
                rel_lines.append(f"- [[{rel['rel_link']}|{rel['title']}]]")
            body_parts.append("\n".join(rel_lines))

        tag_tokens = ["am", n["type"], re.sub(r"[^\w\-]", "-", n["project"]).strip("-")]
        if n.get("tags"):
            for t in n["tags"].split(","):
                t_clean = re.sub(r"[^\w\-]", "", t.strip())
                if t_clean:
                    tag_tokens.append(t_clean)
        seen_tags = []
        for t in tag_tokens:
            if t and t not in seen_tags:
                seen_tags.append(t)
        body_parts.append("\n" + " ".join(f"#{t}" for t in seen_tags) + "\n")

        new_text = "\n".join(body_parts)
        if not note_path.exists() or note_path.read_text(encoding="utf-8", errors="replace") != new_text:
            note_path.write_text(new_text, encoding="utf-8")
            try:
                os.chmod(note_path, 0o664)
            except OSError:
                pass

    # Remove stale generated files under memories/
    for existing in memories_root.rglob("*.md"):
        if existing not in expected_paths:
            existing.unlink()

    # Build MOC_Topics.md
    by_topic: dict[str, list[dict]] = defaultdict(list)
    for n in notes:
        by_topic[n["topic"]].append(n)

    moc_topics = ["# MOC — Topik Second Brain", ""]
    for topic in sorted(by_topic.keys()):
        items = sorted(by_topic[topic], key=lambda x: (x["importance"], x["id"]), reverse=True)
        moc_topics.append(f"## {topic} ({len(items)})")
        for it in items:
            stars = "★" * int(it["importance"])
            moc_topics.append(f"- [[{it['rel_link']}|{it['title']}]] `{it['project']}` {stars}")
        moc_topics.append("")
    (vault_dir / "MOC_Topics.md").write_text("\n".join(moc_topics), encoding="utf-8")

    # Build MOC_Agents.md
    by_agent: dict[str, list[dict]] = defaultdict(list)
    for n in notes:
        by_agent[n.get("agent_id") or "shared"].append(n)

    moc_agents = ["# MOC — Sumber Agent & Ruang Memori", ""]
    for agent in sorted(by_agent.keys()):
        items = sorted(by_agent[agent], key=lambda x: x["id"], reverse=True)
        moc_agents.append(f"## {agent} ({len(items)})")
        for it in items:
            moc_agents.append(f"- [[{it['rel_link']}|{it['title']}]] (`{it['project']}`, imp {it['importance']})")
        moc_agents.append("")
    (vault_dir / "MOC_Agents.md").write_text("\n".join(moc_agents), encoding="utf-8")

    # Build MOC_Recent.md
    recent_notes = sorted(notes, key=lambda x: x["id"], reverse=True)[:30]
    moc_recent = ["# MOC — Catatan Terbaru", ""]
    for it in recent_notes:
        date_s = (it.get("updated_at") or it.get("created_at") or "")[:10]
        moc_recent.append(f"- `{date_s}` [[{it['rel_link']}|{it['title']}]] (`{it.get('agent_id') or '?'}`)")
    moc_recent.append("")
    (vault_dir / "MOC_Recent.md").write_text("\n".join(moc_recent), encoding="utf-8")

    # Build 00_Home.md
    user_notes = sorted((vault_dir / "notes").rglob("*.md"))
    home = [
        "# Second Brain (`am` ↔ Obsidian)",
        "",
        f"Total memori tersinkron: **{len(notes)}** catatan.",
        "",
        "## Peta Utama (MOC)",
        "- [[MOC_Topics|Topic Map]] - every topic with at least one note",
        "- [[MOC_Agents|Agent Map]] - notes grouped by the agent that wrote them",
        "- [[MOC_Recent|Recent Notes]] - the 30 latest updates",
        "",
        "## Two-way Use",
        "- **Agent to phone:** every new memory appears in `memories/` with `[[Related]]` links for Graph View.",
        "- **Phone to agent:** edit a note in `notes/` from Obsidian, then sync - it is imported into the `am` database.",
        "",
    ]
    if user_notes:
        home.append(f"## Catatan Buatan Sendiri (`notes/`: {len(user_notes)})")
        for un in user_notes[:20]:
            rel = un.relative_to(vault_dir).with_suffix("")
            home.append(f"- [[{rel.as_posix()}|{un.stem}]]")
        home.append("")
    (vault_dir / "00_Home.md").write_text("\n".join(home), encoding="utf-8")
    return len(notes)


def main() -> int:
    ap = argparse.ArgumentParser(description="Sync Agent Memory SQLite <-> Obsidian Second Brain")
    ap.add_argument("--db", type=Path, default=DEFAULT_DB)
    ap.add_argument("--vault", type=Path, default=DEFAULT_VAULT)
    ap.add_argument("--import-only", action="store_true")
    ap.add_argument("--export-only", action="store_true")
    args = ap.parse_args()

    if not args.db.exists():
        print(f"DB not found: {args.db}", file=sys.stderr)
        return 1

    imported = 0
    exported = 0
    if not args.export_only:
        imported = import_from_vault(args.db, args.vault)
    if not args.import_only:
        exported = export_vault(args.db, args.vault)

    print(f"sync_second_brain: imported={imported}, exported={exported}, vault={args.vault}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
