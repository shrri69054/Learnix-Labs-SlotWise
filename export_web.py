"""Solve the sample college and write web/schedule.json for the static Netlify demo.
   python export_web.py"""
import json
from pathlib import Path

from slotwise.data import Settings, make_sample, parse_unavailable, validate_input
from slotwise.solver import solve
from slotwise.verify import metrics, verify


def main():
    data, s = make_sample(), Settings(time_limit=60)
    errors, _ = validate_input(data, s)
    assert not errors, errors
    res = solve(data, s)
    assert res.ok, res.message
    bad = verify(res.schedule, data, s)
    assert not bad, bad
    m = metrics(res.schedule, data, s)
    days = list(s.days)
    out = {
        "meta": {"days": days, "periods": s.periods, "lunch_after": s.lunch_after if s.has_lunch else 0,
                 "max_theory_per_day": s.max_theory_per_day, "labels": s.labels()},
        "classes": list(data.classes["class"]), "rooms": list(data.rooms.room),
        "faculty": {f.faculty: {"max": int(f.max_per_day),
                                "unavailable": sorted([days.index(d), q] for d, q in parse_unavailable(f.unavailable, days, s.periods))}
                    for f in data.faculty.itertuples()},
        "sessions": [{"id": int(i), "course": r.course, "cls": r._3, "faculty": r.faculty, "room": r.room,
                      "type": r.type, "day": int(r.day_idx), "start": int(r.start), "len": int(r.length)}
                     for i, r in enumerate(res.schedule.itertuples())],
        "stats": {"status": res.status, "seconds": res.seconds, "gaps": m["gaps"], "repeats": m["repeats"]},
    }
    Path("web").mkdir(exist_ok=True)
    Path("web/schedule.json").write_text(json.dumps(out, separators=(",", ":")))
    print(f"Wrote web/schedule.json: {len(out['sessions'])} sessions, status {res.status}, gaps {m['gaps']}")


if __name__ == "__main__":
    main()
