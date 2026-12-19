# 06 · Dashboard

[Project map](../README.md) · [Streamlit app](../../dashboard.py) · [Render test](../../test_dashboard.py)

**Goal** — Help an engineer review evidence, uncertainty and the next troubleshooting step.

The sidebar submits snapshots and demo cases to FastAPI. The main panel loads recent history, filters by source, displays summary counts and shows the selected case. Resource trends use case ID. Hourly counts use UTC ingestion time.

Start the API first. In another terminal run `python -m streamlit run dashboard.py --server.address 127.0.0.1`. Set `API_URL` if the backend is elsewhere.

**Check changes** — Run `python -m pytest -q test_dashboard.py`. The render test mocks HTTP. Also check an empty history, a supported diagnosis, an uncertain result and an offline API manually. Show generated drafts separately from evidence. Label counts as snapshots because repeated submissions can represent the same incident.
