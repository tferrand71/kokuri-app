<#
 Installation utilisateur de Pointage - AUCUN droit administrateur requis.
   - copie dans %LOCALAPPDATA%\Programs\Pointage
   - raccourci dans le menu Demarrer utilisateur
   - lancement au demarrage de session (HKCU\...\Run, ou dossier shell:startup)
   - entree de desinstallation (HKCU) visible dans Parametres > Applications
 Utilisation : install.bat   (ou)   powershell -ExecutionPolicy Bypass -File install.ps1 [-Autostart Run|Startup|None] [-NoLaunch]
#>
param(
    [ValidateSet("Run","Startup","None")][string]$Autostart = "Run",
    [switch]$NoLaunch
)
$ErrorActionPreference = "Stop"
$App     = "Pointage"
$Version = "1.1"
$Dest    = Join-Path $env:LOCALAPPDATA "Programs\$App"
$StartMenu = Join-Path $env:APPDATA "Microsoft\Windows\Start Menu\Programs"
$StartupDir = [Environment]::GetFolderPath("Startup")        # = shell:startup
$RunKey  = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Run"
$UninstKey = "HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\$App"

# 1) Localiser l'exe (a cote du script, ou dans .\dist)
$Src = Join-Path $PSScriptRoot "$App.exe"
if (-not (Test-Path $Src)) { $Src = Join-Path $PSScriptRoot "dist\$App.exe" }
if (-not (Test-Path $Src)) { throw "$App.exe introuvable. Lancez d'abord build.bat." }

# 2) Arreter une instance en cours puis copier
Get-Process -Name $App -ErrorAction SilentlyContinue | Stop-Process -Force
Start-Sleep -Milliseconds 600
New-Item -ItemType Directory -Force -Path $Dest | Out-Null
Copy-Item $Src (Join-Path $Dest "$App.exe") -Force
foreach ($f in "uninstall.ps1","uninstall.bat") {
    $p = Join-Path $PSScriptRoot $f
    if (Test-Path $p) { Copy-Item $p $Dest -Force }
}
$Exe = Join-Path $Dest "$App.exe"

# 3) Raccourcis
$wsh = New-Object -ComObject WScript.Shell
function New-Lnk($path, $target, $arguments = "", $desc = "") {
    $s = $wsh.CreateShortcut($path)
    $s.TargetPath = $target; $s.Arguments = $arguments
    $s.WorkingDirectory = $Dest; $s.Description = $desc
    $s.IconLocation = "$Exe,0"; $s.Save()
}
New-Item -ItemType Directory -Force -Path $StartMenu | Out-Null
New-Lnk (Join-Path $StartMenu "Kokuri.lnk") $Exe "" "Kokuri - pointage automatique"
New-Lnk (Join-Path $StartMenu "Desinstaller Kokuri.lnk") "powershell.exe" `
    "-NoProfile -ExecutionPolicy Bypass -File `"$Dest\uninstall.ps1`"" "Desinstaller Kokuri"

# 4) Demarrage automatique (un seul mecanisme actif a la fois)
Remove-ItemProperty -Path $RunKey -Name $App -ErrorAction SilentlyContinue
Remove-Item (Join-Path $StartupDir "$App.lnk") -ErrorAction SilentlyContinue
switch ($Autostart) {
    "Run"     { Set-ItemProperty -Path $RunKey -Name $App -Value "`"$Exe`"" }
    "Startup" { New-Lnk (Join-Path $StartupDir "$App.lnk") $Exe "" "Kokuri - pointage automatique" }
}

# 5) Entree de desinstallation utilisateur
New-Item -Path $UninstKey -Force | Out-Null
$size = [int]((Get-Item $Exe).Length / 1KB)
$vals = @{
    DisplayName = "Kokuri"; DisplayVersion = $Version; Publisher = "Kokuri"
    InstallLocation = $Dest; DisplayIcon = $Exe
    UninstallString = "powershell.exe -NoProfile -ExecutionPolicy Bypass -File `"$Dest\uninstall.ps1`""
}
foreach ($k in $vals.Keys) { Set-ItemProperty -Path $UninstKey -Name $k -Value $vals[$k] }
Set-ItemProperty -Path $UninstKey -Name NoModify -Value 1 -Type DWord
Set-ItemProperty -Path $UninstKey -Name NoRepair -Value 1 -Type DWord
Set-ItemProperty -Path $UninstKey -Name EstimatedSize -Value $size -Type DWord

Write-Host "Installe dans $Dest"
Write-Host "Menu Demarrer : Kokuri | Demarrage auto : $Autostart"
if (-not $NoLaunch) { Start-Process $Exe }
