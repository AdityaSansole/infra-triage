"""Read-only Linux probe. Install on the remote host as ~/.local/bin/infra_probe.py."""
import json
import platform
import subprocess


def sample():
    import psutil
    if platform.system() != "Linux":
        raise RuntimeError("Expected Linux")
    failed = None
    try:
        proc = subprocess.run(["systemctl", "list-units", "--failed", "--no-legend",
                               "--no-pager", "--plain", "--type=service"],
                              capture_output=True, text=True, timeout=2, check=True)
        failed = len(proc.stdout.strip().splitlines())
    except (OSError, subprocess.SubprocessError):
        pass
    return dict(cpu=psutil.cpu_percent(interval=0.5), memory=psutil.virtual_memory().percent,
                disk=psutil.disk_usage("/").percent, failed=failed)


if __name__ == "__main__":
    print(json.dumps(sample()))
