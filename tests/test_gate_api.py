"""HTTP-level tests for /gate/decision, /webhook/jira-transition, /webhook/github-pr."""

from __future__ import annotations

from datetime import datetime, timezone

from httpx import Response

from app.models import EvidenceManifest, TestEvidence, TestType


def _now():
    return datetime.now(timezone.utc)


def _passing_ui_manifest(ticket_key: str) -> EvidenceManifest:
    now = _now()
    return EvidenceManifest(
        manifest_id=f"m-{ticket_key.lower()}",
        ticket_key=ticket_key,
        created_at=now,
        tests=[
            TestEvidence(test_type=TestType.PLAYWRIGHT, passed=True, ran_at=now, runner="lvr"),
            TestEvidence(test_type=TestType.A11Y, passed=True, ran_at=now, runner="lvr"),
            TestEvidence(test_type=TestType.CWV, passed=True, ran_at=now, runner="lvr"),
        ],
    )


def _mock_no_manifest(router, evidence_url, ticket_key):
    router.get(f"{evidence_url}/tickets/{ticket_key}/latest").mock(
        return_value=Response(404, json={"detail": "not found"})
    )


def _mock_manifest(router, evidence_url, manifest: EvidenceManifest):
    router.get(f"{evidence_url}/tickets/{manifest.ticket_key}/latest").mock(
        return_value=Response(200, json=manifest.model_dump(mode="json"))
    )


def test_healthz(client):
    r = client.get("/healthz")
    assert r.status_code == 200
    assert r.json()["ok"] is True


def test_metrics_exposes_counters(client):
    r = client.get("/metrics")
    assert r.status_code == 200
    body = r.text
    assert "dod_gate_decisions_total" in body
    assert "dod_gate_missing_tests_total" in body


def test_gate_decision_missing_when_no_evidence(client, mocked_http, evidence_url):
    _mock_no_manifest(mocked_http, evidence_url, "STOL-2000")
    r = client.post(
        "/gate/decision",
        json={"ticket_key": "STOL-2000", "context": {"key": "STOL-2000", "ticket_type": "ui"}},
    )
    assert r.status_code == 200
    body = r.json()
    assert body["decision"] == "MISSING"
    assert "playwright" in body["missing_tests"]


def test_gate_decision_pass(client, mocked_http, evidence_url):
    _mock_manifest(mocked_http, evidence_url, _passing_ui_manifest("STOL-2001"))
    r = client.post(
        "/gate/decision",
        json={"ticket_key": "STOL-2001", "context": {"key": "STOL-2001", "ticket_type": "ui"}},
    )
    assert r.status_code == 200
    assert r.json()["decision"] == "PASS"


def test_jira_webhook_allows_non_done_transitions(client, mocked_http):
    r = client.post(
        "/webhook/jira-transition",
        json={
            "issue": {"key": "STOL-2100", "fields": {"labels": [], "issuetype": {"name": "Story"}}},
            "transition": {"from": "To Do", "to": "In Progress"},
        },
    )
    assert r.status_code == 200
    assert r.json()["allow"] is True


def test_jira_webhook_blocks_done_when_missing(client, mocked_http, evidence_url):
    _mock_no_manifest(mocked_http, evidence_url, "STOL-2101")
    r = client.post(
        "/webhook/jira-transition",
        json={
            "issue": {
                "key": "STOL-2101",
                "fields": {"labels": ["ui"], "issuetype": {"name": "Story"}},
            },
            "transition": {"from": "In Review", "to": "Done"},
        },
    )
    assert r.status_code == 409
    detail = r.json()["detail"]
    assert detail["allow"] is False
    assert detail["decision"] == "MISSING"


def test_jira_webhook_allows_done_when_passes(client, mocked_http, evidence_url):
    _mock_manifest(mocked_http, evidence_url, _passing_ui_manifest("STOL-2102"))
    r = client.post(
        "/webhook/jira-transition",
        json={
            "issue": {
                "key": "STOL-2102",
                "fields": {"labels": ["ui"], "issuetype": {"name": "Story"}},
            },
            "transition": {"from": "In Review", "to": "Done"},
        },
    )
    assert r.status_code == 200
    assert r.json()["allow"] is True


def test_github_webhook_rejects_pr_without_ticket_key(client, mocked_http):
    r = client.post(
        "/webhook/github-pr",
        json={
            "action": "opened",
            "pull_request": {"title": "misc cleanup", "body": "", "head": {"ref": "cleanup"}},
            "repository": {"full_name": "thivaan/caia-platform"},
        },
    )
    assert r.status_code == 200
    body = r.json()
    assert body["allow"] is False
    assert body["decision"] == "MISSING"


def test_github_webhook_uses_ticket_from_pr_title(client, mocked_http, evidence_url):
    _mock_no_manifest(mocked_http, evidence_url, "STOL-2200")
    r = client.post(
        "/webhook/github-pr",
        json={
            "action": "opened",
            "pull_request": {
                "title": "STOL-2200: add /widgets endpoint",
                "body": "",
                "head": {"ref": "feat/STOL-2200-widgets"},
                "labels": [{"name": "api"}],
            },
            "repository": {"full_name": "thivaan/caia-platform"},
        },
    )
    assert r.status_code == 200
    body = r.json()
    assert body["allow"] is False
    assert body["decision"] == "MISSING"
    assert "contract" in body["missing_tests"] and "integration" in body["missing_tests"]


def test_evidence_store_outage_fails_closed(client, mocked_http, evidence_url):
    mocked_http.get(f"{evidence_url}/tickets/STOL-2300/latest").mock(return_value=Response(503))
    r = client.post(
        "/gate/decision",
        json={"ticket_key": "STOL-2300", "context": {"key": "STOL-2300", "ticket_type": "ui"}},
    )
    assert r.status_code == 200
    assert r.json()["decision"] == "MISSING"
    assert any("evidence-store unreachable" in reason for reason in r.json()["reasons"])


def test_status_endpoint(client, mocked_http, evidence_url):
    _mock_no_manifest(mocked_http, evidence_url, "STOL-2400")
    r = client.get("/status/STOL-2400")
    assert r.status_code == 200
    assert r.json()["ticket_key"] == "STOL-2400"
