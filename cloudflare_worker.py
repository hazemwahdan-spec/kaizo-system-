"""Cloudflare Workers entrypoint for the isolated KAIZO Coach Staging Worker.

This Staging deployment is intentionally memory-only and must never connect to
PostgreSQL, Hyperdrive, or any production persistence service.
"""
from __future__ import annotations

import os

# This Worker is Staging-only. Sanitize inherited process variables before
# importing the Core app: backend/main.py initializes PostgreSQL during import
# when PostgreSQL mode is enabled; Staging forbids that mode.
os.environ["KAIZO_ENVIRONMENT"] = "staging"
os.environ["KAIZO_PERSISTENCE_MODE"] = "memory"
os.environ.pop("DATABASE_URL", None)

# Fail during Worker startup if the RS256 cryptographic backend required by
# PyJWT is unavailable in the Pyodide/PyEmscripten runtime. A successful
# dependency resolution or dry-run bundle alone is not sufficient evidence.
try:
    from jwt.algorithms import has_crypto as _jwt_has_crypto
    from cryptography.hazmat.primitives.asymmetric import rsa as _rsa
except ImportError as exc:
    raise RuntimeError(
        "KAIZO Coach Staging requires PyJWT RS256 cryptography support"
    ) from exc

if not _jwt_has_crypto:
    raise RuntimeError(
        "KAIZO Coach Staging requires the PyJWT cryptography backend for RS256"
    )

from workers import WorkerEntrypoint, asgi

# Import during startup so Cloudflare can snapshot the FastAPI application.
from app import app


STAGING_OIDC_AUDIENCE = "https://api.staging.kaizo.system"


class Default(WorkerEntrypoint):
    async def fetch(self, request):
        environment = str(getattr(self.env, "KAIZO_ENVIRONMENT", "")).strip().lower()
        persistence_mode = str(
            getattr(self.env, "KAIZO_PERSISTENCE_MODE", "memory")
        ).strip().lower()

        if environment != "staging":
            raise RuntimeError("KAIZO Coach Worker accepts only the staging environment")
        if getattr(self.env, "HYPERDRIVE", None) is not None:
            raise RuntimeError("Memory-only Staging refuses any Hyperdrive binding")
        if persistence_mode != "memory":
            raise RuntimeError("KAIZO Coach Staging requires memory-only persistence")

        # Fail closed: no database URL may leak into the in-memory Staging runtime.
        os.environ.pop("DATABASE_URL", None)
        os.environ["KAIZO_ENVIRONMENT"] = "staging"
        os.environ["KAIZO_PERSISTENCE_MODE"] = "memory"

        for name, default in (
            ("KAIZO_IDENTITY_MODE", "oidc"),
            ("KAIZO_OIDC_ISSUER", "https://kaizo-system.us.auth0.com/"),
            ("KAIZO_OIDC_AUDIENCE", STAGING_OIDC_AUDIENCE),
            (
                "KAIZO_OIDC_JWKS_URL",
                "https://kaizo-system.us.auth0.com/.well-known/jwks.json",
            ),
        ):
            value = getattr(self.env, name, None)
            os.environ[name] = str(value if value is not None else default)

        # A dashboard override must never make this memory-only Staging Worker
        # accept Production tokens. Reject any non-Staging audience at runtime.
        if os.environ["KAIZO_IDENTITY_MODE"].strip().lower() != "oidc":
            raise RuntimeError("KAIZO Coach Staging requires OIDC identity mode")
        if os.environ["KAIZO_OIDC_AUDIENCE"].strip() != STAGING_OIDC_AUDIENCE:
            raise RuntimeError("KAIZO Coach Staging refuses a non-Staging OIDC audience")

        return await asgi.fetch(app, request, self.env)
