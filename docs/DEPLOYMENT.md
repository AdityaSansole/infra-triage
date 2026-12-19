[Infra Triage](../README.md)

# Deployment

Use [native Python](../README.md#run-locally) for semantic search and local generation. Docker Compose runs the API, dashboard and PostgreSQL. The Kubernetes manifests create disposable test workloads only. They do not deploy the assistant itself.

Use synthetic examples only. Start in the directory containing `compose.yaml`. Choose either [native setup](../README.md#run-locally) or Compose so the ports stay available.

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

Open the [dashboard](http://127.0.0.1:8501). Open **Past checks** and use **Refresh** after submitting requests from a shell. The following works in PowerShell with either deployment. Each POST creates one persistent case.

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
4. In **Past checks**, select **Add 16 demo snapshots** and filter by evidence source. Explain why a high classifier vote can coexist with no anomaly. Use [the field report](EVALUATION.md#linux-and-kubernetes-lab-results) to contrast a real missing image with a CPU saturation event.

## Verify persistence and analytics

For the dedicated Compose lab only, restart the services and check the original ID. These commands briefly interrupt that deployment.

```powershell
docker compose restart db
docker compose restart api
docker compose up -d --wait --wait-timeout 240
$cases = Invoke-RestMethod "$base/history"
if ($full.id -notin $cases.id) { throw "Expected case missing" }
Get-Content -Raw evaluation/analysis.sql | docker compose exec -T db psql -U postgres -v ON_ERROR_STOP=1
docker compose down
```

The query groups snapshots by UTC hour, source and category. Review-only matches count as deferred. The named volume retains cases. Stop native services with Ctrl+C in each terminal.

## Disposable Kubernetes Lab Scenarios

All scenarios run exclusively inside the isolated `infra-triage-lab` namespace with strict `ResourceQuota`, `LimitRange`, non-root `securityContext`, and `activeDeadlineSeconds` bounds designed for an ~8 GB RAM laptop.

> [!CAUTION]
> Never apply these manifests to a production or shared cluster. Always verify `kubectl config current-context` points to a local disposable cluster (`kind`, `minikube`, `k3d`, or `docker-desktop`).

### 1. Initialize the isolated namespace and quota

```powershell
kubectl --context kind-lab apply -f kubernetes/namespace-quota.yaml
```

### 2. Scenarios included

| File | Fault family | Mechanism | Safety bound |
|---|---|---|---|
| `00-healthy-control.yaml` | Normal control | Sleeps cleanly after printing `health check passed` | `32Mi` RAM, `300s` deadline |
| `01-crashloopbackoff.yaml` | CrashLoopBackOff | Exits with status `1` on startup | `32Mi` RAM, `300s` deadline |
| `02-imagepullbackoff.yaml` | ImagePullBackOff | References non-existent tag `busybox:nonexistent-triage-tag-404` | `32Mi` RAM, `300s` deadline |
| `03-oomkilled.yaml` | OOMKilled | Allocates bounded string inside `32Mi` memory limit | Cgroup OOM at `32Mi`, `300s` deadline |
| `04-high-cpu.yaml` | High CPU | Busy loop capped by `100m` CPU limit | `100m` CPU limit, `180s` deadline |
| `05-service-connectivity.yaml` | Network | Service selector `version: v2-missing` mismatches backend `version: v1` | Loopback cluster service only, `300s` deadline |
| `06-disk-exhaustion.yaml` | Disk full | Writes `16Mi` into an isolated `8Mi` `emptyDir` volume (never host disk) | `8Mi` `emptyDir` `sizeLimit`, `180s` deadline |
| `07-permission-error.yaml` | Permission | Unprivileged UID `10001` reads a `000` mode fixture file | `runAsNonRoot: true`, `180s` deadline |

### 3. Collect evidence with `collect.py`

Apply one scenario at a time in the verified lab context, then capture its evidence.

```powershell
kubectl --context kind-lab apply -f kubernetes/scenarios/01-crashloopbackoff.yaml
python collect.py --context kind-lab --namespace infra-triage-lab --pod triage-crashloop --container app --auto-metrics --details
```

### 4. Clean up immediately after capturing observations

```powershell
python infrastructure/run_lab_scenarios.py cleanup --context kind-lab
```

Cleanup targets pods and services labeled `app.kubernetes.io/part-of=infra-triage-lab` in the lab namespace. It leaves the namespace, quota and unrelated resources intact.

For a new cluster, follow the [kind setup and trial procedure](TESTING.md#collect-and-verify-kubernetes-lab-observations).

## Copilot clients

Start one native service per computer. For Docker use `python -m copilot --docker` with a trusted Docker environment. For Kubernetes add `--context YOUR_CONTEXT --namespace YOUR_NAMESPACE` using a trusted kubeconfig with permission to list pods in that namespace. Both switches can be combined. The connectors read status metadata every 15 seconds, display up to 100 objects per source and flag changes. Add `--logs` to scan recent logs locally. Kubernetes also requires get permission on pods/log. Each poll checks the first four running Docker containers and the first container status of up to four running pods. Only enable this on trusted sources. Each scan requests the last 100 lines within 30 seconds, analyzing up to 64 KiB per workload. Docker may transfer larger lines before truncation. Categories and counts are displayed instead of raw text. Windows overlap so counts must not be summed. Log access errors show as Unavailable. Workloads beyond this budget have status coverage only. Brief failures between polls may be missed.

- Desktop widget: run `python -m copilot.widget` in another terminal. Close the window to hide it.
- VS Code: from the repository run `cd editor`, then `npx --yes @vscode/vsce package --skip-license --out ../../infra-triage.vsix` and `code --install-extension ../../infra-triage.vsix`. Expand **Explorer > Infra Triage**. Select an incident for its evidence or run **Infra Triage: Ask about this computer** from the command palette.
- MCP: configure a trusted local client to launch the following stdio server. Replace both paths. A client may send tool results including application and workload names to its model provider.

```json
{
  "mcpServers": {
    "infra-triage": {
      "command": "C:/path/to/python.exe",
      "args": ["-m", "copilot.mcp_server"],
      "cwd": "C:/path/to/infra-triage"
    }
  }
}
```

Use the native dashboard bound to loopback. Host monitoring is disabled in Compose. The service needs no separate triage API. Allow time for the first reading before troubleshooting connectivity.

## Connected monitoring

Install `requirements-copilot.txt` in the interpreter used to run the monitor. Only run one monitor on port 8765. Stop any foreground monitor with Ctrl+C before switching to background mode. The dashboard and analysis API are separate processes.

### Notifications and background startup

Use `python -m copilot --notify` to request desktop alerts. Plyer needs a working signed-in desktop with notifications allowed. The monitor sends a generic count, batches changes for up to a minute and suppresses unchanged failures. Alerts include open host incidents, flagged workloads, failed remote checks and unavailable connectors. Existing incidents can alert on startup. No external messaging account is needed.

Windows PowerShell, from the repository root, in the activated Python environment:

```powershell
.\infrastructure\monitor.ps1 Install -Notify
.\infrastructure\monitor.ps1 Status
```

This registers a limited, per-user Task Scheduler job using pythonw and starts it immediately. It runs at sign-in and ends at logout. Use the same script with Stop, Start or Remove to manage it. To change options remove the task and reinstall. Optional install flags include -Docker, -Logs and -Linux labserver. The registered interpreter and repository paths must stay in place.

On a Linux desktop the supplied systemd user service assumes a checkout at ~/infra-triage with a .venv. Adjust the two paths to your installation. Use a user session with a notification provider or omit --notify on headless hosts.

```bash
mkdir -p ~/.config/systemd/user
cp infrastructure/infra-triage.service ~/.config/systemd/user/
systemctl --user daemon-reload
systemctl --user enable --now infra-triage.service
systemctl --user status infra-triage.service
```

To stop and disable, run `systemctl --user disable --now infra-triage.service`.

### Remote Linux probe

Only use machines you administer or have permission to observe. On the remote machine install Python 3 and psutil for a dedicated unprivileged user. Place infrastructure/infra_probe.py in that user's ~/.local/bin/infra_probe.py. Run it with python3 to verify JSON output. Configure a trusted SSH alias locally with key-based access and verify the server host key independently before the first connection. Prefer a dedicated SSH key restricted to this fixed probe command.

Run `python -m copilot --linux labserver --notify` with your configured alias. Repeat --linux for additional hosts. Copilot polls the probe over SSH with strict host key checks and no interactive passwords or agent forwarding. The agent returns CPU, RAM, root disk use and the number of failed systemd services when available. It does not open an inbound web port or collect raw remote logs. Select the Linux source under Evidence from. A failed connection clears its readings.

### Human-approved recovery

The only executable action starts a local Docker container that exited unsuccessfully. Only mark a trusted, disposable workload at creation with `--label infra-triage.recovery=start`. Inspect its entrypoint, volumes and logs before proceeding. Starting it can resume jobs and write data. The dashboard shows a review command for eligible failures. In an interactive terminal use `python -m copilot.recover CONTAINER_ID`. The CLI checks the local Docker socket, shows the target and requires the exact confirmation phrase. Anything else cancels. It rechecks the exit state and finish time before starting. Check health and logs afterward. Remote Docker contexts, Kubernetes, SSH, chat and MCP cannot execute this action.

## Windows installation and storage

Install.cmd is a per-user installer. It requires Python 3.11+ with venv, PowerShell with permission to run local scripts, Task Scheduler and internet access for packages. Keep the checkout in a trusted directory. The installer refuses occupied ports 8000, 8501 and 8765. It uses .venv, creates a random API token in ~/.infra-triage/triage_api_token and registers windowless tasks for the API, monitor with notifications, and Streamlit at sign-in. It does not install Ollama or Docker. Do not move the checkout while the tasks are registered.

By default the installer saves host incidents to ~/.infra-triage/monitor.sqlite3. For a dedicated PostgreSQL 16 instance, start Docker Desktop and run the following from the project root before the first install.

```powershell
$env:TRIAGE_INSTALL_POSTGRES = "1"
.\Install.cmd
```

The separate history stack binds to 127.0.0.1 on port 55432 with a named Docker volume. Keep Docker Desktop running. The installer stores credentials in ~/.infra-triage/pg_password and the connection URL in ~/.infra-triage/history_url. Restrict this directory to your account. An existing history_url takes priority over provisioning. To use an existing database, set TRIAGE_HISTORY_URL in the monitor process environment to a SQLAlchemy postgresql+psycopg connection URL. For scheduled launches use a user-level setting available at sign-in or the private history_url file. The role needs permission to create and update monitor_incidents. A foreground monitor without either option remains memory-only.

Open Copilot, expand Saved host incidents and click Load latest 100. Incident titles, timestamps, status, tips and timelines can include process names. The writer saves changed host records about every five seconds. Records survive restarts but old open states are historical and never trigger new alerts. An abrupt shutdown may lose recent changes. A database outage leaves live monitoring available. Archive retention is manual. This store is separate from Past checks and excludes raw monitoring samples and container logs.

Manage all three tasks in PowerShell:

```powershell
.\infrastructure\monitor.ps1 Status -FullStack
.\infrastructure\monitor.ps1 Stop -FullStack
.\infrastructure\monitor.ps1 Start -FullStack
.\infrastructure\monitor.ps1 Remove -FullStack
```

Remove unregisters tasks. It retains the virtual environment, databases, credentials and any provisioned PostgreSQL container. Stop the dedicated history stack without deleting its data using the following commands.

```powershell
$env:POSTGRES_PASSWORD = Get-Content "$HOME\.infra-triage\pg_password" -Raw
docker compose -p infra-triage-history -f infrastructure/history.yaml stop
Remove-Item Env:POSTGRES_PASSWORD
```
