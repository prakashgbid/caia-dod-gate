# caia-dod-gate

Code-enforced Definition of Done gate. Rejects Jira Done transitions and
GitHub PR merges when required test evidence is missing.

Companion spike: **STOL-1065** — Enforced E2E Testing + DoD Gate Framework.

## Why this exists

DoD used to live in an agent memory rule (`dod-hard-rule`). Agents forgot.
Tickets were closed while their URLs 404'd (caia.stolution.com incident
2026-08-16). This service moves enforcement out of the LLM context window
and into three deterministic gates.

## Gates

| Gate                 | Trigger                          | Endpoint                        |
|----------------------|----------------------------------|---------------------------------|
| Jira Done transition | Jira automation pre-transition   | `POST /webhook/jira-transition` |
| GitHub PR merge      | GitHub required check            | `POST /webhook/github-pr`       |
| CAIA pipeline SF-98  | wizard-generated tickets         | `POST /gate/decision`           |

## Required tests (chosen by ticket type + paths changed)

| Ticket type        | Required tests                                     |
|--------------------|----------------------------------------------------|
| UI                 | Playwright (deployed URL, visible content asserts) |
| API                | contract (schemathesis) + integration vs real API  |
| Event              | CloudEvents produce/consume vs real Kafka          |
| DB                 | migration + query vs real Postgres                 |
| Observability      | metric + log + trace assert vs Loki/Prom/Tempo     |
| Cross-cutting      | SAST/DAST + axe-core a11y + Lighthouse CI CWV      |

All tests are free OSS, self-hosted on the stolution runner
(per `ci-cost-elimination-direction`).

## Reused services (per `stolution-reuse-doctrine`)

- `live-verify-runner` (STOL-863) — executes Playwright / a11y / CWV
- `evidence-store` (STOL-860) — 24h TTL test evidence store
- `factory-otel` (STOL-865) — gate metric/log/trace emission
- OPA (CAIA Kernel-3) — Rego rules deciding required tests

## Endpoints

### `POST /gate/decision`
```json
{ "ticket_key": "STOL-9999", "test_evidence_manifest_id": "manifest-abc" }
```
Returns:
```json
{
  "decision": "PASS" | "FAIL" | "MISSING",
  "reasons": ["..."],
  "required_tests": ["playwright", "axe"],
  "passed_tests": ["playwright"],
  "missing_tests": ["axe"]
}
```

### `POST /webhook/jira-transition`
Jira automation body (subset):
```json
{ "issue": {"key":"STOL-9999","fields":{...}},
  "transition": {"from":"To Do","to":"Done"} }
```
Returns `200 {allow:true}` or `409 {allow:false,reasons:[...]}`.

### `POST /webhook/github-pr`
GitHub check-run request. Returns check-run conclusion `success` or
`failure` with a summary linking to the evidence manifest.

### `GET /status/{ticket_key}`
Read-only current decision + last evidence manifest id.

## Metrics

Prometheus scrape on `:9109/metrics`:

- `dod_gate_decisions_total{ticket_type,decision}` — counter
- `dod_gate_missing_tests_total{test_type}` — counter
- `dod_gate_evaluation_seconds` — histogram
- `dod_gate_evidence_age_seconds` — histogram (freshness of matched evidence)

## Deploy

Container: `ghcr.io/thivaan/caia-dod-gate:{sha}`
Compose stanza: `ops/docker-compose.dod-gate.yml`
Prom scrape: `ops/prometheus-scrape.yml`

## Local dev

```
uv sync
uv run uvicorn app.main:app --reload --port 9108
uv run pytest -q
```
