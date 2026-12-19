import os

import streamlit as st

from copilot.client import request


def render():
    st.subheader("Infrastructure copilot")
    if os.getenv("NO_HOST_MONITOR") == "1" or st.context.ip_address not in ("127.0.0.1", "::1", "::ffff:127.0.0.1"):
        st.info("Use the native dashboard on localhost to see this computer.")
        return
    st.caption("This view follows the background service. It has its own session, separate from Live monitor.")
    live()


@st.fragment(run_every=5)
def live():
    data = request()
    if "error" in data:
        st.info("Start the background service in another terminal from the project folder. This page reconnects automatically.")
        st.code("python -m copilot", language="bash")
        st.caption("Add --docker to include local containers. Press Ctrl+C in that terminal to stop monitoring.")
        return
    r = data["reading"]
    if r:
        st.caption(data["system"] + " · " + r["time"])
        for col, key in zip(st.columns(3), ("cpu", "memory", "disk")):
            col.metric(key.upper(), f"{r[key]}%", border=True)
        for item in data.get("near_limit", []):
            st.info(f"{item['resource']} is near its alert threshold "
                    f"({item['used']}% used, threshold {item['limit']}%).")
        for item in data.get("pressure", []):
            duration = "Sustained for at least 30 seconds" if item["sustained"] else "High on this reading"
            st.warning(f"{item['resource']} is at {item['used']}% (limit {item['limit']}%). "
                       f"{duration}. {item['tip']}")
        for text in data["forecast"]:
            st.warning("Experimental forecast. " + text)
        if not data["forecast"]:
            st.caption("Trend alerts need 24 continuous readings. Sudden spikes can occur without warning.")
    st.caption(data["message"])
    for name, source in data["sources"].items():
        st.text(name + " · " + source["status"])
        if source["items"]:
            st.dataframe(source["items"], hide_index=True)
        for change in source["changes"][:4]:
            st.text(change)
    items = {i["id"]: i for i in data["incidents"]}
    st.write("**Investigate a host issue**")
    uid = st.selectbox("Choose a topic", [0, *items], format_func=lambda i: f"#{i} {items[i]['title']}" if i else "Current system readings")
    if uid:
        st.write(items[uid]["tip"])
        for when, message in items[uid]["timeline"][-6:]:
            st.text(when + "  " + message)
    with st.form("copilot-question"):
        question = st.text_input("Your question", placeholder="Which app uses the most memory?", max_chars=400)
        generate = st.checkbox("Explain this incident using local Ollama", disabled=not uid)
        if st.form_submit_button("Ask", type="primary"):
            payload = dict(question=question.strip() or ("Explain this incident" if uid else "System health"),
                           incident=uid or None, generate=bool(uid and generate))
            st.session_state.copilot_reply = uid, payload["question"], request(payload)
    previous = st.session_state.get("copilot_reply")
    if previous and previous[0] == uid:
        st.text(previous[1])
        reply = previous[2]
        st.text(reply.get("answer") or reply.get("error"))
        if reply.get("hypothesis"):
            st.caption("Local model hypothesis · verify against the timeline")
            st.text(reply["hypothesis"])
            st.caption(reply["source"])
    st.write("**Recent activity**")
    for event in data["events"][:6]:
        st.text(event["time"] + "  " + event["message"])
