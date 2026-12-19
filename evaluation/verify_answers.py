"""Use isolated SQLite, real HTTP and local Ollama. No lab logs go to the generator."""
import json
import os
import socket
import tempfile
import threading
import time
from pathlib import Path

import httpx
import numpy as np
import uvicorn

CASES = {
    "memory": ("OOMKilled memory limit", 20, 99, 40, 3),
    "disk": ("no space left on device", 20, 45, 99, 0),
    "permission": ("permission denied opening file", 10, 30, 48, 0),
    "image": ("ImagePullBackOff registry unavailable", 6, 25, 36, 0),
    "network": ("service connection refused", 28, 45, 48, 0),
    "cpu": ("high cpu utilization", 98, 40, 50, 0),
    "crash": ("CrashLoopBackOff startup failure", 40, 38, 54, 5),
}
UNKNOWN = ["Certificate expired during TLS handshake", "NTP clock drift on host",
           "Waiting for a spreadsheet export", "USB device disconnected",
           "Unexpected timezone in audit record", "Database deadlock detected"]


def verify(port):
    rows = []
    from triage.access import headers
    with httpx.Client(headers=headers("http://127.0.0.1:8000"), base_url=f"http://127.0.0.1:{port}", timeout=210, trust_env=False) as client:
        def post(message, cpu, memory, disk, restarts):
            start = time.perf_counter()
            response = client.post("/triage?generate=true", json=dict(
                message=message, cpu=cpu, memory=memory, disk=disk, restarts=restarts))
            response.raise_for_status()
            result = response.json()["result"]
            return dict(message=message, seconds=round(time.perf_counter()-start, 3),
                        source=result["source"], draft=result["draft"], status=result["status"])

        for label, args in CASES.items():
            row = dict(expected=label, **post(*args))
            rows.append(row)
            print(label, row["seconds"], bool(row["draft"]), flush=True)
        for query in UNKNOWN:
            rows.append(dict(expected=None, **post(query, 25, 45, 38, 0)))
    known = [r for r in rows if r["expected"]]
    outputs = [r for r in known if r["draft"]]
    return dict(model=os.getenv("MODEL", "qwen2.5:1.5b"), retrieval="lexical",
                known=len(known), generated=len(outputs),
                correct_category=sum(bool(r["source"]) and r["source"]["category"] == r["expected"] for r in known),
                matched_ids=sum(r["source"]["id"] == r["draft"]["citation"] for r in outputs),
                unknown=len(UNKNOWN), unknown_deferred=sum(not r["source"] and r["status"]=="insufficient evidence"
                                                          for r in rows if not r["expected"]),
                generated_seconds_p50_p95=np.percentile([r["seconds"] for r in outputs], [50,95]).tolist()
                if outputs else None, rows=rows)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as directory, socket.socket() as sock:
        os.environ["DATABASE_URL"] = "sqlite:///" + (Path(directory)/"eval.db").as_posix()
        os.environ["DENSE"] = "0"
        import api
        sock.bind(("127.0.0.1", 0))
        server = uvicorn.Server(uvicorn.Config(api.app, log_level="error"))
        thread = threading.Thread(target=server.run, kwargs={"sockets": [sock]}, daemon=True)
        thread.start()
        try:
            for _ in range(200):
                if server.started:
                    break
                time.sleep(.05)
            results = verify(sock.getsockname()[1])
            Path("results/answers_current.json").write_text(json.dumps(results, indent=2), encoding="utf8")
        finally:
            server.should_exit = True
            thread.join(10)
            api.db.dispose()
