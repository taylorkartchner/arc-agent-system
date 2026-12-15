---
name: handoff
description: Hand a long, independent task to Taylor's always-on VM so it keeps working with the laptop closed and texts him on Telegram when the deliverable is done. Use when Taylor says "hand this off", "hand it to the VM", "let the VM do it", "run this while I'm gone", or wants an agent to work for hours on its own (research, a big edit, a long build-out) in a OneDrive project or a repo. NOT for repeating tasks (those are `agent-job` on the VM) and NOT for anything needing Windows apps, his logged-in browser, or answers from him mid-task.
allowed-tools: Bash, Read, Write
---

# Handoff

The VM (`arc-agent-01`) runs Claude as an unprivileged `handoff` user on a **copy** of one OneDrive
folder or one pushed repo, then copies new and changed files back (OneDrive) or pushes branch
`handoff/ID` (repo), and texts Taylor ✅ done / ⚠️ stuck / ❌ failed. Full details:
`~/coding-projects/ARC/arc-cloud/README.md` › Handoffs.

## Steps

1. **Pick the target.** One OneDrive folder the deliverable belongs in, usually a project
   (`Projects/<name>`), or a git repo. No catch-all folders: if no project fits, ask Taylor which.
   For a repo, commit and push first (the VM starts from the pushed commit).
2. **Write the brief** to the scratchpad (never into the project). The VM agent knows nothing
   about this conversation, so the brief has to stand alone:
   - Goal, in one or two sentences.
   - Context: what was decided here, what's already done, files that matter (paths relative to
     the target folder).
   - The deliverable and exactly where to save it, e.g. `Research/<topic>.md` inside the target.
   - What "done" looks like, as a **numbered list of checkable requirements**, each with how to
     check it (a command, a file that must exist, a number that must match). The VM agent turns
     this list into its done-list, so vague items ("make it good") can't be proven. Say what to do
     if something is ambiguous (pick a sensible default and note it, rather than stopping).
3. **Choose extras.**
   - `--skill NAME` for each arc-code skill whose rules apply (e.g. a formatting skill
     for a document project). Skills that need Windows, Edge or Outlook won't work there.
   - `--also FOLDER` for other OneDrive folders it should read (read-only, never written).
   - `--hours N`: default 8, max 24. Be generous; he wants it perfect, not fast.
4. **Check the fit.** It works on a copy with no Windows apps, no logged-in browser (headless
   Chromium only) and about 800 MB of RAM. One handoff runs at a time. If the task needs any of
   those, say so instead of handing it off.
5. **Run it:**
   ```bash
   ~/coding-projects/ARC/arc-cloud/handoff.sh BRIEF.md TARGET [--skill NAME]... [--also FOLDER]... [--hours N]
   ```
   If it says the handoff agent isn't signed in, Taylor runs `arc-connect handoff` on the VM once.
6. **Tell Taylor** in two lines: what it's doing and where the result will land. He'll get a text.
   He can watch with `ssh arc-agent-01 handoff watch ID`.

## Done-list and progress (long handoffs)

A handoff with a limit of 2 hours or more (the default is 4) makes the VM agent first write
`.handoff/DONE-LIST.json` (each requirement with a one-line check, `passes: false`) and
`.handoff/PROGRESS.md`. It may flip an item only after running its check, and must record what it
saw as `evidence`; an item without evidence counts as failing. The files stay in its workspace and
never go back with the deliverables, but a restarted agent (usage-limit pause, `handoff continue`)
reads them first and resumes. The final text includes `Done-list: N of M pass.` plus the items that
don't, computed by the VM (not the agent's own claim). For a quick task, pass `--hours 1` to skip it.

## After

- When it's done, the OneDrive files are already updated. For a repo, Taylor replies "ship" to the
  ✅ text and the VM merges and deploys it (`vm/bin/ship`; security files still need a session).
- `ssh arc-agent-01 handoff list` shows every handoff; `handoff result ID` shows the final message
  and done-list state; `handoff progress ID` shows the done-list and PROGRESS.md of a running one.
- If the text says N of M pass, the unflipped items are the follow-up: read them before merging.
