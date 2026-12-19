"""Local within-reviewer usability pilot. Run with streamlit run evaluation/pilot.py."""
import csv
from io import StringIO
import random
import time
from uuid import uuid4
from pathlib import Path

import streamlit as st

CAP = 120
NOTES = {}
for line in (Path(__file__).resolve().parents[1] / "triage" / "notes.tsv").read_text(encoding="utf-8-sig").splitlines():
    key, context, check, _ = line.split("|")
    NOTES[key] = (context, check)

# Each pair tests similar evidence. Reviewers see each case once.
PAIRS = [
    ("image", "A pod reports ErrImagePull for a newly tagged build.",
     "The application never starts. Pod events show ImagePullBackOff.",
     "Compare the requested image reference and registry pull events.",
     "Inspect the application stack trace.", "Compare filesystem inode use."),
    ("memory", "The container restarted. Its previous termination was OOMKilled.",
     "Last state shows OOMKilled. Memory usage after restart is low.",
     "Compare peak memory, container limits and node pressure at termination.",
     "Inspect the DNS search path.", "Check the image tag."),
    ("network", "A Service refuses connections while its backend pods are Running.",
     "Clients time out through a Service, but can reach a pod directly.",
     "Compare EndpointSlices, selectors and target ports.",
     "Inspect private registry credentials.", "Check free blocks on the log mount."),
    ("permission", "A non-root service cannot read its settings file. Error EACCES.",
     "An app reports Permission denied opening a mounted configuration file.",
     "Check effective identity, permissions and related SELinux denials.",
     "Compare the CPU limit with observed demand.", "Inspect the Service selector."),
]


def schedule(seed):
    rng = random.Random(seed)
    first, second = [], []
    for i, (key, a, b, answer, *others) in enumerate(PAIRS):
        variants = [a, b]
        rng.shuffle(variants)
        for j, block in enumerate((first, second)):
            options = [answer, *others]
            rng.shuffle(options)
            block.append(dict(key=key, prompt=variants[j], variant="A" if variants[j] == a else "B",
                              assisted=bool((i + j + seed) % 2), options=options, answer=answer))
    rng.shuffle(first)
    rng.shuffle(second)
    return first + second


def render():
    st.set_page_config(page_title="Infra Triage · Pilot", layout="centered")
    st.title("Choose the first diagnostic check")
    state = st.session_state
    if "cases" not in state:
        st.write("Eight short lab cases. Four include a curated assistant note. "
                 "Aim for accuracy first. Timing starts when each case is displayed. "
                 "Answers over 120 seconds count as timeouts. No names or logs are collected.")
        st.caption("Results stay in this session unless you download the CSV. Close to withdraw.")
        if st.button("Start pilot", type="primary"):
            state.seed = uuid4().int % 2**32
            state.cases = schedule(state.seed)
            state.rows = []
            st.rerun()
        return
    i = len(state.rows)
    if i == len(state.cases):
        st.success("Pilot complete")
        for mode in ["logs", "assisted"]:
            subset = [r for r in state.rows if r["mode"] == mode]
            mean = sum(r["penalized_seconds"] for r in subset) / len(subset)
            st.write(f"{mode.title()} · {sum(r['correct'] for r in subset)}/{len(subset)} correct"
                     f" · mean time with errors capped {mean:.1f} s")
        buffer = StringIO()
        writer = csv.DictWriter(buffer, fieldnames=state.rows[0].keys())
        writer.writeheader()
        writer.writerows(state.rows)
        st.download_button("Save anonymous results", buffer.getvalue(), "pilot.csv", "text/csv")
        st.caption("Learning, case order and prior experience may affect these results.")
        return
    case = state.cases[i]
    st.progress(i / len(state.cases), text=f"Case {i + 1} of {len(state.cases)}")
    st.subheader(case["prompt"])
    if case["assisted"]:
        st.info(" ".join(NOTES[case["key"]]))
    if "started" not in state:
        state.started = time.perf_counter()
    for j, option in enumerate(case["options"]):
        if st.button(option, key=f"answer-{i}-{j}"):
            elapsed = time.perf_counter() - state.pop("started")
            correct = option == case["answer"] and elapsed <= CAP
            state.rows.append(dict(seed=state.seed, position=i+1, family=case["key"],
                                   variant=case["variant"], mode="assisted" if case["assisted"] else "logs",
                                   correct=int(correct), timeout=int(elapsed > CAP), seconds=round(elapsed, 3),
                                   penalized_seconds=round(elapsed, 3) if correct else CAP))
            st.rerun()


if __name__ == "__main__":
    render()
