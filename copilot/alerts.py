"""Notify the signed-in user. Keep system details off the lock screen."""
import logging
import time


def desktop(count):
    from plyer import notification
    notification.notify(title="Infra Triage", app_name="Infra Triage", timeout=8,
                        message=f"{count} new infrastructure alert(s). Open Copilot to investigate.")


def notify_loop(host, watches, send=desktop):
    seen = set()
    pending = 0
    last = float("-inf")
    while not host.stop.wait(5):
        current = {("host", i["id"], i.get("count", 1)) for i in host.incident_list() if i["status"] != "Resolved"}
        for name, watch in watches.items():
            source = watch.snapshot()
            if source["status"].startswith(("Unavailable", "Stale")):
                current.add((name, "offline"))
                current.update(k for k in seen if k[0] == name)
            for row in source["items"]:
                if row["issue"]:
                    current.add((name, row["name"], row["state"]))
        pending += len(current - seen)
        seen = current
        now = time.monotonic()
        if pending and now - last >= 60:
            try:
                send(pending)
            except Exception:
                logging.warning("Desktop notifications unavailable. Check desktop permissions.")
            pending = 0
            last = now
