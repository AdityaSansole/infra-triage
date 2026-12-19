"""Isolate the API before any test module imports it, regardless of collection order."""
import os
from pathlib import Path

os.environ["DATABASE_URL"] = "sqlite://"
os.environ["DENSE"] = "0"

# Never read the installed user's API token during offline tests.
from triage import access
access.HOME = Path(__file__).parent / "fixtures" / "isolated-user"
os.environ.pop("TRIAGE_API_TOKEN", None)
os.environ.pop("TRIAGE_DASHBOARD_PASSWORD", None)
os.environ.pop("TRIAGE_SENSITIVE_FORECAST", None)
