"""Pydantic contracts for the DoD gate."""

from __future__ import annotations

from datetime import datetime
from enum import Enum
from typing import Literal

from pydantic import BaseModel, Field


class TestType(str, Enum):
    PLAYWRIGHT = "playwright"
    CONTRACT = "contract"
    INTEGRATION = "integration"
    EVENT = "event"
    DB_MIGRATION = "db_migration"
    OBSERVABILITY = "observability"
    A11Y = "a11y"
    CWV = "cwv"
    SAST = "sast"
    DAST = "dast"
    UNIT = "unit"


class TicketType(str, Enum):
    UI = "ui"
    API = "api"
    EVENT = "event"
    DB = "db"
    OBSERVABILITY = "observability"
    CROSS_CUTTING = "cross_cutting"
    SPIKE = "spike"  # spikes require design-doc evidence only
    CONTROL_PLANE = "control_plane"  # backend service w/ no UI — see app caia.yaml manifest
    OTHER = "other"


class Decision(str, Enum):
    PASS = "PASS"
    FAIL = "FAIL"
    MISSING = "MISSING"


class TestEvidence(BaseModel):
    test_type: TestType
    passed: bool
    ran_at: datetime
    runner: str  # e.g. "live-verify-runner"
    manifest_url: str | None = None
    details: dict = Field(default_factory=dict)


class EvidenceManifest(BaseModel):
    manifest_id: str
    ticket_key: str
    created_at: datetime
    tests: list[TestEvidence] = Field(default_factory=list)


class TicketContext(BaseModel):
    """Everything the gate needs to decide required tests."""

    key: str
    ticket_type: TicketType = TicketType.OTHER
    labels: list[str] = Field(default_factory=list)
    changed_paths: list[str] = Field(default_factory=list)
    deployed_url: str | None = None


class GateDecisionRequest(BaseModel):
    ticket_key: str
    test_evidence_manifest_id: str | None = None
    context: TicketContext | None = None


class GateDecisionResponse(BaseModel):
    ticket_key: str
    decision: Decision
    reasons: list[str] = Field(default_factory=list)
    required_tests: list[TestType] = Field(default_factory=list)
    passed_tests: list[TestType] = Field(default_factory=list)
    missing_tests: list[TestType] = Field(default_factory=list)
    stale_tests: list[TestType] = Field(default_factory=list)
    evidence_manifest_id: str | None = None
    evaluated_at: datetime


class JiraTransitionWebhook(BaseModel):
    """Subset of Jira Automation webhook payload we consume."""

    issue: dict
    transition: dict | None = None
    test_evidence_manifest_id: str | None = None


class GithubPRWebhook(BaseModel):
    """Subset of GitHub PR check-request payload."""

    action: Literal["opened", "synchronize", "reopened", "ready_for_review"] | str
    pull_request: dict
    repository: dict
    installation: dict | None = None
    test_evidence_manifest_id: str | None = None


class WebhookDecisionResponse(BaseModel):
    allow: bool
    decision: Decision
    reasons: list[str] = Field(default_factory=list)
    missing_tests: list[TestType] = Field(default_factory=list)
