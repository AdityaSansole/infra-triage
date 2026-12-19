from pathlib import Path

import httpx

TOKEN = Path.home() / ".infra-triage" / "token"


def request(payload=None, *, history=False):
    try:
        token = TOKEN.read_text().strip()
        with httpx.Client(base_url="http://127.0.0.1:8765", trust_env=False,
                          headers={"Authorization": "Bearer " + token}, timeout=190 if payload else 3) as client:
            response = client.get("/incidents" if history else "/status") if payload is None else client.post("/ask", json=payload)
            response.raise_for_status()
            return response.json()
    except (OSError, ValueError, httpx.HTTPError):
        return {"error": "Unable to read Copilot. Run python -m copilot locally and refresh."}
