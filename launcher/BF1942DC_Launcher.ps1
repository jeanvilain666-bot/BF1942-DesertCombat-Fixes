<#
.SYNOPSIS
  BF1942: Desert Combat Preference Launcher
  - Dark military GUI menu for Mod, Borderless Fullscreen / Windowed, Resolution, FOV, Graphics, Bodies Stay Mod
  - Persistent Borderless Fullscreen watcher: keeps BF1942 100% fullscreen across Menu -> Map Load -> In-Game -> ESC -> Next Map!
#>
param(
  [switch]$AutoLaunch,
  [switch]$NoGui,
  [string]$PreselectMod = "",
  [string]$ForceMode = "",
  [string]$ForceRes = "",
  [int]$WatchPid = 0
)

Add-Type @"
using System;
using System.Collections.Generic;
using System.Runtime.InteropServices;

public class Win32Borderless {
  public const int GWL_STYLE = -16;
  public const int GWL_EXSTYLE = -20;
  public const uint WS_POPUP = 0x80000000;
  public const uint WS_CAPTION = 0x00C00000;
  public const uint WS_BORDER = 0x00800000;
  public const uint WS_DLGFRAME = 0x00400000;
  public const uint WS_THICKFRAME = 0x00040000;
  public const uint WS_MINIMIZEBOX = 0x00020000;
  public const uint WS_MAXIMIZEBOX = 0x00010000;
  public const uint WS_SYSMENU = 0x00080000;
  public const uint WS_EX_DLGMODALFRAME = 0x00000001;
  public const uint WS_EX_WINDOWEDGE = 0x00000100;
  public const uint WS_EX_CLIENTEDGE = 0x00000200;
  public const uint WS_EX_STATICEDGE = 0x00020000;
  public const uint SWP_NOZORDER = 0x0004;
  public const uint SWP_NOACTIVATE = 0x0010;
  public const uint SWP_FRAMECHANGED = 0x0020;
  public const uint SWP_NOOWNERZORDER = 0x0200;
  public const uint MONITOR_DEFAULTTOPRIMARY = 0x00000001;

  [StructLayout(LayoutKind.Sequential)] public struct RECT { public int L, T, R, B; }
  [StructLayout(LayoutKind.Sequential)] public struct MONITORINFO {
    public int cbSize;
    public RECT rcMonitor;
    public RECT rcWork;
    public uint dwFlags;
  }

  public delegate bool EnumWindowsProc(IntPtr hWnd, IntPtr lParam);

  [DllImport("user32.dll")] public static extern uint GetWindowLong(IntPtr hWnd, int nIndex);
  [DllImport("user32.dll")] public static extern uint SetWindowLong(IntPtr hWnd, int nIndex, uint dwNewLong);
  [DllImport("user32.dll")] public static extern bool SetWindowPos(IntPtr hWnd, IntPtr hWndInsertAfter, int X, int Y, int cx, int cy, uint uFlags);
  [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr hWnd, out RECT r);
  [DllImport("user32.dll")] public static extern int GetSystemMetrics(int nIndex);
  [DllImport("user32.dll")] public static extern bool SetProcessDPIAware();
  [DllImport("user32.dll")] public static extern bool SetProcessDpiAwarenessContext(IntPtr value);
  [DllImport("user32.dll")] public static extern bool EnumWindows(EnumWindowsProc lpEnumFunc, IntPtr lParam);
  [DllImport("user32.dll")] public static extern uint GetWindowThreadProcessId(IntPtr hWnd, out uint lpdwProcessId);
  [DllImport("user32.dll")] public static extern bool IsWindowVisible(IntPtr hWnd);
  [DllImport("user32.dll")] public static extern bool IsIconic(IntPtr hWnd);
  [DllImport("user32.dll")] public static extern IntPtr GetWindow(IntPtr hWnd, uint uCmd);
  [DllImport("user32.dll")] public static extern IntPtr MonitorFromWindow(IntPtr hWnd, uint dwFlags);
  [DllImport("user32.dll")] public static extern bool GetMonitorInfo(IntPtr hMonitor, ref MONITORINFO lpmi);

  private static bool _dpiInit = false;
  public static void InitDpi() {
    if (_dpiInit) return;
    _dpiInit = true;
    try {
      // DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2 = (HANDLE)-4
      if (!SetProcessDpiAwarenessContext(new IntPtr(-4))) {
        SetProcessDPIAware();
      }
    } catch {
      try { SetProcessDPIAware(); } catch {}
    }
  }

  public static void EnsureBorderlessFullscreen(IntPtr hWnd) {
    if (hWnd == IntPtr.Zero) return;
    if (!IsWindowVisible(hWnd) || IsIconic(hWnd)) return;
    // Skip owned popup/tool/dialog windows
    if (GetWindow(hWnd, 4) != IntPtr.Zero) return;
    InitDpi();

    int mx = 0, my = 0, mw = GetSystemMetrics(0), mh = GetSystemMetrics(1);
    IntPtr hMon = MonitorFromWindow(hWnd, MONITOR_DEFAULTTOPRIMARY);
    if (hMon != IntPtr.Zero) {
      MONITORINFO mi = new MONITORINFO();
      mi.cbSize = Marshal.SizeOf(typeof(MONITORINFO));
      if (GetMonitorInfo(hMon, ref mi)) {
        mx = mi.rcMonitor.L;
        my = mi.rcMonitor.T;
        mw = mi.rcMonitor.R - mi.rcMonitor.L;
        mh = mi.rcMonitor.B - mi.rcMonitor.T;
      }
    }

    uint style = GetWindowLong(hWnd, GWL_STYLE);
    uint wantStyle = (style & ~(WS_CAPTION | WS_BORDER | WS_DLGFRAME | WS_THICKFRAME | WS_MINIMIZEBOX | WS_MAXIMIZEBOX | WS_SYSMENU)) | WS_POPUP;
    uint ex = GetWindowLong(hWnd, GWL_EXSTYLE);
    uint wantEx = ex & ~(WS_EX_DLGMODALFRAME | WS_EX_WINDOWEDGE | WS_EX_CLIENTEDGE | WS_EX_STATICEDGE);

    RECT r;
    GetWindowRect(hWnd, out r);
    bool wrongRect = (r.L != mx || r.T != my || (r.R - r.L) != mw || (r.B - r.T) != mh);

    if (style != wantStyle || ex != wantEx || wrongRect) {
      if (style != wantStyle) SetWindowLong(hWnd, GWL_STYLE, wantStyle);
      if (ex != wantEx) SetWindowLong(hWnd, GWL_EXSTYLE, wantEx);
      SetWindowPos(hWnd, IntPtr.Zero, mx, my, mw, mh, SWP_FRAMECHANGED | SWP_NOZORDER | SWP_NOACTIVATE | SWP_NOOWNERZORDER);
    }
  }

  public static int EnsureAllForPids(int[] pids) {
    if (pids == null || pids.Length == 0) return 0;
    InitDpi();
    HashSet<uint> pidSet = new HashSet<uint>();
    foreach (int p in pids) { if (p > 0) pidSet.Add((uint)p); }
    int matched = 0;
    EnumWindows(delegate(IntPtr hWnd, IntPtr lParam) {
      uint wpid;
      GetWindowThreadProcessId(hWnd, out wpid);
      if (pidSet.Contains(wpid) && IsWindowVisible(hWnd) && GetWindow(hWnd, 4) == IntPtr.Zero) {
        EnsureBorderlessFullscreen(hWnd);
        matched++;
      }
      return true;
    }, IntPtr.Zero);
    return matched;
  }
}
"@

# Detached persistent watcher mode:
# - Uses EnumWindows across ALL BF1942.exe processes (never breaks when MainWindowHandle becomes 0 during D3D8 Reset on map abort)
# - Survives BlackScreen.exe / PID restarts with an 8-second grace period after BF1942/BlackScreen exit
# - Single-instance Mutex prevents duplicate watchers
if ($WatchPid -gt 0) {
  [Win32Borderless]::InitDpi()
  $createdNew = $false
  $mutex = New-Object System.Threading.Mutex($true, "Local\BF1942DC_BorderlessWatcher", [ref]$createdNew)
  if (-not $createdNew) { exit 0 }
  try {
    $emptySince = $null
    while ($true) {
      $bfProcs = @(Get-Process -Name "BF1942" -ErrorAction SilentlyContinue)
      $bsProcs = @(Get-Process -Name "BlackScreen" -ErrorAction SilentlyContinue)
      if ($bfProcs.Count -gt 0) {
        $emptySince = $null
        $pids = @($bfProcs | ForEach-Object { [int]$_.Id })
        [void][Win32Borderless]::EnsureAllForPids($pids)
      } elseif ($bsProcs.Count -gt 0) {
        # BlackScreen.exe is restarting BF1942.exe with a new PID - keep watching!
        $emptySince = $null
      } else {
        if ($null -eq $emptySince) {
          $emptySince = [DateTime]::UtcNow
        } elseif (([DateTime]::UtcNow - $emptySince).TotalSeconds -ge 8) {
          break
        }
      }
      Start-Sleep -Milliseconds 120
    }
  } finally {
    try { $mutex.ReleaseMutex() } catch {}
    $mutex.Dispose()
  }
  exit 0
}

[Win32Borderless]::InitDpi()

Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing

$GameRoot = $PSScriptRoot
$PrefsPath = Join-Path $GameRoot "launcher_prefs.json"

$prefs = @{
  Mod         = "DC_Final"
  DisplayMode = "Borderless Fullscreen"
  Resolution  = "1920x1080"
  Fov         = "1.15"
  BodiesStay  = $true
  Quality     = "High"
  StartMode   = "Quick Start (Skip Intro)"
}
if (Test-Path $PrefsPath) {
  try {
    $loaded = Get-Content $PrefsPath -Raw | ConvertFrom-Json
    foreach ($k in @("Mod","DisplayMode","Resolution","Fov","BodiesStay","Quality","StartMode")) {
      if ($null -ne $loaded.$k) { $prefs[$k] = $loaded.$k }
    }
  } catch {}
}
if ($PreselectMod) { $prefs.Mod = $PreselectMod }
if ($ForceMode)    { $prefs.DisplayMode = $ForceMode }
if ($ForceRes)     { $prefs.Resolution  = $ForceRes }

function Apply-SettingsAndLaunch($cfg) {
  $cfg | ConvertTo-Json | Set-Content -Path $PrefsPath -Encoding UTF8

  # 1. Toggle Bodies Stay Mod RFA cleanly
  $pairs = @(
    @{ Live = "$GameRoot\mods\DC_Final\Archives\objects.rfa";     Stay = "$GameRoot\mods\DC_Final\Archives\objects.rfa.bodies_stay";     Orig = "$GameRoot\mods\DC_Final\Archives\objects.rfa.orig" },
    @{ Live = "$GameRoot\mods\DesertCombat\Archives\OBJECTS.rfa"; Stay = "$GameRoot\mods\DesertCombat\Archives\OBJECTS.rfa.bodies_stay"; Orig = "$GameRoot\mods\DesertCombat\Archives\OBJECTS.rfa.orig" }
  )
  foreach ($p in $pairs) {
    $src = if ($cfg.BodiesStay) { $p.Stay } else { $p.Orig }
    if (Test-Path $src) {
      $srcLen = (Get-Item $src).Length
      $curLen = if (Test-Path $p.Live) { (Get-Item $p.Live).Length } else { -1 }
      if ($srcLen -ne $curLen) { Copy-Item -Path $src -Destination $p.Live -Force }
    }
  }

  # 2. Write VideoDefault.con (always renderer.setFullScreen 0 under DXVK -> zero ESC crash, zero mode-switch bug!)
  $fovVal = $cfg.Fov
  $vidDefault = @"
renderer.setFullScreen 0
renderer.fieldOfView $fovVal
renderer.globalLodRadius 1
renderer.globalLodRadiusScaleFactor 5
console.showStats 0
renderer.allowAllRefreshRates 1
"@
  Set-Content -Path "$GameRoot\Mods\bf1942\Settings\VideoDefault.con" -Value $vidDefault -Encoding ASCII

  # 3. Write all Video*.con profiles
  $parts = $cfg.Resolution -split "x"
  $rw = [int]$parts[0]; $rh = [int]$parts[1]
  $q  = if ($cfg.Quality -eq "High") { 3 } else { 2 }
  $dt = if ($cfg.Quality -eq "High") { 4 } else { 2 }
  $vidProfile = @"
rem Generated by BF1942DC Preference Launcher ($($cfg.DisplayMode) ${rw}x${rh})
game.setGameDisplayMode $rw $rh 32 60
game.setDetailTexture $dt
game.setShadows 1
game.setEnvironmentMapping 1
game.setGraphicsQuality $q
game.setLightmaps 1
game.setRenderWhenSpawnMenu 1
game.setMenuViewdistance 100
game.setEffectsQuality $q
game.setPerformance $q
"@
  foreach ($vp in @(
    "$GameRoot\Mods\bf1942\Settings\Video.con",
    "$GameRoot\Mods\bf1942\Settings\Profiles\Default\Video.con",
    "$GameRoot\Mods\bf1942\Settings\Profiles\Default\VideoCustom.con",
    "$GameRoot\Mods\bf1942\Settings\Profiles\Custom\Video.con",
    "$GameRoot\Mods\bf1942\Settings\Profiles\Custom\VideoCustom.con"
  )) {
    if (Test-Path $vp) { Set-Content -Path $vp -Value $vidProfile -Encoding ASCII }
  }

  # 4. Launch BF1942.exe (Quick Start passes +restart 1 to skip intro movies; Normal Start plays intro cutscene)
  $argList = @()
  if ($cfg.StartMode -like "Quick*") { $argList += "+restart 1" }
  if ($cfg.Mod -ne "Vanilla BF1942") { $argList += "+game $($cfg.Mod)" }
  $args = $argList -join " "
  if ($args) {
    $proc = Start-Process -FilePath "$GameRoot\BF1942.exe" -ArgumentList $args -WorkingDirectory $GameRoot -PassThru
  } else {
    $proc = Start-Process -FilePath "$GameRoot\BF1942.exe" -WorkingDirectory $GameRoot -PassThru
  }

  # 5. If Borderless Fullscreen selected, spawn persistent watcher for the entire game session!
  if ($cfg.DisplayMode -eq "Borderless Fullscreen") {
    Start-Process -FilePath "powershell.exe" -WindowStyle Hidden -ArgumentList @(
      "-NoProfile", "-ExecutionPolicy", "Bypass",
      "-File", "$GameRoot\BF1942DC_Launcher.ps1",
      "-WatchPid", "$($proc.Id)"
    )
    # Also apply immediately once the main window opens so first frame is already fullscreen
    for ($i = 0; $i -lt 30; $i++) {
      Start-Sleep -Milliseconds 150
      if ($proc.HasExited) { break }
      if ([Win32Borderless]::EnsureAllForPids(@([int]$proc.Id)) -gt 0) {
        break
      }
    }
  }
  return $proc
}

if ($NoGui -or $AutoLaunch) {
  $p = Apply-SettingsAndLaunch $prefs
  Write-Host "Launched PID=$($p.Id) Mode=$($prefs.DisplayMode) Res=$($prefs.Resolution) Mod=$($prefs.Mod) BodiesStay=$($prefs.BodiesStay)"
  exit 0
}

# ---------- Dark Military Preference GUI ----------
[System.Windows.Forms.Application]::EnableVisualStyles()
$form = New-Object System.Windows.Forms.Form
$form.Text = "BF1942: Desert Combat — Launcher"
$form.Size = New-Object System.Drawing.Size(470, 465)
$form.StartPosition = "CenterScreen"
$form.FormBorderStyle = "FixedDialog"
$form.MaximizeBox = $false
$form.TopMost = $true
$form.BackColor = [System.Drawing.Color]::FromArgb(24, 22, 18)
$form.ForeColor = [System.Drawing.Color]::FromArgb(238, 226, 200)
$form.Font = New-Object System.Drawing.Font("Segoe UI", 9.5)

$hdr = New-Object System.Windows.Forms.Label
$hdr.Text = "BF1942: DESERT COMBAT LAUNCHER"
$hdr.Font = New-Object System.Drawing.Font("Segoe UI", 13, [System.Drawing.FontStyle]::Bold)
$hdr.ForeColor = [System.Drawing.Color]::FromArgb(230, 178, 76)
$hdr.Location = New-Object System.Drawing.Point(20, 16)
$hdr.AutoSize = $true
$form.Controls.Add($hdr)

$sub = New-Object System.Windows.Forms.Label
$sub.Text = "DXVK Vulkan  |  Persistent Borderless Fullscreen & Zero-Crash ESC"
$sub.ForeColor = [System.Drawing.Color]::FromArgb(165, 155, 135)
$sub.Location = New-Object System.Drawing.Point(21, 44)
$sub.AutoSize = $true
$form.Controls.Add($sub)

function Add-Row($y, $labelText, $items, $selected) {
  $lbl = New-Object System.Windows.Forms.Label
  $lbl.Text = $labelText
  $lbl.Location = New-Object System.Drawing.Point(22, ($y + 4))
  $lbl.Size = New-Object System.Drawing.Size(135, 22)
  $form.Controls.Add($lbl)

  $cb = New-Object System.Windows.Forms.ComboBox
  $cb.DropDownStyle = "DropDownList"
  $cb.Location = New-Object System.Drawing.Point(162, $y)
  $cb.Size = New-Object System.Drawing.Size(272, 26)
  $cb.BackColor = [System.Drawing.Color]::FromArgb(38, 35, 29)
  $cb.ForeColor = [System.Drawing.Color]::FromArgb(242, 232, 210)
  foreach ($it in $items) { [void]$cb.Items.Add($it) }
  $idx = $cb.Items.IndexOf($selected)
  $cb.SelectedIndex = if ($idx -ge 0) { $idx } else { 0 }
  $form.Controls.Add($cb)
  return $cb
}

$cbMod   = Add-Row 82  "Mod Version:"   @("DC_Final", "DesertCombat", "Vanilla BF1942") $prefs.Mod
$cbMode  = Add-Row 122 "Display Mode:"  @("Borderless Fullscreen", "Windowed") $prefs.DisplayMode
$cbRes   = Add-Row 162 "Resolution:"    @("1920x1080", "2560x1440", "1600x900", "1400x1050", "1280x960") $prefs.Resolution
$cbFov   = Add-Row 202 "Field of View:" @("1.00", "1.15", "1.25") $prefs.Fov
$cbQual  = Add-Row 242 "Graphics:"      @("High", "Medium") $prefs.Quality
$cbStart = Add-Row 282 "Start Mode:"    @("Quick Start (Skip Intro)", "Normal Start (With Intro Cutscene)") $prefs.StartMode

$chkBodies = New-Object System.Windows.Forms.CheckBox
$chkBodies.Text = "Bodies Stay Mod (Fallen soldiers stay on battlefield)"
$chkBodies.Checked = [bool]$prefs.BodiesStay
$chkBodies.Location = New-Object System.Drawing.Point(22, 328)
$chkBodies.Size = New-Object System.Drawing.Size(410, 24)
$chkBodies.ForeColor = [System.Drawing.Color]::FromArgb(225, 210, 175)
$form.Controls.Add($chkBodies)

$tip = New-Object System.Windows.Forms.Label
$tip.Text = "Tip: Press Enter in-game to open Spawn Screen (pick Kit + Flag -> Enter)."
$tip.ForeColor = [System.Drawing.Color]::FromArgb(145, 138, 122)
$tip.Font = New-Object System.Drawing.Font("Segoe UI", 8.5)
$tip.Location = New-Object System.Drawing.Point(22, 356)
$tip.AutoSize = $true
$form.Controls.Add($tip)

$btnPlay = New-Object System.Windows.Forms.Button
$btnPlay.Text = "SAVE && PLAY"
$btnPlay.Font = New-Object System.Drawing.Font("Segoe UI", 10.5, [System.Drawing.FontStyle]::Bold)
$btnPlay.BackColor = [System.Drawing.Color]::FromArgb(72, 132, 62)
$btnPlay.ForeColor = [System.Drawing.Color]::White
$btnPlay.FlatStyle = "Flat"
$btnPlay.Location = New-Object System.Drawing.Point(162, 384)
$btnPlay.Size = New-Object System.Drawing.Size(170, 36)
$form.Controls.Add($btnPlay)

$btnExit = New-Object System.Windows.Forms.Button
$btnExit.Text = "Close"
$btnExit.BackColor = [System.Drawing.Color]::FromArgb(58, 52, 44)
$btnExit.ForeColor = [System.Drawing.Color]::White
$btnExit.FlatStyle = "Flat"
$btnExit.Location = New-Object System.Drawing.Point(342, 384)
$btnExit.Size = New-Object System.Drawing.Size(92, 36)
$btnExit.Add_Click({ $form.Close() })
$form.Controls.Add($btnExit)

$btnPlay.Add_Click({
  $cfg = @{
    Mod         = $cbMod.SelectedItem.ToString()
    DisplayMode = $cbMode.SelectedItem.ToString()
    Resolution  = $cbRes.SelectedItem.ToString()
    Fov         = $cbFov.SelectedItem.ToString()
    Quality     = $cbQual.SelectedItem.ToString()
    StartMode   = $cbStart.SelectedItem.ToString()
    BodiesStay  = $chkBodies.Checked
  }
  $form.Hide()
  Apply-SettingsAndLaunch $cfg | Out-Null
  $form.Close()
})

$form.Add_Shown({ $form.Activate() })
[void]$form.ShowDialog()
