"""Guided investigation of a single incident, with history available separately."""
from html import escape
import os

import httpx
import pandas as pd
import streamlit as st

from triage.chat_ui import chat
from triage.access import headers
from triage.design import banner, section, shell, snapshot

st.set_page_config(page_title="Infra Triage", layout="wide", page_icon=":material/monitor_heart:")
BASE = os.getenv("API_URL", "http://127.0.0.1:8000").rstrip("/")
EXAMPLES = {
    "My container ran out of memory": ("OOMKilled memory limit", 42, 98, 56, 3),
    "My container keeps restarting": ("CrashLoopBackOff startup failure", 40, 38, 54, 5),
    "My container image won't download": ("ImagePullBackOff registry unavailable", None, None, None, 0),
    "My CPU usage is high": ("high cpu utilization", 98, 40, 50, 0),
    "My service refuses connections": ("service connection refused", 28, 45, 48, 0),
    "My app can't save files": ("no space left on device", 20, 45, 99, 0),
    "My app can't open a file": ("permission denied opening file", 10, 30, 48, 0),
    "An unrelated device disconnected": ("USB device disconnected", 25, 45, 38, 0),
}
GUIDANCE = {
    "memory": ("The container ran out of memory", "Find the memory limit for this container. Compare it with the highest memory usage just before the restart. If the limit looks sufficient, check whether the whole machine was short of memory."),
    "image": ("The image download failed", "Open the pod's Events section. Check the image name and version first. If the event says access was denied, check whether the pod can use the registry credentials."),
    "crash": ("The container keeps restarting", "Read the previous container's last log lines. Look for the first error before it stopped, then check the exit code and health checks."),
    "cpu": ("The workload may be hitting its CPU limit", "Compare CPU use with the configured limit over several minutes. Check whether requests slowed down at the same time."),
    "network": ("Traffic may not be reaching the app", "Check that the Service selects the right pods and that its target port matches the port the app listens on."),
    "disk": ("The affected filesystem may be full", "Check the exact folder where the write failed. Check both free space and available file entries (inodes). A different disk may still have space."),
    "permission": ("The service may lack file access", "Identify the user running the service. Check that user can enter each parent folder and access the file. If those permissions look right, check for SELinux denials."),
}
FIELDS = ("cpu", "memory", "disk", "restarts")
LABELS = ("CPU", "Memory", "Disk", "Restarts")


class ServiceUnavailable(Exception):
    pass


def request(method, path, **kwargs):
    try:
        response = httpx.request(method, BASE + path, timeout=240, headers=headers(BASE), trust_env=False, **kwargs)
        response.raise_for_status()
        return response.json()
    except httpx.ConnectError:
        st.error("The dashboard is open, but it cannot reach the analysis service.")
        if BASE == "http://127.0.0.1:8000":
            st.write("Open a second terminal in the project folder. Start the service and leave it running.")
            st.code("python -m uvicorn api:app --host 127.0.0.1 --port 8000", language="bash")
        else:
            st.write("Check the API_URL setting and whether the API container is running.")
        st.info("Once the service starts, repeat your last action.")
    except httpx.TimeoutException:
        st.error("The service took too long. Check Past checks before submitting again.")
    except httpx.HTTPStatusError as error:
        if error.response.status_code == 401:
            st.error("API authentication failed. Check TRIAGE_API_TOKEN and restart both services.")
        elif error.response.status_code == 429:
            st.warning("Request limit reached. Please wait one minute.")
        elif error.response.status_code == 422:
            st.error("Check the error text, percentages (0 to 100) and whole-number restart count.")
        else:
            st.error("The analysis service returned an error. Check the API terminal for details.")
    except httpx.HTTPError:
        st.error("Connection interrupted. Check Past checks before submitting again.")
    raise ServiceUnavailable()


def measurements(item):
    for col, field, label in zip(st.columns(4), FIELDS, LABELS):
        value = item[field]
        suffix = "" if field == "restarts" else "%"
        col.metric(label, "—" if value is None else f"{value:g}{suffix}", border=True)


def show_result(row):
    result, evidence = row["result"], row["evidence"]
    doc = result["source"]
    missing = result.get("missing_metrics", [])
    if missing:
        names = ", ".join(missing).replace("cpu", "CPU")
        st.warning(f"Missing readings for {names}. Only the error text was checked. Resource use and urgency could not be assessed.")
    if result["status"] == "no alert":
        st.success("No warning signs found in this check.")
        st.write("If the problem continues, collect another reading while it happens.")
    elif doc:
        category = result.get("suggestion") or result["prediction"]
        title, step = GUIDANCE.get(category, (doc["context"], doc["check"]))
        if result["severity"] == "high":
            reasons = [f"{label} at {evidence[key]:g}%" for key, label in zip(FIELDS, LABELS)
                       if key != "restarts" and evidence[key] >= 95]
            if evidence["restarts"] >= 4:
                reasons.append(f"{evidence['restarts']} restarts")
            st.warning("Check soon — " + ", ".join(reasons) + ".")
        st.caption("POSSIBLE EXPLANATION" if not missing else "CLUE FROM THE LOG")
        st.subheader(title)
        st.write("**What to do first**")
        st.write(step if "." not in doc["id"] else doc["check"])
        st.link_button("Read the troubleshooting reference ↗", doc["url"])
        if result.get("draft"):
            st.write("**Optional AI explanation • verify against the reference**")
            st.text(result["draft"]["diagnosis"])
            st.caption("Source ID · " + result["draft"]["citation"])
        if result.get("generation_error"):
            st.info("The local AI explanation was unavailable. You can still use the documented check.")
    else:
        st.info("There isn't enough evidence to suggest a cause.")
        st.write("Find the first error just before the problem started. Include the affected service and nearby warning messages, then run a new check.")
    with st.expander("How was this result reached?"):
        st.text(evidence["message"])
        if doc:
            st.write(doc["context"])
            st.write(doc["check"])
        vote = result.get("text_vote", result.get("vote"))
        if vote is not None:
            st.caption(f"Model vote for the leading category • {vote:.0%}. This is not the probability that the cause is correct.")
        if result["anomaly"] is not None:
            st.write("Resource use looks unusual compared with training examples." if result["anomaly"]
                     else "Resource use was within the model's usual range. An error can still occur.")
        if evidence.get("details"):
            st.json(evidence["details"])
        st.json(result)
    st.caption(f"Saved as check #{row['id']} in Past checks.")


def history():
    section("Past checks", "M3 11a9 9 0 1 1 2 7M3 5v6h6m3-4v5l3 2")
    st.caption("Up to 200 recent submissions. Each row is a saved check. Several checks can describe the same problem.")
    refresh, demo = st.columns(2)
    refresh.button("Refresh", use_container_width=True)
    if demo.button("Add 16 demo snapshots", use_container_width=True):
        request("POST", "/demo")
    rows = request("GET", "/history")
    if not rows:
        st.info("No checks saved yet. Choose Try an example above to get started.")
        return
    sources = list(dict.fromkeys(row["evidence"]["source"] for row in rows))
    source = st.selectbox("Filter by source", [None, *sources], format_func=lambda x: x or "All sources")
    if source is not None:
        rows = [row for row in rows if row["evidence"]["source"] == source]
    by_id = {row["id"]: row for row in rows}
    def label(uid):
        row = by_id[uid]
        return f"#{uid}  ·  {row['created_utc'][:16].replace('T', ' ')} UTC  ·  {row['evidence']['message'][:60]}"
    uid = st.selectbox("Open a saved check", list(by_id), format_func=label)
    row = by_id[uid]
    measurements(row["evidence"])
    show_result(row)
    st.session_state.rag_context = (row["evidence"]["message"], f"saved check #{uid}")
    with st.expander("View trends and all saved checks"):
        df = pd.json_normalize(rows)
        st.write(f"{len(df)} checks · {df['result.anomaly'].eq(True).sum()} unusual readings · "
                 f"{df['result.severity'].eq('high').sum()} high priority · "
                 f"{df['result.severity'].eq('review').sum()} need review")
        metrics = df.set_index("id")[[f"evidence.{f}" for f in FIELDS[:3]]].sort_index()
        if metrics.notna().any().any():
            metrics.columns = LABELS[:3]
            st.write("**Resource use by check number (%)**")
            st.line_chart(metrics.astype(float))
        st.write("**Model predictions before evidence checks**")
        st.bar_chart(df["result.prediction"].fillna("unscored").value_counts())
        st.write("**Checks per hour by priority (UTC)**")
        df["hour"] = pd.to_datetime(df.created_utc, format="mixed", utc=True).dt.floor("h")
        st.bar_chart(pd.crosstab(df.hour, df["result.severity"]))
        st.dataframe(df[["id","created_utc","evidence.source","evidence.message","result.severity"]], hide_index=True)


def investigate(example):
    if example:
        left, right = st.columns([1.18, 1], gap="medium")
        form = left.container(key="case")
        with form:
            section("Incident details", "M4 4h16v16H4zM8 9l3 3-3 3m5 0h3")
            name = st.selectbox("Sample scenario", list(EXAMPLES))
            message, *values = EXAMPLES[name]
            item = dict(source="synthetic", message=message, **dict(zip(FIELDS, values)))
            st.markdown(f'<div class="terminal"><span>&gt;_</span>{escape(message)}</div>', unsafe_allow_html=True)
        with right.container(key="snapshot"):
            snapshot(values)
    else:
        form = st.container(key="case")
        with form:
            section("Incident details", "M4 4h16v16H4zM8 9l3 3-3 3m5 0h3")
            st.caption("Remove credentials and personal information before submitting.")
            message = st.text_area("Error log", max_chars=4096, height=140,
                                   placeholder="Paste the error and any nearby warnings here...")
            restarts = st.number_input("Service restarts", 0, 1000000, value=None,
                                       placeholder="Enter 0 if the service did not restart")
            with st.expander("Add resource readings (optional)"):
                st.caption("Enter percentages at the time of the error. Leave unknown values blank.")
                metrics = [col.number_input(label + " (%)", 0.0, 100.0, value=None, placeholder="Unknown")
                           for col, label in zip(st.columns(3), LABELS)]
            item = dict(message=message.strip(), source="manual", restarts=restarts,
                        **dict(zip(FIELDS, metrics)))
    st.session_state.rag_context = (item["message"], "sample error" if example else "log text")
    with form:
        gen = False
        if os.getenv("NO_OLLAMA") != "1" and None not in item.values():
            gen = st.checkbox("Include an AI explanation", help="Uses local Ollama with Qwen. May take longer.")
        submitted = st.button("Run diagnosis", icon=":material/troubleshoot:", type="primary", use_container_width=True)
        st.caption("Checks are saved locally. Your system stays unchanged.")
    if submitted:
        if not item["message"] or item["restarts"] is None:
            st.error("Enter the error text and restart count. Use 0 if there were no restarts.")
            return
        with st.spinner("Checking the log and finding relevant documentation..."):
            row = request("POST", "/triage", json=item, params={"generate": gen})
        st.session_state.last_check = (item, gen, row)
    previous = st.session_state.get("last_check")
    if previous and previous[:2] == (item, gen):
        with st.container(key="outcome"):
            show_result(previous[2])


def require_login():
    password = os.getenv("TRIAGE_DASHBOARD_PASSWORD")
    if password is None:
        return
    import secrets
    import time
    if len(password) < 12:
        st.error("Choose a dashboard password of at least 12 characters and restart.")
        st.stop()
    if time.monotonic() < st.session_state.get("signed_in_until", 0):
        if st.button("Sign out"):
            st.session_state.clear()
            st.rerun()
        return
    if "signed_in_until" in st.session_state:
        st.session_state.clear()
    with st.form("login", clear_on_submit=True):
        st.title("Infra Triage")
        supplied = st.text_input("Dashboard password", type="password")
        if st.form_submit_button("Sign in", type="primary"):
            if secrets.compare_digest(supplied.encode(), password.encode()):
                st.session_state.signed_in_until = time.monotonic() + 3600
                st.rerun()
            st.error("Sign-in failed.")
    st.stop()


require_login()
mode, opened = shell()
telemetry = None
st.session_state.rag_context = ("", "")
if opened:
    main, right = st.columns([2.45, 1], gap="medium")
else:
    main = st.container()
with main:
    banner(mode)
    try:
        if mode in ("Try an example", "Check my own log"):
            investigate(mode == "Try an example")
        else:
            with st.container(key="page"):
                if mode == "Copilot":
                    from copilot.panel import render
                    telemetry = render()
                elif mode == "Live monitor":
                    from triage.live_ui import render
                    telemetry = render()
                else:
                    history()
    except ServiceUnavailable:
        pass
if opened:
    with right.container(key="ragpanel"):
        chat(*st.session_state.rag_context, telemetry=telemetry)
