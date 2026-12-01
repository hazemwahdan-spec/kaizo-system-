"""GET-only Auth0 OIDC proof for the isolated KAIZO Coach Staging API.

This phase verifies JWT trust only. It does not call Coach roster, athlete,
PostgreSQL, persistence, or mutation endpoints. Tokens are never printed.
"""
from __future__ import annotations

import json
import os
import sys
import urllib.error
import urllib.parse
import urllib.request


def request(base: str, token: str | None):
    headers = {"Accept": "application/json"}
    if token is not None:
        headers["Authorization"] = "Bearer " + token
    req = urllib.request.Request(
        base.rstrip("/") + "/api/v1/product/auth/oidc/verify",
        headers=headers,
        method="GET",
    )
    try:
        with urllib.request.urlopen(req, timeout=20) as response:
            raw = response.read()
            return response.status, json.loads(raw.decode("utf-8")) if raw else {}
    except urllib.error.HTTPError as exc:
        raw = exc.read()
        try:
            payload = json.loads(raw.decode("utf-8")) if raw else {}
        except Exception:
            payload = {}
        return exc.code, payload


def require_status(label: str, actual: int, expected: int):
    if actual != expected:
        raise RuntimeError(f"{label}: expected HTTP {expected}, received HTTP {actual}")
    print(f"PASS {label}: HTTP {expected}")


def main():
    base = os.environ["KAIZO_STAGING_API_URL"].strip().rstrip("/")
    token = os.environ["KAIZO_OIDC_BEARER_TOKEN"].strip()
    staging_host = os.environ.get("KAIZO_STAGING_API_HOST", "").strip().lower().rstrip(".")
    production_host = os.environ.get("KAIZO_PRODUCTION_API_HOST", "").strip().lower().rstrip(".")
    parsed = urllib.parse.urlparse(base)
    actual_host = (parsed.hostname or "").lower().rstrip(".")

    if parsed.scheme != "https" or not actual_host:
        raise RuntimeError("Staging API URL must be HTTPS and include a hostname")
    if parsed.username or parsed.password or parsed.query or parsed.fragment:
        raise RuntimeError("Staging API URL must not contain credentials, query parameters, or fragments")
    if not staging_host or not production_host or staging_host == production_host:
        raise RuntimeError("Distinct trusted Staging and Production API host variables are required")
    if actual_host != staging_host or actual_host == production_host:
        raise RuntimeError("Refusing OIDC proof: target is not the trusted Staging API host")
    if not token:
        raise RuntimeError("A disposable Auth0 Staging bearer token is required")

    status, identity = request(base, token)
    require_status("Auth0 JWT signature / issuer / audience / expiry verification", status, 200)
    if identity.get("verified") is not True or identity.get("source") != "oidc_jwt":
        raise RuntimeError("OIDC endpoint did not return a verified JWT principal")

    status, _ = request(base, None)
    require_status("Anonymous OIDC verification denial", status, 401)

    status, _ = request(base, "invalid-not-a-jwt")
    require_status("Malformed Bearer token denial", status, 401)

    wrong_audience = os.getenv("KAIZO_OIDC_WRONG_AUDIENCE_TOKEN", "").strip()
    if wrong_audience:
        status, _ = request(base, wrong_audience)
        require_status("Wrong-audience Auth0 token denial", status, 401)
    else:
        print("SKIP Wrong-audience token: optional Staging negative-test secret is not configured")

    print("PASS Staging OIDC-only live proof completed; no Coach data or persistence endpoints were called.")


if __name__ == "__main__":
    try:
        main()
    except Exception as exc:
        print(f"FAIL Staging OIDC-only live proof: {exc}", file=sys.stderr)
        sys.exit(1)
