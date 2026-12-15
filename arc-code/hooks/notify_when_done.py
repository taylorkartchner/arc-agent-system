#!/usr/bin/env python3
"""Windows notification when a local agent finishes a turn that took a while.

Wired as a UserPromptSubmit hook (`start`: note the time) and a Stop hook (`stop`: notify if the
turn ran at least MIN_SECONDS), for Claude and Codex. Quick back-and-forth stays silent; anything
long enough that Taylor went and did something else (guitar, studying) pings him when it ends,
whether it finished or is waiting on him.
"""
import json
import subprocess
import sys
import time
from pathlib import Path

MIN_SECONDS = 60
NOTIFY = Path(__file__).resolve().parent.parent / "tools" / "notify"
STATE = Path("/tmp/arc-turns")


def main():
    try:
        event = json.load(sys.stdin)
    except ValueError:
        event = {}
    session = "".join(c for c in str(event.get("session_id", "default")) if c.isalnum() or c in "-_") or "default"
    STATE.mkdir(exist_ok=True)
    mark = STATE / session
    if sys.argv[1:] == ["start"]:
        mark.write_text(str(time.time()))
        return
    try:
        elapsed = time.time() - float(mark.read_text())
    except (OSError, ValueError):
        return
    mark.unlink(missing_ok=True)
    if elapsed < MIN_SECONDS:
        return
    project = Path(event.get("cwd") or ".").resolve().name
    last = " ".join(str(event.get("last_assistant_message") or "").split())
    text = f"Done in {project} ({int(elapsed // 60)} min)" + (f": {last[:120]}" if last else "")
    subprocess.Popen([str(NOTIFY), text], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)


if __name__ == "__main__":
    main()
