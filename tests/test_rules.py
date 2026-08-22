"""Rules-engine unit tests — ticket-type inference + required-test selection."""

from __future__ import annotations

from app.models import TestType, TicketContext, TicketType
from app.rules import infer_ticket_type, required_tests_local


def test_ui_ticket_requires_playwright_a11y_cwv():
    ctx = TicketContext(key="STOL-1", ticket_type=TicketType.UI)
    assert set(required_tests_local(ctx)) >= {TestType.PLAYWRIGHT, TestType.A11Y, TestType.CWV}


def test_api_ticket_requires_contract_and_integration():
    ctx = TicketContext(key="STOL-2", ticket_type=TicketType.API)
    assert set(required_tests_local(ctx)) == {TestType.CONTRACT, TestType.INTEGRATION}


def test_event_ticket_requires_event_roundtrip():
    ctx = TicketContext(key="STOL-3", ticket_type=TicketType.EVENT)
    assert required_tests_local(ctx) == [TestType.EVENT]


def test_db_ticket_requires_migration():
    ctx = TicketContext(key="STOL-4", ticket_type=TicketType.DB)
    assert required_tests_local(ctx) == [TestType.DB_MIGRATION]


def test_observability_ticket_requires_observability():
    ctx = TicketContext(key="STOL-5", ticket_type=TicketType.OBSERVABILITY)
    assert required_tests_local(ctx) == [TestType.OBSERVABILITY]


def test_spike_ticket_requires_nothing_runtime():
    ctx = TicketContext(key="STOL-6", ticket_type=TicketType.SPIKE)
    assert required_tests_local(ctx) == []


def test_cross_cutting_requires_sast_and_dast():
    ctx = TicketContext(key="STOL-7", ticket_type=TicketType.CROSS_CUTTING)
    assert set(required_tests_local(ctx)) >= {TestType.SAST, TestType.DAST}


def test_path_inference_ui():
    ctx = TicketContext(key="STOL-8", changed_paths=["apps/web/src/foo.tsx"])
    assert infer_ticket_type(ctx) is TicketType.UI


def test_path_inference_db():
    ctx = TicketContext(key="STOL-9", changed_paths=["db/migrations/2026_08_16.sql"])
    assert infer_ticket_type(ctx) is TicketType.DB


def test_label_forces_type():
    ctx = TicketContext(key="STOL-10", labels=["api"])
    assert infer_ticket_type(ctx) is TicketType.API


def test_ui_paths_add_playwright_to_non_ui_ticket():
    ctx = TicketContext(
        key="STOL-11",
        ticket_type=TicketType.API,
        changed_paths=["apps/api/main.py", "apps/web/src/x.tsx"],
    )
    req = set(required_tests_local(ctx))
    assert TestType.PLAYWRIGHT in req and TestType.A11Y in req and TestType.CWV in req


def test_security_label_adds_sast_dast():
    ctx = TicketContext(key="STOL-12", ticket_type=TicketType.API, labels=["security"])
    req = set(required_tests_local(ctx))
    assert TestType.SAST in req and TestType.DAST in req


def test_observability_label_adds_obs_check():
    ctx = TicketContext(key="STOL-13", ticket_type=TicketType.OTHER, labels=["observability"])
    req = set(required_tests_local(ctx))
    assert TestType.OBSERVABILITY in req


def test_default_conservative_playwright_only():
    ctx = TicketContext(key="STOL-14")
    assert required_tests_local(ctx) == [TestType.PLAYWRIGHT]


def test_control_plane_ticket_requires_unit_and_integration_only():
    """STOL-6799 PR unblock: control-plane services (caia-orchestrator,
    caia-jira-bridge) have no UI, so playwright/a11y/cwv must NOT be
    required. See apps/caia-orchestrator/caia.yaml + apps/caia-jira-bridge/caia.yaml."""
    ctx = TicketContext(key="STOL-6799", ticket_type=TicketType.CONTROL_PLANE)
    assert set(required_tests_local(ctx)) == {TestType.UNIT, TestType.INTEGRATION}
    assert TestType.PLAYWRIGHT not in required_tests_local(ctx)


def test_control_plane_inferred_from_label():
    ctx = TicketContext(key="STOL-6799", labels=["control_plane"], changed_paths=["apps/caia-orchestrator/app/main.py"])
    assert infer_ticket_type(ctx) == TicketType.CONTROL_PLANE
    assert set(required_tests_local(ctx)) == {TestType.UNIT, TestType.INTEGRATION}


def test_infra_label_maps_to_cross_cutting_requires_sast_dast():
    # STOL-1011 regression: Jira label "infra" (not the literal enum value
    # "cross_cutting") must still resolve to CROSS_CUTTING and require SAST+DAST.
    ctx = TicketContext(key="STOL-1011", labels=["infra", "pgvector", "postgres"])
    assert infer_ticket_type(ctx) is TicketType.CROSS_CUTTING
    req = set(required_tests_local(ctx))
    assert TestType.SAST in req and TestType.DAST in req


def test_control_plane_dockerfile_change_adds_sast_dast():
    # SF-99a/STOL-9901: a control-plane app's Dockerfile counts as an infra
    # change -> sast+dast on top of the usual unit+integration.
    ctx = TicketContext(key="STOL-9901", ticket_type=TicketType.CONTROL_PLANE,
                        changed_paths=["apps/caia-dod-gate/Dockerfile"])
    req = set(required_tests_local(ctx))
    assert req == {TestType.UNIT, TestType.INTEGRATION, TestType.SAST, TestType.DAST}


def test_control_plane_without_infra_files_stays_unit_integration_only():
    ctx = TicketContext(key="STOL-9902", ticket_type=TicketType.CONTROL_PLANE,
                        changed_paths=["apps/caia-dod-gate/app/rules.py"])
    req = set(required_tests_local(ctx))
    assert req == {TestType.UNIT, TestType.INTEGRATION}


def test_docker_compose_change_adds_sast_dast():
    ctx = TicketContext(key="STOL-9903", ticket_type=TicketType.CONTROL_PLANE,
                        changed_paths=["apps/caia-scheduler/docker-compose.yml"])
    req = set(required_tests_local(ctx))
    assert TestType.SAST in req and TestType.DAST in req
