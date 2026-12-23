<# Desinstallation de @TITLE@ (aucun droit admin). Options : -DeleteData (supprime aussi %APPDATA%\@TITLE@) / -KeepData #>
param([switch]$DeleteData, [switch]$KeepData)
$ErrorActionPreference = "SilentlyContinue"
$App = "@ID@"; $Title = "@TITLE@"
$Dest = Join-Path $env:LOCALAPPDATA "Programs\$App"; $Data = Join-Path $env:APPDATA "@TITLE@"
Set-Location $env:TEMP
Get-Process -Name $App | Stop-Process -Force
Get-CimInstance Win32_Process -Filter "Name='pythonw.exe'" | Where-Object { $_.ExecutablePath -like "$Dest\*" } |
    ForEach-Object { Stop-Process -Id $_.ProcessId -Force }
Start-Sleep -Milliseconds 600
Remove-ItemProperty -Path "HKCU:\Software\Microsoft\Windows\CurrentVersion\Run" -Name $App
Remove-Item "HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\$App" -Recurse
$sm = Join-Path $env:APPDATA "Microsoft\Windows\Start Menu\Programs"
Remove-Item (Join-Path $sm "$Title.lnk"); Remove-Item (Join-Path $sm "Desinstaller $Title.lnk")
if (-not $DeleteData -and -not $KeepData -and (Test-Path $Data)) {
    $r = Read-Host "Supprimer aussi vos donnees de pointage ($Data) ? [o/N]"
    if ($r -match '^(o|y)') { $DeleteData = $true }
}
if ($DeleteData) { Remove-Item $Data -Recurse -Force }
Remove-Item $Dest -Recurse -Force
if (Test-Path $Dest) { Start-Process cmd.exe -ArgumentList "/c ping -n 3 127.0.0.1 >nul & rmdir /s /q `"$Dest`"" -WindowStyle Hidden }
Write-Host "$Title desinstalle."
if ($DeleteData) { Write-Host "Donnees supprimees." } elseif (Test-Path $Data) { Write-Host "Donnees conservees : $Data" }
Start-Sleep -Seconds 2
