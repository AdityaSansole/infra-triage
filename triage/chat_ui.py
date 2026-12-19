"""A session-local right panel that reruns separately from the workspace."""
import os
from urllib.parse import urlparse

import streamlit as st

from triage.design import section
from triage.masking import clean


def reply(result):
    with st.chat_message("assistant", avatar=":material/auto_awesome:"):
        st.text(result["answer"])
        if "source" in result:
            doc = result["source"]
            st.markdown("**Next check**")
            st.text(result["check"])
            st.markdown(f"[{doc['id']} / {urlparse(doc['url']).hostname}]({doc['url']})")
            st.caption(result["mode"] + "  /  " + result["index"])
        if result.get("offline"):
            st.caption("No validated Ollama answer. Showing the reference instead.")


@st.fragment
def chat(context, label):
    turns = st.session_state.setdefault("rag_turns", [])
    section("Triage assistant", "M12 2l2.5 7.5L22 12l-7.5 2.5L12 22l-2.5-7.5L2 12l7.5-2.5z")
    st.caption("RAG  /  Linux and Kubernetes documentation")
    if context:
        attach = st.checkbox("Include " + label, value=label == "sample error", key="attach_" + label,
                             help="Use only the error text. Remove sensitive details first.")
    else:
        attach = False
    generate = False
    if os.getenv("NO_OLLAMA") != "1":
        generate = st.toggle("Local AI", value=True, key="rag_ai",
                             help="Use Ollama to explain the retrieved note. Turn off for instant reference lookup.")
    log = st.container(height=342, border=False)
    prompt = st.chat_input("Ask about an error...", max_chars=500, key="rag_prompt")
    if turns and st.button("Clear chat", icon=":material/delete_outline:", key="clear_rag"):
        turns.clear()
        st.rerun()
    if not turns and not prompt:
        with log:
            st.markdown("**What are you troubleshooting?**")
            st.caption("Choose a question or type your own below. Answers include a source when a note matches.")
            suggestions = ["Why is my pod in CrashLoopBackOff?", "What does OOMKilled mean?", "Why is permission denied?"]
            if attach:
                suggestions[0] = "What should I check first for this error?"
            for q in suggestions:
                if st.button(q, key="ask_" + q, use_container_width=True):
                    prompt = q
    if prompt and prompt.strip():
        from triage.assistant import respond
        previous = turns[-1][1].get("source", {}).get("id", "") if turns else ""
        with st.spinner("Looking up documentation..."):
            response = respond(prompt, context if attach else "", previous, generate)
        turns.append((clean(prompt), response, label if attach else ""))
        del turns[:-10]
        st.rerun()
    with log:
        for q, result, attached in reversed(turns):
            with st.chat_message("user", avatar=":material/person:"):
                st.text(q)
                if attached:
                    st.caption("Included " + attached)
            reply(result)
