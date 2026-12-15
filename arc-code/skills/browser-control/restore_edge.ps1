param([string]$Profile = 'edge-agent', [string]$Exe = 'msedge.exe')

Add-Type @"
using System;
using System.Runtime.InteropServices;
public class WinApi {
  [DllImport("user32.dll")] public static extern bool ShowWindow(IntPtr hWnd, int nCmdShow);
  [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr hWnd);
  [DllImport("user32.dll")] public static extern bool IsIconic(IntPtr hWnd);
}
"@

$procs = Get-CimInstance Win32_Process -Filter "Name='$Exe'" |
  Where-Object { $_.CommandLine -and $_.CommandLine -like "*$Profile*" -and $_.CommandLine -notlike '*--type=*' }

if (-not $procs) { Write-Output 'NOPROC'; exit 1 }

$done = $false
foreach ($p in $procs) {
  $ps = Get-Process -Id $p.ProcessId -ErrorAction SilentlyContinue
  if ($ps -and $ps.MainWindowHandle -ne 0) {
    [void][WinApi]::ShowWindow($ps.MainWindowHandle, 9)   # SW_RESTORE
    [void][WinApi]::SetForegroundWindow($ps.MainWindowHandle)
    Write-Output "RESTORED $($p.ProcessId) $($ps.MainWindowTitle)"
    $done = $true
  }
}
if (-not $done) { Write-Output 'NOWINDOW'; exit 1 }
