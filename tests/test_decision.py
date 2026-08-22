"""Decision-engine unit tests."""

from __future__ import annotations

from datetime import timedelta

from app.decision import evaluate
from app.models import Decision, TestType, TicketContext, TicketType


def test_pass_when_all_required_present_and_passing(make_manifest, now):
    ctx = TicketContext(key="STOL-1000", ticket_type=TicketType.UI)
    m = make_manifest(
        "STOL-1000",
        [
            (TestType.PLAYWRIGHT, True, timedelta(minutes=5)),
            (TestType.A11Y, True, timedelta(minutes=5)),
            (TestType.CWV, True, timedelta(minutes=5)),
        ],
    )
    r = evaluate(ctx, m, [TestType.PLAYWRIGHT, TestType.A11Y, TestType.CWV], now=now)
    assert r.decision is Decision.PASS
    assert not r.missing_tests
    assert set(r.passed_tests) == {TestType.PLAYWRIGHT, TestType.A11Y, TestType.CWV}


def test_missing_when_no_manifest(now):
    ctx = TicketContext(key="STOL-1001", ticket_type=TicketType.UI)
    r = evaluate(ctx, None, [TestType.PLAYWRIGHT], now=now)
    assert r.decision is Decision.MISSING
    assert TestType.PLAYWRIGHT in r.missing_tests


def test_missing_when_partial_evidence(make_manifest, now):
    ctx = TicketContext(key="STOL-1002", ticket_type=TicketType.UI)
    m = make_manifest("STOL-1002", [(TestType.PLAYWRIGHT, True, timedelta(minutes=1))])
    r = evaluate(ctx, m, [TestType.PLAYWRIGHT, TestType.A11Y, TestType.CWV], now=now)
    assert r.decision is Decision.MISSING
    assert TestType.A11Y in r.missing_tests and TestType.CWV in r.missing_tests
    assert TestType.PLAYWRIGHT in r.passed_tests


def test_fail_when_test_evidence_says_failed(make_manifest, now):
    ctx = TicketContext(key="STOL-1003", ticket_type=TicketType.API)
    m = make_manifest(
        "STOL-1003",
        [
            (TestType.CONTRACT, True, timedelta(minutes=1)),
            (TestType.INTEGRATION, False, timedelta(minutes=1)),  # <-- failed
        ],
    )
    r = evaluate(ctx, m, [TestType.CONTRACT, TestType.INTEGRATION], now=now)
    assert r.decision is Decision.FAIL
    assert TestType.INTEGRATION in r.missing_tests  # "missing" in response = missing|stale|failed


def test_stale_evidence_treated_as_missing(make_manifest, now):
    ctx = TicketContext(key="STOL-1004", ticket_type=TicketType.API)
    # 25h old > 24h freshness window
    m = make_manifest("STOL-1004", [(TestType.CONTRACT, True, timedelta(hours=25))])
    r = evaluate(ctx, m, [TestType.CONTRACT], now=now)
    assert r.decision is Decision.MISSING
    assert TestType.CONTRACT in r.stale_tests


def test_latest_evidence_wins_over_older_failure(make_manifest, now):
    ctx = TicketContext(key="STOL-1005", ticket_type=TicketType.API)
    m = make_manifest(
        "STOL-1005",
        [
            (TestType.CONTRACT, False, timedelta(hours=2)),  # older, failed
            (TestType.CONTRACT, True, timedelta(minutes=5)),  # newer, passed
        ],
    )
    r = evaluate(ctx, m, [TestType.CONTRACT], now=now)
    assert r.decision is Decision.PASS


def test_spike_passes_with_empty_required(now):
    from app.models import EvidenceManifest

    ctx = TicketContext(key="STOL-1006", ticket_type=TicketType.SPIKE)
    m = EvidenceManifest(manifest_id="m-empty", ticket_key="STOL-1006", created_at=now, tests=[])
    r = evaluate(ctx, m, [], now=now)
    assert r.decision is Decision.PASS
