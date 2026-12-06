"""Native-process memory ownership contract test; never connects to a database.

This complements (but does not replace) the local Workerd OIDC-denial smoke test.
Development identity is used only in this disposable test process to exercise
Coach roster create/read and cross-Coach/cross-tenant isolation in memory.
"""
from __future__ import annotations

import os

os.environ["KAIZO_ENVIRONMENT"] = "staging"
os.environ["KAIZO_PERSISTENCE_MODE"] = "memory"
os.environ["KAIZO_IDENTITY_MODE"] = "development"
os.environ.pop("DATABASE_URL", None)

import persistence  # noqa: E402

if persistence.is_postgres_enabled():
    raise RuntimeError("Refusing memory ownership test: PostgreSQL persistence is enabled")
if os.environ.get("DATABASE_URL"):
    raise RuntimeError("Refusing memory ownership test: DATABASE_URL is present")

from app import app  # noqa: E402,F401
from fastapi import HTTPException  # noqa: E402
from productization import coach_roster  # noqa: E402
from productization.product_api import (  # noqa: E402
    CoachAthleteCreateRequest,
    create_coach_athlete,
    get_coach_athlete,
)


def identity(actor: str, tenant: str) -> dict:
    return {
        "authorization": None,
        "actor_id": actor,
        "role": "coach",
        "tenant_id": tenant,
        "owner": None,
    }


def main() -> None:
    coach_roster.reset_memory_state()
    owner = identity("coach-memory-a", "academy-memory-a")
    other_coach = identity("coach-memory-b", "academy-memory-a")
    other_tenant = identity("coach-memory-c", "academy-memory-b")

    created = create_coach_athlete(
        CoachAthleteCreateRequest(
            display_name="Disposable Coach Memory Athlete",
            metadata={"test_only": True, "source": "local-memory-contract"},
        ),
        **owner,
    )
    athlete_id = created["athlete_id"]
    if created.get("execution_authorized") is not False:
        raise AssertionError("Coach creation must not grant execution authority")

    loaded = get_coach_athlete(athlete_id=athlete_id, **owner)
    if loaded.get("display_name") != "Disposable Coach Memory Athlete":
        raise AssertionError("Owner Coach could not read the newly created athlete")

    for foreign_identity, label in (
        (other_coach, "cross-Coach"),
        (other_tenant, "cross-tenant"),
    ):
        try:
            get_coach_athlete(athlete_id=athlete_id, **foreign_identity)
        except HTTPException as exc:
            if exc.status_code != 404:
                raise AssertionError(f"{label} access returned HTTP {exc.status_code}") from exc
        else:
            raise AssertionError(f"{label} access unexpectedly returned the athlete")

    if persistence.is_postgres_enabled() or os.environ.get("DATABASE_URL"):
        raise AssertionError("Memory ownership test crossed the database boundary")

    print("PASS memory-only Coach create/read cycle")
    print("PASS cross-Coach isolation")
    print("PASS cross-tenant isolation")
    print("PASS execution_authorized remains false")
    print("PASS no DATABASE_URL and no PostgreSQL persistence")


if __name__ == "__main__":
    main()
