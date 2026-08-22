"""Prometheus metrics — scraped by factory-otel (STOL-865)."""

from prometheus_client import Counter, Histogram

dod_gate_decisions_total = Counter(
    "dod_gate_decisions_total",
    "Gate decisions bucketed by ticket type and outcome.",
    ["ticket_type", "decision"],
)

dod_gate_missing_tests_total = Counter(
    "dod_gate_missing_tests_total",
    "Missing/stale evidence per test type.",
    ["test_type"],
)

dod_gate_evaluation_seconds = Histogram(
    "dod_gate_evaluation_seconds",
    "Wall time to evaluate a gate decision.",
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0),
)

dod_gate_evidence_age = Histogram(
    "dod_gate_evidence_age_seconds",
    "Age of matched evidence at evaluation time.",
    ["test_type"],
    buckets=(60, 300, 900, 3600, 6 * 3600, 12 * 3600, 18 * 3600, 24 * 3600, 48 * 3600),
)

dod_gate_webhook_total = Counter(
    "dod_gate_webhook_total",
    "Webhook invocations bucketed by source and outcome.",
    ["source", "outcome"],
)
