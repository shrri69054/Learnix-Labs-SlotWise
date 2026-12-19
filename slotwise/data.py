"""Input tables, settings, validation and a ready-made sample college."""
import re
from dataclasses import dataclass
from pathlib import Path

import pandas as pd

ALL_DAYS = ("Mon", "Tue", "Wed", "Thu", "Fri", "Sat")
COLS = {
    "classes": ["class", "size"],
    "faculty": ["faculty", "max_per_day", "unavailable"],
    "rooms": ["room", "capacity", "type"],
    "courses": ["course", "class", "faculty", "hours", "type"],
}


@dataclass
class Settings:
    days: tuple = ("Mon", "Tue", "Wed", "Thu", "Fri")
    periods: int = 7
    lunch_after: int = 4          # lunch between this period and the next (0 = no lunch)
    time_limit: int = 30
    max_theory_per_day: int = 2   # max periods of one theory course per day
    start_time: str = "09:00"
    period_min: int = 50
    lunch_min: int = 45
    w_gap: int = 10
    w_repeat: int = 3

    @property
    def has_lunch(self) -> bool:
        return 0 < self.lunch_after < self.periods

    def labels(self) -> list:
        h, m = map(int, self.start_time.split(":"))
        t, out = h * 60 + m, []
        for p in range(1, self.periods + 1):
            out.append(f"P{p} {t // 60:02d}:{t % 60:02d}-{(t + self.period_min) // 60:02d}:{(t + self.period_min) % 60:02d}")
            t += self.period_min + (self.lunch_min if p == self.lunch_after and self.has_lunch else 0)
        return out


@dataclass
class Data:
    classes: pd.DataFrame
    faculty: pd.DataFrame
    rooms: pd.DataFrame
    courses: pd.DataFrame


def parse_unavailable(text, days, periods) -> set:
    """'Fri:5-7;Mon:1' -> {('Fri',5),('Fri',6),('Fri',7),('Mon',1)}"""
    out = set()
    for tok in str(text or "").split(";"):
        tok = tok.strip()
        if not tok:
            continue
        m = re.fullmatch(r"([A-Za-z]{3}):(\d+)(?:-(\d+))?", tok)
        if not m or m.group(1).title() not in ALL_DAYS:
            raise ValueError(f"Bad unavailable entry '{tok}' (use e.g. Fri:5-7;Mon:1)")
        a, b = int(m.group(2)), int(m.group(3) or m.group(2))
        if not (1 <= a <= b <= periods):
            raise ValueError(f"Period range out of bounds in '{tok}'")
        out.update((m.group(1).title(), q) for q in range(a, b + 1))
    return out


def clean(data: Data) -> Data:
    d = Data(*(t.copy() for t in (data.classes, data.faculty, data.rooms, data.courses)))
    for t in (d.classes, d.faculty, d.rooms, d.courses):
        for c in t.columns:
            if t[c].dtype == object:
                t[c] = t[c].astype(str).str.strip()
    d.faculty["unavailable"] = d.faculty["unavailable"].replace({"nan": ""}).fillna("")
    d.courses["type"] = d.courses["type"].str.lower()
    d.rooms["type"] = d.rooms["type"].str.lower()
    d.courses = d.courses.reset_index(drop=True)
    return d


def from_tables(classes, faculty, rooms, courses) -> Data:
    tabs = dict(classes=classes, faculty=faculty, rooms=rooms, courses=courses)
    for name, t in tabs.items():
        missing = [c for c in COLS[name] if c not in t.columns]
        if name == "faculty" and missing == ["unavailable"]:
            t["unavailable"] = ""
            missing = []
        if name == "faculty" and "max_per_day" in missing:
            t["max_per_day"] = 4
            missing.remove("max_per_day")
        if missing:
            raise ValueError(f"{name}.csv is missing column(s): {', '.join(missing)}")
    return clean(Data(**{k: v[COLS[k]] for k, v in tabs.items()}))


def load_folder(folder) -> Data:
    f = Path(folder)
    return from_tables(*(pd.read_csv(f / f"{n}.csv") for n in ("classes", "faculty", "rooms", "courses")))


def validate_input(data: Data, s: Settings):
    """Return (errors, warnings). Errors mean no timetable can exist or the data is malformed."""
    err, warn = [], []
    slots = len(s.days) * s.periods
    for name, col in (("classes", "class"), ("faculty", "faculty"), ("rooms", "room")):
        dup = data.__dict__[name][col][data.__dict__[name][col].duplicated()].unique()
        if len(dup):
            err.append(f"Duplicate {col} name(s): {', '.join(map(str, dup))}")
    for name, col, num in (("classes", "size", "size"), ("faculty", "max_per_day", "max_per_day"),
                           ("rooms", "capacity", "capacity"), ("courses", "hours", "hours")):
        t = data.__dict__[name]
        bad = pd.to_numeric(t[col], errors="coerce")
        if bad.isna().any() or (bad <= 0).any():
            err.append(f"{name}.csv: '{col}' must be a positive number in every row")
    if err:
        return err, warn
    data.classes["size"] = data.classes["size"].astype(int)
    data.faculty["max_per_day"] = data.faculty["max_per_day"].astype(int)
    data.rooms["capacity"] = data.rooms["capacity"].astype(int)
    data.courses["hours"] = data.courses["hours"].astype(int)

    c = data.courses
    for col, ref, label in (("class", data.classes["class"], "class"), ("faculty", data.faculty["faculty"], "faculty")):
        unk = sorted(set(c[col]) - set(ref))
        if unk:
            err.append(f"courses.csv refers to unknown {label}(s): {', '.join(unk)}")
    if not set(c["type"]) <= {"theory", "lab"}:
        err.append("courses.csv: 'type' must be 'theory' or 'lab'")
    if not set(data.rooms["type"]) <= {"classroom", "lab"}:
        err.append("rooms.csv: 'type' must be 'classroom' or 'lab'")
    if (c[c.type == "lab"].hours % 2).any():
        err.append("Lab courses need an even number of hours (they run as 2-period blocks)")
    if err:
        return err, warn
    for f, u in zip(data.faculty.faculty, data.faculty.unavailable):
        try:
            parse_unavailable(u, s.days, s.periods)
        except ValueError as e:
            err.append(f"{f}: {e}")
    sizes = dict(zip(data.classes["class"], data.classes["size"]))
    for _, r in c.iterrows():
        need = "classroom" if r.type == "theory" else "lab"
        if not ((data.rooms.type == need) & (data.rooms.capacity >= sizes[r["class"]])).any():
            err.append(f"No {need} is big enough for {r['class']} ({sizes[r['class']]} students): {r.course}")
    for cls, g in c.groupby("class"):
        if g.hours.sum() > slots:
            err.append(f"{cls} has {g.hours.sum()} hours but only {slots} slots exist per week")
        elif g.hours.sum() > 0.85 * slots:
            warn.append(f"{cls} is {g.hours.sum()}/{slots} slots full; the solver may struggle")
    for _, f in data.faculty.iterrows():
        load = c[c.faculty == f.faculty].hours.sum()
        try:
            free = slots - len(parse_unavailable(f.unavailable, s.days, s.periods))
        except ValueError:
            continue
        cap = min(free, len(s.days) * f.max_per_day)
        if load > cap:
            err.append(f"{f.faculty} teaches {load} h/week but can take at most {cap} (days x max per day / availability)")
    n_cl = (data.rooms.type == "classroom").sum() * slots
    if c[c.type == "theory"].hours.sum() > n_cl:
        err.append("Not enough classroom time slots for all theory hours")
    n_lab = (data.rooms.type == "lab").sum() * slots
    if c[c.type == "lab"].hours.sum() > n_lab:
        err.append("Not enough lab time slots for all lab hours")
    return err, warn


def make_sample() -> Data:
    """A small engineering college: 6 sections, 17 faculty, 7 rooms."""
    depts = {
        "CSE": ([("Data Structures", "Dr. Ravi Kumar", 4), ("Operating Systems", "Prof. Meena Raj", 4),
                 ("DBMS", "Dr. Suresh Babu", 3), ("Computer Networks", "Prof. Divya Nair", 3),
                 ("Discrete Mathematics", "Dr. Kavitha S", 3)],
                [("DS Lab", "Mr. Arun Prakash"), ("DBMS Lab", "Mr. Arun Prakash")]),
        "ECE": ([("Signals and Systems", "Dr. Lakshmi Narayan", 4), ("Analog Circuits", "Prof. Karthik R", 4),
                 ("Digital Electronics", "Dr. Priya Dharshini", 3), ("Electromagnetic Fields", "Prof. Vijay Anand", 3),
                 ("Engineering Mathematics", "Dr. Kavitha S", 3)],
                [("Circuits Lab", "Ms. Sangeetha M"), ("Digital Electronics Lab", "Ms. Sangeetha M")]),
        "MECH": ([("Thermodynamics", "Dr. Murugan P", 4), ("Fluid Mechanics", "Prof. Selvi K", 4),
                  ("Strength of Materials", "Prof. Rajesh Kannan", 3), ("Manufacturing Processes", "Mr. Dinesh Kumar", 3),
                  ("Applied Mathematics", "Dr. Balaji T", 4)],
                [("Thermal Lab", "Mr. Gopal S"), ("Workshop Practice", "Mr. Gopal S")]),
    }
    classes, courses = [], []
    for dept, (theory, labs) in depts.items():
        for sec, size in (("A", 60), ("B", 58)):
            cls = f"{dept}-{sec}"
            classes.append((cls, size))
            courses += [(n, cls, f, h, "theory") for n, f, h in theory]
            courses += [(n, cls, f, 2, "lab") for n, f in labs]
    unavailable = {"Dr. Ravi Kumar": "Fri:5-7", "Prof. Meena Raj": "Mon:1-2", "Dr. Murugan P": "Wed:5-7"}
    names = sorted({c[2] for c in courses})
    faculty = [(n, 4, unavailable.get(n, "")) for n in names]
    rooms = [("R101", 70, "classroom"), ("R102", 70, "classroom"), ("R103", 65, "classroom"),
             ("R104", 65, "classroom"), ("LAB-1", 65, "lab"), ("LAB-2", 65, "lab"), ("LAB-3", 65, "lab")]
    return from_tables(pd.DataFrame(classes, columns=COLS["classes"]), pd.DataFrame(faculty, columns=COLS["faculty"]),
                       pd.DataFrame(rooms, columns=COLS["rooms"]), pd.DataFrame(courses, columns=COLS["courses"]))


def write_sample(folder="data/sample"):
    d, f = make_sample(), Path(folder)
    f.mkdir(parents=True, exist_ok=True)
    for n in ("classes", "faculty", "rooms", "courses"):
        getattr(d, n).to_csv(f / f"{n}.csv", index=False)
