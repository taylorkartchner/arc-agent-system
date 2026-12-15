; Copilot key -> VS Code (Taylor, 2026-11-24: "the copilot button should only do that").
; ARC window not open: open it with a fresh Claude Code session in the primary editor.
; ARC window already open: open a new blank VS Code window.
; Nothing else. 1Password, Handy and OneDrive start at login instead (laptop_tune.ps1 keeps them on).
; setup.sh copies this to %LOCALAPPDATA%\ARC and starts it at login. Edit it here.
#Requires AutoHotkey v2.0
#SingleInstance Force
#NoTrayIcon
SetTitleMatchMode 2
ARC := "ARC [WSL: Ubuntu] - Visual Studio Code"
CODE := '"' EnvGet("LOCALAPPDATA") '\Programs\Microsoft VS Code\bin\code.cmd"'

; Windows sends the Copilot key as Win+Shift+F23. "$" makes AutoHotkey grab it with its keyboard
; hook so Windows never sees it (without it, Explorer also launched the Copilot app, 2026-11-21).
; A press while ARC is still opening is ignored (one run of a hotkey at a time), so it can't double up.
$#+F23::Press()

Press() {
    if WinExist(ARC)
        BlankWindow()
    else
        OpenARC()
}

; VS Code opens the new window without bringing it forward (it landed behind other apps when tested
; 2026-11-24), so wait for it and bring it forward here; the hotkey is allowed to take focus.
BlankWindow() {
    before := WinGetList("ahk_exe Code.exe")
    Run(CODE ' --new-window', , "Hide")
    deadline := A_TickCount + 10000
    while A_TickCount < deadline {
        for h in WinGetList("ahk_exe Code.exe") {
            if !HasValue(before, h) && WinGetTitle(h) != "" {
                WinActivate(h)
                return
            }
        }
        Sleep 100
    }
}

HasValue(list, v) {
    for x in list
        if x = v
            return true
    return false
}

; Open VS Code on ARC, wait until Claude Code has activated on the WSL side, then open the session.
; A fixed wait was not enough on a cold boot, when WSL itself is still starting.
OpenARC() {
    since := DateDiff(A_NowUTC, "19700101000000", "Seconds") - 5
    Run(CODE ' --remote wsl+Ubuntu /home/taylor/coding-projects/ARC', , "Hide")
    ; VS Code's WSL extension host logs each extension it activates; a log written since the launch
    ; that names Claude Code means its link handler is up.
    ready := 'wsl.exe -d Ubuntu -e sh -c "find ~/.vscode-server/data/logs -name remoteexthost.log'
        . ' -newermt @' since ' -exec grep -l ' "'doActivateExtension Anthropic.claude-code'"
        . ' {} + | grep -q ."'
    deadline := A_TickCount + 180000
    while A_TickCount < deadline && RunWait(ready, , "Hide")
        Sleep 2000
    if !WinWait(ARC, , 30)
        return
    Sleep 2000  ; activation is logged as it starts; give it a moment to register the handler
    ; The extension's own link: always a new session, always in the primary editor (whatever
    ; claudeCode.preferredLocation says). VS Code hands a link to its focused window, so focus ARC.
    WinActivate(ARC)
    WinWaitActive(ARC, , 3)
    Run("vscode://anthropic.claude-code/open")
}
