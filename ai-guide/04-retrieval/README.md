# 04 · Retrieval and generation

[Project map](../README.md) · [Search and drafting](../../engine.py) · [Source notes](../../notes.tsv)

**Goal** — Give the engineer a relevant source and a defensible next check.

Despite its filename, each line in `notes.tsv` uses pipes in the order `id|context|check|url`. Use a unique ID. The prefix before the first dot must match a fault label. Each family has two notes. These are original notes linked to public documentation. The app does not crawl those pages at runtime.

The default search ranks notes with TF-IDF. Set `$env:DENSE="1"` in PowerShell before starting the API for normalized MiniLM embeddings and FAISS. The model must be cached or downloaded as described in the [setup guide](../../README.md).

Only accepted complete snapshots can request a local Ollama draft. The next check always comes from the note. The application validates the citation ID and retains the note when generation fails. Treat log text as untrusted input. A matching ID cannot establish that every sentence is supported.

**Check changes** — Test a paraphrase, an unrelated query, conflicting evidence and an invalid citation. Confirm that an unavailable generator leaves the source visible. Review new claims against the linked documentation.
