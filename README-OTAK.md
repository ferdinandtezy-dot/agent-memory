# agentmemory — Otak Bersama Semua Agent

Provider memori Hermes: satu SQLite+FTS5 lokal dipakai semua agent di VPS ini.
Nol dependency, nol daemon, nol jaringan. 287 baris, 12 KB.

## Apa yang dia lakukan

- **Recall otomatis tiap turn.** `queue_prefetch()` jalan di belakang, `prefetch()`
  baca cache. Latensi terukur **0.8 ms median** (p95 1.1 ms) vs timeout Hermes **8 s**.
- **Isolasi per agent.** Tulis privat masuk `agent.<nama>`; cuma pemiliknya yang baca.
  `--project global` = dibaca semua agent.
- **Orchestrator baca semua** (`AGENT_NAME=orchestrator`).
- **Mirror MEMORY.md/USER.md** Hermes ke DB bersama via `on_memory_write()`,
  supaya otak built-in dan otak bersama nggak jadi dua tempat terpisah.

## Lokasi

| Item | Path |
|---|---|
| Provider | `/root/.hermes/hermes-agent/plugins/memory/agentmemory/__init__.py` |
| Manifest | `/root/.hermes/hermes-agent/plugins/memory/agentmemory/plugin.yaml` |
| DB | `/root/agent-memory/data/memory.db` |
| CLI inti | `/root/agent-memory/memory.py` |
| Server MCP | `/root/agent-memory/memory_mcp.py` |
| Backup | `/root/agent-memory/backup/` |

## Aktifkan

```bash
hermes config set memory.provider agentmemory   # config otomatis
hermes memory status                            # Provider: agentmemory, Status: available
```
Config tidak bisa ditulis langsung — guard Hermes menolak. Pakai `hermes config set`.

## Pakai dari agent mana pun

```bash
export AGENT_MEMORY_DIR=/root/agent-memory/data
export AGENT_NAME=hermes          # atau opencode, belajarpakeai, orchestrator
python3 /root/agent-memory/memory.py store --type semantic --content "..." --project global
python3 /root/agent-memory/memory.py search "kata kunci"
```

## Keputusan desain (jangan diubah tanpa alasan)

1. **Path di-bind di `initialize()`, bukan import.** Dua profil jalan di thread
   beda; path modul-level = bug profil.
2. **`snippet(..., 12)` bukan `SELECT content`.** Cuma potongan yang keluar dari
   disk, bukan isi penuh.
3. **Koneksi `mode=ro&uri`.** Reader nggak pernah ambil write lock, jadi penulis
   farm nggak bisa nge-block turn.
4. **TTL cache 30 s.** Cache basi = konteks salah masuk turn yang nggak nyambung.
   Lebih baik kosong daripada basi.
5. **Dedup di sisi baca, bukan index unik di DB.** Tabel `memories` milik
   `memory.py`; constraint dari provider bisa bikin store normal crash. DB tetap
   simpan semua baris (attribution utuh), presentasi recall yang dibersihkan.
6. **`system_prompt_block()` statis.** Apa pun yang bergerak di situ bikin prompt
   caching jebol tiap turn.

## Jebakan yang sudah kena

- `mcp 2.x`: `FastMCP` → `MCPServer`. Import pakai try/except fallback.
- `mcp 2.x` `app_lifespan` dipanggil dengan argumen → `async def app_lifespan(*_args, **_kwargs)`.
- Query FTS5 dengan `-` (`web-kasir`) = `no such column: kasir`. Quote tiap token.
- `global` pernah mati: `resolve_write_project()` di `memory.py:220` salah lump
  `global`/`None` dengan project asing. Sudah dibetulkan.

## Verifikasi

```bash
cd /root/agent-memory && python3 test_cross_agent.py    # 7/7
hermes mcp test memory                                  # 12 tool
hermes memory status                                    # provider active
```
