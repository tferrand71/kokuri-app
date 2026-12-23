# SPDX-License-Identifier: GPL-3.0-only
# Copyright (C) 2026 l'auteur de Kokuri. Logiciel libre, sans garantie : voir LICENSE.
"""
pointage_excel.py - Export en classeur Excel : une feuille par mois, plus une synthèse pour tout l'historique.

Les heures sont de vraies heures et les totaux des formules. Chaque formule est écrite avec son résultat, pour que le
fichier s'affiche aussi là où rien n'est recalculé (aperçu, mode protégé d'Excel, téléphone).
"""
from __future__ import annotations

import io
from datetime import date, datetime, timedelta
from itertools import groupby

import xlsxwriter

from pointage_api import APP_TITLE, MOIS
from pointage_core import DAY_TYPES, SLOTS, _dt, _worked, fmt_pauses, fmt_signed

INK, MUTED, LINE, SOFT, GOOD, BAD = "#1f2430", "#6b7280", "#d9dde5", "#f3f4f7", "#15803d", "#c81e3a"
TINTS = {"cours": "#ede9fe", "formation": "#d5f5ee", "conge": "#dbeafe", "ferie": "#fef0c7"}
HEAD = ("Date", "Statut", "Arrivée", "Pause", "Reprise", "Départ", "Autres pauses", "Travaillé", "Objectif", "Solde", "Remarques")
WIDTHS = (15, 12, 10, 10, 10, 10, 17, 12, 12, 12, 30)
FIRST, LAST = 1, len(HEAD)              # colonnes B à L ; A sert de marge
DAY = 86400


def _balance(row: int, w: str = "I", t: str = "J") -> str:
    """Solde signé, vide s'il n'y a rien à compter. En texte : Excel n'affiche pas les durées négatives."""
    w, t = f"{w}{row}", f"{t}{row}"
    return f'=IF({w}+{t}=0,"",IF({w}<{t},"-","+")&TEXT(ABS({w}-{t}),"[h]:mm"))'


def _signed(worked: float, target: float) -> str:
    return fmt_signed(worked - target).replace("h", ":") if worked or target else ""


class _Book:
    def __init__(self, st, now: datetime, accent: str, on_accent: str):
        self.st, self.now, self.accent, self.on = st, now, accent, on_accent
        self.out, self.cache = io.BytesIO(), {}
        self.wb = xlsxwriter.Workbook(self.out, {"in_memory": True})
        self.wb.set_properties({"title": "Relevé d'heures", "comments": f"Créé avec {APP_TITLE}"})

    def f(self, **k):
        """Format, créé une seule fois par combinaison."""
        key = tuple(sorted(k.items()))
        if key not in self.cache:
            self.cache[key] = self.wb.add_format({"font_name": "Segoe UI", "font_size": 10, "font_color": INK, "valign": "vcenter", **k})
        return self.cache[key]

    def sheet(self, name: str, title: str, widths, last: int):
        ws = self.wb.add_worksheet(name)
        ws.hide_gridlines(2)
        ws.set_tab_color(self.accent)
        ws.set_column(0, 0, 2)
        for i, w in enumerate(widths):
            ws.set_column(FIRST + i, FIRST + i, w)
        ws.set_row(0, 8)
        ws.set_row(1, 34)
        ws.merge_range(1, FIRST, 1, last, title, self.f(bold=True, font_size=18, bg_color=self.accent, font_color=self.on, indent=1))
        ws.set_row(2, 22)
        ws.set_row(4, 20)
        ws.merge_range(2, FIRST, 2, last, f"Base {float(self.st.cfg['weekly_hours']):g} h par semaine, relevé du {self.now:%d/%m/%Y} à {self.now:%H:%M}",
                       self.f(font_color=MUTED, bg_color=SOFT, indent=1))
        ws.set_landscape()
        ws.set_paper(9)
        ws.set_margins(.4, .4, .5, .6)
        ws.center_horizontally()
        ws.set_footer(f"&L&8{APP_TITLE}&C&8&A&R&8Page &P / &N")
        return ws

    def card(self, ws, c0: int, c1: int, label: str, value, formula: str = "", **k):
        """Chiffre clé : libellé (ligne 5) et valeur (ligne 6)."""
        top, val = self.f(font_size=9, font_color=MUTED, align="center", bg_color=SOFT, top=2, top_color=self.accent), \
            self.f(**{"bold": True, "font_size": 15, "align": "center", "bg_color": SOFT, **k})
        if c1 > c0:
            ws.merge_range(4, c0, 4, c1, label, top)
            ws.merge_range(5, c0, 5, c1, "", val)
        else:
            ws.write_string(4, c0, label, top)
        ws.write_formula(5, c0, formula, val, value) if formula else ws.write(5, c0, value, val)

    def tone(self, ws, where: str, rule: str):
        ws.conditional_format(where, {"type": "formula", "criteria": f"={rule}", "format": self.wb.add_format({"font_color": BAD})})

    def month(self, first: date) -> dict:
        st, now, f = self.st, self.now, self.f
        days, name = st.month_days(first), f"{MOIS[first.month - 1].capitalize()} {first.year}"
        ws = self.sheet(name, name, WIDTHS, LAST)
        head = dict(bold=True, font_size=9, bg_color=self.accent, font_color=self.on)
        ws.set_row(7, 24)
        for i, h in enumerate(HEAD):
            ws.write_string(7, FIRST + i, h, f(**head, align="left" if i in (0, 10) else "center", indent=1 if i in (0, 10) else 0))
        row, subs, total, goal = 8, [], 0, 0
        for week, group in groupby(days, lambda d: d.isocalendar()[1]):
            start, w_sum, t_sum = row + 1, 0, 0
            for d in group:
                w, t = self._day(ws, row, d)
                row, w_sum, t_sum = row + 1, w_sum + w, t_sum + t
            sub = dict(bold=True, bg_color=SOFT, top=1, bottom=1, top_color=LINE, bottom_color=LINE)
            ws.set_row(row, 20)
            ws.merge_range(row, FIRST, row, 7, f"Semaine {week}", f(**sub, font_color=MUTED, indent=1))
            self._sums(ws, row, [f"SUM(I{start}:I{row})", f"SUM(J{start}:J{row})"], w_sum, t_sum, sub)
            subs.append(row + 1)
            row, total, goal = row + 1, total + w_sum, goal + t_sum
        end = dict(bold=True, font_size=12, bg_color=self.accent, font_color=self.on)
        ws.set_row(row, 28)
        ws.merge_range(row, FIRST, row, 7, f"Total {name.lower()}", f(**end, indent=1))
        self._sums(ws, row, ["+".join(f"{c}{r}" for r in subs) for c in "IJ"], total, goal, end)
        n = row + 1
        pr, gain = st.presence(days), st.earnings(days, now)
        off = " · ".join(f"{pr[k]} {many if pr[k] > 1 else one}" for k, one, many in (
            ("conge", "congé", "congés"), ("cours", "cours", "cours"), ("formation", "formation", "formations")) if pr[k])
        self.card(ws, 1, 2, "Heures travaillées", total / DAY, f"=I{n}", num_format="[h]:mm")
        self.card(ws, 3, 4, "Objectif", goal / DAY, f"=J{n}", num_format="[h]:mm")
        self.card(ws, 5, 6, "Solde du mois", _signed(total, goal), f"=K{n}", font_color=GOOD)
        self.card(ws, 7, 8, "Jours au bureau", pr["bureau"])
        self.card(ws, 9, 10, "Jours ailleurs", off or "0", font_size=15 if len(off) < 12 else 10)
        self.card(ws, 11, 11, "Gain brut estimé", round(gain, 2), num_format='#,##0.00 "€"')
        ws.set_row(5, 30)
        self.tone(ws, "F6", f"$I${n}<$J${n}")
        self.tone(ws, f"K9:K{n - 1}", "$I9<$J9")
        ws.freeze_panes(8, 0)
        ws.repeat_rows(7)
        ws.print_area(0, 0, row, LAST)
        ws.set_portrait()
        ws.fit_to_pages(1, 1)
        return {"name": name, "n": n, "worked": total, "target": goal, "days": pr["bureau"], "gain": gain}

    def _sums(self, ws, row: int, formulas: list[str], w: int, t: int, style: dict):
        num = self.f(**style, num_format="[h]:mm;;", align="center")       # rien pour zéro
        for c, x, v in ((8, formulas[0], w), (9, formulas[1], t)):
            ws.write_formula(row, c, "=" + x, num, v / DAY)
        color = {} if "font_color" in style else {"font_color": GOOD}
        ws.write_formula(row, 10, _balance(row + 1), self.f(**style, **color, align="center"), _signed(w, t))
        ws.write_blank(row, 11, None, self.f(**style))

    def _day(self, ws, row: int, d: date) -> tuple[int, int]:
        st, rec = self.st, self.st.get(d)
        counted, holiday, typ = st.counted(d), st.is_holiday(d), rec["type"]
        off = d.weekday() not in st.cfg["work_days"]
        tint = TINTS.get(typ) or (TINTS["ferie"] if holiday else SOFT if off else "")
        base = {"bottom": 1, "bottom_color": LINE, **({"bg_color": tint} if tint else {})}
        cell = lambda **k: self.f(**{**base, "align": "center", **k})
        ws.set_row(row, 19)
        ws.write_datetime(row, 1, datetime(d.year, d.month, d.day), cell(num_format="[$-40C]ddd dd mmm", align="left", indent=1,
                                                                       font_color=MUTED if off or holiday else INK))
        label = DAY_TYPES[typ] if typ != "bureau" or counted else "Férié" if holiday else ""
        ws.write_string(row, 2, label, cell())
        for i, s in enumerate(SLOTS):
            if rec[s]:
                ws.write_number(row, 3 + i, (_dt(d, rec[s]) - _dt(d, "00:00:00")).total_seconds() / DAY, cell(num_format="hh:mm"))
            else:
                ws.write_blank(row, 3 + i, None, cell())
        ws.write_string(row, 7, fmt_pauses(rec["pauses"]), cell(font_size=9))
        notes = st.anomalies(d, self.now)
        ws.write_string(row, 11, ", ".join(notes).capitalize(), cell(align="left", indent=1, font_size=9, font_color="#b45309"))
        if not counted:
            for c in (8, 9, 10):
                ws.write_blank(row, c, None, cell())
            return 0, 0
        worked, target, n = st.day_worked(d, self.now), st.target(d), row + 1
        ws_w = self._formula(d, rec, n, worked)
        fmt = cell(num_format="[h]:mm", bold=True)
        ws.write_formula(row, 8, ws_w, fmt, worked / DAY) if ws_w else ws.write_number(row, 8, worked / DAY, fmt)
        ws.write_number(row, 9, target / DAY, cell(num_format="[h]:mm", font_color=MUTED))
        ws.write_formula(row, 10, _balance(n), cell(font_color=GOOD), _signed(worked, target))
        return worked, target

    @staticmethod
    def _formula(d: date, rec: dict, n: int, worked: int) -> str:
        """Formule du temps travaillé si la journée est complète et sans autre pause, sinon rien (la valeur est écrite)."""
        a, p, r, e = (_dt(d, rec[s]) if rec[s] else None for s in SLOTS)
        if rec["pauses"] or not (a and e) or bool(p) != bool(r) or not a <= (p or a) <= (r or a) <= e or _worked(a, p, r, e) != worked:
            return ""
        return f"=(G{n}-D{n})-(F{n}-E{n})" if p else f"=G{n}-D{n}"

    def summary(self, ws, months: list[dict]):
        f, k = self.f, len(months)
        for i, h in enumerate(("Mois", "Jours au bureau", "Travaillé", "Objectif", "Solde", "Gain brut estimé")):
            ws.write_string(7, 1 + i, h, f(bold=True, font_size=9, bg_color=self.accent, font_color=self.on, align="left" if not i else "center", indent=0 if i else 1))
        ws.set_row(7, 24)
        bal = lambda r: _balance(r, "D", "E")
        for i, m in enumerate(months):
            r, q = 8 + i, "'" + m["name"] + "'"
            cell = lambda **x: f(**{"bottom": 1, "bottom_color": LINE, "align": "center", **x})
            ws.set_row(r, 21)
            ws.write_url(r, 1, f"internal:{q}!B2", cell(align="left", indent=1, underline=1), m["name"])
            ws.write_number(r, 2, m["days"], cell())
            ws.write_formula(r, 3, f"={q}!I{m['n']}", cell(num_format="[h]:mm", bold=True), m["worked"] / DAY)
            ws.write_formula(r, 4, f"={q}!J{m['n']}", cell(num_format="[h]:mm", font_color=MUTED), m["target"] / DAY)
            ws.write_formula(r, 5, bal(r + 1), cell(font_color=GOOD), _signed(m["worked"], m["target"]))
            ws.write_number(r, 6, round(m["gain"], 2), cell(num_format='#,##0.00 "€"'))
        r, tot = 8 + k, {x: sum(m[x] for m in months) for x in ("days", "worked", "target")}
        tot["gain"] = sum(round(m["gain"], 2) for m in months)
        end = dict(bold=True, font_size=12, bg_color=self.accent, font_color=self.on)
        ws.set_row(r, 28)
        ws.write_string(r, 1, "Total", f(**end, indent=1))
        for c, v, nf in ((2, tot["days"], "0"), (3, tot["worked"] / DAY, "[h]:mm"), (4, tot["target"] / DAY, "[h]:mm"), (6, tot["gain"], '#,##0.00 "€"')):
            col = "ABCDEFG"[c]
            ws.write_formula(r, c, f"=SUM({col}9:{col}{r})", f(**end, num_format=nf, align="center"), v)
        ws.write_formula(r, 5, bal(r + 1), f(**end, align="center"), _signed(tot["worked"], tot["target"]))
        live, _ = self.st.balance(self.now)
        self.card(ws, 1, 2, "Heures travaillées", tot["worked"] / DAY, f"=D{r + 1}", num_format="[h]:mm")
        self.card(ws, 3, 4, "Solde cumulé, avec le solde de départ", _signed(live, 0) or "+0:00", font_color=GOOD if live >= 0 else BAD)
        self.card(ws, 5, 6, "Gain brut estimé", tot["gain"], f"=G{r + 1}", num_format='#,##0.00 "€"')
        ws.set_row(5, 30)
        self.tone(ws, f"F9:F{r}", "$D9<$E9")
        ch, q = self.wb.add_chart({"type": "column"}), "=Synthèse!"
        font = {"name": "Segoe UI", "size": 9, "color": MUTED}
        for col, title, color in (("D", "Travaillé", self.accent), ("E", "Objectif", "#c3c8d4")):
            ch.add_series({"name": title, "categories": f"{q}$B$9:$B${r}", "values": f"{q}${col}$9:${col}${r}", "fill": {"color": color}, "gap": 80, "overlap": -5})
        ch.set_title({"name": "Heures par mois", "name_font": {"name": "Segoe UI", "size": 12, "color": INK}})
        ch.set_legend({"position": "bottom", "font": font})
        ch.set_x_axis({"num_font": font, "line": {"color": LINE}})
        ch.set_y_axis({"num_font": font, "num_format": "[h]", "min": 0, "major_gridlines": {"visible": True, "line": {"color": LINE}}, "line": {"none": True}})
        ch.set_chartarea({"border": {"none": True}})
        ch.set_size({"width": 780, "height": 300})
        ws.insert_chart(r + 2, 1, ch, {"description": "Heures travaillées et objectif, mois par mois"})
        ws.fit_to_pages(1, 0)


def export_xlsx(st, month: date | None = None, now: datetime | None = None, accent: str = "#3b82f6", on_accent: str = "#ffffff") -> bytes:
    """Classeur d'un seul mois, ou de tout l'historique avec une synthèse en première feuille."""
    now = now or datetime.now()
    with st.lock:
        firsts = [month] if month else sorted({d.replace(day=1) for d in st.all_days()})
        if not firsts:
            firsts = [now.date().replace(day=1)]
        b = _Book(st, now, accent, on_accent)
        ws = None if month else b.sheet("Synthèse", "Synthèse des heures", (22, 17, 17, 17, 17, 20), 6)
        months = [b.month(m) for m in firsts]
        if ws:
            b.summary(ws, months)
    b.wb.close()
    return b.out.getvalue()
