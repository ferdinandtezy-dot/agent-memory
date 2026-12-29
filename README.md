# agent-memory

[![tests](https://github.com/ferdinandtezy-dot/agent-memory/actions/workflows/tests.yml/badge.svg)](https://github.com/ferdinandtezy-dot/agent-memory/actions/workflows/tests.yml)

A shared persistent memory for multiple AI agents running on the same host. It is a single SQLite database with FTS5 full-text search: no daemon, no network service, and no third-party dependencies.

AI agents normally forget everything between sessions. `am` gives them memory that survives both sessions and agents: one place to keep lessons learned, decisions, file paths, verified figures, and procedures that are known to work.

## Features

- **One brain, many agents.** Any number of agents on the same machine read and write the same database.
- **Full-text search** using SQLite FTS5, with relevance ranking.
- **Namespaced projects** with explicit read and write rules (see below).
- **Typed memories** with tags, importance levels, and access counters.
- **Three interfaces:** a command-line tool, an MCP server, and a Hermes memory provider.
- **Two-way Obsidian sync**, so the same memory can be read as Markdown by a human.
- **Lightweight by design.** Python standard library only; processes exit after use instead of staying resident.

## Quick start

Requires Python 3.8 or newer. There is nothing to install.

```bash
export AGENT_MEMORY_DIR="$HOME/.agent-memory"   # optional; a default location is used otherwise
python3 memory.py --help

python3 memory.py store --type semantic \
  --content "Reload nginx instead of stopping the service" --project global
python3 memory.py search --query "nginx"
python3 memory.py list --limit 10
python3 memory.py stats
```

The database is created automatically on first use.

Optional: install it as a command.

```bash
pip install .
am-memory --help
```

## Access model

Every agent has a namespace named `agent.<name>`. The database also contains project namespaces, such as `global` or a product name.

- **Read:** all projects, except another agent's `agent.<name>` namespace. Personal notes stay private to their owner.
- **Write:** the agent's own namespace or `global` only. A write aimed at any other project is redirected to the agent's own namespace.
- **Orchestrator:** unrestricted read and write.

Consequently, knowledge meant for everyone belongs in `global` or a project namespace, never in a personal namespace.

## Configuration

| Variable | Purpose |
|---|---|
| `AGENT_MEMORY_DIR` | Database location. Always takes precedence over the default. |
| `AGENT_NAME` | Agent name, used for the `agent.<name>` namespace. |
| `HERMES_SESSION_PROFILE` / `HERMES_HOME` | Identity when running under Hermes. Takes precedence over `AGENT_NAME`. |
| `OBSIDIAN_VAULT` | Obsidian vault directory used for synchronization. |

## Interfaces

- **Command line:** `memory.py` provides `store`, `search`, `list`, `update`, `delete`, `export`, `import`, `stats`, `who`, `agents`, `sync-to-vault`, `sync-from-vault`, and `generate-context`.
- **MCP server:** `memory_mcp.py` exposes the memory to any client that supports the Model Context Protocol. Register it as an MCP server and set `AGENT_NAME` for the agent that will use it.
- **Hermes provider:** the memory can be installed as a Hermes memory provider (`agentmemory`), giving an agent automatic recall on every turn.
- **Obsidian sync:** `memory.py sync-to-vault` and `sync-from-vault`, or the more complete `sync_second_brain.py`.

## Repository layout

| File | Purpose |
|---|---|
| `memory.py` | Core engine: schema, operations, command-line interface |
| `memory_mcp.py` | MCP server |
| `sync_second_brain.py` | Obsidian vault synchronization |
| `migrate_projects.py` | Utility for migrating project names |
| `test_*.py` | Test suite (see below) |
| `bin/am_backup.sh` | SQLite-aware backup script |
| `docs/ARCHITECTURE.md` | Design decisions and known pitfalls |

## Testing

```bash
python3 test_core.py                  # core store/search/update/delete (standalone, no Hermes)
python3 test_cross_agent.py          # isolation and shared global (standalone)
python3 test_seq.py                  # version sequence and cache consistency (Hermes provider)
python3 test_recall.py               # recall and relevance (Hermes provider)
python3 test_provider_isolated.py    # provider isolation (Hermes provider, uses a copy of the database)
```

The last three tests exercise the Hermes memory provider and need a Hermes installation (`HERMES_AGENT_DIR`, `HERMES_HOME`). The first two run anywhere. Continuous integration runs the standalone ones on every push.

`test_cross_agent.py` must run in a clean environment. If `HERMES_SESSION_PROFILE` is inherited, the identity of the subprocess agents becomes inconsistent and the test reports false failures.

## License

MIT. See [LICENSE](LICENSE).
