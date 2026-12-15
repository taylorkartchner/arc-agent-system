#!/usr/bin/env python3
"""Dedicated-Edge helper for Playwright drivers. Runs under WSL python3.

Subcommands:

  up [url]                 launch the dedicated Edge on CDP if it is not up, restore its window
  window <url>             open <url> in a NEW window of the dedicated Edge (launching it if
                           needed) and print the new tab's id; every task starts this way
  status                   print UP or DOWN, plus how many processes hold the profile
  tabs                     probe every tab; HUNG ones would freeze any Playwright connect
  close <id>               close one tab by id (from `tabs` or `window`)
  quit                     close the dedicated Edge cleanly (no crash-restore of old tabs next launch).
                           Never kill its processes: Edge then restores stale tabs on the next start
  restore                  un-minimise the dedicated Edge window
  run <driver.py> [args]   probe the tabs, then stage a Windows-python Playwright driver into
                           the Windows temp dir and run it there, unbuffered, killed after
                           ARC_EDGE_TIMEOUT seconds (default 900)

Settings come from the environment so several flows can keep separate profiles:

  ARC_EDGE_PORT     CDP port (default 9222)
  ARC_EDGE_PROFILE  Windows --user-data-dir (default C:\\Users\\<ARC_WIN_USER>\\edge-agent)

A run refuses to start while a tab is HUNG, because connect_over_cdp would block
forever on it; close that tab (edge.py close <id>) and rerun. `run` forwards ARC_CDP_URL to the driver, so a driver connects with
`pw.chromium.connect_over_cdp(os.environ["ARC_CDP_URL"])`. Any sibling files the
driver imports can be staged with ARC_EDGE_STAGE="helper.py,other.py".
"""

import json
import os
import shutil
import subprocess
import sys
import time

# The agent browser is Edge (Taylor's choice, 2026-12-06) in its own profile, signed OUT once by Taylor, launched
# with --disable-extensions --disable-sync. Edge attaches his Windows Microsoft account to every NEW profile, so a
# fresh profile needs that one sign-out; account_guard blocks it until then.
EDGE = os.environ.get("ARC_BROWSER", "/mnt/c/Program Files (x86)/Microsoft/Edge/Application/msedge.exe")
BROWSER_EXE = os.path.basename(EDGE)
PORT = os.environ.get("ARC_EDGE_PORT", "9222")
WIN_USER = os.environ.get("ARC_WIN_USER", "taylo")   # the Windows account name (C:\Users\<this>)
PROFILE = os.environ.get("ARC_EDGE_PROFILE", rf"C:\Users\{WIN_USER}\edge-agent")
PROFILE_NAME = PROFILE.rsplit("\\", 1)[-1]
CDP_URL = f"http://127.0.0.1:{PORT}"
WINPY = "/mnt/c/arc-venv/Scripts/python.exe"
WIN_TMP_WSL = f"/mnt/c/Users/{WIN_USER}/AppData/Local/Temp"
WIN_TMP_WIN = rf"C:\Users\{WIN_USER}\AppData\Local\Temp"
WIN_CURL = "/mnt/c/Windows/System32/curl.exe"
POWERSHELL = "/mnt/c/Windows/System32/WindowsPowerShell/v1.0/powershell.exe"
TIMEOUT = int(os.environ.get("ARC_EDGE_TIMEOUT", "900"))
SKILL_DIR = os.path.dirname(os.path.abspath(__file__))


def stage(path):
    """Copy a file into the Windows temp dir and return its Windows path.

    Windows python cannot read a WSL path reliably, so files are staged fresh
    on every call; edits take effect at once.
    """
    name = os.path.basename(path)
    shutil.copy(path, os.path.join(WIN_TMP_WSL, name))
    return WIN_TMP_WIN + "\\" + name


def profile_procs():
    """Count browser processes bound to the dedicated profile.

    Chromium's process singleton is keyed on --user-data-dir, so Taylor's normal
    Edge never swallows a launch against this profile; only a live instance of
    this same profile does. tasklist cannot show command lines, CIM can.
    """
    out = subprocess.run(
        [POWERSHELL, "-NoProfile", "-NonInteractive", "-Command",
         f"(Get-CimInstance Win32_Process -Filter \"Name='{BROWSER_EXE}'\")"
         ".CommandLine -join \"`n\""],
        capture_output=True, text=True, errors="replace").stdout
    needle = PROFILE.lower()
    return sum(1 for line in out.splitlines() if needle in line.lower())


def cdp_up():
    r = subprocess.run([WIN_CURL, "-s", "--max-time", "5", f"{CDP_URL}/json/version"],
                       capture_output=True, text=True, errors="replace")
    return "webSocketDebuggerUrl" in r.stdout


def targets():
    """Page tabs as [{id, url, ...}] from the CDP HTTP endpoint (Windows side)."""
    r = subprocess.run([WIN_CURL, "-s", "--max-time", "5", f"{CDP_URL}/json/list"],
                       capture_output=True, text=True, errors="replace")
    try:
        return [t for t in json.loads(r.stdout) if t.get("type") == "page"]
    except ValueError:
        return []


def probe():
    """(exit code, text) from cdp_probe.py: 0 all tabs answer, 3 some tab is HUNG."""
    r = subprocess.run([WINPY, stage(os.path.join(SKILL_DIR, "cdp_probe.py")), CDP_URL],
                       capture_output=True, text=True, errors="replace", timeout=30)
    return r.returncode, (r.stdout + r.stderr).strip()


def restore():
    """Un-minimise the dedicated window. Minimised => document.hidden => throttled rendering."""
    r = subprocess.run([POWERSHELL, "-NoProfile", "-NonInteractive",
                        "-ExecutionPolicy", "Bypass", "-File",
                        stage(os.path.join(SKILL_DIR, "restore_edge.ps1")),
                        "-Profile", PROFILE_NAME, "-Exe", BROWSER_EXE],
                       capture_output=True, text=True, errors="replace")
    return r.stdout.strip()


def wsl_path(win):
    return "/mnt/" + win[0].lower() + win[2:].replace("\\", "/")


ALLOWED_FILE = os.path.expanduser("~/.local/share/arc/agent-edge-account")  # one line: the agent's own account; untracked


def account_guard():
    """The agent Edge may be signed into its own account, or none, but never Taylor's (Taylor, 2026-12-06).
    Every profile in the agent user-data-dir must match ~/.local/share/arc/agent-edge-account (or be signed out)."""
    root = wsl_path(PROFILE)
    try:
        cache = json.load(open(f"{root}/Local State", encoding="utf-8"))["profile"]["info_cache"]
    except Exception:
        return
    allowed = ""
    if os.path.exists(ALLOWED_FILE):
        allowed = open(ALLOWED_FILE).read().strip().lower()
    bad = [k for k, v in cache.items() if v.get("user_name") and v["user_name"].lower() != allowed]
    if bad:
        sys.exit("BLOCKED: the agent Edge is signed into an account that isn't the agent's own "
                 f"(profile {', '.join(bad)}). It must never use Taylor's account. Sign that profile out "
                 f"in the agent Edge, or put the agent account in {ALLOWED_FILE}.")


def agent_profile_dir():
    """The profile folder signed into the agent's own account (Taylor, 2026-12-06). Launching it directly means
    Edge never shows the signed-out 'Sign in as Taylor' prompt. None if no profile holds the agent account."""
    if not os.path.exists(ALLOWED_FILE):
        return None
    allowed = open(ALLOWED_FILE).read().strip().lower()
    try:
        cache = json.load(open(f"{wsl_path(PROFILE)}/Local State", encoding="utf-8"))["profile"]["info_cache"]
    except Exception:
        return None
    return next((k for k, v in cache.items() if (v.get("user_name") or "").lower() == allowed), None)


def prep_profile():
    """Before a cold launch: mark the last exit clean and start on a fresh window, so Edge
    never restores old tabs (Settings pages, blank tabs) into the task's window."""
    root = wsl_path(PROFILE)
    try:
        last = agent_profile_dir() or json.load(open(f"{root}/Local State", encoding="utf-8"))["profile"].get("last_used", "Default")
    except Exception:
        last = "Default"
    pref = f"{root}/{last}/Preferences"
    try:
        d = json.load(open(pref, encoding="utf-8"))
    except Exception:
        return
    d.setdefault("profile", {}).update({"exit_type": "Normal", "exited_cleanly": True})
    d.setdefault("session", {})["restore_on_startup"] = 5
    json.dump(d, open(pref, "w", encoding="utf-8"), separators=(",", ":"))


def cmd_quit():
    """Close the dedicated Edge through CDP (a clean exit), falling back to WM_CLOSE."""
    if not cdp_up():
        print("DOWN (nothing to close)")
        return
    code = ("import sys; from playwright.sync_api import sync_playwright\n"
            "with sync_playwright() as pw:\n"
            "    b = pw.chromium.connect_over_cdp(sys.argv[1])\n"
            "    b.new_browser_cdp_session().send('Browser.close')\n")
    subprocess.run([WINPY, "-c", code, CDP_URL], capture_output=True, text=True, timeout=60)
    for _ in range(15):
        time.sleep(1)
        if profile_procs() == 0:
            print("CLOSED cleanly")
            return
    print("still running; close its window by hand (don't kill it)")


def cmd_up(url=None):
    if url in (None, "", "about:blank"):
        sys.exit("Give the task's real URL; never open a blank window.")
    account_guard()
    if not cdp_up():
        if profile_procs() > 0:
            sys.exit(f"BLOCKED: an Edge window is open on the dedicated profile ({PROFILE}) "
                     f"but nothing listens on {PORT}. It was launched without the flag, so a "
                     "new launch would hand off to it. Close THAT window only, then retry.")
        prep_profile()
        prof = agent_profile_dir()
        if os.path.exists(ALLOWED_FILE) and not prof:
            sys.exit("BLOCKED: no profile in the agent Edge is signed into the agent account. Taylor signs it in "
                     "once in setup mode (no debugging port); never fall back to a signed-out profile.")
        args = [EDGE, f"--remote-debugging-port={PORT}", f"--user-data-dir={PROFILE}",
                *( [f"--profile-directory={prof}"] if prof else [] ),
                "--no-first-run", "--no-default-browser-check",
                "--disable-extensions", "--disable-sync"]  # no extensions or sync, ever (Taylor, 2026-12-06)
        if url:
            args.append(url)
        subprocess.Popen(args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         start_new_session=True)
        for _ in range(20):
            time.sleep(2)
            if cdp_up():
                break
        else:
            sys.exit(f"Edge did not come up on {CDP_URL}")
    print(f"UP {CDP_URL} profile={PROFILE}")
    print(restore())


def cmd_window(url):
    """Open url in a new window of the running dedicated Edge.

    Launching msedge again with the same --user-data-dir hands the URL to the
    live instance (which keeps its debugging port), so this is a real window, not
    a tab, and it needs no Playwright connection that a stuck tab could freeze.
    """
    if url in ("", "about:blank"):
        sys.exit("Give the task's real URL; never open a blank window.")
    account_guard()
    if not cdp_up():
        cmd_up(url)
        host = url.split("/")[2] if "://" in url else url[:40]
        new = [t for t in targets() if host in t.get("url", "")]
        print(f"WINDOW {new[0]['id'] if new else '?'} {url}")
        return
    before = {t["id"] for t in targets()}
    prof = agent_profile_dir()
    subprocess.Popen([EDGE, f"--user-data-dir={PROFILE}", *( [f"--profile-directory={prof}"] if prof else [] ),
                      "--new-window", url],
                     stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                     start_new_session=True)
    for _ in range(20):
        time.sleep(1)
        new = [t for t in targets() if t["id"] not in before]
        if new:
            print(f"WINDOW {new[0]['id']} {url}")
            return
    sys.exit(f"No new window appeared for {url}")


def cmd_tabs():
    if not cdp_up():
        sys.exit(f"DOWN {CDP_URL}: no dedicated Edge running. Start one with `edge.py window <url>`.")
    code, text = probe()
    print(text)
    sys.exit(code)


def cmd_close(tab_id):
    """Close a tab and wait until it is gone (a frozen one takes a few seconds)."""
    subprocess.run([WIN_CURL, "-s", "--max-time", "5", f"{CDP_URL}/json/close/{tab_id}"],
                   capture_output=True, text=True, errors="replace")
    for _ in range(20):
        if all(t["id"] != tab_id for t in targets()):
            print(f"CLOSED {tab_id}")
            return
        time.sleep(1)
    sys.exit(f"STILL OPEN {tab_id} after 20s")


def cmd_status():
    print(("UP" if cdp_up() else "DOWN") + f" {CDP_URL} profile_procs={profile_procs()}")


def cmd_run(driver, *args):
    account_guard()
    if not cdp_up():
        sys.exit(f"DOWN {CDP_URL}: the dedicated Edge isn't running (closed?). Open the task's "
                 "window first with `edge.py window <url>`, then rerun with its tab id.")
    if True:
        code, text = probe()
        if code:
            sys.exit("BLOCKED: a tab is HUNG, so connect_over_cdp would hang forever.\n"
                     f"{text}\nClose it with `edge.py close <id>` (a tab you opened; ask "
                     "Taylor before closing one of his) and rerun.")
    for extra in filter(None, os.environ.get("ARC_EDGE_STAGE", "").split(",")):
        stage(os.path.join(os.path.dirname(os.path.abspath(driver)), extra.strip()))
    env = os.environ.copy()
    env["ARC_CDP_URL"] = CDP_URL
    env["PYTHONUNBUFFERED"] = "1"  # driver prints arrive live, and survive a kill
    env["PYTHONIOENCODING"] = "utf-8"  # page text is not cp1252; printing it crashed drivers
    wslenv = [item for item in env.get("WSLENV", "").split(":") if item]
    for name in ("ARC_CDP_URL", "PYTHONUNBUFFERED", "PYTHONIOENCODING"):
        if name not in wslenv:
            wslenv.append(name)
    env["WSLENV"] = ":".join(wslenv)
    restore()
    staged = stage(driver)
    try:
        code = subprocess.run([WINPY, staged, *args], env=env, timeout=TIMEOUT).returncode
    except subprocess.TimeoutExpired:
        # Killing the WSL side can leave the Windows python alive; end it by its command line.
        subprocess.run([POWERSHELL, "-NoProfile", "-NonInteractive", "-Command",
                        "Get-CimInstance Win32_Process -Filter \"Name='python.exe'\" | "
                        f"Where-Object {{ $_.CommandLine -like '*{os.path.basename(staged)}*' }} | "
                        "ForEach-Object { Stop-Process -Id $_.ProcessId -Force }"],
                       capture_output=True)
        print(f"TIMEOUT: driver killed after {TIMEOUT}s. Tabs now:\n{probe()[1]}")
        code = 124
    sys.exit(code)


def main():
    # Windows .exe children launched from WSL read our stdin: inside `while read ...; do edge.py run ...; done`
    # they swallow the loop's remaining lines (learned 2026-12-13). Nothing here needs stdin, so detach it.
    os.dup2(os.open(os.devnull, os.O_RDONLY), 0)
    cmd, args = (sys.argv[1], sys.argv[2:]) if len(sys.argv) > 1 else ("", [])
    if cmd == "up":
        cmd_up(*args[:1])
    elif cmd == "window" and args:
        cmd_window(args[0])
    elif cmd == "status":
        cmd_status()
    elif cmd == "tabs":
        cmd_tabs()
    elif cmd == "close" and args:
        cmd_close(args[0])
    elif cmd == "quit":
        cmd_quit()
    elif cmd == "restore":
        print(restore())
    elif cmd == "run" and args:
        cmd_run(*args)
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
