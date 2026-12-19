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
