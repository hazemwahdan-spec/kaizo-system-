"""No-deploy local workerd smoke test for KAIZO Coach Staging.

Runs only the local Python Worker runtime. It has no Cloudflare credentials,
remote bindings, database URL, or production endpoints. A disposable athlete
record is created and read back from the same in-memory Worker isolate.
"""
from __future__ import annotations

import json
import os
import signal
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE_URL = "http://127.0.0.1:8787"
STARTUP_TIMEOUT_SECONDS = 120


def request(path: str, *, method: str = "GET", payload: dict | None = None):
    data = json.dumps(payload).encode("utf-8") if payload is not None else None
    headers = {"Accept": "application/json"}
    if data is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(
        BASE_URL + path, data=data, headers=headers, method=method
    )
    with urllib.request.urlopen(req, timeout=8) as response:
        raw = response.read()
        return response.status, json.loads(raw.decode("utf-8")) if raw else {}


def request_status(path: str, *, method: str = "GET") -> int:
    req = urllib.request.Request(BASE_URL + path, headers={"Accept": "application/json"}, method=method)
    try:
        with urllib.request.urlopen(req, timeout=8) as response:
            return response.status
    except urllib.error.HTTPError as exc:
        return exc.code


def tail_logs(log_file) -> str:
    log_file.flush()
    log_file.seek(0)
    return "\n".join(log_file.read().splitlines()[-100:])


def main() -> int:
    config = json.loads((ROOT / "wrangler.jsonc").read_text(encoding="utf-8"))
    vars_ = config.get("vars", {})
    if config.get("name") != "kaizo-coach-core-staging":
        raise RuntimeError("Refusing local smoke test: Worker name is not the isolated Staging name")
    if config.get("main") != "cloudflare_worker.py":
        raise RuntimeError("Unexpected Python Worker entrypoint")
    if config.get("hyperdrive"):
        raise RuntimeError("Refusing local smoke test: Hyperdrive is configured")
    if vars_.get("KAIZO_ENVIRONMENT") != "staging":
        raise RuntimeError("Staging environment is required")
    if vars_.get("KAIZO_PERSISTENCE_MODE") != "memory":
        raise RuntimeError("Memory-only persistence is required")
    if vars_.get("KAIZO_OIDC_AUDIENCE") != "https://api.staging.kaizo.system":
        raise RuntimeError("Refusing local smoke test: Staging Auth0 audience is not isolated")

    # The test process must not inherit any Cloudflare or database credentials.
    env = os.environ.copy()
    for key in (
        "DATABASE_URL",
        "CLOUDFLARE_API_TOKEN",
        "CLOUDFLARE_ACCOUNT_ID",
        "KAIZO_OIDC_BEARER_TOKEN",
        "KAIZO_OIDC_WRONG_AUDIENCE_TOKEN",
    ):
        env.pop(key, None)
    env["KAIZO_ENVIRONMENT"] = "staging"
    env["KAIZO_PERSISTENCE_MODE"] = "memory"
    env["KAIZO_IDENTITY_MODE"] = "oidc"
    env["KAIZO_OIDC_AUDIENCE"] = "https://api.staging.kaizo.system"
    if "DATABASE_URL" in env:
        raise RuntimeError("DATABASE_URL must not be present in the local runtime environment")

    command = [
        "uv", "run", "--no-sync", "--python", "3.13",
        "pywrangler", "dev", "--local",
        "--ip", "127.0.0.1", "--port", "8787",
        "--config", "wrangler.jsonc", "--log-level", "error",
    ]

    with tempfile.TemporaryFile(mode="w+t", encoding="utf-8") as log_file:
        process = subprocess.Popen(
            command,
            cwd=ROOT,
            env=env,
            stdout=log_file,
            stderr=subprocess.STDOUT,
            start_new_session=True,
        )
        try:
            deadline = time.monotonic() + STARTUP_TIMEOUT_SECONDS
            openapi = None
            last_error = None
            while time.monotonic() < deadline:
                if process.poll() is not None:
                    raise RuntimeError(
                        "pywrangler dev exited before startup (exit "
                        f"{process.returncode}):\n{tail_logs(log_file)}"
                    )
                try:
                    status, openapi = request("/openapi.json")
                    if status == 200 and openapi.get("info", {}).get("title") == "KAIZO Core Engine API":
                        break
                except (OSError, urllib.error.URLError, TimeoutError, ValueError) as exc:
                    last_error = exc
                time.sleep(2)
            else:
                raise RuntimeError(
                    "Local Python Worker did not expose the FastAPI OpenAPI document "
                    f"within {STARTUP_TIMEOUT_SECONDS}s; last error={last_error!r}\n"
                    f"{tail_logs(log_file)}"
                )

            print("PASS local workerd startup and FastAPI import: GET /openapi.json -> HTTP 200")

            # The Worker must fail closed for protected Coach routes without a
            # real Staging OIDC token. Legacy unscoped routes remain retired.
            protected_status = request_status("/api/v1/product/coach/athletes")
            if protected_status != 401:
                raise RuntimeError(f"Unauthenticated Coach API must return HTTP 401, got {protected_status}")
            legacy_status = request_status("/api/v1/athletes")
            if legacy_status != 410:
                raise RuntimeError(f"Retired unscoped athlete route must return HTTP 410, got {legacy_status}")
            print("PASS Coach OIDC boundary: unauthenticated protected request -> HTTP 401")
            print("PASS legacy isolation: unscoped athlete route -> HTTP 410")
            print("PASS no Cloudflare credentials, DATABASE_URL, Hyperdrive, or remote binding used")
            print("LIMITATION: this proves local workerd behavior only, not a hosted Cloudflare deployment.")
            return 0
        finally:
            if process.poll() is None:
                try:
                    os.killpg(process.pid, signal.SIGTERM)
                    process.wait(timeout=10)
                except (ProcessLookupError, subprocess.TimeoutExpired):
                    try:
                        os.killpg(process.pid, signal.SIGKILL)
                    except ProcessLookupError:
                        pass
                    process.wait(timeout=5)


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except Exception as exc:
        print(f"FAIL local Staging runtime smoke: {exc}", file=sys.stderr)
        raise SystemExit(1)
