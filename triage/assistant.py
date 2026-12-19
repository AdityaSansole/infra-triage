"""Read-only troubleshooting chat. Sources always come from the local note index."""
from functools import lru_cache
import re

import httpx

from triage.engine import NOTES, Search, draft, search
from triage.masking import clean


@lru_cache(maxsize=1)
def fallback_index():
    return Search(False)


def respond(question, incident="", previous="", generate=True):
    question = clean(question)
    incident = clean(incident)
    followup = re.search(r"\b(it|this|that|those|these|next|why|more|them)\b", question, re.I)
    if not question:
        return {"answer": "Enter a troubleshooting question."}
    try:
        index = search()
    except (ImportError, OSError, RuntimeError, ValueError):
        index = fallback_index()

    def match(query):
        doc, score = index.rank(query)[0]
        return doc if score >= (0.32 if index.dense else 0.12) else None

    # Generic words like "error" otherwise match the filesystem note.
    terms = re.sub(r"\b(check|first|error|errors|problem|issue|help|explain|fix|should|next)\b",
                   " ", question, flags=re.I)
    doc = match(terms)
    attached = match(incident) if incident else None
    if not doc and (followup or re.search(r"\b(check|error|problem|issue|fix|explain)\b", question, re.I)):
        doc = attached
    if doc and attached and doc["category"] != attached["category"]:
        incident = ""
    if not doc and followup:
        doc = NOTES.get(previous)
    if not doc:
        return {"answer": "I couldn't find a reliable reference. Include an error such as OOMKilled, permission denied or connection refused."}
    return explain(question, incident, doc, "FAISS" if index.dense else "TF-IDF", generate)


def explain(question, incident, doc, method, generate):
    result = dict(answer=doc["context"], check=doc["check"], source=doc,
                  mode="Reference", index=method)
    if generate:
        try:
            result["answer"] = draft(dict(question=question, incident=incident), doc, chat=True)["diagnosis"]
            result["mode"] = "Local AI"
        except (httpx.HTTPError, ValueError):
            result["offline"] = True
    return result
