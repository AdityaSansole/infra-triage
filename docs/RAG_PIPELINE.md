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
