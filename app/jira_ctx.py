"""Extract TicketContext from a Jira webhook payload."""

from __future__ import annotations

from .models import TicketContext, TicketType

# Jira issue-type name -> our TicketType.
_JIRA_TYPE_MAP: dict[str, TicketType] = {
    "story": TicketType.OTHER,
    "task": TicketType.OTHER,
    "bug": TicketType.OTHER,
    "spike": TicketType.SPIKE,
    "epic": TicketType.OTHER,
}


def context_from_jira(issue: dict) -> TicketContext:
    fields = issue.get("fields") or {}
    labels = [str(l) for l in (fields.get("labels") or [])]

    # Explicit test-scope label wins over issue-type inference.
    ticket_type: TicketType = TicketType.OTHER
    for lab in labels:
        low = lab.lower()
        if low in {t.value for t in TicketType}:
            ticket_type = TicketType(low)
            break
    if ticket_type is TicketType.OTHER:
        jira_type = ((fields.get("issuetype") or {}).get("name") or "").lower()
        ticket_type = _JIRA_TYPE_MAP.get(jira_type, TicketType.OTHER)

    # Changed paths may be provided via custom field or by GitHub-Jira bridge.
    changed_paths = fields.get("customfield_changed_paths") or []

    # Deployed URL commonly lives in a Confluence-style custom field or the description.
    deployed_url = fields.get("customfield_deployed_url")

    return TicketContext(
        key=issue.get("key", ""),
        ticket_type=ticket_type,
        labels=labels,
        changed_paths=list(changed_paths),
        deployed_url=deployed_url,
    )
