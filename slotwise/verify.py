"""Independent checker: re-validates a finished timetable against every hard rule."""
from collections import defaultdict

import pandas as pd

from .data import Data, Settings, parse_unavailable


def verify(sched: pd.DataFrame, data: Data, s: Settings) -> list:
    """Returns a list of violation messages (empty list = valid timetable)."""
    bad, P, days = [], s.periods, list(s.days)
    sizes = dict(zip(data.classes["class"], data.classes["size"]))
    rooms = data.rooms.set_index("room")
    maxday = dict(zip(data.faculty.faculty, data.faculty.max_per_day))
    unavail = {f: parse_unavailable(u, days, P) for f, u in zip(data.faculty.faculty, data.faculty.unavailable)}
    occ = defaultdict(list)
    load, per_cd = defaultdict(int), defaultdict(int)
    for r in sched.itertuples():
        span = range(r.start, r.start + r.length)
        if r.start < 1 or r.start + r.length - 1 > P:
            bad.append(f"{r.course} ({r._3}) does not fit inside the day")
        if r.length == 2 and s.has_lunch and r.start == s.lunch_after:
            bad.append(f"Lab {r.course} ({r._3}) straddles lunch")
        need = "classroom" if r.type == "theory" else "lab"
        if rooms.loc[r.room, "type"] != need:
            bad.append(f"{r.course}: {r.room} is the wrong room type")
        if rooms.loc[r.room, "capacity"] < sizes[r._3]:
            bad.append(f"{r.course}: {r.room} is too small for {r._3}")
        for q in span:
            if (r.day, q) in unavail[r.faculty]:
                bad.append(f"{r.faculty} is unavailable on {r.day} P{q}")
            for kind, who in (("class", r._3), ("faculty", r.faculty), ("room", r.room)):
                occ[(kind, who, r.day, q)].append(r.course)
        load[(r.faculty, r.day)] += r.length
        per_cd[(r.course_id, r.day)] += 1
    for (kind, who, day, q), names in occ.items():
        if len(names) > 1:
            bad.append(f"Clash: {kind} {who} has {len(names)} sessions on {day} P{q} ({', '.join(names)})")
    for (f, day), h in load.items():
        if h > maxday[f]:
            bad.append(f"{f} teaches {h}h on {day} (max {maxday[f]})")
    types = dict(zip(data.courses.index, data.courses.type))
    for (cid, day), n in per_cd.items():
        cap = s.max_theory_per_day if types[cid] == "theory" else 1
        if n > cap:
            bad.append(f"{data.courses.loc[cid, 'course']} has {n} sessions on {day} (max {cap})")
    got = sched.groupby("course_id")["length"].sum()
    for i, c in data.courses.iterrows():
        if got.get(i, 0) != c.hours:
            bad.append(f"{c.course} ({c['class']}) has {got.get(i, 0)}h scheduled, needs {c.hours}h")
    return bad


def metrics(sched: pd.DataFrame, data: Data, s: Settings) -> dict:
    """Soft-goal numbers: free periods between classes (gaps) and repeated theory sessions on one day."""
    gaps = 0
    for (cls, day), g in sched.groupby(["class", "day"]):
        used = set()
        for r in g.itertuples():
            used.update(range(r.start, r.start + r.length))
        gaps += (max(used) - min(used) + 1) - len(used)
    th = sched[sched.type == "theory"].groupby(["course_id", "day"]).size()
    return {"gaps": int(gaps), "repeats": int((th - 1).clip(lower=0).sum()), "sessions": len(sched)}
