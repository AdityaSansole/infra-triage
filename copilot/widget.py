from concurrent.futures import ThreadPoolExecutor
import tkinter as tk

from copilot.client import request


def summary(data):
    if not data.get("reading"):
        return data.get("error") or data["message"]
    r = data["reading"]
    lines = [f"CPU {r['cpu']}%   RAM {r['memory']}%   Disk {r['disk']}%"]
    for item in data.get("pressure", []):
        if not item["sustained"]:
            lines.append(f"{item['resource']} high now. {item['tip']}")
    lines.extend(data["forecast"])
    for name, source in data["sources"].items():
        issues = [i for i in source["items"] if i["issue"]]
        lines.append(f"{name} | {source['status']} | {len(issues)} flagged")
        if issues:
            lines.append(issues[0]["name"] + " " + issues[0]["state"])
    for item in data["incidents"][:3]:
        if item["status"] != "Resolved":
            lines.append(item["title"] + " " + item["tip"])
    if data["events"]:
        lines.append(data["events"][0]["message"])
    return "\n".join(lines)


def main():
    root = tk.Tk()
    root.title("Infra Triage")
    root.minsize(350, 80)
    root.attributes("-topmost", True)
    label = tk.Label(root, text="Connecting...", bg="#102336", fg="#c3fbea",
                     padx=14, pady=12, wraplength=320, justify="left")
    label.pack(fill="both", expand=True)
    with ThreadPoolExecutor(1) as worker:
        def refresh(job=None):
            if job is None:
                job = worker.submit(request)
            if job.done():
                label.configure(text=summary(job.result()))
                root.after(5000, refresh)
            else:
                root.after(150, refresh, job)
        refresh()
        root.mainloop()


if __name__ == "__main__":
    main()
