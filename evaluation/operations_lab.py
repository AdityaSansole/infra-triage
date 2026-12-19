"""Opt-in local integration check with ephemeral PostgreSQL and BusyBox."""
from contextlib import closing
import os
import secrets
import time

from copilot.archive import Archive
from copilot.recover import LABEL, recover


def verify():
    import docker
    from sqlalchemy.exc import SQLAlchemyError
    with closing(docker.DockerClient(base_url=(
            "npipe:////./pipe/docker_engine" if os.name == "nt"
            else "unix:///var/run/docker.sock"))) as client:
        password = secrets.token_hex(24)
        pg = client.containers.run("postgres:16-alpine", detach=True,
            environment={"POSTGRES_PASSWORD": password}, ports={"5432/tcp": ("127.0.0.1", None)},
            mem_limit="256m")
        try:
            pg.reload()
            port = pg.attrs["NetworkSettings"]["Ports"]["5432/tcp"][0]["HostPort"]
            url = f"postgresql+psycopg://postgres:{password}@127.0.0.1:{port}/postgres"
            store = Archive(url)
            event = dict(id=1, title="Test", status="Open", timeline=[("12:00", "Test")])
            for _ in range(40):
                try:
                    store.save([event])
                    break
                except SQLAlchemyError:
                    time.sleep(1)
            else:
                raise RuntimeError("Disposable PostgreSQL did not start")
            store.save([dict(event, status="Resolved")])
            store.db.dispose()
            other = Archive(url)
            assert other.recent()[0]["incident"]["status"] == "Resolved"
            other.save([event])
            assert len(other.recent()) == 2
            other.db.dispose()
            print("PostgreSQL update, reopen and separate sessions passed", flush=True)
        finally:
            pg.remove(force=True, v=True)
        lab = client.containers.run("busybox:1.36", ["sh","-c","exit 2"], detach=True,
                labels={LABEL:"start"}, network_disabled=True, read_only=True,
                cap_drop=["ALL"], mem_limit="32m")
        try:
            lab.wait(timeout=20)
            assert "Cancelled" in recover(lab, lambda _: "no")
            assert lab.status == "exited"
            print("Disposable recovery cancellation passed")
        finally:
            lab.remove(force=True)


if __name__ == "__main__":
    verify()
