# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 l'auteur de Kokuri. Logiciel libre, sans garantie : voir LICENSE.
"""CONDITIONS.txt -> CONDITIONS.pdf et LICENSE -> LICENSE.pdf, avec Microsoft Edge. À relancer après chaque changement du texte."""
import base64, re, subprocess, tempfile
from html import escape
from pathlib import Path

HERE = Path(__file__).resolve().parent
EDGE = r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe"
title, version, *lines = (HERE / "CONDITIONS.txt").read_text("utf-8-sig").splitlines()
body, in_list = "", False
for line in lines:
    item = line.startswith("- ")
    if item != in_list:
        body += "<ul>" if item else "</ul>"
        in_list = item
    if item:
        body += f"<li>{escape(line[2:])}</li>"
    elif re.match(r"\d+\. ", line):
        body += f"<h2>{escape(line)}</h2>"
    elif line.strip():
        body += f"<p>{escape(line)}</p>"
icon = base64.b64encode((HERE / "img" / "icon.png").read_bytes()).decode()
page = f"""<!DOCTYPE html><html lang="fr"><meta charset="utf-8"><title>{escape(title.capitalize().replace("kokuri", "Kokuri"))}</title><style>
@page{{size:A4;margin:18mm 20mm 20mm;@bottom-center{{content:"Page " counter(page) " / " counter(pages);font:9pt "Segoe UI";color:#666}}}}
body{{font:10.5pt/1.5 "Segoe UI",sans-serif;color:#1b1918;margin:0}}
header{{display:flex;align-items:center;gap:14px;border-bottom:2px solid #d95338;padding-bottom:12px}}
header img{{width:60px}}h1{{font-size:17pt;line-height:1.2;margin:0}}header p{{margin:3px 0 0;color:#555}}
h2{{font-size:11.5pt;color:#b23c24;margin:16px 0 4px;break-after:avoid}}p{{margin:0 0 6px;orphans:3;widows:3}}ul{{margin:0 0 6px;padding-left:20px}}</style>
<header><img src="data:image/png;base64,{icon}" alt=""><div><h1>Conditions d'utilisation et confidentialité</h1><p>Kokuri. {escape(version)}</p></div></header>{body}</html>"""
gpl = f"""<!DOCTYPE html><html lang="en"><meta charset="utf-8"><title>GNU General Public License, version 3</title><style>
@page{{size:A4;margin:16mm 20mm 18mm;@bottom-center{{content:"Page " counter(page) " / " counter(pages);font:9pt "Segoe UI";color:#666}}}}
pre{{font:9.5pt/1.35 Consolas,monospace;white-space:pre-wrap;margin:0;orphans:3;widows:3}}</style><pre>{escape((HERE / "LICENSE").read_text("utf-8"))}</pre></html>"""


def pdf(html: str, name: str) -> None:
    with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as tmp:
        src, out = Path(tmp) / "c.html", Path(tmp) / "c.pdf"
        src.write_text(html, "utf-8")
        subprocess.run([EDGE, "--headless", "--disable-gpu", "--no-pdf-header-footer", f"--user-data-dir={tmp}\\profil",
                        f"--print-to-pdf={out}", src.as_uri()], check=True, capture_output=True, timeout=90)
        (HERE / name).write_bytes(out.read_bytes())
    print("OK", name)


pdf(page, "CONDITIONS.pdf")
pdf(gpl, "LICENSE.pdf")
