# arc-code

The laptop half of ARC: open formats that any agent reads, plus thin wiring per tool.

| Path | What it is |
|---|---|
| `config/global/AGENTS.md` | The one instruction file for every agent |
| `skills/<name>/SKILL.md` | Skills (open Agent Skills format), only for what a model can't know on its own |
| `hooks/inject_memory_precis.py` | Loads `ARCmemory/context.md` and the last open items at session start |
| `hooks/notify_when_done.py` | A Windows notification when a long turn ends |
| `config/claude/settings.json`, `config/codex/` | Per-tool wiring: the hooks and deny rules |
| `config/git/pre-push` | Machine-wide guard against force pushes from any tool |
| `tools/` | `new_project.sh`, `copilot_key.ahk`, `onedrive`, `secrets_backup.py`, `vault_check.py`, `notify` |
| `docs/ARCHITECTURE.md` | The whole system on one page |
| `setup.sh` | The only installer: `./setup.sh` installs or repairs, `./setup.sh --check` verifies |

## New machine

1. Install WSL, git, Python 3, VS Code with Remote WSL, and the agent CLIs you use.
2. Clone this repo to `~/coding-projects/ARC` and your memory vault to `~/coding-projects/ARCmemory`.
3. `arc-code/setup.sh`, then `arc-code/setup.sh --check`.
4. Restore secrets: put the age private key at `~/.config/arc/secrets-identity.txt` (mode 600),
   then `python3 arc-code/tools/secrets_backup.py restore`.
