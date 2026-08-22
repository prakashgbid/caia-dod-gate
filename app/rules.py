"""Rules engine — decides which tests are required for a given ticket context.

Primary implementation queries OPA (Kernel-3 in CAIA blueprint STOL-1034) with
a Rego policy. When OPA is unreachable, we fall back to an in-process
deterministic ruleset that mirrors the Rego so behavior is identical in tests.

This is *not* a temporary shim (per no-temporary-work). The in-process
implementation IS the canonical spec; the Rego policy under `rules/dod_gate.rego`
must remain byte-equivalent in decisions. A CI test asserts parity.
"""

from __future__ import annotations

import re

import httpx
import structlog

from .config import settings
from .models import TestType, TicketContext, TicketType

log = structlog.get_logger(__name__)


# Path-prefix -> ticket-type inference.
_PATH_TYPE_HINTS: list[tuple[str, TicketType]] = [
    ("apps/web/", TicketType.UI),
    ("apps/hub/", TicketType.UI),
    ("apps/caia-web/", TicketType.UI),
    ("packages/ui/", TicketType.UI),
    ("apps/api/", TicketType.API),
    ("packages/api-", TicketType.API),
    ("packages/contracts/", TicketType.API),
    ("packages/events/", TicketType.EVENT),
    ("apps/kafka-", TicketType.EVENT),
    ("db/migrations/", TicketType.DB),
    ("packages/db/", TicketType.DB),
    ("infrastructure/observability/", TicketType.OBSERVABILITY),
    ("packages/otel/", TicketType.OBSERVABILITY),
    ("infrastructure/", TicketType.CROSS_CUTTING),
    (".github/", TicketType.CROSS_CUTTING),
]

# Label synonyms that mean "this is an infra/platform change" but are not
# literal TicketType enum values (e.g. Jira label "infra" on STOL-1011).
# Added 2026-08-21 (SF-99a/STOL-9901) after SF-105 correctly blocked
# STOL-1011 pending SAST/DAST evidence but the "infra" label itself wasn't
# wired to CROSS_CUTTING.
_LABEL_SYNONYMS: dict[str, TicketType] = {
    "infra": TicketType.CROSS_CUTTING,
    "infrastructure": TicketType.CROSS_CUTTING,
    "platform": TicketType.CROSS_CUTTING,
    "devops": TicketType.CROSS_CUTTING,
    "backend": TicketType.CROSS_CUTTING,
}

# Files that make ANY app -- including a control-plane app whose base
# requirement is only [unit, integration] -- an infra change: the per-app
# caia.yaml manifest declares these under `infra_test_types` (SF-99a,
# STOL-9901). Single-sourced here (code-first-ai-only-for-decisions) rather
# than parsed per-app from YAML at request time.
_INFRA_FILE_RE = re.compile(
    r"(^|/)(Dockerfile[\w.\-]*|docker-compose[\w.\-]*\.ya?ml|deploy[\w.\-]*\.sh"
    r"|.*\.tf|k8s/.*\.ya?ml|infra(structure)?/.*)$"
)


def _touches_infra_files(changed_paths: list[str]) -> bool:
    return any(_INFRA_FILE_RE.search(p) for p in changed_paths)


def infer_ticket_type(ctx: TicketContext) -> TicketType:
    """Explicit ticket_type wins; then labels; then path prefixes; else OTHER."""

    if ctx.ticket_type is not TicketType.OTHER:
        return ctx.ticket_type

    for label in ctx.labels:
        lab = label.lower()
        for t in TicketType:
            if lab == t.value:
                return t
        if lab in _LABEL_SYNONYMS:
            return _LABEL_SYNONYMS[lab]

    for path in ctx.changed_paths:
        for prefix, t in _PATH_TYPE_HINTS:
            if path.startswith(prefix):
                return t

    return TicketType.OTHER


# Base requirements per ticket type. Cross-cutting adds SAST/DAST/a11y/CWV
# on top of whatever the ticket already needs.
_BASE_REQUIRED: dict[TicketType, list[TestType]] = {
    TicketType.UI: [TestType.PLAYWRIGHT, TestType.A11Y, TestType.CWV],
    TicketType.API: [TestType.CONTRACT, TestType.INTEGRATION],
    TicketType.EVENT: [TestType.EVENT],
    TicketType.DB: [TestType.DB_MIGRATION],
    TicketType.OBSERVABILITY: [TestType.OBSERVABILITY],
    TicketType.CROSS_CUTTING: [TestType.SAST, TestType.DAST],
    TicketType.SPIKE: [],  # spikes evidenced by design doc, not runtime tests
    # Control-plane services declare `type: control-plane` in their app
    # caia.yaml manifest (no UI => playwright/a11y/cwv do not apply).
    TicketType.CONTROL_PLANE: [TestType.UNIT, TestType.INTEGRATION],
    TicketType.OTHER: [TestType.PLAYWRIGHT],  # conservative default: at least prove URL renders
}


def required_tests_local(ctx: TicketContext) -> list[TestType]:
    """Deterministic in-process ruleset. Canonical spec."""

    ticket_type = infer_ticket_type(ctx)
    required: list[TestType] = list(_BASE_REQUIRED.get(ticket_type, []))

    # Any UI-changed path forces a11y + CWV even on non-UI tickets.
    if any(p.startswith(("apps/web/", "apps/hub/", "apps/caia-web/")) for p in ctx.changed_paths):
        for t in (TestType.PLAYWRIGHT, TestType.A11Y, TestType.CWV):
            if t not in required:
                required.append(t)

    # security label always adds SAST + DAST.
    if any(l.lower() in ("security", "sec", "cve") for l in ctx.labels):
        for t in (TestType.SAST, TestType.DAST):
            if t not in required:
                required.append(t)

    # observability label always adds observability assert.
    if any(l.lower() in ("observability", "otel", "metrics") for l in ctx.labels):
        if TestType.OBSERVABILITY not in required:
            required.append(TestType.OBSERVABILITY)

    # SF-99a / STOL-9901: ANY ticket (including control-plane, whose base is
    # only unit+integration) that touches infra files (Dockerfile,
    # docker-compose*, deploy*.sh, terraform, k8s manifests, infra*/) needs
    # SAST/DAST evidence on top of its normal requirement -- this is the
    # per-app manifest declaration referenced in apps/*/caia.yaml
    # (`infra_test_types: [sast, dast]`).
    if _touches_infra_files(ctx.changed_paths):
        for t in (TestType.SAST, TestType.DAST):
            if t not in required:
                required.append(t)

    return required


async def required_tests(ctx: TicketContext, http: httpx.AsyncClient | None = None) -> list[TestType]:
    """Prefer OPA; fall back to local ruleset with a warn log."""

    payload = {"input": ctx.model_dump(mode="json")}
    client = http or httpx.AsyncClient(timeout=2.0)
    try:
        r = await client.post(f"{settings.opa_url}/v1/data/dod_gate/required_tests", json=payload)
        r.raise_for_status()
        body = r.json()
        # OPA returns {} (no `result` key) when the policy path is not loaded.
        # That's not "no tests required" — that's "policy missing" — so fall back.
        if "result" not in body:
            log.warning("opa_policy_missing_falling_back", ticket=ctx.key)
            return required_tests_local(ctx)
        data = body["result"] or []
        # Defensive: an OPA rule that yields empty list is treated as policy bug
        # (never legitimate for a real ticket) — fall back to local canonical spec.
        if not data:
            log.warning("opa_returned_empty_falling_back", ticket=ctx.key)
            return required_tests_local(ctx)
        return [TestType(t) for t in data]
    except Exception as e:  # noqa: BLE001 — fall back deliberately
        log.warning("opa_unreachable_falling_back", error=str(e), ticket=ctx.key)
        return required_tests_local(ctx)
    finally:
        if http is None:
            await client.aclose()
