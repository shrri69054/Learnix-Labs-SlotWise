"""python solve_cli.py                 (uses data/sample)
   python solve_cli.py --data my_folder --time 60"""
import argparse
from pathlib import Path

from slotwise.data import Settings, load_folder, validate_input, write_sample
from slotwise.solver import solve
from slotwise.verify import metrics, verify
from slotwise.views import to_excel


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--data", default="data/sample")
    p.add_argument("--time", type=int, default=30)
    a = p.parse_args()
    if a.data == "data/sample" and not Path("data/sample/courses.csv").exists():
        write_sample()
    data, s = load_folder(a.data), Settings(time_limit=a.time)
    errors, warns = validate_input(data, s)
    for w in warns:
        print("Warning:", w)
    if errors:
        raise SystemExit("Input problems:\n- " + "\n- ".join(errors))
    res = solve(data, s)
    print(f"Status: {res.status} in {res.seconds}s")
    if not res.ok:
        raise SystemExit(res.message)
    bad = verify(res.schedule, data, s)
    m = metrics(res.schedule, data, s)
    print(f"Sessions: {m['sessions']}  gaps: {m['gaps']}  same-day repeats: {m['repeats']}  rule violations: {len(bad)}")
    Path("results").mkdir(exist_ok=True)
    res.schedule.to_csv("results/schedule.csv", index=False)
    to_excel(res.schedule, data, s, "results/timetable.xlsx", {"Status": res.status, **m, "Violations": len(bad)})
    print("Saved results/schedule.csv and results/timetable.xlsx")


if __name__ == "__main__":
    main()
