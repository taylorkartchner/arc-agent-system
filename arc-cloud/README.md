# ARC Cloud

The always-on half of ARC: an Azure for Students VM (`arc-agent-01`, Ubuntu 24.04, B2ats_v2, 1 GB
RAM plus swap, about $7/month) that keeps agents working while my laptop is closed.

**Nothing on the VM starts by itself.** It does two kinds of work, and I start both:

- **Handoffs:** one long task (research, a big edit, a build) on a copy of a OneDrive project or a
  repo branch. Started from a laptop session ("hand this off") or by texting the Telegram bot. The
  result goes back where it came from and Telegram says it's done. See [Handoffs](#handoffs).
- **Repeating jobs:** `agent-job`, for something already proven by hand that I asked to repeat.
  `agent-job list` shows every one.

Two small services support that: the **Telegram listener** (waits for my texts) and the
**handoff queue timer** (starts the next queued handoff; one runs at a time).

How the VM keeps an agent that goes wrong away from what matters: [SECURITY.md](SECURITY.md).

## Getting around

| You want to… | Do this |
|---|---|
| Open the VM | VS Code → Remote Explorer → **arc-agent-01** → Connect. Or `ssh arc-agent-01`. |
| See what's scheduled | `systemctl list-timers` (job units start with `agent-job-`) |
| Read a service's log | `journalctl -u UNIT -n 50`, or `-f` to follow it live |
| Check sign-ins | `arc-connect` |
| Start something long and close the laptop | `work`, then `claude` or `codex`, give it the task, close the lid. `work` again reattaches. |
| Hand off a long task | Ask the laptop agent to "hand this off" (the `handoff` skill). On the VM: `handoff list`, `handoff watch ID`, `handoff stop ID`. |
| Run a prompt on a schedule | `agent-job new NAME "daily 08:00" "PROMPT"`. The result arrives on Telegram. |
| Ship code changes to the VM | Commit and push, then on the laptop: `arc-cloud/deploy.sh` |

## How code gets to the VM

GitHub is the hub. The VM has a deploy key with write access for every live repo (SSH alias
`github-<repo>` in the VM's `~/.ssh/config`; `deploy.sh` adds one for any new repo), so its agents
can clone, change and push any of them. The VM keeps its own setup clone of ARC at the same path as
the laptop, sparse, with only `arc-cloud/` and the skills checked out. `deploy.sh` refuses unless
the laptop repos are committed and pushed, then the VM pulls and runs `vm/setup.sh`. Setup installs
commands and services but never turns a job on. Agents never edit the setup clone; they work in
their own clones.

## One-time sign-ins

On the VM:

```bash
arc-connect            # shows what is connected
arc-connect telegram   # makes your bot and links your phone
arc-connect claude     # sign in to Claude
arc-connect handoff    # a separate long-lived token for the handoff and answer agents
arc-connect codex      # optional, for Codex
```

On the laptop:

```bash
arc-cloud/connect-onedrive.sh   # Microsoft sign-in in your browser; only the rclone token goes to the VM
arc-cloud/deploy.sh             # pulls code onto the VM and runs setup
```

## Which model runs things

```bash
arc-model            # show the default (Claude to start)
arc-model codex      # switch scheduled jobs to Codex (sign in first: arc-connect codex)
arc-model claude     # switch back
```

A single job can pin its own model with `--claude` or `--codex`. Both run locked down: Claude with
an explicit tool allowlist and `--strict-mcp-config`, Codex in its workspace sandbox. Adding another
model is one new branch in `vm/bin/agent-job-run`.

## Telegram

`telegram-tasks.service` runs `vm/telegram/tasks.py`, which long-polls the bot and accepts only my
chat. Voice notes are transcribed on the VM (ffmpeg + whisper.cpp `base.en`). Claude picks a mode:

- **Answer:** an agent with broad read access (shell, Python office libraries, web, OneDrive, the
  memory vault, earlier task results) works it out and texts the reply. It runs as the `answer`
  user (no sudo, no keys or tokens) and reaches OneDrive and GitHub only through the two helpers in
  `vm/helpers/`: deletes go to the recycle bin, and pushes are fast-forward only, so it can't
  force-push or delete a branch.
- **Task:** the result is worth keeping as files, so it starts at once as a handoff in one repo
  (work comes back on branch `handoff/<id>`) or one OneDrive folder, and texts ✅ / ⚠️ / ❌ at the end.

It replies "👍 On it" at once, then texts only results, or a question it truly can't guess. Replying
to any bot text follows up: it continues an answer, answers a question, or starts a follow-up run on
a task. Replying "ship" to a ✅ code handoff merges and deploys it (`vm/bin/ship`). `/status` lists
handoffs, `/stop ID` stops one.

## Handoffs

A handoff gives one long task to an agent on the VM and texts me when it's done. I normally say
"hand this off" to the laptop agent; it writes the brief and runs:

```bash
arc-cloud/handoff.sh BRIEF.md Projects/Some-Project          # a OneDrive folder
arc-cloud/handoff.sh BRIEF.md ~/coding-projects/some-repo    # a pushed repo
  [--skill NAME]... [--also Career/Resume]... [--hours 4] [--queue]
```

1. The laptop first checks OneDrive is uploading (`arc-code/tools/onedrive wait`): it starts the
   client if it stopped and waits until every file in the target and `--also` folders is in the
   cloud, so the VM never reads a stale or missing folder. Then the VM copies the folder down (or
   clones the repo at the pushed commit).
2. Claude works on the copy as the `handoff` user, with web access and headless Chromium. That user
   has no sudo and can't see my OneDrive token, GitHub keys or Telegram secrets. Skills named with
   `--skill` come along; `--also` folders come along read-only.
3. When it finishes or gets stuck, new and changed files go back into the same OneDrive folder
   (never deleted; if I changed a file meanwhile, mine stays and the VM's lands beside it as
   `name (from VM).ext`), or the repo work is pushed to branch `handoff/ID`. The agent's own user
   packs its work; the wrapper takes only regular files (no links) or only the branch's commits (no
   agent git config or hooks), and the bundle's `meta.json` is validated, never executed.
4. Telegram: ✅ done (what, where, which files changed), ⚠️ stuck (its question; work so far is
   saved), or ❌ failed (nothing copied back; the workspace stays in `/srv/handoffs/ID`).

**Done-lists.** Handoffs of 2 hours or more start by writing `.handoff/DONE-LIST.json` (each
requirement with the check that proves it) and `.handoff/PROGRESS.md`. An item may flip to passing
only with recorded evidence. A restarted agent resumes from both files, and the final text says
`Done-list: N of M pass`, computed by `vm/bin/donelist-summary` from the file, not taken from the
agent's own claim.

**Usage limits.** A run that hits the Claude usage limit sleeps until the reset and resumes the same
session, up to 12 times for resets up to 6 hours away. Past that it stops with the `handoff continue`
command to run.

On the VM: `handoff list`, `handoff watch ID` (live view), `handoff result ID`, `handoff progress
ID`, `handoff stop ID`, `handoff continue ID`, `handoff queue`, `handoff clean`.

## Scheduled jobs

```bash
agent-job new morning-brief "weekdays 07:30" "Summarize the top 5 neurotech news items from the last day with links."
agent-job list
agent-job run morning-brief      # run now; the result comes to Telegram
agent-job last morning-brief     # read the last result
agent-job edit morning-brief     # change the prompt
agent-job pause|resume|rm NAME
```

Schedules: `every 3h`, `every 30m`, `daily 08:00`, `weekdays 07:30`, `mondays 09:00`, or any systemd
`OnCalendar` string. Add `--quiet` to hear only about failures. A job whose answer starts with
`NOTHING NEW` stays silent that run. Each job runs in `~/jobs/NAME/work` with web access; results are
saved in `~/jobs/NAME/runs/`, and missed runs catch up after a restart (`Persistent=true`).

The agents never see the Telegram token. Unattended jobs are kept to research, summaries and file
output: nothing that sends, posts, buys or changes accounts.

## Costs and hardening

- About $7/month for the VM on Azure for Students credit. The subscription has no card attached, so
  it stops instead of billing.
- SSH is key-only, no root login; `ufw` allows only SSH and Tailscale inbound; Azure's NSG is the
  outer wall. Security patches install automatically (unattended-upgrades).
- Secrets live in `/etc/arc-cloud/secrets.env` (root, 600), never in git, never passed to an agent.

## Layout

| Path | Job |
|---|---|
| `deploy.sh` | Laptop → GitHub → VM: checks the repos are pushed, the VM pulls them, then runs setup; registers a VM deploy key per repo |
| `handoff.sh` | Laptop side of a handoff: validates the target, waits for OneDrive, ships the bundle |
| `connect-onedrive.sh` | Laptop-side Microsoft sign-in; the token goes to the VM's rclone over SSH stdin |
| `vm/setup.sh` | Idempotent VM setup: packages, swap, users, commands, services, firewall |
| `vm/bin/handoff`, `ship`, `donelist-summary` | Run a handoff, ship its branch, summarize its done-list |
| `vm/bin/agent-job`, `agent-job-run` | Scheduled agent jobs on systemd timers |
| `vm/bin/arc-connect`, `arc-model` | Sign-ins; default model |
| `vm/bin/notify` | Send a Telegram message or file |
| `vm/helpers/` | Root-owned OneDrive and git helpers with fixed verbs, for the `answer` agent |
| `vm/telegram/tasks.py` | Telegram listener: a text or voice note becomes an answer or a handoff |
| `vm/home/AGENTS.md` | What Claude and Codex on the VM read at session start |
| `vm/systemd/` | Service and timer units |
