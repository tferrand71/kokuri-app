<#
 Desinstallation utilisateur de Pointage (aucun droit admin).
 Option : -DeleteData (supprime aussi %APPDATA%\Kokuri) / -KeepData (conserve, sans question)
#>
param([switch]$DeleteData, [switch]$KeepData)
$ErrorActionPreference = "SilentlyContinue"
$App = "Pointage"
$Dest = Join-Path $env:LOCALAPPDATA "Programs\$App"
$Data = Join-Path $env:APPDATA "Kokuri"
Set-Location $env:TEMP

Get-Process -Name $App | Stop-Process -Force
Start-Sleep -Milliseconds 600

Remove-ItemProperty -Path "HKCU:\Software\Microsoft\Windows\CurrentVersion\Run" -Name $App
Remove-Item (Join-Path ([Environment]::GetFolderPath("Startup")) "$App.lnk")
$sm = Join-Path $env:APPDATA "Microsoft\Windows\Start Menu\Programs"
foreach ($n in "Kokuri", "Tempo", "Pointage", "Pointage Perso") { Remove-Item (Join-Path $sm "$n.lnk"); Remove-Item (Join-Path $sm "Desinstaller $n.lnk") }
Remove-Item "HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\$App" -Recurse

if (-not $DeleteData -and -not $KeepData -and (Test-Path $Data)) {
    $r = Read-Host "Supprimer aussi vos donnees de pointage ($Data) ? [o/N]"
    if ($r -match '^(o|y)') { $DeleteData = $true }
}
if ($DeleteData) { Remove-Item $Data -Recurse -Force }

Remove-Item $Dest -Recurse -Force
if (Test-Path $Dest) {   # fichier encore verrouille : suppression differee
    Start-Process cmd.exe -ArgumentList "/c ping -n 3 127.0.0.1 >nul & rmdir /s /q `"$Dest`"" -WindowStyle Hidden
}
Write-Host "Kokuri desinstalle."
if ($DeleteData) { Write-Host "Donnees supprimees." } elseif (Test-Path $Data) { Write-Host "Donnees conservees : $Data" }
Start-Sleep -Seconds 2
