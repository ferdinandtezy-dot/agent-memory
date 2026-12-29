# Architecture

`am` has two parts: the **core engine** (`memory.py`, which owns the schema and every operation) and the **interfaces** built on top of it (command line, MCP server, and the Hermes memory provider).

## How it works

- **Automatic recall on every turn.** The provider schedules prefetch work in the background and reads the result from a cache. Measured latency is roughly 0.8 ms median (1.1 ms at p95), against a Hermes timeout measured in seconds.
- **Per-agent isolation.** Private writes go to `agent.<name>` and are readable only by their owner. `--project global` is readable by every agent.
- **Orchestrator access.** An agent started as the orchestrator reads and writes everything.
- **Mirroring.** Writes to the built-in `MEMORY.md` and `USER.md` are mirrored into the shared database through `on_memory_write()`, so the built-in memory and the shared brain do not drift into two separate places.

## Components

| Component | Role |
|---|---|
| Provider plugin | Hermes memory provider (`agentmemory`) with its manifest |
| Database | SQLite file holding memories plus the FTS5 index |
| `memory.py` | Core engine and command-line interface |
| `memory_mcp.py` | MCP server |
| `bin/am_backup.sh` | SQLite-aware backup (local copies plus optional off-host copy) |

## Enabling the Hermes provider

```bash
hermes config set memory.provider agentmemory
hermes memory status          # expected: Provider: agentmemory, Status: available
```

The configuration file cannot be edited by hand: Hermes' guard rejects direct writes. Use `hermes config set`.

## Using it from any agent

```bash
export AGENT_MEMORY_DIR="$HOME/agent-memory/data"
export AGENT_NAME=my-agent
python3 memory.py store --type semantic --content "..." --project global
python3 memory.py search "keyword"
```

## Design decisions

These are deliberate; do not change them without a reason.

1. **Paths are bound in `initialize()`, never at import time.** Two profiles can run in different threads, and module-level paths cause cross-profile bugs.
2. **Use `snippet(...)` rather than `SELECT content`.** Only the matching fragment is read from disk, not the entire entry.
3. **Readers use read-only URI connections.** A reader never takes a write lock, so a busy writer cannot block a turn.
4. **Cache TTL is 30 seconds.** A stale cache injects the wrong context into a turn; empty is better than stale.
5. **Deduplicate on the read side, not with a unique index.** The `memories` table belongs to the core engine, and constraints imposed by a provider can make normal stores crash. The database keeps every row (full attribution); only the recall presentation is deduplicated.
6. **`system_prompt_block()` is static.** Anything dynamic there breaks prompt caching on every turn.

## Known pitfalls

- `mcp` 2.x renamed `FastMCP` to `MCPServer`. Import with a `try/except` fallback.
- In `mcp` 2.x, `app_lifespan` is called with arguments, so it must accept them: `async def app_lifespan(*_args, **_kwargs)`.
- An FTS5 query containing a hyphen (for example `web-kasir`) is parsed as an expression and fails with `no such column: kasir`. Quote every token.
- The `global` project once became unreachable because `resolve_write_project()` conflated `global`/`None` with a foreign project. This has been fixed; keep the distinction in mind when touching that code.

## Verification

```bash
python3 test_cross_agent.py       # isolation and shared global
hermes mcp test memory           # MCP server responds
hermes memory status             # provider active
```
