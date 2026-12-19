"""Isolate the API before any test module imports it, regardless of collection order."""
import os

os.environ["DATABASE_URL"] = "sqlite://"
os.environ["DENSE"] = "0"
