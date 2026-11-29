"""API-level positive and negative authorization regression tests.

These tests run only against the local TestClient with explicitly unverified
development identity headers. They do not call production or use real tokens.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT))

from fastapi.testclient import TestClient
from main import app


def client():
    return TestClient(app)


def headers(role="coach", tenant="TENANT-A", actor="test-actor", owner=None):
    value = {
        "X-KAIZO-Actor": actor,
        "X-KAIZO-Role": role,
        "X-KAIZO-Tenant": tenant,
    }
    if owner is not None:
        value["X-KAIZO-Resource-Owner"] = owner
    return value


def owned_athlete_id():
    from productization import coach_roster

    coach_roster.reset_memory_state()
    athlete = coach_roster.create_owned_athlete(
        tenant_id="TENANT-A",
        coach_actor_id="test-actor",
        display_name="Security regression athlete",
    )
    return athlete["athlete_id"]


def decision_payload(resource_tenant_id="TENANT-A", athlete_id=None):
    payload = {
        "resource_tenant_id": resource_tenant_id,
        "case_id": "SECURITY-REGRESSION-CASE",
        "decision": {"choice": "adapt"},
        "intervention": {"drill": "controlled-test"},
        "response_kpi": {"score": 1},
        "retest": {"score": 2},
    }
    if athlete_id is not None:
        payload["athlete_id"] = athlete_id
    return payload


def test_missing_identity_headers_and_bearer_fail_closed():
    response = client().get("/api/v1/product/navigation")
    # The active test environment may be development or production; both
    # must deny the request when no identity headers or bearer are supplied.
    assert response.status_code == 503


def test_unknown_role_is_rejected_closed(monkeypatch):
    monkeypatch.setenv("KAIZO_IDENTITY_MODE", "development")
    response = client().get(
        "/api/v1/product/navigation",
        headers=headers(role="administrator"),
    )
    assert response.status_code == 503


def test_athlete_cannot_read_another_athletes_progress():
    response = client().get(
        "/api/v1/product/athletes/athlete-B/progress",
        params={"resource_tenant_id": "TENANT-A"},
        headers=headers(role="athlete", owner="athlete-A"),
    )
    assert response.status_code == 403


def test_athlete_progress_rejects_cross_tenant_resource():
    response = client().get(
        "/api/v1/product/athletes/athlete-A/progress",
        params={"resource_tenant_id": "TENANT-B"},
        headers=headers(role="athlete", owner="athlete-A"),
    )
    assert response.status_code == 403


def test_intervention_requires_coach_role_and_explicit_approval():
    c = client()
    athlete_id = owned_athlete_id()
    unapproved = {
        **decision_payload(athlete_id=athlete_id),
        "coach_approved": False,
    }
    denied = c.post(
        "/api/v1/product/intervention",
        json=unapproved,
        headers=headers(role="coach", owner=athlete_id),
    )
    assert denied.status_code == 403

    non_coach = {
        **decision_payload(athlete_id=athlete_id),
        "coach_approved": True,
    }
    role_denied = c.post(
        "/api/v1/product/intervention",
        json=non_coach,
        headers=headers(role="athlete", owner=athlete_id),
    )
    assert role_denied.status_code == 403


def test_intervention_with_coach_approval_stays_non_executing():
    athlete_id = owned_athlete_id()
    response = client().post(
        "/api/v1/product/intervention",
        json={
            **decision_payload(athlete_id=athlete_id),
            "coach_approved": True,
        },
        headers=headers(role="coach", owner=athlete_id),
    )
    assert response.status_code == 200
    body = response.json()
    assert body["execution_authorized"] is False
    assert body["coach_final_authority"] is True


def test_oidc_verify_rejects_missing_bearer():
    response = client().get("/api/v1/product/auth/oidc/verify")
    assert response.status_code == 401


def _verified_product_principal(
    role="coach", actor="auth0|coach-A", tenant="TENANT-A",
    owner=None, academy_id=None, permissions=None,
):
    from types import SimpleNamespace

    return SimpleNamespace(
        actor_id=actor,
        role=role,
        tenant_id=tenant,
        resource_owner_id=owner,
        verified=True,
        source="oidc_jwt",
        permissions=frozenset(permissions or {"product"}),
        academy_id=academy_id,
    )


def test_verified_coach_progress_is_limited_to_primary_owned_athletes_and_ignores_headers(monkeypatch):
    from productization import product_api

    monkeypatch.setenv("KAIZO_IDENTITY_MODE", "oidc")
    principal = _verified_product_principal()
    monkeypatch.setattr(product_api, "resolve_principal", lambda *args: principal)
    monkeypatch.setattr(product_api.persistence, "is_postgres_enabled", lambda: True)

    observed = {}

    def owned_lookup(**kwargs):
        observed.update(kwargs)
        if kwargs["athlete_id"] == "ATHLETE-OWNED":
            return {"athlete_id": kwargs["athlete_id"]}
        return None

    monkeypatch.setattr(product_api.coach_roster, "get_owned_athlete", owned_lookup)

    foreign = client().get(
        "/api/v1/product/athletes/ATHLETE-FOREIGN/progress",
        params={"resource_tenant_id": "TENANT-A"},
        headers={
            "Authorization": "Bearer verified-coach-token",
            "X-KAIZO-Actor": "auth0|forged",
            "X-KAIZO-Role": "administrator",
            "X-KAIZO-Tenant": "TENANT-FORGED",
            "X-KAIZO-Resource-Owner": "ATHLETE-FOREIGN",
        },
    )
    assert foreign.status_code == 404
    assert observed == {
        "tenant_id": "TENANT-A",
        "coach_actor_id": "auth0|coach-A",
        "athlete_id": "ATHLETE-FOREIGN",
    }

    own = client().get(
        "/api/v1/product/athletes/ATHLETE-OWNED/progress",
        params={"resource_tenant_id": "TENANT-A"},
        headers={"Authorization": "Bearer verified-coach-token"},
    )
    assert own.status_code == 200, own.text
    assert own.json()["athlete_id"] == "ATHLETE-OWNED"


def test_verified_athlete_progress_uses_token_owner_not_spoofed_headers(monkeypatch):
    from productization import product_api

    monkeypatch.setenv("KAIZO_IDENTITY_MODE", "oidc")
    principal = _verified_product_principal(
        role="athlete", actor="auth0|athlete-A", owner="ATHLETE-A"
    )
    monkeypatch.setattr(product_api, "resolve_principal", lambda *args: principal)

    denied = client().get(
        "/api/v1/product/athletes/ATHLETE-B/progress",
        params={"resource_tenant_id": "TENANT-A"},
        headers={
            "Authorization": "Bearer verified-athlete-token",
            "X-KAIZO-Role": "coach",
            "X-KAIZO-Resource-Owner": "ATHLETE-B",
        },
    )
    assert denied.status_code == 403

    own = client().get(
        "/api/v1/product/athletes/ATHLETE-A/progress",
        params={"resource_tenant_id": "TENANT-A"},
        headers={"Authorization": "Bearer verified-athlete-token"},
    )
    assert own.status_code == 200, own.text


def test_academy_cannot_use_unscoped_athlete_progress_endpoint(monkeypatch):
    from productization import product_api

    monkeypatch.setenv("KAIZO_IDENTITY_MODE", "oidc")
    principal = _verified_product_principal(
        role="academy", actor="auth0|academy-A", academy_id="ACADEMY-A",
        permissions={"product", "academy:read"},
    )
    monkeypatch.setattr(product_api, "resolve_principal", lambda *args: principal)

    response = client().get(
        "/api/v1/product/athletes/ATHLETE-A/progress",
        params={"resource_tenant_id": "TENANT-A"},
        headers={"Authorization": "Bearer verified-academy-token"},
    )
    assert response.status_code == 403


def test_progress_routes_accept_bearer_without_identity_headers(monkeypatch):
    from productization import product_api

    observed = {}

    def fake_ctx(actor_id, role, tenant_id, owner, authorization=None):
        observed["authorization"] = authorization
        return object()

    class FakeSurface:
        def parent_progress(self, context, resource_tenant_id, athlete_id, extra):
            return {"ok": True}

    monkeypatch.setattr(product_api, "ctx", fake_ctx)
    monkeypatch.setattr(product_api, "get_surface", lambda: FakeSurface())

    response = client().get(
        "/api/v1/product/parents/linked/ATHLETE-A/progress",
        params={"resource_tenant_id": "TENANT-A"},
        headers={"Authorization": "Bearer verified-parent-token"},
    )
    assert response.status_code == 200
    assert observed["authorization"] == "Bearer verified-parent-token"
