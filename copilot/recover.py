"""Interactive, local-only recovery. Never expose this module as an HTTP or MCP tool."""
import argparse
from contextlib import closing
import os
import re
import sys

LABEL = "infra-triage.recovery"


def eligible(attrs):
    state = attrs["State"]
    return (attrs["Config"].get("Labels") or {}).get(LABEL) == "start" and (
        state["Status"] == "exited" and not state["Running"] and state["ExitCode"] != 0)


def recover(container, confirm=input):
    container.reload()
    if not eligible(container.attrs):
        raise ValueError("Only opted-in containers with a nonzero exit code can be started.")
    finished = container.attrs["State"]["FinishedAt"]
    phrase = "START " + container.id[:12]
    print(f"Start {container.name} ({container.id[:12]}), exit {container.attrs['State']['ExitCode']}.")
    print("This runs its configured entrypoint and may resume network traffic or data writes.")
    if confirm(f"Type {phrase} to approve this single start: ") != phrase:
        return "Cancelled. No changes made."
    container.reload()
    if not eligible(container.attrs) or container.attrs["State"]["FinishedAt"] != finished:
        raise ValueError("State changed. Inspect the failure again.")
    container.start()
    container.reload()
    return "Start requested. Current state: " + container.attrs["State"]["Status"]


def main():
    import docker
    parser = argparse.ArgumentParser()
    parser.add_argument("container", help="Local container name or ID")
    args = parser.parse_args()
    if not re.fullmatch("[a-zA-Z0-9][a-zA-Z0-9_.-]*", args.container):
        parser.error("Invalid container name")
    if not sys.stdin.isatty():
        parser.error("Confirm from an interactive terminal")
    endpoint = "npipe:////./pipe/docker_engine" if os.name == "nt" else "unix:///var/run/docker.sock"
    try:
        with closing(docker.DockerClient(base_url=endpoint, timeout=10)) as client:
            print(recover(client.containers.get(args.container)))
    except (ValueError, docker.errors.DockerException, EOFError) as exc:
        parser.exit(1, str(exc) if isinstance(exc, ValueError) else "Check local Docker and container state.")


if __name__ == "__main__":
    main()
