---
name: browser-control
description: Drive a real web browser (click, type, read pages, fill forms, scrape a site, log into a web app, wait on a long-running page) with Playwright against the agent's own Edge profile, and see Taylor's windows read-only. Use whenever a task needs a browser, before the first browser action. Includes the edge.py launcher/runner and the traps that cost real time. Never attach to Taylor's normal browser.
---

# Browser control

Drive the browser with Playwright from a Python script, attached over CDP to the agent's own Edge:
a separate `--user-data-dir`, signed into the agent's own Microsoft account, launched with
`--disable-extensions --disable-sync`. Never Taylor's normal browser, never Playwright's own
`launch`. `ARC_BROWSER` overrides the binary. The whole flow runs inside one script call, so even a
20-minute wait costs nothing. Use `get_by_role`/`get_by_text` selectors and
`keyboard.insert_text()` for rich editors.

## The shape that works

Two processes. Long waits live inside the Windows script, never in a bash poll loop.

1. **Orchestrator, WSL `python3`**: owns paths, project files and the run. Launches the dedicated
   Edge if it is not already up, then shells out per step.
2. **Driver, Windows Python (`C:\arc-venv`)**: imports Playwright, `connect_over_cdp`s to the
   running Edge, does the browser work and writes output to the Windows temp folder, which the
   orchestrator reads from the WSL side.

### `edge.py` does the plumbing

`edge.py` (next to this file) owns launch, new windows, the hung-tab probe, window restore, staging
and the run timeout, so a new flow only writes its driver:

```bash
B=~/.agents/skills/browser-control
python3 $B/edge.py window "https://example.com" # NEW window (launches Edge if needed), prints WINDOW <tab id>
python3 $B/edge.py run ./my_driver.py <tab id>   # probe tabs, stage + run a Windows-python driver
python3 $B/edge.py tabs                          # OK/HUNG per tab; HUNG freezes every connect
python3 $B/edge.py close <tab id>                # close a tab and wait until it is gone
python3 $B/edge.py quit                          # close the agent Edge CLEANLY (never kill it: a killed
                                                 # Edge crash-restores stale tabs into the next window)
python3 $B/edge.py status                        # UP/DOWN + processes on the profile
```

**Never on Taylor's account.** Edge attaches the Windows Microsoft account to any profile that has
no account, even after it is signed out. So the agent Edge lives in a profile signed into its
**own** account (named in an untracked file, `~/.local/share/arc/agent-edge-account`). `edge.py`
launches that profile by `--profile-directory`, refuses to run if no profile holds the agent
account, and refuses if any profile is signed into anything else. Re-setup on a new machine: open
`msedge.exe --user-data-dir=<agent profile dir> edge://settings/profiles` without a debugging port
and have Taylor sign in the agent account; agents never type its password.

**Never open a blank window.** `window`/`up` refuse `about:blank`; open the task's real URL. Cold
launches mark the last exit clean (`session.restore_on_startup`=5), so no old tabs come back.

**Every task opens its own new window** with `edge.py window` and drives only that tab, found by id:
`next(p for p in ctx.pages if ctx.new_cdp_session(p).send("Target.getTargetInfo")["targetInfo"]["targetId"] == tab_id)`.
Never reuse or navigate a tab he has open. Several tasks at once means one agent window each.

`run` refuses to start while any tab is HUNG, streams the driver's prints live, and kills it after
`ARC_EDGE_TIMEOUT` seconds (default 900). Still give every `goto`/`evaluate` its own timeout.

`ARC_EDGE_PORT` / `ARC_EDGE_PROFILE` pick a different port and profile, so separate flows never
share a login. `ARC_EDGE_STAGE="a.py,b.py"` stages sibling files the driver imports. A minimal
driver:

```python
import os
from playwright.sync_api import sync_playwright

with sync_playwright() as pw:
    browser = pw.chromium.connect_over_cdp(os.environ["ARC_CDP_URL"])
    page = next(p for p in browser.contexts[0].pages if "example.com" in p.url)
    page.get_by_role("button", name="Search").click()
    out = os.path.join(os.environ["TEMP"], "my_out.txt")
    open(out, "w", encoding="utf-8").write(page.evaluate("() => document.body.innerText"))
    # no browser.close(): we attached, it is not ours
```

### Launch the dedicated browser (never Playwright's own `launch`)

`launch_persistent_context` kills the browser when the Python process exits, which loses the page
between steps. `edge.py` launches Edge detached and drivers attach:

```bash
msedge.exe --remote-debugging-port=9222 --user-data-dir="<agent profile dir>" --profile-directory="<agent profile>" \
  --no-first-run --no-default-browser-check --disable-extensions --disable-sync
```

Never call `browser.close()`: it is not our browser. Let the context manager exit.

### Traps that cost real time

- **"Help me with this": see his window, act in yours.** Look at what he has open with
  `winshot.ps1` (a read-only screenshot of any window by title, even behind others), then do the
  work in a new agent window on the same URL (read it off the screenshot's address bar). Never drive
  his own windows. Window titles: `Get-Process | ? MainWindowTitle`.
- **His own Edge can't be driven anyway.** Chromium 136+ ignores `--remote-debugging-port` on the
  default profile ([Chrome blog](https://developer.chrome.com/blog/remote-debugging-port)), so there
  is nothing to attach to. Don't restart his browser to try.
- **A different `--user-data-dir` means a separate browser process.** A normal Edge window open does
  *not* swallow the flags; only a live instance of the *same* profile does. Check command lines via
  CIM, not `tasklist` (which cannot see them).
- **Un-minimise before driving.** Minimised ⇒ `document.hidden` ⇒ throttled rendering. Behind other
  windows is fine.
- **`locator.fill()` is not enough for Quill/Angular editors.** The text appears but the app's form
  state stays empty and the first Send click is swallowed with no error. Use
  `page.keyboard.insert_text()`, then verify the composer emptied after sending.
- **Text fields with a cap truncate silently.** `fill`/`insert_text` stop at `maxlength` without an
  error: compare `input_value()` to the intended text before submitting.
- **Logins are manual, once per profile.** Taylor signs in himself; agents never type credentials
  and never read them off a screenshot. Sign into sites only, never into Edge itself: a synced
  profile mirrors his main browser.
- **Role selectors drift less than CSS.** Prefer `get_by_role(..., name=...)`. When a label appears
  twice (a menu item and the chip it creates), match by role, not by text. Menu items with no
  accessible name: find the visible element whose trimmed `innerText` equals the label (smallest box
  wins) and click its center.
- **One frozen tab freezes every connection.** `connect_over_cdp` attaches to every tab and waits
  for each to answer, so a tab whose renderer is stuck (a goto that timed out mid-redirect, a
  spinning script) makes every later run hang with no error, and WSL `curl` to 127.0.0.1:9222 cannot
  even see the port (use Windows `curl.exe`, as `edge.py` does). `edge.py run` probes first
  (`cdp_probe.py`) and names the HUNG tab; `edge.py close <id>` clears it. Wait with
  `wait_until="commit"` plus `wait_for_load_state`, not one long `domcontentloaded` goto.
- **A "Leave site?" dialog hangs every connect too.** Register
  `page.on("dialog", lambda d: d.accept())` before navigating a page a test touched, and keep one tab
  of an app per profile.
- **Never act on the page while waiting for a long job.** "Quiet" and "finished" look the same by
  page length. A nudge typed into a quiet but healthy run destroyed a 20-minute generation once. If
  it does not finish, report NOT DONE and leave it alone.
- **Never detect "finished" from progress words in the page text.** They scroll out of the tail and
  a live run reads as done. Detect the controls that only exist on a finished result (rating, copy,
  export buttons), plus a stable length.
- **When a selector breaks,** dump `document.body.innerText` to a temp file from inside the driver
  and read it from WSL. Don't screenshot-loop from bash.

## Forms

`google_form_step.py` (next to this file): one call fills a page of a Google Form, optionally
presses Next, and writes the page text plus every control's state, so what got set can be verified.
"Pick all that apply" questions are `checkbox`, single choice is `radio`; labels repeat across
questions, so scope by the question title. Personal or preference answers are Taylor's: propose
them, he confirms. He presses Submit, never the agent.
