param([string]$Phase="dump", [string]$FilePath="", [string]$EngineName="Windows OCR Arabic")
Add-Type -AssemblyName UIAutomationClient
Add-Type -AssemblyName UIAutomationTypes
$appDir = Join-Path $PSScriptRoot "v101-test\app"
$exe = Join-Path $appDir "Moss.Native.exe"
$out = Join-Path $PSScriptRoot "v101-test\dump-$Phase.txt"

function Dump-Tree($root, $path, $depth) {
  $lines = @()
  $cond = New-Object System.Windows.Automation.PropertyCondition([System.Windows.Automation.AutomationElement]::ControlTypeProperty, [System.Windows.Automation.ControlType]::Button)
  # generic recursive walk limited
  $queue = New-Object System.Collections.Generic.Queue[object]
  $queue.Enqueue(@($root,0))
  while ($queue.Count -gt 0) {
    $item = $queue.Dequeue(); $el = $item[0]; $d = $item[1]
    if ($d -gt 14) { continue }
    $name = $el.Current.Name
    $ct = $el.Current.ControlType.ProgrammaticName -replace 'ControlType\.',''
    $aid = $el.Current.AutomationId
    $en = $el.Current.IsEnabled
    $lines += ("  "*$d + "$ct Name='$name' Id='$aid' Enabled=$en")
    $walker = [System.Windows.Automation.TreeWalker]::RawViewWalker
    $child = $walker.GetFirstChild($el)
    while ($child) { $queue.Enqueue(@($child, $d+1)); $child = $walker.GetNextSibling($child) }
    if ($lines.Count -gt 600) { break }
  }
  $lines | Out-File -FilePath $path -Encoding utf8
  return $lines
}

function Find-Button($root, $matchText) {
  $cond = New-Object System.Windows.Automation.PropertyCondition([System.Windows.Automation.AutomationElement]::ControlTypeProperty, [System.Windows.Automation.ControlType]::Button)
  $els = $root.FindAll([System.Windows.Automation.TreeScope]::Descendants, $cond)
  foreach ($el in $els) { if ($el.Current.Name -like "*$matchText*") { return $el } }
  return $null
}
function Invoke-El($el) {
  $pat = $el.GetCurrentPattern([System.Windows.Automation.InvokePattern]::Pattern)
  $pat.Invoke()
}

$p = Start-Process -FilePath $exe -WorkingDirectory $appDir -PassThru
Start-Sleep -Seconds 10
$p.Refresh()
"PID=$($p.Id) title=$($p.MainWindowTitle) responding=$($p.Responding)" | Tee-Object -FilePath $out
if ($p.HasExited) { "EXITED code=$($p.ExitCode)" | Tee-Object -Append -FilePath $out; exit 1 }
$root = [System.Windows.Automation.AutomationElement]::FromHandle($p.MainWindowHandle)
Dump-Tree $root "$out.main.txt" 0 | Out-Null
"--- dumped main tree to $out"

function Get-DFS($root) {
  $list = New-Object System.Collections.Generic.List[object]
  $stack = New-Object System.Collections.Generic.Stack[object]
  $stack.Push($root)
  while ($stack.Count -gt 0) {
    $el = $stack.Pop(); $list.Add($el)
    $kids = @()
    $walker = [System.Windows.Automation.TreeWalker]::RawViewWalker
    $ch = $walker.GetFirstChild($el)
    while ($ch) { $kids += $ch; $ch = $walker.GetNextSibling($ch) }
    for ($i=$kids.Count-1; $i -ge 0; $i--) { $stack.Push($kids[$i]) }
  }
  return $list.ToArray()
}
function Open-MM($root, $proc) {
  $texts = $root.FindAll([System.Windows.Automation.TreeScope]::Descendants, (New-Object System.Windows.Automation.PropertyCondition([System.Windows.Automation.AutomationElement]::ControlTypeProperty, [System.Windows.Automation.ControlType]::Text)))
  $btn = $null
  foreach ($tx in $texts) {
    if ($tx.Current.Name -like "*OCRia*" -or $tx.Current.Name -like "Model:*") {
      $walker = [System.Windows.Automation.TreeWalker]::RawViewWalker; $cur = $tx
      for ($i=0; $i -lt 6 -and $cur; $i++) { $par = $walker.GetParent($cur); if (-not $par) { break }; if ($par.Current.ControlType -eq [System.Windows.Automation.ControlType]::Button) { $btn = $par; break }; $cur = $par }
      break
    }
  }
  Invoke-El $btn
  Start-Sleep -Seconds 12
  $all = [System.Windows.Automation.AutomationElement]::RootElement.FindAll([System.Windows.Automation.TreeScope]::Descendants, (New-Object System.Windows.Automation.PropertyCondition([System.Windows.Automation.AutomationElement]::ControlTypeProperty, [System.Windows.Automation.ControlType]::Window)))
  foreach ($w in $all) { if ($w.Current.ProcessId -eq $proc.Id -and $w -ne $root) { return $w } }
  return $null
}
function Open-FileDialog($root, $proc, $path) {
  $mi = $root.FindFirst([System.Windows.Automation.TreeScope]::Descendants, (New-Object System.Windows.Automation.PropertyCondition([System.Windows.Automation.AutomationElement]::NameProperty, "File")))
  "FileMenu found: $($mi -ne $null) name=$($mi.Current.Name)" | Tee-Object -Append -FilePath $out
  $ec = $mi.GetCurrentPattern([System.Windows.Automation.ExpandCollapsePattern]::Pattern)
  $ec.Expand()
  Start-Sleep -Seconds 2
  $mi2 = $root.FindFirst([System.Windows.Automation.TreeScope]::Descendants, (New-Object System.Windows.Automation.PropertyCondition([System.Windows.Automation.AutomationElement]::NameProperty, "Open File...")))
  if ($mi2) { Invoke-El $mi2 }
  Start-Sleep -Seconds 3
  $all = [System.Windows.Automation.AutomationElement]::RootElement.FindAll([System.Windows.Automation.TreeScope]::Descendants, (New-Object System.Windows.Automation.PropertyCondition([System.Windows.Automation.AutomationElement]::ControlTypeProperty, [System.Windows.Automation.ControlType]::Window)))
  $dlg = $null
  foreach ($w in $all) { if ($w.Current.ClassName -eq '#32770') { $dlg = $w; break } }
  if (-not $dlg) { foreach ($w in $all) { if ($w.Current.ProcessId -eq $proc.Id -and $w -ne $root -and $w.Current.Name) { $dlg = $w; break } } }
  "Dialog: $($dlg.Current.Name) pid=$($dlg.Current.ProcessId) class=$($dlg.Current.ClassName)" | Tee-Object -Append -FilePath $out
  Dump-Tree $dlg "$out.dlg.txt" 0 | Out-Null
  foreach ($w in $all) { "WIN name='$($w.Current.Name)' pid=$($w.Current.ProcessId) class=$($w.Current.ClassName)" | Tee-Object -Append -FilePath $out }
  $dfs = Get-DFS $dlg
  $edit = $null
  foreach ($el in $dfs) { if ($el.Current.ControlType -eq [System.Windows.Automation.ControlType]::Edit -and $el.Current.AutomationId -eq '1148') { $edit = $el; break } }
  if (-not $edit) { foreach ($el in $dfs) { if ($el.Current.ControlType -eq [System.Windows.Automation.ControlType]::Edit) { $edit = $el; break } } }
  "FilenameEdit: $($edit.Current.AutomationId)" | Tee-Object -Append -FilePath $out
  $edit.SetFocus()
  $vp = $edit.GetCurrentPattern([System.Windows.Automation.ValuePattern]::Pattern)
  $vp.SetValue($path)
  Start-Sleep -Seconds 1
  foreach ($el in (Get-DFS $dlg)) { if ($el.Current.ControlType -eq [System.Windows.Automation.ControlType]::Button -and $el.Current.Name -eq 'Open') { Invoke-El $el; break } }
  Start-Sleep -Seconds 6
}
function Set-Engine($root, $name) { Set-Combo2 $root "OcrEngineChoice" $name }
function Set-Combo2($root, $id, $name) {
  $combo = $root.FindFirst([System.Windows.Automation.TreeScope]::Descendants, (New-Object System.Windows.Automation.PropertyCondition([System.Windows.Automation.AutomationElement]::AutomationIdProperty, $id)))
  if (-not $combo) { "Engine combo NOT found" | Tee-Object -Append -FilePath $out; return }
  $ep = $combo.GetCurrentPattern([System.Windows.Automation.ExpandCollapsePattern]::Pattern)
  $ep.Expand(); Start-Sleep -Seconds 2
  $items = $combo.FindAll([System.Windows.Automation.TreeScope]::Descendants, (New-Object System.Windows.Automation.PropertyCondition([System.Windows.Automation.AutomationElement]::ControlTypeProperty, [System.Windows.Automation.ControlType]::ListItem)))
  foreach ($it in $items) { if ($it.Current.Name -eq $name) { $sp = $it.GetCurrentPattern([System.Windows.Automation.SelectionItemPattern]::Pattern); $sp.Select(); "Engine set: $name" | Tee-Object -Append -FilePath $out; break } }
  try { $ep.Collapse() } catch {}
  Start-Sleep -Seconds 2
}
function Dump-Texts($root, $label) {
  $dfs = Get-DFS $root
  $seen = @{}
  foreach ($el in $dfs) {
    $n = $el.Current.Name
    if ($n -and $n.Length -gt 2 -and -not $seen.ContainsKey($n)) { $seen[$n]=1; "TEXT[$label] $n" | Tee-Object -Append -FilePath $out }
  }
}
if ($Phase -eq "pdftext") {
  Open-FileDialog $root $p $FilePath
  Set-Combo2 $root "ExtractionMode" "Current PDF page"
  Set-Engine $root $EngineName
  $ex = $null
  foreach ($tx in (Get-DFS $root)) { if ($tx.Current.Name -eq 'Extract Text') { $walker = [System.Windows.Automation.TreeWalker]::RawViewWalker; $cur = $tx; for ($i=0; $i -lt 6 -and $cur; $i++) { $par = $walker.GetParent($cur); if (-not $par) { break }; if ($par.Current.ControlType -eq [System.Windows.Automation.ControlType]::Button) { $ex = $par; break }; $cur = $par }; break } }
  if (-not $ex) { $ex = Find-Button $root "Extract" }
  "ExtractBtn: $($ex -ne $null)" | Tee-Object -Append -FilePath $out
  if ($ex) { Invoke-El $ex }
  for ($t=0; $t -lt 8; $t++) { Start-Sleep -Seconds 5; Dump-Texts $root "t$($t*5)s" }
  Dump-Tree $root "$out.tree.txt" 0 | Out-Null
}
if ($Phase -eq "paddleverify") {
  $mm = Open-MM $root $p
  "MM: $($mm.Current.Name)" | Tee-Object -Append -FilePath $out
  $dfs = Get-DFS $mm
  $idx = -1
  for ($i=0; $i -lt $dfs.Count; $i++) { if ($dfs[$i].Current.Name -eq 'PaddleOCR PP-OCRv5 Arabic') { $idx = $i; break } }
  "PaddleTextIdx=$idx of $($dfs.Count)" | Tee-Object -Append -FilePath $out
  $vbtn = $null
  for ($i=$idx+1; $i -lt [Math]::Min($idx+40, $dfs.Count); $i++) { if ($dfs[$i].Current.ControlType -eq [System.Windows.Automation.ControlType]::Button -and $dfs[$i].Current.Name -eq 'Verify' -and $dfs[$i].Current.IsEnabled) { $vbtn = $dfs[$i]; break } }
  "VerifyBtn found: $($vbtn -ne $null)" | Tee-Object -Append -FilePath $out
  Invoke-El $vbtn
  $receipt = Join-Path $appDir "data\models\paddle-ppocrv5-ar\moss-verified-paddle.json"
  for ($t=0; $t -lt 30; $t++) { Start-Sleep -Seconds 3; if (Test-Path $receipt) { break } }
  "Receipt exists: $(Test-Path $receipt)" | Tee-Object -Append -FilePath $out
  if (Test-Path $receipt) { Get-Content $receipt | Tee-Object -Append -FilePath $out }
  $dfs2 = Get-DFS $mm
  for ($i=0; $i -lt $dfs2.Count; $i++) { if ($dfs2[$i].Current.Name -like "*PaddleOCR ready*" -or $dfs2[$i].Current.Name -like "*verified*") { "MSG: $($dfs2[$i].Current.Name)" | Tee-Object -Append -FilePath $out } }
  Dump-Tree $mm "$out.mm.txt" 0 | Out-Null
}
if ($Phase -eq "checkpersist") {
  $mm = Open-MM $root $p
  "MM: $($mm.Current.Name)" | Tee-Object -Append -FilePath $out
  Dump-Tree $mm "$out.mm.txt" 0 | Out-Null
  $receipt = Join-Path $appDir "data\models\paddle-ppocrv5-ar\moss-verified-paddle.json"
  "Receipt exists at open: $(Test-Path $receipt)" | Tee-Object -Append -FilePath $out
}
if ($Phase -eq "verify") {
  $texts = $root.FindAll([System.Windows.Automation.TreeScope]::Descendants, (New-Object System.Windows.Automation.PropertyCondition([System.Windows.Automation.AutomationElement]::ControlTypeProperty, [System.Windows.Automation.ControlType]::Text)))
  $btn = $null
  foreach ($tx in $texts) {
    if ($tx.Current.Name -like "*OCRia*" -or $tx.Current.Name -like "Model:*") {
      "StatusText found: '$($tx.Current.Name)'" | Tee-Object -Append -FilePath $out
      $walker = [System.Windows.Automation.TreeWalker]::RawViewWalker
      $cur = $tx
      for ($i=0; $i -lt 6 -and $cur; $i++) {
        $par = $walker.GetParent($cur)
        if (-not $par) { break }
        if ($par.Current.ControlType -eq [System.Windows.Automation.ControlType]::Button) { $btn = $par; break }
        $cur = $par
      }
      break
    }
  }
  if (-not $btn) { $btn = Find-Button $root "Model:" }
  "ModelBtn found: $($btn -ne $null) name=$($btn.Current.Name)" | Tee-Object -Append -FilePath $out
  Invoke-El $btn
  Start-Sleep -Seconds 12
  $all = [System.Windows.Automation.AutomationElement]::RootElement.FindAll([System.Windows.Automation.TreeScope]::Descendants, (New-Object System.Windows.Automation.PropertyCondition([System.Windows.Automation.AutomationElement]::ControlTypeProperty, [System.Windows.Automation.ControlType]::Window)))
  $mm = $null
  foreach ($w in $all) { if ($w.Current.ProcessId -eq $p.Id -and $w -ne $root) { $mm = $w; break } }
  if ($mm) {
    "MM window: $($mm.Current.Name)" | Tee-Object -Append -FilePath $out
    Dump-Tree $mm "$out.mm.txt" 0 | Out-Null
    "--- MM dumped to $out.mm.txt"
  } else { "MM window NOT found" | Tee-Object -Append -FilePath $out }
}
Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue
Start-Sleep -Seconds 2
Get-Process moss-ocr-studio -ErrorAction SilentlyContinue | Where-Object { $_.Path -like "*v101-test*" } | Stop-Process -Force -ErrorAction SilentlyContinue
"done"
