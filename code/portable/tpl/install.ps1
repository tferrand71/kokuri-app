<# Installation utilisateur de @TITLE@ (sans exe, sans droits admin) : Python embarque + code source.
   Lancer : install.bat   (ou clic droit sur install.ps1 > Executer avec PowerShell)   [-NoLaunch] #>
param([switch]$NoLaunch)
$ErrorActionPreference = "Stop"
$App = "@ID@"; $Title = "@TITLE@"
$Dest = Join-Path $env:LOCALAPPDATA "Programs\$App"
$Pay = Join-Path $PSScriptRoot "payload"
if (-not (Test-Path (Join-Path $Pay "python\pythonw.exe"))) { throw "Dossier payload introuvable : dezippez tout le paquet avant d'installer." }

# 1) Arreter une instance en cours (ancienne version exe ou version Python) puis copier
Get-Process -Name $App -ErrorAction SilentlyContinue | Stop-Process -Force
Get-CimInstance Win32_Process -Filter "Name='pythonw.exe'" | Where-Object { $_.ExecutablePath -like "$Dest\*" } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force }
Start-Sleep -Milliseconds 600
foreach ($d in "python", "site", "app") { Remove-Item (Join-Path $Dest $d) -Recurse -Force -ErrorAction SilentlyContinue }
Remove-Item (Join-Path $Dest "$App.exe") -ErrorAction SilentlyContinue
New-Item -ItemType Directory -Force -Path $Dest | Out-Null
foreach ($d in "python", "site", "app") { Copy-Item (Join-Path $Pay $d) $Dest -Recurse -Force }
Copy-Item (Join-Path $PSScriptRoot "uninstall.ps1") $Dest -Force
$Pyw = Join-Path $Dest "python\pythonw.exe"; $Script = Join-Path $Dest "app\pointage.py"
$Cmd = "`"$Pyw`" `"$Script`""; $Ico = Join-Path $Dest "app\pointage.ico"

# 2) Raccourcis menu Demarrer
$wsh = New-Object -ComObject WScript.Shell
function New-Lnk($path, $target, $arguments, $desc) {
    $s = $wsh.CreateShortcut($path); $s.TargetPath = $target; $s.Arguments = $arguments
    $s.WorkingDirectory = Join-Path $Dest "app"; $s.Description = $desc; $s.IconLocation = "$Ico,0"; $s.Save()
}
$sm = Join-Path $env:APPDATA "Microsoft\Windows\Start Menu\Programs"
New-Item -ItemType Directory -Force -Path $sm | Out-Null
New-Lnk (Join-Path $sm "$Title.lnk") $Pyw "`"$Script`"" "$Title - pointage automatique"
New-Lnk (Join-Path $sm "Desinstaller $Title.lnk") "powershell.exe" `
    "-NoProfile -ExecutionPolicy Bypass -File `"$Dest\uninstall.ps1`"" "Desinstaller $Title"

# 3) Demarrage auto (HKCU\Run) + entree de desinstallation
Set-ItemProperty -Path "HKCU:\Software\Microsoft\Windows\CurrentVersion\Run" -Name $App -Value $Cmd
$k = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\$App"
New-Item -Path $k -Force | Out-Null
$v = @{ DisplayName = $Title; DisplayVersion = "3.0"; InstallLocation = $Dest; DisplayIcon = $Ico
        UninstallString = "powershell.exe -NoProfile -ExecutionPolicy Bypass -File `"$Dest\uninstall.ps1`"" }
foreach ($n in $v.Keys) { Set-ItemProperty -Path $k -Name $n -Value $v[$n] }
Set-ItemProperty -Path $k -Name NoModify -Value 1 -Type DWord; Set-ItemProperty -Path $k -Name NoRepair -Value 1 -Type DWord

Write-Host "$Title installe dans $Dest (demarrage auto active)."
if (-not $NoLaunch) { Start-Process $Pyw -ArgumentList "`"$Script`"" -WorkingDirectory (Join-Path $Dest "app") }
