[Infra Triage](../README.md)

# REST API

Start the [local service](../README.md#run-locally) and open [Swagger UI](http://127.0.0.1:8000/docs). The service has no authentication. Keep it on loopback and submit reviewed data only.

| Request | Successful response |
|---|---|
| `POST /triage` | A stored case with `id`, `created_utc`, `evidence` and `result` |
| `GET /history?limit=20` | Array of cases, newest first. Default 200, range 1–1000 |
| `POST /demo` | Array of IDs for 16 newly inserted synthetic snapshots |

## Submit a case

Send JSON with `Content-Type: application/json`. Add `?generate=true` to request a local draft for a supported complete fault. The default is false.

```json
{"source":"lab/api","message":"OOMKilled memory limit","cpu":42,"memory":98,"disk":56,"restarts":3}
```

| Field | Contract |
|---|---|
| `source` | Optional string, 1–120 characters, defaults to `manual` |
| `message` | Required string, 1–4096 characters before masking and truncation |
| `cpu`, `memory`, `disk` | Include all three keys. Each accepts a percentage from 0 to 100 or explicit `null` |
| `restarts` | Required integer from 0 to 1,000,000 |
| `details` | Optional object with `pod_phase`, `disk_free_bytes`, `failed_services` or `metric_notes` |

The [request models](../api.py) reject unknown keys. Invalid input such as `cpu: 101` or an omitted disk field returns HTTP 422. Sending `"disk": null` is valid.

## Interpret the response

The example above should return `result.status` of `hypothesis`, `prediction` of `memory` and `severity` of `high`. Check `source` for the note and URL. If the generator fails, inspect `generation_error` and use the note.

With a missing percentage, inspect `missing_metrics` and the optional `suggestion`. A `text match for review` remains unscored. For `insufficient evidence`, collect corroborating events before acting. The [walkthrough](DEPLOYMENT.md#two-minute-walkthrough) sends all three examples and compares their responses.

## Local copilot

The native service listens on 127.0.0.1 port 8765. Clients read the bearer credential from ~/.infra-triage/token. Keep this file private. GET /status returns the latest reading, incidents, events, forecast and source snapshots. POST /ask accepts `{"question":"What happened?","incident":1,"generate":false}`. Omit incident for host questions. Only explicit generation for a selected incident uses Ollama. General questions use keyword matching.

MCP tools are get_system_health, get_incidents, get_container_status and ask_about_incident. All are read-only.

### Reading status

The dashboard distinguishes measurements from projections. The `near_limit` array lists metrics within two percentage points below the threshold. The `pressure` array lists current readings at or above threshold, including `sustained` and a troubleshooting tip. Both are empty for missing or stale samples. The threshold is 90% for CPU and memory and 95% for disk. `forecast` contains experimental trend estimates. A forecast can be absent even when the next sample crosses a threshold.

## Access and history

The analysis API accepts a bearer token from TRIAGE_API_TOKEN or the installed user's private triage_api_token file. Use at least 32 random ASCII characters. With a configured token, requests without a match return 401 and authenticated requests share a limit of 120 per minute. The dashboard and collector read this token locally. Manual installations without a token retain unauthenticated local operation. The dashboard can require a separate TRIAGE_DASHBOARD_PASSWORD of at least 12 characters. The session is checked on full page runs and expires after one hour. Sign out to clear session state. These are single-user controls. Keep services bound to loopback.

The monitor uses its separate existing bearer credential. GET /incidents returns the latest 100 persisted host records with their session-scoped keys. It returns 404 when disabled and 503 on storage failure. GET /status includes archive availability.
