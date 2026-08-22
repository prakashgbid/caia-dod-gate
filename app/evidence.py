"""Evidence-store client (reuses STOL-860 evidence-store).

STOL-860 API (verified on stolution 2026-08-16):
  POST /evidence  {ticket_key, phase, payload}  -> {id, signature}
  GET  /evidence/{manifest_id}                  -> {id, ticket_key, phase,
                                                    payload, signature,
                                                    verifier_verdict, created_at}

There is no server-side "latest by ticket" endpoint — the caller MUST pass
`manifest_id`. See follow-up STOL-1066 to add ticket-latest to evidence-store.
Until then, calling without a manifest_id returns None (which surfaces as
Decision.MISSING at the gate — fail closed per dod-hard-rule).

The `payload` field of a manifest is expected to carry the shape:
    {"tests": [{"test_type": "...", "passed": bool, "ran_at": iso, "runner": "..."}]}
which live-verify-runner (STOL-863) writes when it produces evidence.
"""

from __future__ import annotations

from datetime import datetime, timezone

import httpx
import structlog

from .config import settings
from .models import EvidenceManifest, TestEvidence

log = structlog.get_logger(__name__)


class EvidenceStoreError(RuntimeError):
    pass


def _row_to_manifest(row: dict) -> EvidenceManifest:
    """Adapt STOL-860 row shape to our EvidenceManifest."""

    payload = row.get("payload") or {}
    raw_tests = payload.get("tests") or []
    tests: list[TestEvidence] = []
    for t in raw_tests:
        # Silently skip malformed entries — evidence-store trusts payload shape.
        try:
            tests.append(TestEvidence.model_validate(t))
        except Exception as e:  # noqa: BLE001
            log.warning("evidence_test_entry_invalid", error=str(e), entry=t)
    created_raw = row.get("created_at")
    if isinstance(created_raw, str):
        created_at = datetime.fromisoformat(created_raw.replace("Z", "+00:00"))
    elif isinstance(created_raw, datetime):
        created_at = created_raw
    else:
        created_at = datetime.now(timezone.utc)
    return EvidenceManifest(
        manifest_id=row.get("id") or row.get("manifest_id") or "",
        ticket_key=row.get("ticket_key") or "",
        created_at=created_at,
        tests=tests,
    )


async def fetch_manifest(
    ticket_key: str,
    manifest_id: str | None,
    http: httpx.AsyncClient | None = None,
) -> EvidenceManifest | None:
    """Fetch a specific manifest by id.

    Returns None if evidence-store has nothing for this manifest_id, or if no
    manifest_id was supplied (STOL-860 has no ticket-latest endpoint yet — see
    follow-up STOL-1066). Raises EvidenceStoreError on transport/5xx.
    """

    if not manifest_id:
        # No way to look up latest — fail-closed at the gate.
        log.info("no_manifest_id_supplied", ticket=ticket_key)
        return None

    client = http or httpx.AsyncClient(timeout=5.0)
    close = http is None
    try:
        url = f"{settings.evidence_store_url}/evidence/{manifest_id}"
        r = await client.get(url)
        if r.status_code == 404:
            return None
        r.raise_for_status()
        return _row_to_manifest(r.json())
    except httpx.HTTPError as e:
        raise EvidenceStoreError(str(e)) from e
    finally:
        if close:
            await client.aclose()


def is_fresh(ran_at: datetime, now: datetime | None = None, max_age_s: int | None = None) -> bool:
    now = now or datetime.now(timezone.utc)
    if ran_at.tzinfo is None:
        ran_at = ran_at.replace(tzinfo=timezone.utc)
    age = (now - ran_at).total_seconds()
    return age <= (max_age_s or settings.evidence_max_age_seconds)
