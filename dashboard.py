"""Guided investigation of a single incident, with history available separately."""
import os

import httpx
import pandas as pd
import streamlit as st

st.set_page_config(page_title="Infra Triage", layout="centered")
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


def request(method, path, **kwargs):
    try:
        response = httpx.request(method, BASE + path, timeout=240, **kwargs)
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
        if error.response.status_code == 422:
            st.error("Check the error text, percentages (0 to 100) and whole-number restart count.")
        else:
            st.error("The analysis service returned an error. Check the API terminal for details.")
    except httpx.HTTPError:
        st.error("Connection interrupted. Check Past checks before submitting again.")
    st.stop()


def measurements(item):
    for col, field, label in zip(st.columns(4), FIELDS, LABELS):
        value = item[field]
        suffix = "" if field == "restarts" else "%"
        col.metric(label, "â€”" if value is None else f"{value:g}{suffix}", border=True)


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
            st.warning("Check soon â€” " + ", ".join(reasons) + ".")
        st.caption("POSSIBLE EXPLANATION" if not missing else "CLUE FROM THE LOG")
        st.subheader(title)
        st.write("**What to do first**")
        st.write(step if "." not in doc["id"] else doc["check"])
        st.link_button("Read the troubleshooting reference â†—", doc["url"])
        if result.get("draft"):
            st.write("**Optional AI explanation â€¢ verify against the reference**")
            st.text(result["draft"]["diagnosis"])
            st.caption("Source ID Â· " + result["draft"]["citation"])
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
            st.caption(f"Model vote for the leading category â€¢ {vote:.0%}. This is not the probability that the cause is correct.")
        if result["anomaly"] is not None:
            st.write("Resource use looks unusual compared with training examples." if result["anomaly"]
                     else "Resource use was within the model's usual range. An error can still occur.")
        if evidence.get("details"):
            st.json(evidence["details"])
        st.json(result)
    st.caption(f"Saved as check #{row['id']} in Past checks.")


def history():
    st.subheader("Past checks")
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
        return f"#{uid}  Â·  {row['created_utc'][:16].replace('T', ' ')} UTC  Â·  {row['evidence']['message'][:60]}"
    uid = st.selectbox("Open a saved check", list(by_id), format_func=label)
    row = by_id[uid]
    measurements(row["evidence"])
    show_result(row)
    with st.expander("View trends and all saved checks"):
        df = pd.json_normalize(rows)
        st.write(f"{len(df)} checks Â· {df['result.anomaly'].eq(True).sum()} unusual readings Â· "
                 f"{df['result.severity'].eq('high').sum()} high priority Â· "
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
        name = st.selectbox("1. Choose a sample problem", list(EXAMPLES))
        message, *values = EXAMPLES[name]
        item = dict(source="synthetic", message=message, **dict(zip(FIELDS, values)))
        st.caption("Sample error and readings â€¢ no connection to your computer or cluster")
        st.code(message, language=None)
        measurements(item)
        if None in values:
            st.caption("A dash means no measurement was available.")
    else:
        message = st.text_area("1. Paste the error from your log", max_chars=4096,
                               placeholder="For example, Permission denied opening file",
                               help="Remove passwords, tokens and personal information before submitting.")
        restarts = st.number_input("How many times did the service restart?", 0, 1000000, value=None,
                                   placeholder="Enter 0 if it did not restart")
        with st.expander("Add resource readings if you have them (optional)"):
            st.caption("Use percentages from the time of the error. Leave unknown readings blank.")
            metrics = [col.number_input(label + " (%)", 0.0, 100.0, value=None, placeholder="Unknown")
                       for col, label in zip(st.columns(3), LABELS)]
        item = dict(message=message.strip(), source="manual", restarts=restarts,
                    **dict(zip(FIELDS, metrics)))
    gen = False
    if os.getenv("NO_OLLAMA") != "1" and None not in item.values():
        with st.expander("Optional AI explanation"):
            gen = st.checkbox("Use my local Ollama model", help="Requires Ollama and Qwen. This can take longer.")
    st.caption("Each check saves the submitted text and readings locally. No changes are made to your system.")
    if st.button("2. Check this example" if example else "2. Check my error", type="primary", use_container_width=True):
        if not item["message"] or item["restarts"] is None:
            st.error("Enter the error and the number of restarts. Use 0 only if there were no restarts.")
            return
        with st.spinner("Checking the log and looking for a matching referenceâ€¦"):
            row = request("POST", "/triage", json=item, params={"generate": gen})
        st.session_state.last_check = (item, gen, row)
    previous = st.session_state.get("last_check")
    if previous and previous[:2] == (item, gen):
        st.divider()
        show_result(previous[2])


st.markdown("<style>.stMainBlockContainer{max-width:900px;padding-top:3.5rem} h1,h2,h3{letter-spacing:-.025em}</style>", unsafe_allow_html=True)
st.title("Infra Triage")
st.write("Check a Linux or Kubernetes error, or open Live monitor to track laptop incidents.")
mode = st.radio("Choose a task", ["Try an example", "Check my own log", "Past checks", "Live monitor", "Copilot"],
                horizontal=True, label_visibility="collapsed")
if mode == "Copilot":
    from copilot.panel import render
    render()
elif mode == "Live monitor":
    from triage.live_ui import render
    render()
elif mode == "Past checks":
    history()
else:
    investigate(mode == "Try an example")
