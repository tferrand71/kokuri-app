# Fabrique dist\Kokuri.msi (WiX 3.14, dossier .outils\wix). Lancer make-kokuri-setup.ps1 avant (il prépare le contenu).
$ErrorActionPreference = "Stop"
$wix = Join-Path $PSScriptRoot ".outils\wix"
if (-not (Test-Path $wix)) { $wix = Join-Path $env:WIX "bin" }          # WiX installé sur la machine (GitHub Actions)
Set-Location $PSScriptRoot
& "$PSScriptRoot\.venv\Scripts\python.exe" -B make-msi-ui.py          # images de la fenêtre d'installation
if ($LASTEXITCODE) { throw "make-msi-ui a échoué" }
$pay = (Resolve-Path "$env:TEMP\Pointage-Portable\payload").ProviderPath
# GPL-3.0 : la licence et le code source accompagnent le logiciel.
Copy-Item LICENSE "$pay\licences\Kokuri-GPL-3.0.txt"
foreach ($f in (git -c core.quotepath=off ls-files -co --exclude-standard)) {
    if ($f -match '^(docs/|README\.md|\.git)' -or -not (Test-Path $f)) { continue }
    $to = Join-Path "$pay\sources" $f
    New-Item -ItemType Directory -Force (Split-Path $to) | Out-Null
    Copy-Item $f $to
}
Set-Location (Join-Path $PSScriptRoot "msi")
Get-ChildItem $pay -Recurse -Directory -Filter __pycache__ | Remove-Item -Recurse -Force
& "$wix\heat.exe" dir $pay -nologo -cg Files -dr INSTALLDIR -srd -sreg -ag -var var.Payload -out files.wxs
if ($LASTEXITCODE) { throw "heat a échoué" }
& "$wix\candle.exe" -nologo -arch x64 "-dPayload=$pay" kokuri.wxs ui.wxs files.wxs
if ($LASTEXITCODE) { throw "candle a échoué" }
# ICE38/64/91 : règles "installation par utilisateur" incompatibles avec la collecte automatique des fichiers.
# ICE20 : écrans du mode "installation administrative" (réseau), que Kokuri ne propose pas.
& "$wix\light.exe" -nologo -spdb -sice:ICE20 -sice:ICE38 -sice:ICE64 -sice:ICE91 -ext WixUIExtension -cultures:fr-fr kokuri.wixobj ui.wixobj files.wixobj -out ..\dist\Kokuri.msi
if ($LASTEXITCODE) { throw "light a échoué" }
