"""Extract TicketContext + linked-ticket key from a GitHub PR webhook payload."""

from __future__ import annotations

import re

from .models import TicketContext, TicketType

# Match "STOL-1234" in PR title, branch, or body.
_TICKET_RE = re.compile(r"\b([A-Z][A-Z0-9]+-\d+)\b")


def extract_ticket_key(pull_request: dict) -> str | None:
    for field in ("title", "head_ref", "body"):
        value = pull_request.get(field) if field != "head_ref" else (pull_request.get("head") or {}).get("ref")
        if not value:
            continue
        m = _TICKET_RE.search(str(value))
        if m:
            return m.group(1)
    return None


def context_from_github(pull_request: dict, changed_files: list[str] | None = None) -> TicketContext:
    labels = [str((l.get("name") if isinstance(l, dict) else l)) for l in (pull_request.get("labels") or [])]
    key = extract_ticket_key(pull_request) or ""
    return TicketContext(
        key=key,
        ticket_type=TicketType.OTHER,
        labels=labels,
        changed_paths=list(changed_files or []),
    )
