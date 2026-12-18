"""Cross-component review gates for the public API, using synthetic instructions."""
import pytest
from account_client import AccountClient as TestClient

SOURCE = "Take 1 tablet twice daily after food for 5 days"


@pytest.fixture
def client(tmp_path, monkeypatch):
    from app.main import app
    monkeypatch.setenv("CM_RUNTIME_DIR", str(tmp_path))
    with TestClient(app) as session:
        yield session


@pytest.mark.parametrize("error", ["wrong_dose", "wrong_frequency", "wrong_meal_timing", "wrong_duration"])
def test_live_perturbations_fail_closed(client, error):
    response = client.post("/api/process-prescription", json={"raw_text": SOURCE, "inject_error": error})
    assert response.status_code == 200, response.text
    item = response.json()
    assert item["original_text"] == SOURCE
    assert item["safety_result"]["passed"] is False
    assert item["safety_result"]["detected_issue_fhir"]["resourceType"] == "DetectedIssue"
    assert item["audio_url"] is None
    assert item["kannada_colloquial"] is None
    assert item["amr_guidance"] is None


@pytest.mark.parametrize("text", [
    "Take 1 tablet every other day",
    "Hold amoxicillin if you develop a rash",
    "Take 1 tablet twice daily or take 3 tablets",
    "Amoxicillin 500 mg and Azithromycin 500 mg twice daily",
    "Paracetamol 650mg not twice daily",
    "Take 1 tablet twice daily for 5 days except Monday",
    "Take 1-2 tablets twice daily",
    "Take .5 tablet daily",
])
def test_unsupported_scope_is_preserved_or_explicitly_blocked(client, text):
    result = client.post("/api/process-prescription", json={"raw_text":text})
    assert result.status_code == 200, result.text
    item = result.json()
    assert item["original_text"] == text
    if item["safety_result"]["passed"]:
        # The only supported positive alternative is an explicitly preserved half dose.
        assert text == "Take .5 tablet daily"
        assert item["extracted"]["dose_quantity"] == 0.5
    else:
        assert item["audio_url"] is None


def test_invalid_request_is_rejected_before_processing(client):
    assert client.post("/api/process-prescription", json={"raw_text":"  "}).status_code == 422
    assert client.post("/api/process-prescription", json={"raw_text":SOURCE,"passed":True}).status_code == 422
