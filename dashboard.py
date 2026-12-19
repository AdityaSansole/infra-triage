import os
import httpx
import pandas as pd
import streamlit as st

st.set_page_config(page_title="Infra Triage", layout="wide", initial_sidebar_state="expanded")
base = os.getenv("API_URL", "http://127.0.0.1:8000")
st.markdown("""
<style>
  .stMainBlockContainer {padding-top: 3.8rem; padding-bottom: 2rem; max-width: 1440px}
  [data-testid="stSidebarUserContent"] {padding-top: 2.6rem}
  [data-testid="stMetric"] {border-top: 3px solid #158a88}
  [data-testid="stMetricValue"] {font-variant-numeric: tabular-nums}
  [data-testid="stSidebar"] [data-testid="stForm"] {border: 0; padding: 0}
  h1, h2, h3 {letter-spacing: -0.025em}
</style>
""", unsafe_allow_html=True)
st.title("Infra Triage")
st.caption("Linux and Kubernetes incident review   /   Read-only recommendations")


def request(method, path, **kwargs):
    try:
        r = httpx.request(method, base + path, timeout=240, **kwargs)
        r.raise_for_status()
        return r.json()
    except httpx.HTTPError as exc:
        st.error(f"Check the API and input fields. {exc}")
        st.stop()


with st.sidebar:
    st.header("New snapshot")
    st.caption("Submit sanitized evidence only. Metrics are percentages.")
    with st.form("snapshot"):
        message = st.text_area("Event or log", "OOMKilled memory limit", max_chars=4096)
        missing = st.multiselect("Unavailable measurements", ["cpu", "memory", "disk"])
        cpu = st.slider("CPU", 0, 100, 42)
        memory = st.slider("Memory", 0, 100, 98)
        disk = st.slider("Disk", 0, 100, 56)
        restarts = st.number_input("Restarts", 0, 1000000, 3)
        gen = st.checkbox("Draft with local Ollama", disabled=os.getenv("NO_OLLAMA") == "1" or bool(missing))
        if st.form_submit_button("Analyze", type="primary", use_container_width=True):
            snapshot = dict(message=message, cpu=cpu, memory=memory, disk=disk, restarts=restarts)
            snapshot.update(dict.fromkeys(missing))
            request("POST", "/triage", params={"generate": gen}, json=snapshot)
    if st.button("Add 16 demo snapshots"):
        request("POST", "/demo")
    st.button("Refresh")

rows = request("GET", "/history")
if not rows:
    st.info("Analyze a snapshot or load the demo from the sidebar.")
    st.stop()
df = pd.json_normalize(rows)
filters, selection = st.columns(2)
source = filters.selectbox("Evidence source", ["All sources", *df["evidence.source"].unique()])
if source != "All sources":
    df = df[df["evidence.source"] == source]
a, b, c, d = st.columns(4)
a.metric("Snapshots", len(df), border=True)
b.metric("Anomalies", int(df["result.anomaly"].eq(True).sum()), border=True)
c.metric("High priority", int((df["result.severity"] == "high").sum()), border=True)
d.metric("Needs evidence", int((df["result.severity"] == "review").sum()), border=True)
labels = {r["id"]: f'#{r["id"]}   /   {r["evidence"]["source"]}   /   {r["evidence"]["message"][:52]}' for r in rows}
uid = selection.selectbox("Inspect case", df.id.tolist(), format_func=labels.get)
case = next(r for r in rows if r["id"] == uid)
result = case["result"]
category = result.get("suggestion") or result["prediction"] or "Unscored"
if result["severity"] == "review" and not result.get("source"):
    category = "Review required"
st.subheader(f'{category.title()} · {result["status"]}')
st.code(case["evidence"]["message"], language=None)
vote = "Unscored" if result["vote"] is None else f'Forest vote {result["vote"]:.0%}'
st.caption(f'{vote}  /  Priority {result["severity"]}  /  {case["created_utc"]}')
if case["evidence"].get("details"):
    st.json(case["evidence"]["details"])
doc = result["source"]
if result.get("missing_metrics"):
    st.warning("Missing percentages for " + ", ".join(result["missing_metrics"]) +
               ". Review only. Resource scoring and generation skipped.")
if doc:
    st.write(doc["context"])
    st.info(doc["check"])
    st.link_button("Open supporting documentation", doc["url"])
    if result["draft"]:
        st.write("Generated hypothesis · verify before use")
        st.text(result["draft"]["diagnosis"])
        st.caption("Citation ID · " + result["draft"]["citation"])
    if "generation_error" in result:
        st.warning(result["generation_error"])
elif result["severity"] == "review" and not result.get("missing_metrics"):
    st.warning("Collect matching events, previous logs and resource history before drawing conclusions.")
a, b = st.columns(2)
a.subheader("Resource history (%)")
metrics = df.set_index("id")[["evidence.cpu", "evidence.memory", "evidence.disk"]].sort_index()
if metrics.isna().all().all():
    a.caption("No measured percentages in this selection.")
else:
    a.line_chart(metrics.astype(float).rename(columns=lambda key: key.split(".")[-1].title()), height=240)
b.subheader("Predicted classes")
b.bar_chart(df["result.prediction"].fillna("unscored").value_counts(), color="#158a88", height=240)
st.subheader("Alerts per hour (UTC)")
df["hour"] = pd.to_datetime(df.created_utc, format="mixed", utc=True).dt.floor("h")
st.bar_chart(pd.crosstab(df.hour, df["result.severity"]))
st.subheader("Latest snapshots · up to 200")
st.dataframe(df[["id", "created_utc", "evidence.source", "evidence.message", "result.prediction",
                 "result.anomaly", "result.severity"]], hide_index=True)
