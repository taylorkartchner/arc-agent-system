#!/usr/bin/env bash
# The only installer for my agent setup. Safe to re-run.
#
#   ./setup.sh           install or repair
#   ./setup.sh --check   verify only, change nothing (exit 1 if anything is off)
#
# Wires the open standards into each tool: AGENTS.md for instructions, Agent Skills (SKILL.md)
# for skills, one session-start memory hook, the tools' own deny rules, a global git pre-push
# guard, and the Copilot-key hotkey on Windows. Nothing here is a second copy of anything.
# The laptop runs no scheduled tasks (Taylor, 2026-11-08); anything scheduled runs on the VM.
set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd -P)"
CHECK=0; [[ "${1:-}" == --check ]] && CHECK=1
FAIL=0
ok()  { printf '  \033[32mok\033[0m    %s\n' "$*"; }
fix() { printf '  \033[36mfixed\033[0m %s\n' "$*"; }
bad() { printf '  \033[31mFAIL\033[0m  %s\n' "$*"; FAIL=$((FAIL + 1)); }

# link LABEL TARGET LINK: make LINK a symlink to TARGET (a real file in the way is moved aside)
link() {
  local label="$1" target="$2" path="$3"
  if [[ -L "$path" && "$(readlink -f "$path")" == "$(readlink -f "$target")" ]]; then ok "$label"; return; fi
  if ((CHECK)); then bad "$label (not linked to $target)"; return; fi
  mkdir -p "$(dirname "$path")"
  if [[ -e "$path" && ! -L "$path" ]]; then mv "$path" "$path.before-setup.$(date +%s)"; fi
  ln -sfn "$target" "$path"; fix "$label"
}

echo "Instructions and skills"
link "Claude: CLAUDE.md"  "$REPO/config/global/AGENTS.md" "$HOME/.claude/CLAUDE.md"
link "Codex: AGENTS.md"   "$REPO/config/global/AGENTS.md" "$HOME/.codex/AGENTS.md"
link "skills (~/.agents/skills, read by Codex and others)" "$REPO/skills" "$HOME/.agents/skills"
# Claude keeps its own synced skills in ~/.claude/skills, so that stays a real folder of links.
mkdir -p "$HOME/.claude/skills"
for dir in "$REPO"/skills/*/; do
  name="$(basename "$dir")"; link "Claude skill: $name" "${dir%/}" "$HOME/.claude/skills/$name"
done
for path in "$HOME"/.claude/skills/* "$HOME/.claude/FILE-ORGANIZATION.md" "$HOME/.claude/FILES-FIRST.md"; do
  [[ -L "$path" && "$(readlink "$path")" == "$REPO"* && ! -e "$path" ]] || continue   # dangling link into this repo
  if ((CHECK)); then bad "stale link $path"; else rm "$path"; fix "removed stale $path"; fi
done

echo "Memory hook and guards"
link "Codex: hooks.json (memory at start, notify when done)" "$REPO/config/codex/hooks.json" "$HOME/.codex/hooks.json"
link "Codex: arc.rules (deny rules)" "$REPO/config/codex/arc.rules" "$HOME/.codex/rules/arc.rules"
# Claude's settings.json also holds Taylor's own preferences, so only these keys are managed.
python3 - "$REPO/config/claude/settings.json" "$HOME/.claude/settings.json" "$CHECK" <<'EOF' || FAIL=$((FAIL + 1))
import json, sys, pathlib
managed = json.loads(pathlib.Path(sys.argv[1]).read_text())
path, check = pathlib.Path(sys.argv[2]), sys.argv[3] == "1"
current = json.loads(path.read_text()) if path.exists() else {}
wanted = {**current, **managed}
if wanted == current:
    print("  \033[32mok\033[0m    Claude: settings (memory and done-notification hooks, deny rules, auto-memory off)")
elif check:
    print("  \033[31mFAIL\033[0m  Claude: settings drifted"); sys.exit(1)
else:
    path.write_text(json.dumps(wanted, indent=2) + "\n")
    print("  \033[36mfixed\033[0m Claude: settings (memory and done-notification hooks, deny rules, auto-memory off)")
EOF
if [[ "$(git config --global core.hooksPath || true)" == "$HOME/.githooks" ]] && cmp -s "$REPO/config/git/pre-push" "$HOME/.githooks/pre-push" \
   && [[ ! -e "$HOME/.githooks/pre-commit" ]]; then
  ok "git: pre-push force-push guard"
elif ((CHECK)); then
  bad "git: pre-push guard missing or drifted"
else
  install -D -m 755 "$REPO/config/git/pre-push" "$HOME/.githooks/pre-push"
  rm -f "$HOME/.githooks/pre-commit"
  git config --global core.hooksPath "$HOME/.githooks"; fix "git: pre-push force-push guard"
fi

echo "Memory vault"
# Lint only; never rewrites the vault. Fix with: tools/vault_check.py --fix (generated pages), then by hand.
vault="$HOME/coding-projects/ARCmemory"
if [[ ! -d "$vault" ]]; then
  bad "ARCmemory missing at $vault"
elif out="$(python3 "$REPO/tools/vault_check.py" --vault "$vault" --quiet 2>&1)"; then
  ok "ARCmemory ($out)"
else
  bad "ARCmemory ($out; details: python3 $REPO/tools/vault_check.py)"
fi
# The vault sits on /mnt/c, where every loose git object is a slow 9p open (8,607 of them made a
# 0.3 s `git log` take 28 s, 2026-12-13). Auto-gc starts detached and dies with the shell, so pack here.
if [[ -d "$vault/.git" || -f "$vault/.git" ]]; then
  loose=$(git -C "$vault" count-objects | cut -d' ' -f1)
  if ((loose < 2000)); then
    ok "ARCmemory git packed ($loose loose objects)"
  elif ((CHECK)); then
    bad "ARCmemory has $loose loose git objects (slow on /mnt/c); ./setup.sh packs them"
  else
    git -C "$vault" gc --prune=never -q && ok "ARCmemory git packed (was $loose loose objects)"
  fi
fi

echo "Windows"
if ! command -v powershell.exe >/dev/null; then
  echo "  (powershell.exe not reachable, skipped)"
else
  # WSL->Windows interop sometimes times out (vsock accept4) and returns nothing: retry before failing.
  ps() { local out i; for i in 1 2 3; do
           out=$(powershell.exe -NoProfile -NonInteractive -Command "$1" 2>/dev/null | tr -d '\r')
           [[ -n "$out" ]] && break; sleep 1; done; printf '%s\n' "$out"; }
  # When interop is down every Windows check would fail, so say that once instead.
  if [[ "$(ps 'Write-Output ok')" != ok ]]; then
    bad "Windows not reachable from WSL right now (interop timeout), Windows checks skipped. If it lasts: run wsl --shutdown in Windows, then reopen"
  else
    # browser-control drives Edge from a Windows Python venv that has Playwright.
    if [[ -d /mnt/c/arc-venv ]]; then
      ok "C:\\arc-venv (Windows Python for browser-control)"
    else
      bad "C:\\arc-venv missing (a Windows Python venv with Playwright, for browser-control)"
    fi
    # Copilot key opens VS Code: ARC with Claude Code, else a blank window (Taylor, 2026-11-24). A
    # hotkey he asked for, not a scheduled task. It runs from a Windows-side copy so it works before WSL.
    # It starts from the HKCU Run key with Explorer's startup delay off: as a Startup-folder shortcut it
    # came up 72 s after login, and a press before then did nothing (2026-11-21).
    ahk_src="$REPO/tools/copilot_key.ahk"
    ahk_win="$(ps 'Write-Output $env:LOCALAPPDATA')\\ARC\\copilot_key.ahk"
    ahk_lnk="$(ps "[Environment]::GetFolderPath('Startup')")\\ARC Copilot key.lnk"   # old launcher, removed
    ahk_exe='C:\Program Files\AutoHotkey\v2\AutoHotkey64.exe'
    ahk_cmd="\"$ahk_exe\" \"$ahk_win\""
    run_key='HKCU:\Software\Microsoft\Windows\CurrentVersion\Run'
    serialize='HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\Serialize'
    ahk_running() { [[ -n "$(ps "Get-CimInstance Win32_Process -Filter \"Name='AutoHotkey64.exe'\" | ? CommandLine -like '*copilot_key.ahk*'")" ]]; }
    ahk_at_login() {
      [[ "$(ps "(Get-ItemProperty '$run_key').'ARC Copilot key'")" == "$ahk_cmd" &&
         "$(ps "\$p=Get-ItemProperty '$serialize' -EA 0; '' + \$p.StartupDelayInMSec + \$p.WaitForIdleState")" == 00 &&
         "$(ps "Test-Path '$ahk_lnk'")" == False ]]
    }
    if cmp -s "$ahk_src" "$(wslpath "$ahk_win")" && ahk_at_login && ahk_running; then
      ok "Copilot key -> VS Code (AutoHotkey, starts right at login)"
    elif ((CHECK)); then
      bad "Copilot key script missing, out of date, not starting right at login, or not running"
    else
      mkdir -p "$(dirname "$(wslpath "$ahk_win")")" && cp "$ahk_src" "$(wslpath "$ahk_win")"
      ps "Set-ItemProperty '$run_key' -Name 'ARC Copilot key' -Value '$ahk_cmd'
          if (-not (Test-Path '$serialize')) { New-Item '$serialize' | Out-Null }
          Set-ItemProperty '$serialize' -Name StartupDelayInMSec -Value 0 -Type DWord
          Set-ItemProperty '$serialize' -Name WaitForIdleState -Value 0 -Type DWord
          Remove-Item '$ahk_lnk' -ErrorAction SilentlyContinue
          Start-Process '$ahk_exe' -ArgumentList '\"$ahk_win\"'" >/dev/null
      fix "Copilot key -> VS Code (installed, starts right at login)"
    fi
  fi
fi

echo
if ((FAIL)); then echo "$FAIL problem(s). Run ./setup.sh to repair."; exit 1; fi
echo "all good"
