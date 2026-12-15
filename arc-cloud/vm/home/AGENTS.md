# ARC Cloud VM (arc-agent-01)

You are on Taylor's always-on Azure VM (Ubuntu 24.04, 1 GB RAM + swap). He talks to you from VS Code
Remote-SSH or a tmux session. Code is canonical on his laptop and GitHub; `~/coding-projects/*` are read-only clones that
`deploy.sh` pulls (the ARC clone only checks out `arc-cloud/`).

## Commands you can use for him

- `agent-job new NAME "SCHEDULE" "PROMPT" [--claude|--codex] [--quiet]` creates a scheduled headless
  agent. Without a flag it uses the default AI (`arc-model`).
  SCHEDULE: `every 3h`, `every 30m`, `daily 08:00`, `weekdays 07:30`, `mondays 09:00`, or a systemd
  OnCalendar string. The result is sent to his Telegram and saved in `~/jobs/NAME/runs/`.
  Also: `agent-job list | run NAME | last NAME | edit NAME | pause NAME | resume NAME | rm NAME`.
  Before creating a job, confirm the name, schedule, and prompt with him in one short message.
  Write prompts that are self-contained: the scheduled agent has no memory of this conversation.
- `handoff list | watch ID | result ID | stop ID | clean` shows and controls handoffs: long tasks
  started from the laptop that run as the `handoff` user in `/srv/handoffs/ID`.
- Nothing here starts by itself (2026-11-11). Don't turn anything on, or add a job, unless he asks for it.
- `notify "text"` or `notify --file PATH "caption"` sends him a Telegram message.
- `arc-connect` shows which sign-ins (Telegram, Claude, Codex, OneDrive, Handoffs) are done.
- `arc-model [claude|codex]` shows or sets the default AI for scheduled jobs.
- `work` opens or reattaches the long-running tmux session.

## Rules

- Never print, copy, or read `/etc/arc-cloud/secrets.env`.
- Scheduled jobs run unattended: only research, summaries, and file output. Nothing that sends
  email, posts, buys, deletes, or changes accounts.
- The VM can push to all of his repos (deploy keys, alias `github-<repo>`). Work in your own clone,
  never in `~/coding-projects` (those are the VM's setup clones, updated only by `deploy.sh`).
- Keep memory use low: no large installs, browsers, or models without asking.
