"""Regression tests for the memory-only Cloudflare Staging import boundary."""
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[1]


class CloudflareWorkerImportGuardTests(unittest.TestCase):
    def test_memory_database_and_rs256_guards_precede_core_app_import(self):
        worker_source = (ROOT / "cloudflare_worker.py").read_text()
        core_source = (ROOT / "backend" / "main.py").read_text()

        core_import = worker_source.index("from app import app")
        for guard in (
            'os.environ["KAIZO_ENVIRONMENT"] = "staging"',
            'os.environ["KAIZO_PERSISTENCE_MODE"] = "memory"',
            'os.environ.pop("DATABASE_URL", None)',
            "from cryptography.hazmat.primitives.asymmetric import rsa as _rsa",
            "from jwt.algorithms import has_crypto as _jwt_has_crypto",
        ):
            with self.subTest(guard=guard):
                self.assertLess(worker_source.index(guard), core_import)

        jwt_crypto_import = worker_source.index("from jwt.algorithms import has_crypto as _jwt_has_crypto")
        cryptography_import = worker_source.index("from cryptography.hazmat.primitives.asymmetric import rsa as _rsa")
        self.assertLess(jwt_crypto_import, cryptography_import)
        self.assertIn("if not _jwt_has_crypto:", worker_source)
        self.assertIn("PyJWT RS256 cryptography support", worker_source)

        # This is the import-time side effect the Worker bootstrap must block.
        self.assertIn("if persistence.is_postgres_enabled():", core_source)
        self.assertIn("persistence.initialize()", core_source)


if __name__ == "__main__":
    unittest.main()
