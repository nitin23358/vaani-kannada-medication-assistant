"""Give every API test an isolated audit database and deterministic offline settings."""
import os

import pytest

# Never pick up the developer's real model paths or API keys from local.env.
os.environ["CM_NO_LOCAL_ENV"] = "1"


@pytest.fixture(autouse=True)
def isolated_runtime(tmp_path, monkeypatch):
    monkeypatch.setenv("CM_RUNTIME_DIR", str(tmp_path / "runtime"))
    monkeypatch.setenv("CM_MMS_MODEL_DIR", str(tmp_path / "uninstalled-model"))
    for key in ("CM_AUDIO_MODE","CM_ALLOW_NETWORK_TTS","CM_AUDIO_REVIEWS",
                "INDIC_PARLER_MODEL_DIR","CM_SECURE_COOKIE","INDICTRANS2_MODEL_DIR",
                "PARLER_WORKER_URL","CM_TTS_VOICE","CM_ALLOW_NETWORK_TRANSLATION","BHASHINI_USER_ID",
                "BHASHINI_ULCA_API_KEY","BHASHINI_INFERENCE_URL","BHASHINI_API_KEY","CM_DATABASE_URL"):
        monkeypatch.delenv(key, raising=False)
    # Optional: CM_TEST_DATABASE_URL runs every test against an emptied PostgreSQL database.
    server = os.getenv("CM_TEST_DATABASE_URL")
    if server:
        from sqlalchemy import create_engine
        from app import accounts  # noqa: F401  (registers the account tables)
        from app.store import database_url, metadata
        monkeypatch.setenv("CM_DATABASE_URL", server)
        engine = create_engine(database_url(tmp_path))
        metadata.drop_all(engine)
        engine.dispose()
