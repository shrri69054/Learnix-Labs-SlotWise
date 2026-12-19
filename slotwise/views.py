"""Timetable grids (HTML) and Excel export."""
import html
import re
from pathlib import Path

import pandas as pd

from .data import Data, Settings

PALETTE = ["#cfe8ff", "#ffe2c2", "#d9f2d0", "#f5d0ef", "#fff3b0", "#d6d4ff", "#ffd0d0", "#c9f1ee",
           "#e8dcc8", "#e0e0e0", "#ffd9ec", "#d4f5b5"]
OTHER = {"class": ("faculty", "room"), "faculty": ("class", "room"), "room": ("class", "faculty")}


def _color(name: str) -> str:
    return PALETTE[sum(map(ord, name)) % len(PALETTE)]


def cells(sched: pd.DataFrame, by: str, who: str) -> dict:
    """{(day, period): (course, other1, other2, is_continuation)} for one class/faculty/room."""
    out = {}
    a, b = OTHER[by]
    for _, r in sched[sched[by] == who].iterrows():
        for k in range(r["length"]):
            out[(r["day"], r["start"] + k)] = (r["course"], r[a], r[b], k > 0)
    return out


def grid_html(sched: pd.DataFrame, by: str, who: str, s: Settings) -> str:
    cell, labels = cells(sched, by, who), s.labels()
    e = html.escape
    h = ["<table style='border-collapse:collapse;width:100%;font-size:13px;color:#1f2328'>",
         "<tr><th style='border:1px solid #888;padding:6px;background:#eee'>Period</th>"]
    h += [f"<th style='border:1px solid #888;padding:6px;background:#eee'>{e(d)}</th>" for d in s.days]
    h.append("</tr>")
    for p in range(1, s.periods + 1):
        h.append(f"<tr><td style='border:1px solid #888;padding:6px;background:#f6f6f6;white-space:nowrap'>{e(labels[p - 1])}</td>")
        for d in s.days:
            if (d, p) in cell:
                c, o1, o2, cont = cell[(d, p)]
                body = f"<i>{e(c)} (cont.)</i>" if cont else f"<b>{e(c)}</b><br>{e(o1)}<br>{e(o2)}"
                h.append(f"<td style='border:1px solid #888;padding:6px;background:{_color(c)}'>{body}</td>")
            else:
                h.append("<td style='border:1px solid #888;padding:6px;background:#fff'></td>")
        h.append("</tr>")
        if p == s.lunch_after and s.has_lunch:
            h.append(f"<tr><td colspan='{len(s.days) + 1}' style='text-align:center;background:#eee;padding:3px;border:1px solid #888'>Lunch break</td></tr>")
    h.append("</table>")
    return "".join(h)


def grid_frame(sched: pd.DataFrame, by: str, who: str, s: Settings) -> pd.DataFrame:
    cell, labels = cells(sched, by, who), s.labels()
    rows = []
    for p in range(1, s.periods + 1):
        row = {"Period": labels[p - 1]}
        for d in s.days:
            if (d, p) in cell:
                c, o1, o2, cont = cell[(d, p)]
                row[d] = f"{c} (cont.)" if cont else f"{c} | {o1} | {o2}"
            else:
                row[d] = ""
        rows.append(row)
    return pd.DataFrame(rows)


def _sheet(name, used):
    base = re.sub(r"[\[\]:*?/\\]", "-", name)[:28] or "Sheet"
    n, i = base, 2
    while n in used:
        n, i = f"{base}-{i}", i + 1
    used.add(n)
    return n


def to_excel(sched: pd.DataFrame, data: Data, s: Settings, path, stats: dict) -> Path:
    if not hasattr(path, "write"):  # a file path (not an in-memory buffer)
        path = Path(path)
        path.parent.mkdir(parents=True, exist_ok=True)
    used = set()
    with pd.ExcelWriter(path, engine="openpyxl") as xw:
        pd.DataFrame(list(stats.items()), columns=["Item", "Value"]).to_excel(xw, sheet_name=_sheet("Summary", used), index=False)
        sched.drop(columns=["course_id", "day_idx"]).to_excel(xw, sheet_name=_sheet("All sessions", used), index=False)
        for by, names in (("class", data.classes["class"]), ("faculty", data.faculty.faculty), ("room", data.rooms.room)):
            for who in names:
                grid_frame(sched, by, who, s).to_excel(xw, sheet_name=_sheet(f"{by[0].upper()}-{who}", used), index=False)
        for ws in xw.book.worksheets:
            for col in ws.columns:
                ws.column_dimensions[col[0].column_letter].width = min(max(len(str(c.value or "")) for c in col) + 2, 42)
    return path
