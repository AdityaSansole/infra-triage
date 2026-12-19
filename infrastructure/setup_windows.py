"""Windows setup. No administrator privileges or system-wide Python packages."""
from contextlib import closing
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import time
import webbrowser
from urllib.request import urlopen

ROOT = Path(__file__).resolve().parents[1]
HOME = Path.home() / ".infra-triage"


def secret(path):
    if not path.exists():
        with os.fdopen(os.open(path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600), "w") as f:
            f.write(secrets.token_hex(32))
    value = path.read_text().strip()
    if len(value) < 32:
        raise ValueError("Invalid credential file")
    return value


def available(port):
    with closing(socket.socket()) as sock:
        return sock.connect_ex(("127.0.0.1", port)) != 0


def configure():
    HOME.mkdir(mode=0o700, exist_ok=True)
    secret(HOME / "triage_api_token")
    path = HOME / "history_url"
    if os.getenv("TRIAGE_HISTORY_URL") or path.exists():
        return
    # An explicit local PostgreSQL setup avoids exposing the database to the LAN.
    if os.getenv("TRIAGE_INSTALL_POSTGRES") == "1":
        password = secret(HOME / "pg_password")
        subprocess.run(["docker", "compose", "-p", "infra-triage-history", "-f",
                        "infrastructure/history.yaml", "up", "-d", "--wait"],
                       env=dict(os.environ, POSTGRES_PASSWORD=password), check=True)
        url = f"postgresql+psycopg://postgres:{password}@127.0.0.1:55432/postgres"
    else:
        url = "sqlite:///" + (HOME / "monitor.sqlite3").as_posix()
    with os.fdopen(os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as f:
        f.write(url)


def main():
    if os.name != "nt" or sys.version_info < (3, 11):
        raise SystemExit("Use Windows with Python 3.11 or newer.")
    os.chdir(ROOT)
    for port in (8000, 8501, 8765):
        if not available(port):
            raise SystemExit(f"Port {port} is in use. Stop the existing services before installing.")
    env = ROOT / ".venv"
    python = env / "Scripts" / "python.exe"
    if not python.exists():
        subprocess.run([sys.executable, "-m", "venv", str(env)], check=True)
    subprocess.run([str(python), "-m", "pip", "install", "-r", "requirements-copilot.txt"], check=True)
    configure()
    subprocess.run(["powershell.exe", "-NoProfile", "-File", "infrastructure/monitor.ps1",
                    "Install", "-Notify", "-FullStack"], check=True,
                   env=dict(os.environ, PATH=str(python.parent) + os.pathsep + os.environ["PATH"]))
    for _ in range(90):
        try:
            with urlopen("http://127.0.0.1:8501/_stcore/health", timeout=2) as response:
                if response.status == 200 and all(not available(p) for p in [8000, 8765]):
                    webbrowser.open("http://127.0.0.1:8501")
                    return
        except OSError:
            pass
        time.sleep(1)
    raise SystemExit("Startup incomplete. Check infrastructure/monitor.ps1 Status -FullStack.")


if __name__ == "__main__":
    main()
