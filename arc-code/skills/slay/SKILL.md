---
name: slay
description: Taylor's end-of-session save, also run when he says "checkpoint". Files what this session taught into the ARCmemory vault, writes the session note the next session starts from, refreshes the encrypted secrets backup, commits and pushes every repo with unsaved work, and ends with "safe to /clear" or a list of what isn't saved. Use when Taylor says slay, checkpoint, wrap up, save everything, or is about to clear or close the session.
---

# Slay

Vault: `~/coding-projects/ARCmemory`. Its `README.md` › "Where a new fact goes" is the routing
table; follow it.

## 1. File what this session taught

Go back over the conversation and write each durable fact straight to its home:

- A decision, a gotcha that cost real time, a preference or correction from Taylor, a stable fact
  about a project, a person. One fact, one home; link instead of copying. Date every entry.
  `DECISIONS.md` and `ERRORS.md` are append-only (correct with `~~strike~~` plus a dated note).
- **A story from his life** (a specific scene: a place, a moment, something that went wrong or
  surprised him) gets its own `brain/self/<slug>-story.md`: what happened in his framing with the
  concrete details, what it's evidence of, and how it could land badly. These are his essay
  material. Never fill gaps or sharpen; mark a missing detail as missing.
- **Update before you create.** If a page for that person, project or topic exists, the fact goes
  into it; a new `brain/` file is for a new thing, with frontmatter `title`, `type`, `date`,
  `source`, `areas` (README › "Rules for writing into it"). Link the first mention of a person or
  project.
- If a project card (`projects/<name>/PROJECT.md`) or `context.md` now contradicts what happened,
  **rewrite** the card's current state (never append a dated status line); history goes to its
  `DECISIONS.md`. The dated source wins.
- Active tasks go to TickTick, which is read-only: name them so Taylor adds them.

Skip anything already filed earlier in the session.

## 2. Session note

If something was decided or built (not for a trivial session), write
`log/sessions/<project>__<YYYY-MM-DD>_<HHMM>_<two-to-four-word-topic>.md`:

```markdown
# <topic>
## Summary        (2-3 sentences)
## Decisions      (with the why)
## Open Items     (the startup hook shows these next session; be specific)
```

`<project>` is the repo or OneDrive project the session was about.

## 3. Save and push

```bash
python3 ~/coding-projects/ARC/arc-code/tools/secrets_backup.py backup
```

```bash
python3 ~/coding-projects/ARC/arc-code/tools/vault_check.py --fix   # must end "vault: clean"
```

The first regenerates the vault's generated pages (indexes, area hubs, project table); fix anything
it still lists before committing the vault. Then `git pull --rebase` the vault (other sessions
write to it too).

Then for the vault and every repo under `~/coding-projects/` with changes: read the diff, commit with
a specific one-line message ("Fix launcher paths after the rename", not "Update files"), and push.
Stage by path (`git add -- <paths>`), never `git add -A`: another live session may have
uncommitted work in the same repo. Changes this session didn't make are listed in the verdict as
"another session's, left for it", not committed under this session's message.
A file that shrank to nothing or lost most of its content is a red flag: check before staging it.
If a push fails, report it and move on; never force.

## 4. Verdict

End with exactly one of:

- **✅ Safe to /clear.** Everything is filed, committed and pushed.
- **⚠️ Not yet:** a numbered list of what would be lost (uncommitted work, a decision that lives only
  in chat, a question to Taylor still unanswered, a half-finished step), each with what to do.
