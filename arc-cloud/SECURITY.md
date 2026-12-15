# VM security model

The VM is where every agent runs, so it is built so an agent that goes wrong (a bad prompt, a
poisoned web page, a less-trusted model) can't reach what matters. Taylor's bar (2026-11-08): "a good
balance of getting things done and not having access to important things."

## The rule: one Linux user per trust level

| User | Who runs as it | Can reach | Can't reach |
|---|---|---|---|
| `taylor` | Taylor's own sessions, deterministic services, scheduled jobs (restricted tools) | everything; passwordless sudo; the Claude login with every claude.ai connector | nothing is off limits, so **no free-roaming agent ever runs as taylor** |
| `handoff` | long tasks (`handoff`) | its own workspace, web, a setup token with no connectors | ~taylor, secrets, OneDrive token, sudo; results are published by the wrapper |
| `answer` | the Telegram answer agent | web; OneDrive and repos only through two root-owned helpers | ~taylor, secrets, sudo, Finance, the Personal Vault |
| new user per agent | any future less-trusted agent | only what it is handed | everything above |

Agents running as `taylor` stay boxed by their tool lists: scheduled jobs use `--strict-mcp-config`
with an explicit allowlist (web and file tools only, no shell).

## Rule of Two (checked 2026-11-09)

An agent should have at most two of: **A** reads untrusted content (web, email, other people's
files, journal or task text), **B** reaches sensitive data (journal, OneDrive, secrets, accounts),
**C** can change state or act outward. All three needs a stated mitigation. This is the check to
re-run whenever an agent is added; keep one row per agent.

| Agent (user) | A | B | C | Mitigation |
|---|---|---|---|---|
| Telegram answer (`answer`) | web | OneDrive read and repos via helpers (Finance, Personal Vault refused) | helper writes: recycle-bin deletes, fast-forward pushes | **All three, accepted 2026-11-09:** no sudo, no secrets, no sign-ins, nothing outward (no send, post, buy); every write is reversible (recycle bin, git history). Reduce first if it ever gains a send path. |
| Handoff (`handoff`) | web | one copied OneDrive folder or repo | writes the copy; wrapper publishes it | Two legs in practice: no secrets, no ~taylor, no connectors; the wrapper copies back, so a bad run costs one folder's history. |
| Telegram listener, handoff wrapper (`taylor`) | n/a | n/a | n/a | Deterministic code, no model. |

## Walls

- **Network:** Azure NSG outside; `ufw` inside: inbound SSH (keys only) and Tailscale, nothing else.
- **SSH:** keys only, no root login (`/etc/ssh/sshd_config.d/10-arc-hardening.conf`).
- **Secrets:** `/etc/arc-cloud/secrets.env` (root, 600) for the bot; per-integration tokens in
  `~taylor/.config/arc-cloud/` (600). Never in git, never passed to an agent.
- **OneDrive helper** (`vm/helpers/onedrive`): fixed verbs only, deletes go to the recycle bin,
  Personal Vault and Finance refused.
- **Shipping agent code (`vm/bin/ship`):** a handoff branch reaches main only when Taylor replies
  "ship" to its ✅ text. It must have finished DONE, merge cleanly and pass syntax checks; in ARC it
  refuses any change to this file, setup, helpers, systemd units, the bot, handoff/ship/notify or the
  agent instruction files, which wait for a supervised laptop session.
- **Reversibility:** OneDrive keeps versions and a recycle bin; git refuses force pushes.

## Adding an agent

1. `sudo useradd -m -s /bin/bash <name>`; home 750; no sudo, no groups.
2. Give it only what the task needs (a token of its own, a read-only copy of a folder, a helper
   with fixed verbs through a narrow sudoers rule). Never `taylor`'s Claude login, rclone config or keys.
3. Write it into the table above.
