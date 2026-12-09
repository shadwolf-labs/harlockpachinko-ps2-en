# Apply an .xdelta with the real Delta Patcher GUI (driven by UI automation) to a COPY of a disc image,
# then compare the result with the expected translated disc.
#   powershell -File tools\deltapatcher_test.ps1 -Source <image.bin> -Patch <file.xdelta> -Expected <target.bin> -Work <dir>
param([string]$Source, [string]$Patch, [string]$Expected, [string]$Work,
      [string]$Exe = "DeltaPatcher.exe")
Add-Type -AssemblyName UIAutomationClient, UIAutomationTypes
Add-Type @"
using System; using System.Runtime.InteropServices; using System.Text;
public class W {
  [DllImport("user32.dll", CharSet=CharSet.Unicode)] public static extern IntPtr SendMessage(IntPtr h, int m, IntPtr w, string l);
  [DllImport("user32.dll")] public static extern IntPtr SendMessage(IntPtr h, int m, IntPtr w, IntPtr l);
  [DllImport("user32.dll")] public static extern bool PostMessage(IntPtr h, int m, IntPtr w, IntPtr l);
}
"@
New-Item -ItemType Directory -Force $Work | Out-Null
$copy = Join-Path $Work ([IO.Path]::GetFileName($Source))
Copy-Item $Source $copy -Force
(Get-Item $copy).IsReadOnly = $false   # a read-only copy makes Delta Patcher write "<name>PATCHED.bin" instead
$p = Start-Process $Exe -PassThru
Start-Sleep -Seconds 4
$root = [System.Windows.Automation.AutomationElement]::RootElement
$pc = New-Object System.Windows.Automation.PropertyCondition([System.Windows.Automation.AutomationElement]::ProcessIdProperty, $p.Id)
# wait until the window and its controls exist (slow to appear when the computer is busy)
for ($i = 0; $i -lt 60; $i++) {
  $win = $root.FindFirst([System.Windows.Automation.TreeScope]::Children, $pc)
  if ($win) {
    $all = $win.FindAll([System.Windows.Automation.TreeScope]::Descendants, [System.Windows.Automation.Condition]::TrueCondition)
    $edits = @($all | Where-Object { $_.Current.ClassName -eq "Edit" })
    $apply = $all | Where-Object { $_.Current.Name -eq "Apply patch" } | Select-Object -First 1
    if ($edits.Count -ge 2 -and $apply) { break }
  }
  Start-Sleep -Seconds 1
}
if (-not $apply) { "Delta Patcher window not found"; Stop-Process -Id $p.Id -Force; exit 1 }
[W]::SendMessage([IntPtr]$edits[0].Current.NativeWindowHandle, 0x000C, [IntPtr]::Zero, $copy) | Out-Null    # WM_SETTEXT
[W]::SendMessage([IntPtr]$edits[1].Current.NativeWindowHandle, 0x000C, [IntPtr]::Zero, $Patch) | Out-Null
Start-Sleep -Seconds 1
[W]::PostMessage([IntPtr]$apply.Current.NativeWindowHandle, 0x00F5, [IntPtr]::Zero, [IntPtr]::Zero) | Out-Null  # BM_CLICK
# wait for the result dialog (another top-level window of the process)
$msg = $null
for ($i = 0; $i -lt 900 -and -not $msg; $i++) {
  Start-Sleep -Seconds 1
  if ($p.HasExited) { $msg = "(Delta Patcher was closed before its result could be read)"; break }
  $wins = $root.FindAll([System.Windows.Automation.TreeScope]::Children, $pc)
  foreach ($w in $wins) {
    if ($w.Current.Name -ne "Delta Patcher" -or $wins.Count -gt 1) {
      $texts = $w.FindAll([System.Windows.Automation.TreeScope]::Descendants, [System.Windows.Automation.Condition]::TrueCondition) |
               Where-Object { $_.Current.ControlType.ProgrammaticName -eq "ControlType.Text" } | ForEach-Object { $_.Current.Name }
      if ($texts) { $msg = ($w.Current.Name + ": " + ($texts -join " ")) }
    }
  }
}
"Delta Patcher says: $msg"
if (-not $p.HasExited) { Stop-Process -Id $p.Id -Force }
$h1 = (Get-FileHash $copy -Algorithm MD5).Hash
$h2 = (Get-FileHash $Expected -Algorithm MD5).Hash
"patched md5  $h1"
"expected md5 $h2"
if ($h1 -eq $h2) { "RESULT: identical" } else { "RESULT: DIFFERENT" }
