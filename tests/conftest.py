"""Shared fixtures — pure in-process stubs, no network."""

from __future__ import annotations

import os
from datetime import datetime, timedelta, timezone

# Strip any inherited SOCKS/HTTPS proxy env from the sandbox — respx intercepts
# in-memory, and httpx's proxy autodetection would otherwise pull in socksio.
for _p in ("HTTP_PROXY", "HTTPS_PROXY", "ALL_PROXY", "http_proxy", "https_proxy", "all_proxy"):
    os.environ.pop(_p, None)
os.environ["NO_PROXY"] = "*"
os.environ["no_proxy"] = "*"

import pytest
import respx
from fastapi.testclient import TestClient
from httpx import Response

from app.config import settings
from app.main import app
from app.models import EvidenceManifest, TestEvidence, TestType


@pytest.fixture
def client() -> TestClient:
    return TestClient(app)


@pytest.fixture
def now() -> datetime:
    return datetime(2026, 8, 16, 12, 0, 0, tzinfo=timezone.utc)


@pytest.fixture
def evidence_url() -> str:
    return settings.evidence_store_url


def _ev(t: TestType, passed: bool, ran_at: datetime) -> TestEvidence:
    return TestEvidence(test_type=t, passed=passed, ran_at=ran_at, runner="live-verify-runner")


@pytest.fixture
def make_manifest(now):
    def _make(ticket_key: str, tests: list[tuple[TestType, bool, timedelta]]):
        return EvidenceManifest(
            manifest_id=f"m-{ticket_key.lower()}",
            ticket_key=ticket_key,
            created_at=now,
            tests=[_ev(t, p, now - dt) for (t, p, dt) in tests],
        )

    return _make


@pytest.fixture
def mocked_http():
    """Yield a respx router. OPA always 500s -> forces local ruleset.

    Individual tests attach evidence-store mocks via `router.get(...)`.
    """

    with respx.mock(assert_all_called=False, assert_all_mocked=False) as router:
        router.post(url__regex=r".*/v1/data/dod_gate/required_tests").mock(
            return_value=Response(500, json={"error": "opa forced down"})
        )
        yield router
