# caia-dod-gate — Policy Contract

**Service:** `caia-dod-gate` :9108 (container `caia-dod-gate:0.1.0`)
**Canonical spec:** `app/rules.py::required_tests_local` — the Rego at `rules/dod_gate.rego` MUST remain byte-equivalent in decisions (asserted by a parity test).

## Ticket-type → required tests (`_BASE_REQUIRED`)

| TicketType | Required TestTypes |
|---|---|
| `ui` | `playwright, a11y, cwv` |
| `api` | `contract, integration` |
| `event` | `event` |
| `db` | `db_migration` |
| `observability` | `observability` |
| `cross_cutting` | `sast, dast` |
| `control_plane` | `unit, integration` (STOL-6799) |
| `spike` | `[]` (design-doc evidence only) |
| `other` | `playwright` (conservative default: prove URL renders) |

## Inference precedence (`infer_ticket_type`)
1. Explicit non-`OTHER` `ticket_type` on the request wins.
2. Then labels — literal enum match, then `_LABEL_SYNONYMS` (`infra|infrastructure|platform|devops|backend → cross_cutting`).
3. Then path prefixes (`_PATH_TYPE_HINTS`) — includes `apps/caia- → cross_cutting` (all 12 control-plane apps default to infra unless explicit).
4. Else `OTHER`.

## Widening rules (added AFTER base lookup, in `required_tests_local`)
- Any `apps/{web,hub,caia-web}/…` path → adds `playwright, a11y, cwv`.
- Label `security|sec|cve` → adds `sast, dast`.
- Label `observability|otel|metrics` → adds `observability`.
- `_touches_infra_files` (`Dockerfile*`, `docker-compose*.y[a]ml`, `deploy*.sh`, `*.tf`, `k8s/*.y[a]ml`, `infra*/…`) → adds `sast, dast` (STOL-9901). Applies to control-plane too.

## Per-app manifest (`apps/*/caia.yaml`)
Documentary only — NOT parsed at request time (single-source-of-truth is code, per [[code-first-ai-only-for-decisions]]). Fields:
- `type: control-plane` — declares the app has no UI (no `playwright/a11y/cwv` from base).
- `test_types: [unit, integration]` — mirrors `_BASE_REQUIRED[CONTROL_PLANE]`.
- `infra_test_types: [sast, dast]` — mirrors the `_touches_infra_files` widening.

## Decision engine (`decision.py::evaluate`)
For each required test:
- No evidence → `MISSING`.
- Evidence present but `ran_at` > `settings.evidence_max_age_seconds` (default 86400) → `MISSING` (stale).
- Evidence fresh but `passed=false` → `FAIL`.
- Otherwise → `PASS`.
Overall: `FAIL` if any failed, else `MISSING` if any missing/stale, else `PASS`.
Only the most-recent evidence per `test_type` counts.

## Fail-closed guarantees
- OPA unreachable → fall back to `required_tests_local` (canonical spec) with WARN log.
- OPA policy path missing (returns `{}` with no `result`) → fall back.
- OPA returns empty list → fall back (defensive; empty is treated as policy bug).
- evidence-store unreachable → `MISSING` with reason `evidence-store unreachable (…); failing closed`.

## Enforcement toggle
`DOD_GATE_ENFORCE=true` in prod. When false, Jira webhook still returns the decision but always `allow=true` (shadow mode). GitHub PR webhook always enforces regardless.

## Verified 2026-08-22
5-scenario smoke run (see `apps/caia-slice/docs/SF-105.md`). All decisions matched the contract above.
