import io
import os

import pandas as pd
import streamlit as st

from slotwise.data import ALL_DAYS, COLS, Settings, from_tables, make_sample, validate_input
from slotwise.solver import solve
from slotwise.verify import metrics, verify
from slotwise.views import grid_html, to_excel

st.set_page_config(page_title="SlotWise", page_icon="🗓️", layout="wide")
st.title("🗓️ SlotWise")
st.caption("Smart college timetable generator: clash-free classes, faculty and rooms, with as few free-period gaps as possible.")

with st.sidebar:
    st.header("Data")
    use_sample = st.checkbox("Use the sample college", value=True, key="sample")
    files = {}
    if not use_sample:
        st.caption("Upload 4 CSV files (templates below).")
        for name in COLS:
            files[name] = st.file_uploader(f"{name}.csv", type="csv", key=f"up_{name}")
    with st.expander("Download sample CSV templates"):
        sample = make_sample()
        for name in COLS:
            st.download_button(f"{name}.csv", getattr(sample, name).to_csv(index=False), f"{name}.csv", key=f"dl_{name}")
    st.header("Settings")
    n_days = st.radio("Days per week", [5, 6], horizontal=True, key="days")
    periods = st.slider("Periods per day", 4, 9, 7, key="periods")
    lunch = st.slider("Lunch after period (0 = none)", 0, periods - 1, min(4, periods - 1), key="lunch")
    max_theory = st.slider("Max periods of one theory course per day", 1, 3, 2, key="maxtheory")
    limit = st.slider("Solver time limit (seconds)", 5, 120, int(os.environ.get("SLOTWISE_TIME", 30)), key="limit")
    go = st.button("Generate timetable", type="primary", key="go")

settings = Settings(days=ALL_DAYS[:n_days], periods=periods, lunch_after=lunch, time_limit=limit,
                    max_theory_per_day=max_theory)

if go:
    try:
        if use_sample:
            data = make_sample()
        else:
            missing = [n for n, f in files.items() if f is None]
            if missing:
                raise ValueError("Please upload: " + ", ".join(f"{n}.csv" for n in missing))
            data = from_tables(*(pd.read_csv(files[n]) for n in COLS))
        errors, warns = validate_input(data, settings)
    except Exception as e:
        errors, warns, data = [f"{type(e).__name__}: {e}"], [], None
    st.session_state.pop("out", None)
    for w in warns:
        st.warning(w)
    if errors:
        st.error("Fix these problems first:\n\n" + "\n".join(f"- {e}" for e in errors))
    else:
        with st.spinner("Solving..."):
            res = solve(data, settings)
        if res.ok:
            bad = verify(res.schedule, data, settings)
            st.session_state["out"] = (res, data, settings, bad, metrics(res.schedule, data, settings))
        else:
            st.error(f"{res.status}: {res.message}")

if "out" not in st.session_state:
    st.info("Choose your settings in the sidebar and click **Generate timetable**.")
    st.stop()

res, data, s, bad, m = st.session_state["out"]
c1, c2, c3, c4 = st.columns(4)
c1.metric("Solver status", res.status, f"{res.seconds}s", delta_color="off")
c2.metric("Sessions scheduled", m["sessions"])
c3.metric("Free-period gaps", m["gaps"])
c4.metric("Rule violations", len(bad))
if bad:
    st.error("The checker found problems:\n\n" + "\n".join(f"- {b}" for b in bad[:20]))
else:
    st.success("Independent check passed: no clashes, every course has its full hours, all room and availability rules hold.")
if res.status == "FEASIBLE":
    st.caption("Time ran out before the solver could prove this is the best possible. Raise the time limit to improve it.")

tabs = st.tabs(["By class", "By faculty", "By room", "All sessions", "Export"])
for tab, (by, names) in zip(tabs[:3], (("class", data.classes["class"]), ("faculty", data.faculty.faculty), ("room", data.rooms.room))):
    with tab:
        who = st.selectbox(by.title(), list(names), key=f"sel_{by}")
        st.markdown(grid_html(res.schedule, by, who, s), unsafe_allow_html=True)
        if by == "faculty":
            h = int(res.schedule[res.schedule.faculty == who].length.sum())
            st.caption(f"{who} teaches {h} periods per week.")
with tabs[3]:
    st.dataframe(res.schedule.drop(columns=["course_id", "day_idx"]), hide_index=True, use_container_width=True)
with tabs[4]:
    buf = io.BytesIO()
    to_excel(res.schedule, data, s, buf, {"Status": res.status, **m, "Violations": len(bad)})
    st.download_button("Download Excel (one sheet per class, faculty and room)", buf.getvalue(), "timetable.xlsx",
                       "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", key="xlsx")
    st.download_button("Download schedule CSV", res.schedule.to_csv(index=False), "schedule.csv", key="csv")
