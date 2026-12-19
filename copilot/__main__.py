import argparse
from contextlib import asynccontextmanager
import os
import secrets
import sys
import threading
import time

from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel, Field
import uvicorn

from copilot.analysis import forecast, investigate
from copilot.client import TOKEN
from copilot.archive import Archive, SQLAlchemyError
from triage.access import HOME
from copilot.remote import alias, linux_rows
from copilot.alerts import notify_loop
from copilot.sources import Watch, docker_rows, pod_rows
from triage.live import LABELS, LIMITS, TIPS, Monitor


class Question(BaseModel):
    question: str = Field(min_length=1, max_length=400)
    incident: int | None = None
    generate: bool = False


def build(host, watches, token, notify=False, archive=None):
    @asynccontextmanager
    async def lifespan(app):
        host.thread.start()
        if archive:
            writer = threading.Thread(target=archive.run, args=(host,), daemon=True)
            writer.start()
        if notify:
            threading.Thread(target=notify_loop, args=(host, watches), daemon=True).start()
        for watch in watches.values():
            threading.Thread(target=watch.run, args=(host.stop,), daemon=True).start()
        try:
            yield
        finally:
            host.stop.set()
            if archive:
                writer.join(timeout=6)

    def authorize(authorization: str = Header("")):
        if not secrets.compare_digest(authorization.encode(), ("Bearer " + token).encode()):
            raise HTTPException(401)

    app = FastAPI(lifespan=lifespan, dependencies=[Depends(authorize)], openapi_url=None)

    @app.get("/incidents")
    def archived():
        if archive is None:
            raise HTTPException(404, "History storage is disabled")
        try:
            return {"items": archive.recent()}
        except SQLAlchemyError:
            raise HTTPException(503, "History storage unavailable") from None

    @app.get("/status")
    def status():
        with host.lock:
            history, events, active = host.snapshot()
            incidents = host.incident_list()
            stale = not history or time.monotonic() - host.last > 15 or bool(host.error)
        reading = None if stale else history[-1]
        pressure = []
        near_limit = []
        if reading:
            for key, limit in LIMITS.items():
                if limit - 2 <= reading[key] < limit:
                    near_limit.append(dict(resource=LABELS[key], used=reading[key], limit=limit))
                if reading[key] >= limit:
                    pressure.append(dict(resource=LABELS[key], used=reading[key], limit=limit,
                                         sustained=key in active, tip=TIPS[key]))
        return dict(archive=archive.state if archive else "Disabled", system=host.system, reading=reading, pressure=pressure, near_limit=near_limit,
                    message=host.error or ("Waiting for fresh readings" if stale else host.failure_status),
                    active=active, incidents=incidents, events=events,
                    forecast=[] if stale else forecast(history),
                    sources={k: v.snapshot() for k, v in watches.items()})

    @app.post("/ask")
    def ask(body: Question):
        if body.incident is None and (host.error or not host.history or time.monotonic() - host.last > 15):
            return {"answer": "Waiting for fresh readings."}
        try:
            return investigate(host, body.question, body.incident, body.generate)
        except LookupError:
            return {"answer": "Incident no longer available. Refresh the list."}

    return app


def main():
    # pythonw has no console streams. Uvicorn checks stderr during startup.
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w")
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w")
    parser = argparse.ArgumentParser()
    parser.add_argument("--docker", action="store_true")
    parser.add_argument("--context")
    parser.add_argument("--namespace")
    parser.add_argument("--logs", action="store_true", help="Scan recent workload logs for known symptoms")
    parser.add_argument("--linux", type=alias, action="append", default=[], help="Trusted SSH alias, repeatable")
    parser.add_argument("--notify", action="store_true", help="Send desktop alerts to the current user")
    args = parser.parse_args()
    if args.logs and not (args.docker or args.context):
        parser.error("--logs requires a workload source")
    if bool(args.context) != bool(args.namespace):
        parser.error("Supply both --context and --namespace")
    watches = {f'Linux / {name}': Watch(lambda n=name: linux_rows(n)) for name in args.linux}
    if args.docker:
        import docker
        def read_docker():
            with_client = docker.from_env(timeout=6)
            try:
                return docker_rows(with_client, args.logs)
            finally:
                with_client.close()
        watches["Docker"] = Watch(read_docker)
    if args.context:
        from kubernetes import config, client as kube
        api = kube.CoreV1Api(config.new_client_from_config(context=args.context))
        watches["Kubernetes / " + args.namespace] = Watch(lambda: pod_rows(api, args.namespace, args.logs))
    TOKEN.parent.mkdir(mode=0o700, exist_ok=True)
    try:
        with os.fdopen(os.open(TOKEN, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
            f.write(secrets.token_urlsafe(32))
    except FileExistsError:
        pass
    token = TOKEN.read_text().strip()
    if len(token) < 32:
        parser.error("Invalid local credential")
    path = HOME / "history_url"
    url = os.getenv("TRIAGE_HISTORY_URL") or (path.read_text().strip() if path.is_file() else None)
    archive = Archive(url) if url else None
    uvicorn.run(build(Monitor(), watches, token, args.notify, archive), host="127.0.0.1", port=8765, access_log=False)


if __name__ == "__main__":
    main()
