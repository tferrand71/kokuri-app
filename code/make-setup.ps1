# Génère dist\Pointage-Setup.exe (auto-extractible IExpress, intégré à Windows) : Pointage.exe + install.ps1.
# Prérequis : dist\Pointage.exe déjà compilé (build.bat). Aucun droit admin.
$ErrorActionPreference = "Stop"
$d = Join-Path $PSScriptRoot "dist"
$out = Join-Path $d "Pointage-Setup.exe"
Remove-Item $out -ErrorAction SilentlyContinue
$sed = Join-Path $env:TEMP "pointage-setup.sed"
@"
[Version]
Class=IEXPRESS
SEDVersion=3
[Options]
PackagePurpose=InstallApp
ShowInstallProgramWindow=1
HideExtractAnimation=1
UseLongFileName=1
InsideCompressed=0
CAB_FixedSize=0
CAB_ResvCodeSigning=0
RebootMode=N
InstallPrompt=
DisplayLicense=
FinishMessage=Kokuri est installé. Il se lance au démarrage de Windows.
TargetName=$out
FriendlyName=Installation de Kokuri
AppLaunched=powershell.exe -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File install.ps1
PostInstallCmd=<None>
AdminQuietInstCmd=
UserQuietInstCmd=
SourceFiles=SourceFiles
[Strings]
FILE0="Pointage.exe"
FILE1="install.ps1"
FILE2="uninstall.ps1"
[SourceFiles]
SourceFiles0=$d\
[SourceFiles0]
%FILE0%=
%FILE1%=
%FILE2%=
"@ | Set-Content $sed -Encoding ASCII
Start-Process iexpress.exe -ArgumentList "/N","/Q",$sed -Wait
if (Test-Path $out) { "OK : $out ({0:N1} Mo)" -f ((Get-Item $out).Length / 1MB) } else { throw "IExpress a échoué" }
