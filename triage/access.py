"""Shared local configuration. Credentials are never included in API responses."""
import os
from pathlib import Path
import secrets
import time
from threading import Lock
from collections import deque

from fastapi import Header, HTTPException

HOME = Path.home() / ".infra-triage"


def setting(name):
    value = os.getenv(name)
    if value is None:
        path = HOME / name.lower()
        value = path.read_text().strip() if path.is_file() else None
    if value is not None and len(value) < 32:
        raise RuntimeError(f"{name} must contain at least 32 characters")
    return value


def headers(base):
    token = setting("TRIAGE_API_TOKEN")
    if not token:
        return {}
    if base not in ("http://127.0.0.1:8000", "http://localhost:8000", "http://api:8000"):
        raise ValueError("Refusing to send local credentials to this API URL")
    return {"Authorization": "Bearer " + token}


class Guard:
    def __init__(self, token, limit=120):
        self.token = token
        self.limit = limit
        self.times = deque()
        self.lock = Lock()

    def __call__(self, authorization: str = Header("")):
        if not self.token:
            return
        if not secrets.compare_digest(authorization.encode(), ("Bearer " + self.token).encode()):
            raise HTTPException(401, headers={"WWW-Authenticate": "Bearer"})
        with self.lock:
            now = time.monotonic()
            while self.times and now - self.times[0] >= 60:
                self.times.popleft()
            if len(self.times) >= self.limit:
                raise HTTPException(429, headers={"Retry-After": "60"})
            self.times.append(now)
