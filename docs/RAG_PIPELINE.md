[Infra Triage](../README.md)

# Retrieval and local generation

[triage/notes.tsv](../triage/notes.tsv) contains two original notes for each of seven fault families. Each pipe-delimited row stores an ID, context, diagnostic check and URL. The prefix before the first dot identifies the category. The application indexes the context and check locally.

## Ranking and validation

| Mode | Retrieval | Minimum score |
|---|---|---:|
| Default | Word and bigram TF-IDF with cosine similarity | 0.08 |
| Dense | Normalized MiniLM embeddings and exact FAISS inner product search | 0.25 |

[triage/engine.py](../triage/engine.py) ranks all 14 notes and checks the highest-ranked category against the classifier. The vote must reach 0.40. Disk suggestions also require capacity-related language. These thresholds are heuristics. Agreement can still occur when a log refers to a previous incident.

The optional Qwen prompt includes the message, numeric evidence and selected note. The application checks for a nonempty diagnosis and the selected citation ID, supplies the check directly from the note and retains the URL. A matching ID cannot establish factual accuracy. Review the [generated examples](EVALUATION.md#generated-diagnoses).

## Configure native Python

Start from the [native setup](../README.md#run-locally). The dense encoder is `sentence-transformers/all-MiniLM-L6-v2`. It runs on CPU.

## Enable semantic search

Stop the API and set these variables in its terminal before restarting. The first download requires internet if the model is missing. Clear DOWNLOAD after caching. DENSE=0 selects TF-IDF. On low-memory machines run evaluation and the UI separately.

```powershell
$env:DENSE="1"
$env:DOWNLOAD="1"
$env:OMP_NUM_THREADS="2"
.\.venv\Scripts\python -m evaluation.evaluate
.\.venv\Scripts\python -m uvicorn api:app
```

`evaluation/evaluate.py` writes results/results_current.json and preserves the release snapshot. Set DENSE=1 to include both retrieval methods. The optional local generator uses Ollama on loopback. With Ollama running, run `ollama pull qwen2.5:1.5b` if absent and select **Draft with local Ollama**. Check every generated statement against the linked material. A failed or malformed response leaves the note available.

## Dashboard assistant

Open Assistant from the top navigation. On desktop the chat sits beside the workspace. On small screens it follows the workspace. Choose a suggested question or type a question and press Enter. Select Include sample error to ask about the chosen example. For pasted logs or saved checks, inclusion is opt-in. Remove secrets before entering text because masking is best effort.

The dashboard searches its own local copy of the notes without writing a case to the database. It uses TF-IDF by default. Set DENSE=1 in the dashboard environment for the optional cached MiniLM and FAISS index. If initialization fails, the assistant falls back to keyword retrieval. The answer labels the retrieval method. A short follow-up can reuse the previous source. Questions without a matching reference prompt for more evidence.

Local AI sends the question, selected context and matching note to Ollama on loopback. A missing or invalid model response falls back to the original note. Reference links and next checks come from the note. Citation validation checks the identifier, not factual correctness. The last ten turns stay in Streamlit session state until cleared or the session ends.

## Live evidence

On the local Copilot and active Live monitor pages, Use live readings connects the sidebar to fresh data when a question is submitted. The assistant selects a topic using the question and measured pressure, retrieves a host note with TF-IDF and shows timestamped evidence. For workloads it uses the named flagged resource or the first flagged one. Host readings expire after 15 seconds. A connector drops stale readings after 35 seconds. App names, recent failure summaries and workload names may appear in chat and be sent to local Ollama. Turn off live readings for general documentation questions. Clear chat to discard earlier replies. The assistant has no execution tools.
