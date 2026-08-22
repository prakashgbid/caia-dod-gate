"""FastAPI entrypoint."""

from __future__ import annotations

import time
from datetime import datetime, timezone

import structlog
from fastapi import FastAPI, HTTPException, Response
from prometheus_client import CONTENT_TYPE_LATEST, generate_latest

from .config import settings
from .decision import evaluate
from .evidence import EvidenceStoreError, fetch_manifest
from .github_ctx import context_from_github, extract_ticket_key
from .jira_ctx import context_from_jira
from .metrics import dod_gate_evaluation_seconds, dod_gate_webhook_total
from .models import (
    Decision,
    GateDecisionRequest,
    GateDecisionResponse,
    GithubPRWebhook,
    JiraTransitionWebhook,
    WebhookDecisionResponse,
)
from .rules import required_tests

log = structlog.get_logger(__name__)

app = FastAPI(title="caia-dod-gate", version="0.1.0")


@app.get("/healthz")
async def healthz() -> dict:
    return {"ok": True, "version": "0.1.0", "enforce": settings.enforce}


@app.get("/metrics")
async def metrics() -> Response:
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


@app.post("/gate/decision", response_model=GateDecisionResponse)
async def gate_decision(req: GateDecisionRequest) -> GateDecisionResponse:
    """Primary programmatic entrypoint — used by CAIA pipeline SF-98 step."""

    context = req.context or (await _minimum_context(req.ticket_key))
    return await _evaluate(context, req.test_evidence_manifest_id)


@app.post("/webhook/jira-transition", response_model=WebhookDecisionResponse)
async def jira_transition(payload: JiraTransitionWebhook) -> WebhookDecisionResponse:
    """Called by Jira automation BEFORE any -> Done transition.

    Returns 200 if allow, 409 if deny. Jira automation should treat any non-2xx
    as a hard block on the transition (per no-human-in-loop, no manual override).
    """

    transition = payload.transition or {}
    to_status = (transition.get("to") or "").lower()

    # Fast-path: only gate transitions to Done / Closed / Resolved / Deployed.
    if to_status not in {"done", "closed", "resolved", "deployed", "in production"}:
        dod_gate_webhook_total.labels(source="jira", outcome="not_applicable").inc()
        return WebhookDecisionResponse(allow=True, decision=Decision.PASS, reasons=["transition not gated"])

    context = context_from_jira(payload.issue)
    resp = await _evaluate(context, payload.test_evidence_manifest_id)
    outcome = "allow" if resp.decision is Decision.PASS else "deny"
    dod_gate_webhook_total.labels(source="jira", outcome=outcome).inc()

    if resp.decision is Decision.PASS or not settings.enforce:
        return WebhookDecisionResponse(
            allow=True, decision=resp.decision, reasons=resp.reasons, missing_tests=resp.missing_tests
        )

    raise HTTPException(
        status_code=409,
        detail=WebhookDecisionResponse(
            allow=False,
            decision=resp.decision,
            reasons=resp.reasons,
            missing_tests=resp.missing_tests,
        ).model_dump(mode="json"),
    )


@app.post("/webhook/github-pr", response_model=WebhookDecisionResponse)
async def github_pr(payload: GithubPRWebhook) -> WebhookDecisionResponse:
    """Called by the GitHub App as a required check before merge."""

    changed_files = payload.pull_request.get("_changed_files") or []
    context = context_from_github(payload.pull_request, changed_files=changed_files)
    if not context.key:
        # A PR with no linked ticket is itself a DoD violation.
        dod_gate_webhook_total.labels(source="github", outcome="no_ticket").inc()
        return WebhookDecisionResponse(
            allow=False,
            decision=Decision.MISSING,
            reasons=["PR title/branch/body has no ticket key (STOL-####)"],
        )
    resp = await _evaluate(context, payload.test_evidence_manifest_id)
    outcome = "allow" if resp.decision is Decision.PASS else "deny"
    dod_gate_webhook_total.labels(source="github", outcome=outcome).inc()
    return WebhookDecisionResponse(
        allow=resp.decision is Decision.PASS,
        decision=resp.decision,
        reasons=resp.reasons,
        missing_tests=resp.missing_tests,
    )


@app.get("/status/{ticket_key}", response_model=GateDecisionResponse)
async def status(ticket_key: str) -> GateDecisionResponse:
    context = await _minimum_context(ticket_key)
    return await _evaluate(context, manifest_id=None)


async def _minimum_context(ticket_key: str):
    """When only a ticket key is known (status endpoint), build a minimal context.

    We deliberately do NOT reach into Jira here — the caller can always POST
    /gate/decision with a richer context. The status endpoint reports what the
    gate would decide with defaults only.
    """

    from .models import TicketContext, TicketType

    return TicketContext(key=ticket_key, ticket_type=TicketType.OTHER)


async def _evaluate(context, manifest_id: str | None) -> GateDecisionResponse:
    start = time.perf_counter()
    try:
        req_tests = await required_tests(context)
        try:
            manifest = await fetch_manifest(context.key, manifest_id)
        except EvidenceStoreError as e:
            # Evidence-store outage MUST NOT allow-through — fail closed per dod-hard-rule.
            log.error("evidence_store_unreachable", error=str(e), ticket=context.key)
            return GateDecisionResponse(
                ticket_key=context.key,
                decision=Decision.MISSING,
                reasons=[f"evidence-store unreachable ({e}); failing closed"],
                required_tests=req_tests,
                evaluated_at=datetime.now(timezone.utc),
            )
        return evaluate(context, manifest, req_tests)
    finally:
        dod_gate_evaluation_seconds.observe(time.perf_counter() - start)
