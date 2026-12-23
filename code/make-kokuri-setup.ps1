# Fabrique dist\Kokuri-Setup.exe (IExpress, intégré à Windows) : Python officiel + scripts, installation sans droits admin.
# Réutilise ..\pointage\make-portable.py. L'identifiant interne reste "Pointage" (démarrage automatique).
$ErrorActionPreference = "Stop"
$p = Join-Path $PSScriptRoot "..\pointage"
& "$p\.venv\Scripts\python.exe" "$p\make-portable.py" $PSScriptRoot Pointage Kokuri
if ($LASTEXITCODE) { throw "make-portable a échoué" }
$work = Join-Path $env:TEMP "kokuri-setup"
New-Item -ItemType Directory -Force $work, "$PSScriptRoot\dist" | Out-Null
Copy-Item "$p\portable\Pointage-Portable.zip" "$work\kokuri.zip" -Force
@'
$ErrorActionPreference = "Stop"
$x = Join-Path $env:TEMP ("kokuri" + [guid]::NewGuid().ToString("N"))
Expand-Archive "$PSScriptRoot\kokuri.zip" $x
& "$x\install.ps1"
Remove-Item $x -Recurse -Force -ErrorAction SilentlyContinue
'@ | Set-Content "$work\setup.ps1" -Encoding ASCII
$out = "$PSScriptRoot\dist\Kokuri-Setup.exe"
Remove-Item $out -ErrorAction SilentlyContinue
@"
[Version]
Class=IEXPRESS
SEDVersion=3
[Options]
PackagePurpose=InstallApp
ShowInstallProgramWindow=1
HideExtractAnimation=0
UseLongFileName=1
InsideCompressed=0
CAB_FixedSize=0
CAB_ResvCodeSigning=0
RebootMode=N
InstallPrompt=
DisplayLicense=
FinishMessage=Kokuri est installe.
TargetName=$out
FriendlyName=Installation de Kokuri
AppLaunched=powershell.exe -NoProfile -ExecutionPolicy Bypass -File setup.ps1
PostInstallCmd=<None>
AdminQuietInstCmd=
UserQuietInstCmd=
SourceFiles=SourceFiles
[Strings]
FILE0="kokuri.zip"
FILE1="setup.ps1"
[SourceFiles]
SourceFiles0=$work\
[SourceFiles0]
%FILE0%=
%FILE1%=
"@ | Set-Content "$work\kokuri.sed" -Encoding ASCII
Start-Process iexpress.exe -ArgumentList "/N","/Q","$work\kokuri.sed" -Wait
if (Test-Path $out) { "OK : $out ({0:N1} Mo)" -f ((Get-Item $out).Length / 1MB) } else { throw "IExpress a échoué" }
