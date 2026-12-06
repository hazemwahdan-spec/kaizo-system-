"""Differential, local-only Pyodide/Workerd startup diagnosis.

Runs four isolated Worker entrypoints in local workerd: minimal runtime,
FastAPI/ASGI, PyJWT+cryptography, and the complete KAIZO Staging entrypoint.
No Cloudflare credentials, remote bindings, database URL, or deployment.
"""
from __future__ import annotations

import json
import os
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COMPATIBILITY_DATE = "2026-09-07"

FIXTURES = {
    "minimal-workerd": '''from workers import WorkerEntrypoint, Response
class Default(WorkerEntrypoint):
    async def fetch(self, request):
        return Response("minimal-ok")
''',
    "fastapi-asgi": '''from fastapi import FastAPI
from workers import WorkerEntrypoint, asgi
app = FastAPI()
@app.get("/")
async def root():
    return {"status": "fastapi-ok"}
class Default(WorkerEntrypoint):
    async def fetch(self, request):
        return await asgi.fetch(app, request, self.env)
''',
    "pyjwt-hs256": '''import jwt
from workers import WorkerEntrypoint, Response
SECRET = "local-staging-diagnostic-only"
class Default(WorkerEntrypoint):
    async def fetch(self, request):
        token = jwt.encode({"sub": "staging-smoke"}, SECRET, algorithm="HS256")
        claims = jwt.decode(token, SECRET, algorithms=["HS256"])
        return Response("jwt-ok" if claims.get("sub") == "staging-smoke" else "jwt-invalid")
''',
    "cryptography-import": '''from cryptography.hazmat.primitives.asymmetric import rsa
from workers import WorkerEntrypoint, Response
class Default(WorkerEntrypoint):
    async def fetch(self, request):
        return Response("crypto-import-ok" if callable(rsa.generate_private_key) else "crypto-import-invalid")
''',
    "cryptography-import-jwt-first": '''import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
from workers import WorkerEntrypoint, Response
class Default(WorkerEntrypoint):
    async def fetch(self, request):
        return Response("crypto-import-after-jwt-ok" if callable(rsa.generate_private_key) else "crypto-import-invalid")
''',
    "cryptography-rsa-keygen": '''from cryptography.hazmat.primitives.asymmetric import rsa
from workers import WorkerEntrypoint, Response
class Default(WorkerEntrypoint):
    async def fetch(self, request):
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        return Response("rsa-keygen-ok" if key.key_size == 2048 else "rsa-keygen-invalid")
''',
    "pyjwt-rs256": '''import jwt
from cryptography.hazmat.primitives.asymmetric import rsa
from workers import WorkerEntrypoint, Response
class Default(WorkerEntrypoint):
    async def fetch(self, request):
        key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
        token = jwt.encode({"sub": "staging-smoke"}, key, algorithm="RS256")
        claims = jwt.decode(token, key.public_key(), algorithms=["RS256"])
        return Response("jwt-rs256-ok" if claims.get("sub") == "staging-smoke" else "jwt-rs256-invalid")
''',
}


def free_port() -> int:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        return sock.getsockname()[1]


def wait_http(url: str, process: subprocess.Popen, log_file, timeout: int = 90):
    deadline = time.monotonic() + timeout
    last_error = None
    while time.monotonic() < deadline:
        if process.poll() is not None:
            raise RuntimeError(
                f"workerd exited early (exit={process.returncode})\\n{tail(log_file)}"
            )
        try:
            request = urllib.request.Request(url, headers={"Accept": "application/json"})
            with urllib.request.urlopen(request, timeout=3) as response:
                return response.status, response.read().decode("utf-8", "replace")
        except (OSError, urllib.error.URLError, TimeoutError) as exc:
            last_error = exc
            time.sleep(1)
    raise RuntimeError(f"startup timed out; last_error={last_error!r}\\n{tail(log_file)}")


def tail(log_file) -> str:
    log_file.flush()
    log_file.seek(0)
    return "\\n".join(log_file.read().splitlines()[-70:])


def run_stage(name: str, entrypoint: str, expected: str, probe_path: str = "/") -> bool:
    port = free_port()
    config_path = None
    with tempfile.NamedTemporaryFile(
        mode="w", suffix=".jsonc", prefix=".kaizo-pyodide-diag-",
        dir=ROOT, encoding="utf-8", delete=False
    ) as config_file:
        config_path = Path(config_file.name)
        json.dump({
            "name": "kaizo-coach-core-staging-diagnostic",
            "main": entrypoint,
            "compatibility_date": COMPATIBILITY_DATE,
            "compatibility_flags": ["python_workers"],
            "vars": {
                "KAIZO_ENVIRONMENT": "staging",
                "KAIZO_PERSISTENCE_MODE": "memory",
                "KAIZO_IDENTITY_MODE": "oidc",
                "KAIZO_OIDC_AUDIENCE": "https://api.staging.kaizo.system",
            },
        }, config_file)
    env = os.environ.copy()
    for key in (
        "DATABASE_URL", "CLOUDFLARE_API_TOKEN", "CLOUDFLARE_ACCOUNT_ID",
        "KAIZO_OIDC_BEARER_TOKEN", "KAIZO_OIDC_WRONG_AUDIENCE_TOKEN",
    ):
        env.pop(key, None)
    env.update({
        "KAIZO_ENVIRONMENT": "staging",
        "KAIZO_PERSISTENCE_MODE": "memory",
        "KAIZO_IDENTITY_MODE": "oidc",
        "KAIZO_OIDC_AUDIENCE": "https://api.staging.kaizo.system",
    })
    command = [
        "uv", "run", "--no-sync", "--python", "3.13", "pywrangler", "dev",
        "--local", "--ip", "127.0.0.1", "--port", str(port),
        "--config", str(config_path), "--log-level", "error",
    ]
    ok = False
    try:
        with tempfile.TemporaryFile(mode="w+t", encoding="utf-8") as log_file:
            process = subprocess.Popen(
                command, cwd=ROOT, env=env, stdout=log_file,
                stderr=subprocess.STDOUT, start_new_session=True,
            )
            try:
                status, body = wait_http(f"http://127.0.0.1:{port}{probe_path}", process, log_file)
                if status == 200 and expected in body:
                    print(f"PASS {name}: local workerd HTTP {status}; marker={expected}", flush=True)
                    ok = True
                else:
                    print(f"FAIL {name}: HTTP {status}; body={body!r}\\n{tail(log_file)}", flush=True)
            except Exception as exc:
                print(f"FAIL {name}: {exc}", flush=True)
            finally:
                if process.poll() is None:
                    process.terminate()
                    try:
                        process.wait(timeout=8)
                    except subprocess.TimeoutExpired:
                        process.kill()
                        process.wait(timeout=5)
    finally:
        config_path.unlink(missing_ok=True)
    return ok


def main() -> int:
    results = []
    fixture_paths = []
    try:
        for name, source in FIXTURES.items():
            path = ROOT / f"kaizo_pyodide_diag_{name.replace('-', '_')}.py"
            path.write_text(source, encoding="utf-8")
            fixture_paths.append(path)
            expected = {
                "minimal-workerd": "minimal-ok",
                "fastapi-asgi": "fastapi-ok",
                "pyjwt-hs256": "jwt-ok",
                "cryptography-import": "crypto-import-ok",
                "cryptography-import-jwt-first": "crypto-import-after-jwt-ok",
                "cryptography-rsa-keygen": "rsa-keygen-ok",
                "pyjwt-rs256": "jwt-rs256-ok",
            }[name]
            results.append((name, run_stage(name, path.name, expected)))
        results.append((
            "full-kaizo-entrypoint",
            run_stage("full-kaizo-entrypoint", "cloudflare_worker.py", "KAIZO Core Engine API", "/openapi.json")
        ))
    finally:
        for path in fixture_paths:
            path.unlink(missing_ok=True)

    print("\\nDifferential diagnosis summary:", flush=True)
    for name, passed in results:
        print(f"{'PASS' if passed else 'FAIL'} {name}", flush=True)
    failed = [name for name, passed in results if not passed]
    if failed:
        print("ROOT-CAUSE BOUNDARY: first failing stage in the ordered matrix is the next isolation target.", flush=True)
        return 1
    print("All startup layers passed. Proceed to memory-only API read/write smoke test.", flush=True)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
