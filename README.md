# SlotWise: smart college timetable generator

Give it your classes, faculty, rooms and courses. It builds a clash-free weekly timetable with Google OR-Tools (CP-SAT),
tries to remove free-period gaps, and double-checks the result with an independent rule checker.

## Run
```
python -m venv .venv
.venv\Scripts\activate            # macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```
Click **Generate timetable** in the sidebar. The sample college (`data/sample/`) is used by default;
untick it to upload your own 4 CSV files.

## Other commands
```
python solve_cli.py               # solve data/sample, write results/timetable.xlsx and results/schedule.csv
python solve_cli.py --data my_folder --time 60
python -m pytest -q               # tests
python export_web.py              # rebuild web/schedule.json for the Netlify demo
```

## Your own data (4 CSV files)
| file | columns |
|---|---|
| classes.csv | `class`, `size` |
| faculty.csv | `faculty`, `max_per_day`, `unavailable` (e.g. `Fri:5-7;Mon:1`, optional) |
| rooms.csv | `room`, `capacity`, `type` (`classroom` or `lab`) |
| courses.csv | `course`, `class`, `faculty`, `hours`, `type` (`theory` or `lab`) |

## Rules enforced (hard)
- No class, faculty member or room is in two places at once.
- Every course gets exactly its weekly hours; labs run as 2-period blocks that do not straddle lunch.
- Theory rooms are classrooms, lab sessions use lab rooms, and rooms are big enough for the class.
- Faculty availability and a maximum number of teaching periods per day.
- At most 2 periods of one theory course per day (1 lab block per day).

Goal (soft): minimise free periods between a class's lessons, then same-day repeats of a theory course.

## Files
- `slotwise/data.py`: tables, settings, input validation with plain-English errors, sample college
- `slotwise/solver.py`: the CP-SAT model
- `slotwise/verify.py`: independent checker and quality metrics
- `slotwise/views.py`: timetable grids and Excel export
- `web/`: static demo (browse the sample timetable and test moves in the browser)

## Netlify demo
Netlify cannot run Python, so `web/` shows the solver's output for the sample college and checks moves live in JavaScript
(the JS rules were tested against the Python checker). Deploy by dragging the `web` folder onto https://app.netlify.com/drop,
or connect the GitHub repo (publish directory `web`, no build command).

## Limits
- One teacher per course; no combined classes, electives or multi-room sessions yet.
- Large colleges may need a longer time limit; the app says when a result is feasible but not proven best.
