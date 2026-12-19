FROM python:3.12-slim
WORKDIR /app
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 && rm -rf /var/lib/apt/lists/*
COPY requirements.txt .
RUN grep -Ev '^(faiss-cpu|sentence-transformers|pytest)' requirements.txt > /tmp/runtime.txt && pip install --no-cache-dir -r /tmp/runtime.txt
COPY *.py ./
COPY copilot/panel.py copilot/client.py copilot/__init__.py ./copilot/
COPY triage/*.py triage/notes.tsv ./triage/
COPY collectors/*.py ./collectors/
COPY .streamlit/config.toml ./.streamlit/
USER 10001
ENV HOME=/tmp
CMD ["python","-m","uvicorn","api:app","--host","0.0.0.0"]
