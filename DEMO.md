# Run a support investigation

Use synthetic examples only. Start in the directory containing `compose.yaml`. Choose either [native setup](README.md#run-locally) or Compose so the ports stay available.

## Start the PostgreSQL deployment

Use Docker with Linux containers and Compose v2. Set a private alphanumeric `DB_PASSWORD` once for the database volume. In PowerShell the following first-run example generates a random password without printing it. Keep it in a password manager and reuse the same value on later starts. A new password will not update an existing volume.

```powershell
$env:DB_PASSWORD = [guid]::NewGuid().ToString('N')
docker compose config --quiet
docker compose build api
docker compose up -d --wait --wait-timeout 240
docker compose ps
```

The API and UI share the CPU image. PostgreSQL stays on the Compose network. The API health check reads one history row, which also checks database connectivity. The UI starts after the API is healthy. Host ports bind to loopback. This deployment uses TF-IDF. Use native Python for MiniLM and local Ollama.

## Two-minute walkthrough

Open the [dashboard](http://127.0.0.1:8501). Use **Refresh** after submitting requests from a shell. The following works in PowerShell with either deployment. Each POST creates one persistent case.

```powershell
$base = "http://127.0.0.1:8000"
function Submit-TriageExample([string]$Message, $Disk, [int]$Memory, [int]$Restarts) {
    $body = @{source='walkthrough'; message=$Message; cpu=20; memory=$Memory; disk=$Disk; restarts=$Restarts} | ConvertTo-Json
    Invoke-RestMethod "$base/triage" -Method Post -ContentType application/json -Body $body
}
$full = Submit-TriageExample "OOMKilled memory limit" 46 98 3
$partial = Submit-TriageExample "OOMKilled memory limit" $null 98 3
$unknown = Submit-TriageExample "USB device disconnected" 38 45 0
$full.result, $partial.result, $unknown.result | Select-Object status, severity, prediction, suggestion, anomaly
```

1. Inspect the first ID. Memory at 98% makes this a high-priority hypothesis. Open the reference. A sample taken after a restart cannot establish the earlier peak. Ask for the termination reason, limit and node events.
2. Inspect the second ID. An unknown disk percentage stays null. Look for a memory suggestion labeled for review. The full prediction and anomaly flag are absent. A true zero would have a different meaning.
3. Inspect the third ID. A disconnected USB device offers no evidence of exhausted storage. The assistant should withhold a source and draft. A classifier vote alone cannot justify advice.
4. Select **Add 16 demo snapshots** and filter by evidence source. Explain why a high classifier vote can coexist with no anomaly. Use [the field report](ANTIGRAVITY_PHASE3B_REPORT.md) to contrast a real missing image with a CPU saturation event.

## Verify persistence and analytics

For the dedicated Compose lab only, restart the services and check the original ID. These commands briefly interrupt that deployment.

```powershell
docker compose restart db
docker compose restart api
docker compose up -d --wait --wait-timeout 240
$cases = Invoke-RestMethod "$base/history"
if ($full.id -notin $cases.id) { throw "Expected case missing" }
Get-Content -Raw analysis.sql | docker compose exec -T db psql -U postgres -v ON_ERROR_STOP=1
docker compose down
```

The query groups snapshots by UTC hour, source and category. Review-only matches count as deferred. The named volume retains cases. Stop native services with Ctrl+C in each terminal.

## Reproduce the measurements

Use a native environment with the dependencies installed.

```powershell
python -m pytest -q
python infrastructure/run_lab_scenarios.py validate
python eda.py
python compare_models.py
python evaluate.py
```

Set `DENSE=1` with the model cached to include FAISS. The [evaluation notes](EVALUATION.md) separate the original results from the current corpus. With Ollama running locally and Qwen downloaded, `python verify_answers.py` sends synthetic prompts to an isolated HTTP server backed by temporary SQLite. Read `answers_current.json` before interpreting the counts. The [lab runbook](infrastructure/phase3b_runbook.md) describes how to collect a new local dataset for `python evaluate_lab.py` and `python check_fallback.py`. Private observations are excluded from the release.
