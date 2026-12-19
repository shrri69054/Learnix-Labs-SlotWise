import io
from pathlib import Path

import openpyxl
import pandas as pd
import pytest

from slotwise.data import Data, Settings, make_sample, parse_unavailable, validate_input, write_sample, load_folder
from slotwise.solver import solve
from slotwise.verify import metrics, verify
from slotwise.views import grid_html, to_excel


@pytest.fixture(scope="module")
def solved():
    data, s = make_sample(), Settings(time_limit=30)
    return data, s, solve(data, s)


def test_sample_input_is_valid():
    errors, _ = validate_input(make_sample(), Settings())
    assert errors == []


def test_unavailable_parsing():
    assert parse_unavailable("Fri:5-7;Mon:1", ["Mon", "Fri"], 7) == {("Fri", 5), ("Fri", 6), ("Fri", 7), ("Mon", 1)}
    assert parse_unavailable("", ["Mon"], 7) == set()
    with pytest.raises(ValueError):
        parse_unavailable("Funday:3", ["Mon"], 7)
    with pytest.raises(ValueError):
        parse_unavailable("Mon:8", ["Mon"], 7)


def test_solver_produces_valid_timetable(solved):
    data, s, res = solved
    assert res.ok
    assert verify(res.schedule, data, s) == []
    # every course has exactly its hours, labs are 2-period blocks
    got = res.schedule.groupby("course_id").length.sum()
    assert (got.reindex(data.courses.index) == data.courses.hours).all()
    assert set(res.schedule[res.schedule.type == "lab"].length) == {2}
    m = metrics(res.schedule, data, s)
    if res.status == "OPTIMAL":
        assert res.objective == s.w_gap * m["gaps"] + s.w_repeat * m["repeats"]


def test_verifier_catches_every_kind_of_clash(solved):
    data, s, res = solved
    sched = res.schedule.copy()
    # 1. faculty double-booked: move session B onto session A's slot, keeping B's own class/room
    a = sched[sched.faculty == "Dr. Ravi Kumar"].iloc[0]
    b = sched[(sched.faculty == "Dr. Ravi Kumar")].iloc[1]
    bad = sched.copy()
    bad.loc[b.name, ["day", "day_idx", "start"]] = [a.day, a.day_idx, a.start]
    assert any("faculty Dr. Ravi Kumar" in v for v in verify(bad, data, s))
    # 2. missing session
    assert any("scheduled, needs" in v for v in verify(sched.drop(sched.index[0]), data, s))
    # 3. unavailable slot (Dr. Ravi Kumar is off Fri 5-7)
    bad = sched.copy()
    bad.loc[a.name, ["day", "day_idx", "start"]] = ["Fri", 4, 5]
    assert any("unavailable" in v for v in verify(bad, data, s))
    # 4. lab over lunch
    lab = sched[sched.type == "lab"].iloc[0]
    bad = sched.copy()
    bad.loc[lab.name, "start"] = s.lunch_after
    assert any("lunch" in v for v in verify(bad, data, s))
    # 5. wrong room type
    bad = sched.copy()
    bad.loc[lab.name, "room"] = "R101"
    assert any("wrong room type" in v for v in verify(bad, data, s))


def test_validation_explains_bad_input():
    d = make_sample()
    d.courses.loc[0, "faculty"] = "Nobody"
    assert any("unknown faculty" in e for e in validate_input(d, Settings())[0])
    d = make_sample()
    d.courses.loc[d.courses.type == "lab", "hours"] = 3
    assert any("even number" in e for e in validate_input(d, Settings())[0])
    d = make_sample()
    d.courses.loc[d.courses.faculty == "Dr. Kavitha S", "hours"] = 9
    assert any("Dr. Kavitha S teaches" in e for e in validate_input(d, Settings())[0])
    d = make_sample()
    d.rooms = d.rooms[d.rooms.type != "lab"].reset_index(drop=True)
    assert any("No lab is big enough" in e for e in validate_input(d, Settings())[0])
    d = make_sample()
    d.rooms.loc[:, "capacity"] = 10
    assert any("big enough" in e for e in validate_input(d, Settings())[0])
    d = make_sample()
    d.faculty.loc[0, "unavailable"] = "garbage"
    assert any("Bad unavailable" in e for e in validate_input(d, Settings())[0])


def test_solver_reports_infeasible_instead_of_crashing():
    d = make_sample()
    # input passes the simple checks but cannot be scheduled: all CSE-A theory faculty busy the same single slot window
    d.faculty["unavailable"] = "Mon:1-7;Tue:1-7;Wed:1-7;Thu:1-7"
    d.faculty["max_per_day"] = 4
    res = solve(d, Settings(time_limit=10))
    assert res.status == "INFEASIBLE" and "No timetable" in res.message and res.schedule.empty


def test_csv_round_trip_and_excel(solved, tmp_path):
    data, s, res = solved
    write_sample(tmp_path)
    again = load_folder(tmp_path)
    assert again.courses.equals(data.courses) and again.faculty.equals(data.faculty)
    buf = io.BytesIO()
    to_excel(res.schedule, data, s, buf, {"Status": res.status})
    wb = openpyxl.load_workbook(io.BytesIO(buf.getvalue()))
    assert len(wb.sheetnames) == 2 + 6 + len(data.faculty) + 7
    assert "<table" in grid_html(res.schedule, "class", "CSE-A", s) and "Lunch break" in grid_html(res.schedule, "class", "CSE-A", s)


def test_html_is_escaped(solved):
    data, s, res = solved
    sched = res.schedule.copy()
    sched.loc[0, "course"] = "<script>alert(1)</script>"
    assert "<script>" not in grid_html(sched, "class", sched.loc[0, "class"], s)


def test_app_generates_a_timetable(monkeypatch):
    from streamlit.testing.v1 import AppTest
    monkeypatch.setenv("SLOTWISE_TIME", "20")
    app = Path(__file__).resolve().parent.parent / "app.py"
    at = AppTest.from_file(str(app), default_timeout=180).run()
    assert not at.exception and any("Generate timetable" in i.value for i in at.info)
    at.button(key="go").click().run()
    assert not at.exception, at.exception
    assert any("Independent check passed" in s.value for s in at.success)
    assert len(at.tabs) == 5
    at.selectbox(key="sel_faculty").select("Mr. Gopal S").run()
    assert not at.exception
    at.radio(key="days").set_value(6).run()  # settings change keeps the earlier result on screen
    assert not at.exception
