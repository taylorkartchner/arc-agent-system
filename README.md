# ARC

[![ci](https://github.com/taylorkartchner/arc-agent-system/actions/workflows/ci.yml/badge.svg)](https://github.com/taylorkartchner/arc-agent-system/actions/workflows/ci.yml)

My personal agent system. Claude Code and Codex run on my laptop, an always-on VM takes the long
jobs, and a plain-markdown memory lets every agent pick up where the last one stopped.

I'm an electrical engineering student, I do robotics research, and I work part-time. I built ARC
because I kept running out of hours. I hand it an outcome ("find the cheapest flights for this
trip", "turn these notes into a study guide", "fix this launch file"), and an agent does the work,
saves the result where it belongs and tells me when it's done. I've run my days on it since May
2026. This repo is a cleaned public snapshot of the system code. My memory vault and
my personal workflows stay private.

## How I use it

- **At the laptop.** The Copilot key opens VS Code with a fresh Claude Code session. A session-start
  hook has already loaded who I am and what was left open last time, so I don't re-explain.
- **Leaving with work to do.** I say "hand this off." The agent writes a brief that stands on its
  own and sends it to the VM. Another agent works on a copy of the project for up to 24 hours, with
  the laptop closed, and texts me on Telegram: ✅ done, ⚠️ stuck with one question, or ❌ failed.
- **Away.** I text or voice-note the Telegram bot. Small asks come back as an answer. Bigger ones
  become handoffs. For finished code I reply "ship", and the VM merges and deploys it.
- **After every task.** The agent pushes the code and files what it learned (decisions, fixes,
  my corrections) into memory. The next session starts from that.

## Architecture

```mermaid
flowchart LR
    me([Me])
    subgraph laptop [Laptop: Windows + WSL]
        agents[Claude Code / Codex<br/>one AGENTS.md, shared skills]
        hook[session-start hook]
    end
    subgraph vm [VM arc-agent-01: Azure, ~$7/mo]
        tg[Telegram listener]
        ho[handoff runner<br/>user: handoff]
        ans[answer agent<br/>user: answer]
        jobs[agent-job timers]
    end
    mem[(ARCmemory<br/>markdown in git)]
    gh[(GitHub)]
    od[(OneDrive)]

    me -->|asks| agents
    me -->|text / voice note| tg
    hook -->|context.md + open items| agents
    agents -->|hand this off| ho
    tg --> ans
    tg --> ho
    ho -->|branch handoff/ID| gh
    ho -->|changed files| od
    ho -->|✅ ⚠️ ❌| me
    agents --> mem
    agents --> gh
```

More detail: [the whole system on one page](arc-code/docs/ARCHITECTURE.md) ·
[the VM](arc-cloud/README.md) · [the security model](arc-cloud/SECURITY.md).

## Design decisions worth a look

**An agent that goes wrong can't reach what matters.** On the VM, every kind of agent gets its own
Linux user with no sudo. Handoffs run as `handoff`, Telegram answers as `answer`, and neither can
read my home, keys, tokens or secrets. The `answer` agent reaches OneDrive and GitHub only through
two root-owned helpers with fixed verbs
([`vm/helpers/`](arc-cloud/vm/helpers)). Each agent is checked against the
[Agents Rule of Two](https://ai.meta.com/blog/practical-ai-agent-security/) (untrusted input,
sensitive data, outward action: at most two), and the one agent that has all three has a written
mitigation. See [SECURITY.md](arc-cloud/SECURITY.md).

**Model output is data, never code.** The Telegram planner's JSON is validated against allowed
targets before anything runs ([`tasks.checked()`](arc-cloud/vm/telegram/tasks.py)). A handoff's
`meta.json` is parsed and range-checked, never sourced. When a handoff ends, the agent's own user
packs its workspace. The wrapper then unpacks only regular files, or imports only the branch's
commits into a fresh repo with hooks off. A symlink the agent planted can't make the wrapper read
or upload something the agent couldn't ([`vm/bin/handoff`](arc-cloud/vm/bin/handoff)).

**Every write can be undone.** OneDrive deletes go to the recycle bin. The git helper only pushes
fast-forwards. A machine-wide `pre-push` hook rejects any non-fast-forward push from any tool,
whatever flags it uses ([`config/git/pre-push`](arc-code/config/git/pre-push)). If I edit a file
while a handoff is running, my version stays, and the VM's copy lands beside it as `name (from VM)`.

**"Done" has to be proven.** Long handoffs start by writing a done-list: each requirement with the
check that proves it. An item can be marked passing only with recorded evidence. The text I get
says "N of M pass", and that count comes from the file, not from the agent's own summary
([`donelist-summary`](arc-cloud/vm/bin/donelist-summary)).

**Long jobs survive usage limits.** When a run hits the Claude usage limit, the runner reads the
reset time from the error, sleeps until then and resumes the same session, up to 12 times. A
restarted agent reads its done-list and progress notes first.

**Memory any model can read.** The memory is plain markdown in git, laid out for search
([example](examples/vault)). A linter ([`vault_check.py`](arc-code/tools/vault_check.py)) enforces
the rules (frontmatter, links, size caps) and regenerates the indexes and hub pages, so agents
never hand-edit them. One hook puts the 500-word `context.md` and the last session's open items in
front of every new session.

**Built on open formats.** Instructions are one `AGENTS.md`, and skills are Agent Skills
(`SKILL.md`). `setup.sh` links both into each tool and never copies them. Switching the VM's
default model between Claude and Codex is one command (`arc-model`).

**Nothing runs that I didn't start.** The laptop has no scheduled tasks. The VM has one timer by
default, and it only starts handoffs I queued. A repeating job exists only after the task has
worked by hand and I asked for it.

## What's in here

| Path | What it is |
|---|---|
| [`arc-code/`](arc-code) | The laptop half: agent instructions, skills, the memory hook, deny rules, `setup.sh` |
| [`arc-code/skills/`](arc-code/skills) | `handoff`, `slay` (end-of-session save), `browser-control` (Playwright over CDP to a dedicated Edge profile) |
| [`arc-cloud/`](arc-cloud) | The VM half: handoff runner, Telegram bot, scheduled jobs, helpers, systemd units, `deploy.sh` |
| [`examples/vault/`](examples/vault) | A tiny made-up memory vault in the real format (also the test fixture) |
| [`tests/`](tests) | Tests for the guards, helpers, done-list, memory hook and vault linter |

**Left out on purpose:** my memory vault, about a dozen personal skills (email drafting, trip and
flight planning, scholarships, training, work formats), and anything tied to my accounts. Paths,
usernames and host names are left as they are on my machines (`taylor`, `arc-agent-01`,
`~/coding-projects/ARC`). This is a working system, not a packaged product. To run it yourself,
change those first.

## Checks

```bash
python3 -m unittest discover -s tests -v                               # 21 tests, standard library only
python3 arc-code/tools/vault_check.py --vault examples/vault --quiet    # vault: clean
```

CI runs both, plus `bash -n` on every shell script and a compile of every Python file.

## Built with

Bash and Python (standard library), systemd, an Azure VM behind `ufw` and Tailscale, rclone for
OneDrive, the Telegram Bot API, whisper.cpp for voice notes, Playwright over CDP, AutoHotkey,
Claude Code and Codex.

## License

[MIT](LICENSE)
