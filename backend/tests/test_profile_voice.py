import re

import pytest
from fastapi.testclient import TestClient

from app.main import app
from app.services.kannada_voice import spoken_number


def test_profile_is_account_owned_and_survives_login():
    with TestClient(app) as browser:
        profile = {"name":"New display name","pace":"slow"}
        assert browser.post("/api/auth/profile",json=profile).status_code == 401
        login = {"email":"person@example.test","password":"sample-password"}
        browser.post("/api/auth/register",json={**login,"name":"Original"})
        assert browser.post("/api/auth/profile",json={**profile,"pace":"invalid"}).status_code == 422
        assert browser.post("/api/auth/profile",json={**profile,"email":"other@example.test"}).status_code == 422
        assert browser.post("/api/auth/profile",json=profile).json() == {**profile,"email":login["email"]}
        browser.post("/api/auth/logout")
        other = browser.post("/api/auth/register",json={**login,"email":"other@example.test","name":"Other"}).json()
        assert (other["name"],other["pace"]) == ("Other","standard")
        browser.post("/api/auth/logout")
        assert browser.post("/api/auth/login",json=login).json() == browser.get("/api/auth/me").json() == {**profile,"email":login["email"]}


def test_spoken_fractions_keep_each_decimal_digit():
    number = r"[0-9]+(?:\.[0-9]+)?"
    assert re.sub(number, spoken_number, "0.05") == "ಸೊನ್ನೆ ದಶಮಾಂಶ ಸೊನ್ನೆ ಐದು"
    assert re.sub(number, spoken_number, "500") == "ಐನೂರು"
    with pytest.raises(ValueError):
        re.sub(number, spoken_number, "012")

