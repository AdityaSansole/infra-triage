"""Windowless entry points for per-user scheduled tasks."""
import os
import sys


def main():
    if sys.stderr is None:
        sys.stderr = open(os.devnull, "w")
    if sys.stdout is None:
        sys.stdout = open(os.devnull, "w")
    if sys.argv[1] == "api":
        import uvicorn
        uvicorn.run("api:app", host="127.0.0.1", port=8000, access_log=False)
    elif sys.argv[1] == "dashboard":
        from streamlit.web.cli import main as run
        sys.argv = ["streamlit", "run", "dashboard.py", "--server.address=127.0.0.1",
                    "--server.headless=true", "--server.port=8501"]
        run()


if __name__ == "__main__":
    main()
