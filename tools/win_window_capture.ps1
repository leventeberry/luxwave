# Screenshot one app window several times a second, as a stand-in for screen recording.
# Captures only that window's rectangle (other windows on top of it will show up too).
#
# Usage (from WSL):
#   powershell.exe -NoProfile -ExecutionPolicy Bypass -File tools\win_window_capture.ps1 `
#       -Process "L-Connect 3" -Seconds 40 -Fps 4 -OutDir <windows path>
# Frames are named f<milliseconds since start>.png, so they line up with a capture's time axis.
param(
    [string]$Process = "L-Connect 3",
    [int]$Seconds = 40,
    [int]$Fps = 4,
    [Parameter(Mandatory = $true)][string]$OutDir
)

Add-Type -AssemblyName System.Drawing
Add-Type @"
using System;
using System.Runtime.InteropServices;
public class Win {
    [StructLayout(LayoutKind.Sequential)] public struct RECT { public int Left, Top, Right, Bottom; }
    [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr hWnd, out RECT rect);
    [DllImport("user32.dll")] public static extern bool SetProcessDPIAware();
}
"@
[Win]::SetProcessDPIAware() | Out-Null

$proc = Get-Process -Name $Process -ErrorAction SilentlyContinue | Where-Object { $_.MainWindowHandle -ne 0 } | Select-Object -First 1
if (-not $proc) { Write-Error "No window for process '$Process'"; exit 1 }

New-Item -ItemType Directory -Force -Path $OutDir | Out-Null
$watch = [Diagnostics.Stopwatch]::StartNew()
$interval = [int](1000 / $Fps)
$count = 0
while ($watch.ElapsedMilliseconds -lt $Seconds * 1000) {
    $rect = New-Object Win+RECT
    [Win]::GetWindowRect($proc.MainWindowHandle, [ref]$rect) | Out-Null
    $w = $rect.Right - $rect.Left; $h = $rect.Bottom - $rect.Top
    if ($w -gt 0 -and $h -gt 0) {
        $bmp = New-Object Drawing.Bitmap $w, $h
        $g = [Drawing.Graphics]::FromImage($bmp)
        $g.CopyFromScreen($rect.Left, $rect.Top, 0, 0, $bmp.Size)
        $bmp.Save((Join-Path $OutDir ("f{0:D6}.png" -f $watch.ElapsedMilliseconds)), [Drawing.Imaging.ImageFormat]::Png)
        $g.Dispose(); $bmp.Dispose(); $count++
    }
    $next = ($count) * $interval
    $sleep = $next - $watch.ElapsedMilliseconds
    if ($sleep -gt 0) { Start-Sleep -Milliseconds $sleep }
}
Write-Output "$count frames -> $OutDir"
