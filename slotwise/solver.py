"""CP-SAT model: place every session in a day/period/room with no clashes, minimising gaps."""
from collections import defaultdict
from dataclasses import dataclass, field

import pandas as pd
from ortools.sat.python import cp_model

from .data import Data, Settings, parse_unavailable


@dataclass
class Result:
    status: str
    schedule: pd.DataFrame = field(default_factory=pd.DataFrame)
    objective: float = float("nan")
    bound: float = float("nan")
    seconds: float = 0.0
    message: str = ""

    @property
    def ok(self) -> bool:
        return self.status in ("OPTIMAL", "FEASIBLE")


def solve(data: Data, s: Settings) -> Result:
    P, days = s.periods, list(s.days)
    sizes = dict(zip(data.classes["class"], data.classes["size"]))
    maxday = dict(zip(data.faculty.faculty, data.faculty.max_per_day))
    unavail = {f: parse_unavailable(u, days, P) for f, u in zip(data.faculty.faculty, data.faculty.unavailable)}
    m = cp_model.CpModel()
    y, cover = {}, defaultdict(list)
    per_course, per_cd, fac_load = defaultdict(list), defaultdict(list), defaultdict(list)
    reps = []

    for i, c in data.courses.iterrows():
        L = 1 if c.type == "theory" else 2
        need = int(c.hours) if L == 1 else int(c.hours) // 2
        rtype = "classroom" if L == 1 else "lab"
        elig = [r for r in data.rooms.itertuples() if r.type == rtype and r.capacity >= sizes[c["class"]]]
        for d, day in enumerate(days):
            for p in range(1, P - L + 2):
                if L == 2 and s.has_lunch and p == s.lunch_after:
                    continue  # a lab block may not straddle lunch
                span = range(p, p + L)
                if any((day, q) in unavail[c.faculty] for q in span):
                    continue
                for r in elig:
                    v = m.NewBoolVar(f"y{i}_{d}_{p}_{r.room}")
                    y[(i, d, p, r.room)] = v
                    per_course[i].append(v)
                    per_cd[(i, d)].append(v)
                    fac_load[(c.faculty, d)].append((L, v))
                    for q in span:
                        cover[("c", c["class"], d, q)].append(v)
                        cover[("f", c.faculty, d, q)].append(v)
                        cover[("r", r.room, d, q)].append(v)
        m.Add(sum(per_course[i]) == need)
        cap = s.max_theory_per_day if L == 1 else 1
        for d in range(len(days)):
            vs = per_cd[(i, d)]
            if len(vs) > cap:
                m.Add(sum(vs) <= cap)
            if L == 1 and vs:
                rep = m.NewIntVar(0, cap, f"rep{i}_{d}")
                m.Add(rep >= sum(vs) - 1)
                reps.append(rep)

    for vs in cover.values():
        if len(vs) > 1:
            m.AddAtMostOne(vs)
    for (f, d), items in fac_load.items():
        m.Add(sum(L * v for L, v in items) <= int(maxday[f]))

    gaps = []
    for cls in data.classes["class"]:
        for d in range(len(days)):
            busy, before, after = {}, {}, {}
            for q in range(1, P + 1):
                busy[q] = m.NewBoolVar(f"busy_{cls}_{d}_{q}")
                vs = cover.get(("c", cls, d, q), [])
                m.Add(sum(vs) == busy[q]) if vs else m.Add(busy[q] == 0)
                before[q], after[q] = m.NewBoolVar(""), m.NewBoolVar("")
            for q in range(1, P + 1):
                m.Add(before[q] >= busy[q])
                m.Add(after[q] >= busy[q])
                if q > 1:
                    m.Add(before[q] >= before[q - 1])
                if q < P:
                    m.Add(after[q] >= after[q + 1])
                g = m.NewBoolVar("")
                m.Add(g >= before[q] + after[q] - 1 - busy[q])
                gaps.append(g)
    m.Minimize(s.w_gap * sum(gaps) + s.w_repeat * sum(reps))

    solver = cp_model.CpSolver()
    solver.parameters.max_time_in_seconds = float(s.time_limit)
    solver.parameters.num_workers = 8
    solver.parameters.random_seed = 1
    status = solver.StatusName(solver.Solve(m))
    res = Result(status=status, seconds=round(solver.WallTime(), 1))
    if status in ("OPTIMAL", "FEASIBLE"):
        rows = []
        for (i, d, p, room), v in y.items():
            if solver.Value(v):
                c = data.courses.loc[i]
                rows.append({"course_id": i, "course": c.course, "class": c["class"], "faculty": c.faculty, "room": room,
                             "type": c.type, "day": days[d], "day_idx": d, "start": p, "length": 1 if c.type == "theory" else 2})
        res.schedule = pd.DataFrame(rows).sort_values(["class", "day_idx", "start"]).reset_index(drop=True)
        res.objective, res.bound = solver.ObjectiveValue(), solver.BestObjectiveBound()
    else:
        res.message = ("No timetable satisfies every rule. Try: more rooms or periods, fewer hours, "
                       "fewer faculty unavailability slots, or a higher max-per-day for faculty.")
    return res
