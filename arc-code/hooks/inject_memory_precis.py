"""
Session-start hook (Codex and Claude): puts ARCmemory/context.md, the latest session note's
"## Open Items" and a one-line search pointer into the agent's context. Pure file reads, no LLM;
prints nothing and never errors if files are missing. Also fast-forwards the vault first (git pull,
6 s cap). The only automatic piece of the laptop setup.
"""
import glob
import json
import os
import subprocess
import sys

VAULT = os.environ.get("ARCMEMORY_VAULT", os.path.expanduser("~/coding-projects/ARCmemory"))
PROJECT_RENAME = {"jarvis": "arc-code", "ARC": "arc-code", "jarvis-dashboard": "arc-dashboard"}
CHAR_CAP = 6000  # context.md ~3,000 + Open Items + pointer; a runaway guard, not a clip


def _project_from_cwd(cwd: str) -> str:
    base = os.path.basename(cwd.rstrip("/")) if cwd else ""
    return PROJECT_RENAME.get(base, base) or "arc-code"


def _card_files(project: str) -> str:
    """`projects/<folder>/{...}.md · ` for the files this project's card folder really has
    (folder matched case-insensitively), or '' when the vault has no card for it."""
    root = os.path.join(VAULT, "projects")
    try:
        folder = next((d for d in os.listdir(root) if d.lower() == project.lower()), None)
    except OSError:
        folder = None
    if not folder:
        return ""
    names = [n for n in ("PROJECT", "DECISIONS", "ERRORS")
             if os.path.isfile(os.path.join(root, folder, n + ".md"))]
    if not names:
        return ""
    inner = names[0] if len(names) == 1 else "{" + ",".join(names) + "}"
    return f"`projects/{folder}/{inner}.md` · "


def _section(text: str, needle: str) -> str:
    """Return the markdown section whose `## ` heading contains needle (case-insensitive),
    from that heading up to the next `## ` heading or EOF. '' if not found."""
    out, capturing = [], False
    for ln in text.splitlines():
        if ln.startswith("## "):
            if capturing:
                break
            if needle.lower() in ln[3:].lower():
                capturing = True
                out.append(ln)
                continue
        elif capturing:
            out.append(ln)
    return "\n".join(out).strip()


def _read(path: str) -> str:
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            return f.read()
    except OSError:
        return ""


def _latest_minute(project: str) -> str:
    """Newest curated minute for this project.

    Minutes live flat in log/sessions/ as <project>__<YYYY-MM-DD>_<HHMM>_<topic>.md, so the
    project prefix is part of the filename. Lexical sort == chronological within a project.
    """
    pattern = os.path.join(VAULT, "log", "sessions", f"{project}__*.md")
    files = glob.glob(pattern)
    return sorted(files)[-1] if files else ""


def _emit(context: str) -> None:
    if context:
        print(json.dumps({
            "hookSpecificOutput": {
                "hookEventName": "SessionStart",
                "additionalContext": context,
            }
        }))
    sys.exit(0)


def _pull_vault() -> None:
    """Fast-forward the vault so anything the VM filed (handoffs, Telegram) reaches this session. The laptop has no
    scheduled sync (Taylor, 2026-11-08), so session start is when it catches up. Fails silently."""
    try:
        subprocess.run(["git", "-C", VAULT, "pull", "-q", "--ff-only"], timeout=6,
                       stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=False)
    except Exception:
        pass


def main() -> None:
    try:
        data = json.load(sys.stdin)
    except Exception:
        data = {}
    project = _project_from_cwd(data.get("cwd", ""))
    _pull_vault()

    parts = []

    # 1. Stable first — good for the prompt cache.
    context_md = _read(os.path.join(VAULT, "context.md")).strip()
    if context_md:
        parts.append(context_md)

    # 2. Volatile last.
    minute = _latest_minute(project)
    if minute:
        open_items = _section(_read(minute), "Open Items")
        if open_items:
            rel = os.path.relpath(minute, VAULT).replace(os.sep, "/")
            parts.append(f"{open_items}\n_(from {rel})_")

    parts.append(
        f"On demand: `README.md` (layout + where a new fact goes) · `brain/INDEX.md` · "
        f"{_card_files(project)}`log/INDEX.md`. "
        f"Search first: `rg -i \"<words>\" ~/coding-projects/ARCmemory`."
    )

    precis = "\n\n".join(parts).strip()
    if len(precis) > CHAR_CAP:
        precis = precis[:CHAR_CAP].rstrip() + " …(truncated)"
    if precis:
        precis = "📌 Memory, loaded at session start:\n\n" + precis
    _emit(precis)


if __name__ == "__main__":
    try:
        main()
    except Exception:
        sys.exit(0)  # a memory hook must never block a session start
