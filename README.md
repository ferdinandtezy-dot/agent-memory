# am — agent-memory

**Otak bersama untuk banyak agent di satu mesin.** Satu file SQLite + FTS5, tanpa daemon, tanpa jaringan, tanpa dependency eksternal.

Agent AI biasanya lupa: tiap sesi mulai dari nol. `am` memberi mereka memori yang bertahan lintas sesi *dan* lintas agent — satu tempat untuk menyimpan pelajaran, keputusan, path, angka hasil verifikasi, dan prosedur yang sudah terbukti.

## Kenapa

- **Satu otak, banyak agent.** Hermes, OpenCode, Antigravity, dan agent lain membaca DB yang sama.
- **Pencarian penuh (FTS5)** dengan peringkat relevansi.
- **Ringan.** Python standard library saja; prosesnya keluar setelah dipakai, tidak menetap di VPS.
- **Bisa dipakai dari CLI, MCP, atau sebagai provider Hermes.**
- **Tersinkron ke Obsidian** (dua arah) supaya bisa dibaca manusia.

## Mulai cepat

Butuh Python 3.8+. Tidak ada dependency.

```bash
export AGENT_MEMORY_DIR="$HOME/.agent-memory"   # lokasi DB (opsional, ada default)
python3 memory.py --help

python3 memory.py store --type semantic --content "nginx reload cukup, jangan stop service" --project global
python3 memory.py search --query "nginx"
python3 memory.py list --limit 10
python3 memory.py stats
```

DB dibuat otomatis saat pertama dipakai.

## Model akses (namespace)

Setiap agent punya namespace `agent.<nama>`; ada juga project tematik (`global`, `downgo`, `amfinder`, …).

- **Baca:** semua project, *kecuali* namespace `agent.<lain>` (catatan pribadi agent lain tetap privat).
- **Tulis:** namespace sendiri atau `global` saja. Menulis ke project lain dialihkan ke namespace sendiri.
- **Orchestrator:** bebas baca/tulis semuanya.

Jadi knowledge proyek taruh di `global` atau project tematik, bukan di namespace pribadi.

## Konfigurasi (environment)

| Variabel | Fungsi |
|---|---|
| `AGENT_MEMORY_DIR` | Lokasi DB (selalu menang atas default) |
| `AGENT_NAME` | Nama agent untuk namespace `agent.<nama>` |
| `HERMES_SESSION_PROFILE` / `HERMES_HOME` | Identitas saat dipakai dari Hermes (menang atas `AGENT_NAME`) |
| `OBSIDIAN_VAULT` | Folder vault Obsidian untuk sinkronisasi |

## MCP server

`memory_mcp.py` mengekspos memori ke agent yang mendukung MCP (mis. menyediakan tool cari/simpan/ambil). Daftarkan sebagai server MCP di client kamu, dengan `AGENT_NAME` di-set sesuai agent.

## Sinkronisasi Obsidian

```bash
python3 memory.py sync-to-vault      # DB -> Markdown
python3 memory.py sync-from-vault    # Markdown -> DB
python3 sync_second_brain.py --help  # utility dua arah yang lebih lengkap
```

## Integrasi Hermes

`memory` bisa dipakai sebagai provider memori Hermes (`agentmemory`) sehingga agent otomatis mendapat recall di setiap turn.

## Isi repo

| File | Fungsi |
|---|---|
| `memory.py` | Engine: schema, operasi inti, CLI |
| `memory_mcp.py` | Server MCP |
| `sync_second_brain.py` | Sinkronisasi vault Obsidian |
| `migrate_projects.py` | Utilitas migrasi penamaan project |
| `test_*.py` | Test (lihat bawah) |
| `bin/am_backup.sh` | Backup DB |
| `README-OTAK.md` | Catatan arsitektur lengkap |

## Test

```bash
python3 test_seq.py                    # konsistensi versi/seq & cache
python3 test_recall.py                 # recall & relevansi
python3 test_provider_isolated.py      # provider isolation (butuh salinan DB)
env -u HERMES_SESSION_PROFILE -u HERMES_HOME python3 test_cross_agent.py   # isolasi antar-agent
```

`test_cross_agent.py` harus dijalankan dengan environment bersih: kalau `HERMES_SESSION_PROFILE` ikut terbawa, identitas agent dari subprocess ikut kacau.

## Lisensi

MIT — lihat [LICENSE](LICENSE).
