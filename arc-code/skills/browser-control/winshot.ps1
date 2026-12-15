# Screenshot one window (by title) or the foreground window, read-only. Works behind other windows; fails if minimized.
# usage: powershell.exe -NoProfile -ExecutionPolicy Bypass -File winshot.ps1 [-Title "Notepad"] [-Out C:\path\shot.png]
param([string]$Title = "", [string]$Out = "$env:TEMP\winshot.png")
Add-Type -AssemblyName System.Drawing
Add-Type @"
using System; using System.Runtime.InteropServices;
public class W {
  [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h, out RECT r);
  [DllImport("user32.dll")] public static extern bool PrintWindow(IntPtr h, IntPtr hdc, uint f);
  [DllImport("user32.dll")] public static extern IntPtr GetForegroundWindow();
  [DllImport("user32.dll")] public static extern bool IsIconic(IntPtr h);
  public struct RECT { public int L, T, R, B; }
}
"@
if ($Title) {
  $p = Get-Process | Where-Object { $_.MainWindowHandle -ne 0 -and $_.MainWindowTitle -like "*$Title*" } | Select-Object -First 1
  if (-not $p) { Write-Output "NO WINDOW matching '$Title'"; exit 2 }
  $h = $p.MainWindowHandle; $name = $p.MainWindowTitle
} else { $h = [W]::GetForegroundWindow(); $name = "foreground" }
if ([W]::IsIconic($h)) { Write-Output "MINIMIZED: $name"; exit 3 }
$r = New-Object W+RECT; [void][W]::GetWindowRect($h, [ref]$r)
$w = $r.R - $r.L; $hgt = $r.B - $r.T
$bmp = New-Object System.Drawing.Bitmap $w, $hgt
$g = [System.Drawing.Graphics]::FromImage($bmp); $dc = $g.GetHdc()
[void][W]::PrintWindow($h, $dc, 2); $g.ReleaseHdc($dc); $g.Dispose()
$bmp.Save($Out, [System.Drawing.Imaging.ImageFormat]::Png); $bmp.Dispose()
Write-Output "OK $name ${w}x${hgt} -> $Out"
