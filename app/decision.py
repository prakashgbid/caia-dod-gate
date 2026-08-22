"""Core gate decision logic — pure function of ticket context + evidence manifest."""

from __future__ import annotations

from datetime import datetime, timezone

from .evidence import is_fresh
from .metrics import dod_gate_decisions_total, dod_gate_missing_tests_total, dod_gate_evidence_age
from .models import (
    Decision,
    EvidenceManifest,
    GateDecisionResponse,
    TestType,
    TicketContext,
)
from .rules import infer_ticket_type


def evaluate(
    context: TicketContext,
    manifest: EvidenceManifest | None,
    required: list[TestType],
    now: datetime | None = None,
) -> GateDecisionResponse:
    """Decide PASS/FAIL/MISSING for a ticket.

    Rules (identical between OPA Rego and this):
      * If any required test has no evidence in the manifest -> MISSING.
      * If any required test has evidence but it is stale (>24h) -> MISSING (stale).
      * If any required test's evidence exists+fresh but is `passed=false` -> FAIL.
      * Otherwise -> PASS.
    """

    now = now or datetime.now(timezone.utc)
    ticket_type = infer_ticket_type(context)

    passed: list[TestType] = []
    missing: list[TestType] = []
    stale: list[TestType] = []
    failed: list[TestType] = []
    reasons: list[str] = []

    by_type: dict[TestType, list] = {}
    if manifest:
        for e in manifest.tests:
            by_type.setdefault(e.test_type, []).append(e)

    for t in required:
        entries = by_type.get(t) or []
        # Only the most-recent evidence of each type counts.
        entries.sort(key=lambda x: x.ran_at, reverse=True)
        latest = entries[0] if entries else None
        if latest is None:
            missing.append(t)
            reasons.append(f"no evidence for required test '{t.value}'")
            dod_gate_missing_tests_total.labels(test_type=t.value).inc()
            continue
        if not is_fresh(latest.ran_at, now=now):
            stale.append(t)
            reasons.append(f"evidence for '{t.value}' is stale (ran_at={latest.ran_at.isoformat()})")
            dod_gate_missing_tests_total.labels(test_type=t.value).inc()
            continue
        age = (now - (latest.ran_at if latest.ran_at.tzinfo else latest.ran_at.replace(tzinfo=timezone.utc))).total_seconds()
        dod_gate_evidence_age.labels(test_type=t.value).observe(age)
        if not latest.passed:
            failed.append(t)
            reasons.append(f"evidence for '{t.value}' FAILED (runner={latest.runner})")
            continue
        passed.append(t)

    if failed:
        decision = Decision.FAIL
    elif missing or stale:
        decision = Decision.MISSING
    else:
        decision = Decision.PASS
        reasons.append("all required tests passed within freshness window")

    dod_gate_decisions_total.labels(ticket_type=ticket_type.value, decision=decision.value).inc()

    return GateDecisionResponse(
        ticket_key=context.key,
        decision=decision,
        reasons=reasons,
        required_tests=required,
        passed_tests=passed,
        missing_tests=missing + stale + failed,
        stale_tests=stale,
        evidence_manifest_id=(manifest.manifest_id if manifest else None),
        evaluated_at=now,
    )
