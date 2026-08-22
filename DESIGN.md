# DoD Gate Framework — Design Doc

**Spike:** STOL-1065 (to be filed — payload in `ops/jira-ticket-payload.json`)
**Author:** claude/agent (2026-08-16)
**Status:** Draft — companion to the shipped `caia-dod-gate` service
**Supersedes:** the memory-only enforcement in `dod-hard-rule`

## 1. Problem

DoD enforcement lives in an agent-memory rule. Agents load, forget, or skip
it. Result: on 2026-08-16, `caia.stolution.com` was marked "Done" while the
URL returned 404. This class of failure is undetectable at review time and
compounds — a "done" ticket unblocks other work built on the assumption it
actually works.

## 2. Goals & non-goals

**Goals**
- Move DoD enforcement from memory to code — a service the LLM cannot bypass.
- Same enforcement across three surfaces: Jira transitions, GitHub PR merges,
  CAIA pipeline stages.
- Deterministic decisions (given the same evidence + context, the same outcome).
- Free-OSS-only, self-hosted (per `ci-cost-elimination-direction`).
- No human in loop (per `no-human-in-loop`).

**Non-goals**
- The gate does NOT run tests itself. That's `live-verify-runner`.
- The gate does NOT store evidence. That's `evidence-store`.
- The gate does NOT authorise humans to override. There is no override.

## 3. Architecture

```
                +----------------------+           +------------------+
Jira transition | Jira Automation      |---HTTP--->|                  |
                +----------------------+           |                  |
                +----------------------+           |                  |
GitHub PR check | GitHub App           |---HTTP--->|  caia-dod-gate   |
                +----------------------+           |  (this service)  |
                +----------------------+           |                  |
CAIA pipeline   | caia-orchestrator    |---HTTP--->|                  |
                +----------------------+           +--------+---------+
                                                            |
                                    +---- OPA (Kernel-3) <--+  required tests
                                    |
                                    +---- evidence-store  <--+  passed tests
                                    |     (STOL-860)
                                    |
                                    +---- factory-otel    <--+  metrics/logs
                                          (STOL-865)
```

## 4. Decision algorithm

```
input:  TicketContext { key, ticket_type, labels, changed_paths, deployed_url }
        evidence_manifest_id (optional)

required := OPA.eval("data.dod_gate.required_tests", input)
          | fallback: app/rules.py required_tests_local(input)

manifest := evidence-store.GET /manifests/{id} or /tickets/{key}/latest
         | on 5xx: return MISSING with reason "evidence-store unreachable"
         | on 404: manifest = None

for t in required:
  entries := manifest.tests where test_type == t, sorted by ran_at desc
  latest  := entries[0] or None
  if latest is None:                 → missing += t
  elif latest.ran_at < now - 24h:    → stale   += t
  elif not latest.passed:            → failed  += t
  else:                              → passed  += t

decision :=
  FAIL    if failed
  MISSING if missing or stale
  PASS    otherwise
```

## 5. Ticket-type → required tests (canonical)

| Ticket type   | Required tests                          | Rationale                                              |
|---------------|-----------------------------------------|--------------------------------------------------------|
| UI            | playwright + a11y + cwv                 | prove it renders, prove it's accessible, prove it's fast |
| API           | contract + integration                  | schema stable + real endpoint answers                  |
| Event         | event (produce+consume roundtrip)       | producers AND consumers work                            |
| DB            | db_migration                            | migration applies, query returns expected              |
| Observability | observability (metric+log+trace assert) | it emits what we say it emits                          |
| Cross-cutting | sast + dast                             | security surface unchanged                             |
| Spike         | (none — design-doc evidence suffices)   | spikes are learning, not shipping                      |
| Other         | playwright                              | conservative default: at least the URL renders content |

Modifiers (additive):
- Any UI-changed path → adds playwright + a11y + cwv.
- `security` label → adds sast + dast.
- `observability` label → adds observability assert.

The Rego policy under `rules/dod_gate.rego` and `app/rules.py::required_tests_local`
MUST return identical outputs — enforced by a CI parity test.

## 6. Fail-closed posture

- Evidence-store 5xx → MISSING (never PASS).
- OPA 5xx → local ruleset fallback (which is byte-equivalent).
- Missing ticket key on a PR → MISSING (a PR without a ticket is itself a DoD violation).
- The `DOD_GATE_ENFORCE=false` env exists only for shadow-deploy validation; prod is always `true`.

## 7. Rollout

1. Deploy `caia-dod-gate` container in shadow mode (`enforce=false`) for 24h.
   Compare decisions to reality: any manual-marked-done ticket that would have
   been blocked is a bug in the rules (or a real DoD violation caught).
2. Flip `enforce=true`. Register the Jira automation and the GitHub required check.
3. Wire SF-98 into caia-orchestrator as `on_fail: block_transition`.
4. Update `dod-hard-rule` memory to reference this service.

## 8. Reuse ledger

| Component            | Ticket    | Reuse                              |
|----------------------|-----------|------------------------------------|
| live-verify-runner   | STOL-863  | executes Playwright / a11y / CWV   |
| evidence-store       | STOL-860  | 24h manifest store                 |
| factory-otel         | STOL-865  | Prom + Loki + Tempo pipe           |
| OPA / Kernel-3       | STOL-1034 | Rego evaluator                     |
| Vault (creds)        | (baseline)| Jira token, GitHub App private key |

No new vendors (per `orchestrator_stack_ratified` / `credential_governance`).

## 9. Open questions

- **Jira token provisioning gap** — `secret/stolution/prod/atlassian` isn't
  currently populated (see `atlassian_token_provisioning_gap` memory). This
  service doesn't call Jira, only responds to Jira's webhooks — so it's not
  blocked. But the E2E verify script needs it to create the smoke ticket.
- **Retroactive enforcement** — should existing "Done" tickets be re-scored?
  Recommend: no, but track from cutover forward.
- **Evidence-store TTL** — currently 24h freshness at gate-time. If evidence
  runs cost more than expected, extend to 72h and revisit.
