# Fabrique dist\Kokuri.msi (WiX 3, dossier Documents\wix314). Lancer make-kokuri-setup.ps1 avant (il prépare le contenu).
$ErrorActionPreference = "Stop"
$wix = Join-Path $PSScriptRoot "..\wix314\bin"
Set-Location $PSScriptRoot
& "$PSScriptRoot\..\pointage\.venv\Scripts\python.exe" -B make-msi-ui.py          # images de la fenêtre d'installation
if ($LASTEXITCODE) { throw "make-msi-ui a échoué" }
$pay = (Resolve-Path "$env:TEMP\Pointage-Portable\payload").ProviderPath
# GPL-3.0 : la licence et le code source accompagnent le logiciel.
Copy-Item LICENSE.pdf "$pay\licences\Kokuri-GPL-3.0.pdf"
foreach ($f in (git -c core.quotepath=off ls-files -co --exclude-standard)) {
    if ($f -match '^(docs/|README\.md|\.git)' -or -not (Test-Path $f)) { continue }
    $to = Join-Path "$pay\sources" $f
    New-Item -ItemType Directory -Force (Split-Path $to) | Out-Null
    Copy-Item $f $to
}
$head = "# SPDX-License-Identifier: GPL-3.0-only`n# Copyright (C) 2026 l'auteur de Kokuri. Logiciel libre, sans garantie : voir LICENSE.`n"
[IO.File]::WriteAllText("$pay\sources\make-portable.py", $head + [IO.File]::ReadAllText((Resolve-Path ..\pointage\make-portable.py).ProviderPath))
Set-Location (Join-Path $PSScriptRoot "msi")
Get-ChildItem $pay -Recurse -Directory -Filter __pycache__ | Remove-Item -Recurse -Force
& "$wix\heat.exe" dir $pay -nologo -cg Files -dr INSTALLDIR -srd -sreg -ag -var var.Payload -out files.wxs
if ($LASTEXITCODE) { throw "heat a échoué" }
& "$wix\candle.exe" -nologo -arch x64 "-dPayload=$pay" kokuri.wxs ui.wxs files.wxs
if ($LASTEXITCODE) { throw "candle a échoué" }
# ICE38/64/91 : règles "installation par utilisateur" incompatibles avec la collecte automatique des fichiers.
& "$wix\light.exe" -nologo -spdb -sice:ICE38 -sice:ICE64 -sice:ICE91 -ext WixUIExtension -cultures:fr-fr kokuri.wixobj ui.wixobj files.wixobj -out ..\dist\Kokuri.msi
if ($LASTEXITCODE) { throw "light a échoué" }
