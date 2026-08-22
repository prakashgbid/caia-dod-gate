# CAIA Pipeline — SF-98 Functional Browser as Mandatory DoD Gate

Per the CAIA Master Blueprint (STOL-1034), microfactory **SF-98 Functional
Browser** already produces Playwright evidence via `live-verify-runner`.
This document wires it as a **mandatory** gate before Story → Done.

## Change to the wizard pipeline

In `caia-platform/apps/caia-orchestrator/pipeline.yaml`:

```yaml
stages:
  # ... existing stages ...

  - id: sf-98-functional-browser
    name: Functional Browser Verification
    factory: SF-98
    when: always                      # was: when: ticket.type == "ui"
    outputs:
      - evidence_manifest_id
    on_fail: block_transition          # was: on_fail: warn

  - id: dod-gate
    name: DoD Gate
    when: transition == "story:done"
    action: http_post
    url: http://caia-dod-gate:9108/gate/decision
    body:
      ticket_key: "{{ ticket.key }}"
      test_evidence_manifest_id: "{{ stages.sf-98-functional-browser.outputs.evidence_manifest_id }}"
      context:
        key: "{{ ticket.key }}"
        ticket_type: "{{ ticket.type }}"
        labels: "{{ ticket.labels }}"
        changed_paths: "{{ pr.changed_paths }}"
        deployed_url: "{{ ticket.deployed_url }}"
    fail_if: "response.body.decision != 'PASS'"
    on_fail:
      action: transition_back
      comment: |
        DoD Gate blocked Story → Done.
        Missing: {{ response.body.missing_tests | join(", ") }}
```

## Ticket-type coverage

- **UI ticket** → SF-98 already runs.
- **API ticket** → SF-98 additionally runs contract + integration factory (SF-99).
- **Event ticket** → SF-100 (Event Roundtrip).
- **DB ticket** → SF-101 (Migration Verify).
- **Observability ticket** → SF-102 (OTel Assert).
- **Cross-cutting** → SF-103 (Security + a11y + CWV suite).

Each factory writes evidence to `evidence-store` with the same `manifest_id`;
the DoD gate reads them all in one call.
