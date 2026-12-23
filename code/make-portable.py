# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 l'auteur de Kokuri. Logiciel libre, sans garantie : voir LICENSE.
"""make-portable.py - Paquet autonome SANS exe : Python embarqué (signé PSF) + libs + code source + install.ps1.
    python make-portable.py <dossier_source> <AppId> <Titre>   ->  portable/<AppId>-Portable.zip
Nécessite portable/dl/embed.zip (python-3.12.x-embed-amd64.zip) et le venv du projet source pour les libs."""
import py_compile, shutil, sys, tempfile, zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
src, app_id, title = Path(sys.argv[1]).resolve(), sys.argv[2], sys.argv[3]
site = HERE / ".venv" / "Lib" / "site-packages"
stage = Path(tempfile.gettempdir()) / f"{app_id}-Portable"      # hors de Documents : la synchro le renommait en plein travail
shutil.rmtree(stage, ignore_errors=True)
pay = stage / "payload"

with zipfile.ZipFile(HERE / "portable" / "dl" / "embed.zip") as z:
    z.extractall(pay / "python")
(pay / "python" / "python312._pth").write_text(
    "python312.zip\n.\n..\\app\n..\\site\n..\\site\\win32\n..\\site\\win32\\lib\n", encoding="ascii")

ign = shutil.ignore_patterns("__pycache__", "*.pyc", "tests", "test")
for name in ("PIL", "pystray", "six.py", "pythoncom.py", "win32", "win32com", "win32comext"):
    s, d = site / name, pay / "site" / name
    shutil.copytree(s, d, ignore=ign) if s.is_dir() else (d.parent.mkdir(parents=True, exist_ok=True), shutil.copy2(s, d))
for dll in (site / "pywin32_system32").glob("*.dll"):           # chargées depuis le dossier de python.exe
    shutil.copy2(dll, pay / "python")

app = pay / "app"
app.mkdir(parents=True)
for f in src.glob("pointage*.py"):
    shutil.copy2(f, app)

# Ne livrer que le bytecode : chaque pointage*.py devient un .pyc "sourceless" (importable tel quel
# depuis app/) et le .py source est retiré du paquet. Freine la lecture, un décompilateur en
# reconstitue une partie ; ponytail: protège le code livré, pas le dépôt privé.
for f in list(app.glob("pointage*.py")):
    # dfile : pas de chemin du PC de fabrication dans le .pyc ; optimize=2 : pas de docstrings
    py_compile.compile(str(f), cfile=str(f.with_suffix(".pyc")), dfile=f.name, doraise=True, optimize=2)
    f.unlink()
for d in ("web", "img"):
    if (src / d).is_dir():
        shutil.copytree(src / d, app / d)
if (src / "pointage_ui.py").exists():          # fenêtre Tkinter (Tempo) : absente du Python embarqué
    base = Path(sys.base_prefix)
    shutil.copytree(base / "Lib" / "tkinter", pay / "site" / "tkinter", ignore=ign)
    for f in ("_tkinter.pyd", "tcl86t.dll", "tk86t.dll", "zlib1.dll"):
        shutil.copy2(base / "DLLs" / f, pay / "python")
    for d in ("tcl8.6", "tk8.6"):
        shutil.copytree(base / "tcl" / d, pay / "python" / "tcl" / d, ignore=shutil.ignore_patterns("tzdata", "demos"))
shutil.copy2(src / "pointage.ico", app)
if (src / "CONDITIONS.txt").exists():
    pdf = src / "CONDITIONS.pdf"                # Kokuri livre le PDF, ShadowTick le texte
    shutil.copy2(pdf if pdf.exists() else src / "CONDITIONS.txt", app)
    lic = pay / "licences"                      # exigées par les licences des composants redistribués
    for info in site.glob("*.dist-info"):
        name = info.name.split("-")[0]
        if name.lower() in ("pillow", "pystray", "pywin32", "six"):
            for f in info.rglob("*"):
                if f.is_file() and any(w in f.name.lower() for w in ("license", "copying")):
                    out = lic / name / f.relative_to(info)
                    out.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(f, out)
    shutil.copy2(Path(sys.base_prefix) / "LICENSE.txt", lic / "Python-LICENSE.txt")
    shutil.copy2(Path(sys.base_prefix) / "tcl" / "tk8.6" / "license.terms", lic / "TclTk-license.txt")

fill = lambda t: t.replace("@ID@", app_id).replace("@TITLE@", title)
for name in ("install.ps1", "uninstall.ps1", "install.bat"):
    (stage / name).write_text(fill((HERE / "portable" / "tpl" / name).read_text(encoding="utf-8")),
                              encoding="utf-8-sig" if name.endswith("ps1") else "ascii")

out = HERE / "portable" / f"{app_id}-Portable.zip"
out.unlink(missing_ok=True)
shutil.make_archive(str(out.with_suffix("")), "zip", stage)
print(f"OK {out} ({out.stat().st_size / 1e6:.1f} Mo)")
