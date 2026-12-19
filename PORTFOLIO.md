# Presenting Infra Triage

## Résumé bullets

Use the bullets you can reproduce and explain. Keep the synthetic qualification when shortening them. Describe your own changes and disclose AI assistance when asked.

- Built a FastAPI and Streamlit prototype for seven Linux and Kubernetes fault families, achieving 0.932 macro-F1 on 160 synthetic test snapshots spanning 16 held-out message templates.
- Compared TF-IDF with MiniLM and FAISS across 14 authored queries on 14 documentation notes. Measured first-choice category matches of 11/14 and 13/14 respectively and integrated citation-checked local Qwen drafts.
- Evaluated Isolation Forest against 140 simulated faults and 20 healthy snapshots. Found 36.4% recall and a 10% false-positive rate, motivating separate anomaly and classification signals.

- Reproduced seven Kubernetes fault scenarios and verified replacement recovery after each. Added a text-only review path that suggested the correct family for five of six incomplete lab snapshots and deferred one.
- Deployed FastAPI, PostgreSQL and Streamlit with Docker Compose, verified persistence after service restarts and tested the review workflow with 100 passing automated tests across the project.

[Measured results and limitations](EVALUATION.md) · [Lab evidence](ANTIGRAVITY_PHASE3B_REPORT.md)

## A 60-second project explanation

“I built Infra Triage to help a support engineer choose the next diagnostic check. The most useful finding came from running a Kubernetes lab. Six of eight observations lacked complete metrics, often because the container never started. Filling in a zero would make a missing measurement look real.

“I added a text-only Random Forest and required its category to agree with the retrieved documentation before suggesting a check. On those six observations the assistant suggested the right family five times and withheld one suggestion. All six stayed in the review queue. I would next test on new workloads and measure how often engineers reach the right check with and without the suggestion.”

## Live demonstration

Start with the [three-case demo](DEMO.md). Explain why an OOM kill can coexist with an ordinary anomaly score. Remove the disk measurement and show that a text suggestion can survive while resource scoring stops. Finish with the USB event. The classifier voted for disk, yet there was no storage-capacity evidence. Show how the application blocks that advice. Explain the difference between a model vote, a supported hypothesis and a verified cause.

## Interview rehearsal

**1. What did the system actually diagnose?**

It classified symptoms and proposed a next check. A memory termination alone cannot tell whether an application leaked, a limit was too low or the node was pressured. I would compare peaks, limits and node events before claiming a cause.

**2. What makes this useful in support?**

The engineer sees the original masked observation, uncertainty, a source and the next discriminating check in one case. The measurable business question is whether those details shorten the time to a correct decision. That still needs a user study.

**3. Why can a resource anomaly detector miss a real incident?**

An image fetch failure can occur before the container uses CPU or memory. In the synthetic benchmark the forest caught 51 of 140 incidents. I would add event rates and split results by symptom before tuning thresholds.

**4. How could the classifier score be misleading?**

There are only two test messages per class. Many rows share wording, and synthetic restart counts strongly predict two classes. The split removes exact message overlap, but the same generator produced both sets. Real validation requires independent workloads and later time periods.

**5. Why macro-F1?**

Each class contributes equally. I would inspect individual recall too. CPU recall was only 50%, which the aggregate obscures. For operational priorities I would also measure the cost of missed critical cases.

**6. How does the transformer help?**

Self-attention represents a token in the context of other tokens. MiniLM pools contextual representations into a sentence vector. Normalized dot products retrieve related wording such as RAM and memory. Two additional first-place hits on a tiny test are promising, with limited evidence for generalization.

**7. How do you control hallucinations?**

The classifier and retriever must agree. A structured output constrains citation IDs. The application supplies URLs, shows source notes and abstains on weak evidence. A valid ID can still accompany an unsupported claim, so human review remains essential.

**8. What is the difference between CrashLoopBackOff and ImagePullBackOff?**

The former indicates repeated exits and delayed restarts. Read previous logs and termination details. The latter concerns retrieving the image. Start with pod events and the registry reference. Application logs may never exist.

**9. How do you investigate a permission denial on RHEL?**

Check process identity, directory traversal and ownership, then match the time and resource to SELinux AVC evidence. Verify expected labels and policy. Disabling enforcement would hide the cause and weaken isolation.

**10. How would you prevent double counting in SQL?**

Group by resource UID, container and symptom. Use LAG over event time to identify gaps exceeding the incident window, then a cumulative sum to assign episode IDs. Validate across restarts and pod replacements. The prototype currently counts snapshots.

**11. What is the strongest counterexample to your design?**

An OOM kill followed by a restart delay can produce two valid labels. A single-class model might select the symptom and hide the initiating event. I would preserve event order, support multiple labels and test causal hypotheses against independent measurements.

**12. What would you contribute upstream?**

First reproduce a narrow issue with synthetic fixtures. Check contributor guidance and existing issues. Submit a focused test or documentation improvement with expected and actual behavior. Claim a contribution only after doing the work.

**13. What did you change after testing deployment?**

The first request reached the API before it was ready. I added a readiness check that reads a history row, made the UI wait for the API and verified that PostgreSQL retained the case after restarting the database and API.

**14. What would you say to the customer?**

“The previous container was terminated because of memory pressure. We need its peak usage, configured limit and node events to distinguish the possible causes. Please confirm whether the restart interrupted requests. I'll compare those signals before recommending a change.”

**15. How did you evaluate the LLM?**

Seven synthetic drafts cited the selected note. Six met the full content rubric. The image-pull answer overstated one possible cause. The application now supplies the next check from a curated note, and a human still needs to verify the diagnosis. The pilot was too small to measure productivity.

**16. How did you use coding assistants?**

Describe which parts you personally designed, ran and reviewed. Credit the coding agents for implementation and testing work they performed. Be prepared to trace one request in the code and explain or reproduce a failure independently.
