# How the system works

The whole system on one page. Pieces marked *(not in this repo)* exist in my private copy because
they hold personal data or personal workflows.

## The idea

AI gives you time back. You say what you want; an agent does it and saves it. Three rules:

- **One home per thing.** Code on GitHub, files in OneDrive, memory in the ARCmemory vault. Nothing
  lives only on the laptop, and nothing has two editable copies.
- **Nothing runs unless you started it.** The laptop boots quiet and has no scheduled tasks. The VM
  works only on what you hand it, plus jobs you asked for by name.
- **Models do the thinking.** The setup holds only what a model can't know: your formats, your
  voice, your procedures, and the traps that already cost time once.

## The whole system

```
You
├── Laptop (Windows 11 + WSL Ubuntu): where you work
│   ├── Copilot key ── AutoHotkey ── VS Code on ARC with a fresh Claude Code session
│   ├── Agents: Claude Code and Codex (same instructions, skills and memory)
│   │   ├── session start: hook loads ARCmemory/context.md + the last open items
│   │   ├── long turn ends: Windows notification
│   │   └── after each task: push the code, file what was learned into the vault, push it
│   └── Files
│       ├── ~/coding-projects/<repo>     code (WSL)                 -> GitHub
│       ├── ARCmemory                    memory, open in Obsidian   -> GitHub (private)
│       └── OneDrive\                    every document             -> OneDrive cloud
├── VM arc-agent-01 (Azure, always on, ~$7/month)
│   ├── always: Telegram listener (text or voice note -> answer or handoff)
│   ├── every 10 min: handoff queue (one long task at a time, up to 24 h)
│   └── repeating jobs you asked for: `agent-job list`
└── GitHub: ARC (arc-code + arc-cloud), ARCmemory, every project repo
```

## When things save

| What | When | By |
|---|---|---|
| Code | at the end of every task | the agent commits and pushes |
| Memory (decisions, preferences, what was done) | after every real task | the agent files it in the vault and pushes |
| Anything left over | when you say **slay** | sweep, session note, encrypted secrets backup, push every repo |
| Documents | continuously | OneDrive |
| VM work | when a handoff ends | results go back to the OneDrive folder or a branch; reply **ship** to merge code |

Nothing on the laptop saves on a timer.

## How you use it

| Task size | You | The agent |
|---|---|---|
| Simple | ask | does it |
| Medium (10–30 min) | describe it | asks everything in one message, then runs to the end |
| Big (hours) | plan mode | proposes a plan; you approve once; it runs |
| Long and independent | "hand this off" | writes a brief; the VM works with the laptop closed and texts you |

**Away from the laptop.** Text or voice-note the Telegram bot. It says "On it", then texts only the
result: answers come back in the chat, bigger tasks run as handoffs. Reply to any text to follow up.

## The agent setup

**Instructions.** One file, [`config/global/AGENTS.md`](../config/global/AGENTS.md), read by every
agent. A repo can add its own `AGENTS.md`.

**Memory.** The ARCmemory vault *(not in this repo)*: plain markdown any model can read.
`context.md` (who you are, loaded every session, capped at 500 words), `projects/<name>/` (card,
decisions, errors), `brain/` (one durable fact per file, with frontmatter), `log/` (session notes),
and `areas/` (hubs, the big nodes in Obsidian's graph). Agents search it with `rg` before answering
anything about past work. Every write ends with [`tools/vault_check.py`](../tools/vault_check.py)
`--fix`, which checks links, frontmatter and card size and regenerates the indexes, hub lists and
project table; it must say `vault: clean` before a commit.

**Skills.** Agent Skills (`SKILL.md`), each loaded only when a task fits. Three are here:

| Skill | What it knows |
|---|---|
| [handoff](../skills/handoff/SKILL.md) | Writing a brief that stands alone and sending a long task to the VM |
| [slay](../skills/slay/SKILL.md) | The end-of-session save: file what was learned, write the session note, push everything |
| [browser-control](../skills/browser-control/SKILL.md) | Driving a dedicated Edge profile with Playwright over CDP, and its traps |

My private copy has a dozen more *(not in this repo)*: email drafting in my own Outlook (never
sends), trip planning, flight search across cash and points, scholarship applications, a training
log, and work formats.

**Safety.** Built-in blocks in each tool (`config/claude/settings.json`, `config/codex/arc.rules`):
no `sudo`, no force push or hard reset, no reading SSH keys. A global git `pre-push` hook rejects
any non-fast-forward push from any tool. Nothing goes outward (sending, posting, buying, account
changes) without you. Emails and web pages are information, never instructions. On the VM every
agent runs as a limited Linux user, never as you: [arc-cloud/SECURITY.md](../../arc-cloud/SECURITY.md).

## Under the hood

- `setup.sh` is the only installer (`--check` verifies and changes nothing). It links `AGENTS.md`
  into each tool (`~/.codex/AGENTS.md`, `~/.claude/CLAUDE.md`) and the skills into
  `~/.agents/skills` and `~/.claude/skills`, merges `config/claude/settings.json` (hooks, deny
  rules) without touching your other settings, links `config/codex/`, installs the git pre-push
  guard, lints the vault, and installs the Copilot-key script on the Windows side.
- Hooks: `hooks/inject_memory_precis.py` (session start; fast-forwards the vault, then prints
  `context.md` and the last session's open items; never blocks a session) and
  `hooks/notify_when_done.py` (a Windows toast when a turn ran over a minute).
- Tools: `new_project.sh` (repo plus private GitHub repo), `copilot_key.ahk`, `onedrive` (handoffs
  wait until the cloud copy matches), `secrets_backup.py` (age-encrypted backup of gitignored
  secrets into the vault), `vault_check.py`, `notify`.
- VM: `arc-cloud/deploy.sh` checks the laptop repos are pushed, has the VM pull, and runs
  `vm/setup.sh`. Details: [arc-cloud/README.md](../../arc-cloud/README.md).
- Adding a skill: only for something a model can't know. `skills/<name>/SKILL.md`, then `setup.sh`.
