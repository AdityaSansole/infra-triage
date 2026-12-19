"""Local-only Streamlit view. Collection runs independently of page refreshes."""
import os
import platform
import threading
import time

import pandas as pd
import streamlit as st

from triage.live import LABELS, LIMITS, TIPS, Monitor, answer


@st.cache_resource
def controller():
    return threading.Lock(), {}


def render():
    st.subheader("Live laptop monitor")
    if os.getenv("NO_HOST_MONITOR") == "1" or st.context.ip_address not in ("127.0.0.1", "::1", "::ffff:127.0.0.1"):
        st.info("Open the native dashboard on this computer at http://127.0.0.1:8501 to monitor it. Remote and Compose sessions are disabled.")
        return
    lock, state = controller()
    with lock:
        monitor = state.get("monitor")
        if monitor is None:
            st.write(f"Monitor this {platform.system()} computer. See which apps use the most CPU and memory, and find recent crashes without uploading logs.")
            st.info("Every 5 seconds, check CPU, memory and system disk. After 30 seconds of high use, show an alert and a suggested check.")
            st.caption("Local only. Process names, readings and failure summaries stay in dashboard memory across tabs. Monitoring continues until you stop it or close the dashboard server.")
            if st.button("Start monitoring", type="primary"):
                state["monitor"] = Monitor()
                state["monitor"].thread.start()
                st.rerun()
            return
        if st.button("Stop and clear monitoring history"):
            monitor.stop.set()
            state.pop("monitor")
            st.rerun()
    panel(monitor)


def incident_panel(monitor):
    items = monitor.incident_list()
    unresolved = [item for item in items if item["status"] != "Resolved"]
    with st.container(border=True):
        st.subheader("Incidents")
        st.caption(f"{len(unresolved)} active / {len(items) - len(unresolved)} resolved in this session")
        if not items:
            st.write("No alerts or application failures recorded yet.")
            return
        show_all = st.checkbox("Include resolved incidents", value=False)
        visible = unresolved + [i for i in items if i["status"] == "Resolved"] if show_all else unresolved
        if not visible:
            st.success("No active incidents. Include resolved incidents to review past events.")
            return
        rows = {i["id"]: i for i in visible}
        def label(uid):
            item = rows[uid]
            return f"#{uid} / {item['status']} / {item['title']} ({item['count']} reports)"
        uid = st.selectbox("Choose an incident", list(rows), format_func=label)
        item = rows[uid]
        if item["status"] != "Resolved":
            st.write(item["tip"])
        with st.expander("Timeline and supporting readings", expanded=True):
            st.caption("Times in UTC. A nearby host reading gives context but cannot prove the cause.")
            for when, message in list(item["timeline"])[-6:]:
                st.text(when[:19].replace("T", " ") + "  " + message)
        if item["status"] == "Resolved":
            return
        if item["status"] == "Open":
            st.button("Start investigation", key=f"investigate-{uid}",
                      on_click=monitor.change_status, args=(uid, "Investigating"))
        if item["kind"] == "failure":
            st.caption("Confirm recovery only after checking that the application works again.")
            st.button("Confirm recovery", key=f"resolve-{uid}",
                      on_click=monitor.change_status, args=(uid, "Resolved"))
        else:
            st.caption("This incident closes automatically when usage returns below the recovery threshold.")


@st.fragment(run_every=5)
def panel(monitor):
    if monitor.stop.is_set():
        st.rerun()
    history, events, active = monitor.snapshot()
    if not monitor.thread.is_alive():
        st.error("Monitoring stopped unexpectedly. Stop and restart the monitor.")
        return
    if monitor.error:
        st.error(monitor.error)
    if not history:
        st.info("Taking the first reading…")
        return
    latest = history[-1]
    st.caption(f"{monitor.system} • Last sample {latest['time']} • {monitor.failure_status}")
    if time.monotonic() - monitor.last > 15:
        st.warning("These readings are stale. Check the monitoring service.")
    for col, key in zip(st.columns(3), LIMITS):
        col.metric(LABELS[key], f"{latest[key]}%", border=True)
    st.caption(f"{latest['free_gib']} GiB free on the system drive. Alerts start at 90% CPU or memory and 95% disk use.")
    for key in active:
        st.warning(f"{LABELS[key]} under sustained pressure. {TIPS[key]}")
    if not active:
        st.info("No sustained resource alerts." if not monitor.pending else "High reading detected. Checking whether it lasts 30 seconds.")
    incident_panel(monitor)
    st.write("**Ask about this session**")
    question = st.text_input("Question", placeholder="Which app is using the most memory?", label_visibility="collapsed")
    if question.strip():
        st.text(answer(question, history, events, active))
    st.caption("Uses recorded readings and event summaries. Ask about CPU, RAM, disk, crashes or recent events.")
    st.write("**Activity feed**")
    for event in sorted(events, key=lambda e: e["time"], reverse=True)[:10]:
        st.text(event["time"][:19].replace("T", " ") + " UTC   " + event["message"])
        st.caption(event["tip"])
    st.write("**Top apps right now**")
    left, right = st.columns(2)
    for col, key, unit in [(left,"cpu","CPU %"),(right,"memory","Memory (MiB)")]:
        apps = latest["top"][key]
        if apps:
            col.dataframe(pd.DataFrame([{"Application": a["name"], unit: a[key]} for a in apps]), hide_index=True)
        else:
            col.caption("Waiting for measurable app usage…")
    st.caption("Processes with the same name are grouped. Shared memory may be counted more than once.")
    if len(history) > 1:
        st.write("**Recent usage (%)**")
        chart = pd.DataFrame(history).set_index("time")[list(LIMITS)].rename(columns=LABELS)
        chart.index = pd.to_datetime(chart.index)
        st.line_chart(chart, height=210)
