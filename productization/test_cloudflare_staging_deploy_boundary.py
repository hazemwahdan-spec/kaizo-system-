"""Executable safety checks for the Cloudflare Staging deployment boundary."""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEPLOY = (ROOT / ".github/workflows/cloudflare-worker-staging-deploy.yml").read_text(encoding="utf-8")
CONFIG = json.loads((ROOT / "wrangler.jsonc").read_text(encoding="utf-8"))
AUTH_CONFIG = (ROOT / "frontend/auth-config.js").read_text(encoding="utf-8")
WORKER = (ROOT / "cloudflare_worker.py").read_text(encoding="utf-8")

# The credential-bearing deployment job must never run from PR or feature refs.
assert "workflow_dispatch:" in DEPLOY
assert "if: github.ref == 'refs/heads/main'" in DEPLOY
assert "CLOUDFLARE_API_TOKEN: ${{ secrets.CLOUDFLARE_API_TOKEN }}" in DEPLOY
assert "pywrangler deploy --config wrangler.jsonc" in DEPLOY

# The root configuration is explicitly Staging-only and memory-only.
assert CONFIG.get("name") == "kaizo-coach-core-staging"
assert CONFIG.get("vars", {}).get("KAIZO_ENVIRONMENT") == "staging"
assert CONFIG.get("vars", {}).get("KAIZO_PERSISTENCE_MODE") == "memory"
assert CONFIG.get("vars", {}).get("KAIZO_OIDC_AUDIENCE") == "https://api.staging.kaizo.system"
assert not CONFIG.get("hyperdrive")
assert "kaizo-system" not in CONFIG.get("name", "")

# Never deploy the memory-only Worker with Production Auth0 credentials/audience.
assert 'window.location.hostname === "kaizo-coach-core-staging.hazemwahdan.workers.dev"' in AUTH_CONFIG
assert "clientId: isKaizoCoachStaging" in AUTH_CONFIG
assert "audience: isKaizoCoachStaging" in AUTH_CONFIG
assert "https://api.staging.kaizo.system" in AUTH_CONFIG
assert "https://api.kaizo.system" in AUTH_CONFIG
assert 'STAGING_OIDC_AUDIENCE = "https://api.staging.kaizo.system"' in WORKER
assert '("KAIZO_OIDC_AUDIENCE", STAGING_OIDC_AUDIENCE)' in WORKER
assert 'if os.environ["KAIZO_OIDC_AUDIENCE"].strip() != STAGING_OIDC_AUDIENCE:' in WORKER
assert "refuses a non-Staging OIDC audience" in WORKER
assert 'if os.environ["KAIZO_IDENTITY_MODE"].strip().lower() != "oidc":' in WORKER

# Every Coach workflow that exposes a Staging database or OIDC bearer secret
# must be main-only. This includes the newer OIDC-only proof workflow.
staging_secret_workflows = (
    (".github/workflows/coach-scoped-evidence-staging-schema.yml",
     "prepare-staging-schema", "KAIZO_STAGING_DATABASE_URL"),
    (".github/workflows/coach-auth0-staging-live-proof.yml",
     "auth0-coach-live-proof", "KAIZO_OIDC_BEARER_TOKEN"),
    (".github/workflows/coach-auth0-staging-oidc-only-live-proof.yml",
     "oidc-only-live-proof", "KAIZO_OIDC_BEARER_TOKEN"),
)
for relative_path, job_name, secret_name in staging_secret_workflows:
    source = (ROOT / relative_path).read_text(encoding="utf-8")
    assert secret_name in source, f"{relative_path} must declare its expected Staging secret"
    match = re.search(
        rf"(?ms)^  {re.escape(job_name)}:\\n(.*?)(?=^  [A-Za-z0-9_-]+:|\\Z)",
        source,
    )
    assert match, f"{relative_path} must contain job {job_name}"
    assert re.search(
        r"(?m)^    if: github\\.ref == 'refs/heads/main'$",
        match.group(1),
    ), f"{relative_path} must restrict its secret-bearing job to main"

print("PASS: memory-only Staging Worker, isolated audience, and all Coach Staging secret workflows are main-only")
