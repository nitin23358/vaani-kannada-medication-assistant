import io
from concurrent.futures import ThreadPoolExecutor
from threading import Event

from fastapi.testclient import TestClient
from PIL import Image
import pypdfium2 as pdfium

from app.main import app

USER = {"email": "owner@example.test", "name": "Owner", "password": "local-password-418"}
LINE = "Take 1 tablet twice daily after food for 5 days"


def test_account_ownership_and_logout():
    with TestClient(app) as browser:
        assert browser.get("/api/auth/me").json() is None
        assert browser.post("/api/prescription-upload", content=LINE).status_code == 401
        assert browser.post("/api/auth/register", json=USER).status_code == 201
        assert browser.post("/api/auth/register", json=USER).status_code == 409
        assert browser.get("/api/auth/me").json()["email"] == USER["email"]
        audio = browser.post("/api/process-prescription", json={"raw_text":LINE}).json()["audio_url"]
        token = browser.cookies.get("vaani_account")
        assert browser.post("/api/auth/logout").status_code == 200
        browser.cookies.set("vaani_account", token)
        assert browser.get(audio).status_code == 401
        browser.cookies.clear()
        assert browser.post("/api/auth/register", json={**USER,"email":"next@example.test"}).status_code == 201
        assert browser.get(audio).status_code == 404
        assert browser.get("/api/history").json()["items"] == []
        browser.post("/api/auth/logout")
        login = {"email":USER["email"].upper(), "password":USER["password"]}
        assert browser.post("/api/auth/login", json={**login,"password":"incorrect"}).status_code == 401
        assert browser.post("/api/auth/login", json=login).status_code == 200
        assert browser.get("/api/history").json()["items"][0]["original_text"] == LINE


def test_review_draft_formats_pages_and_limits(monkeypatch):
    from app import uploads
    with TestClient(app) as browser:
        browser.post("/api/auth/register", json=USER)
        def upload(data, mime, page=1):
            return browser.post(f"/api/prescription-upload?page={page}", content=data,
                                headers={"content-type":mime})
        assert upload(LINE, "text/plain").json()["text"] == LINE
        assert upload(b"invalid", "image/jpeg").status_code == 422
        assert upload(b"invalid", "application/pdf").status_code == 422
        assert upload(b"invalid", "text/html").status_code == 415
        assert upload(b"", "text/plain").status_code == 422
        assert upload(b"a"*(uploads.MAX_BYTES+1), "text/plain").status_code == 413
        monkeypatch.setattr(uploads, "read_image", lambda image: LINE)
        pic = io.BytesIO()
        Image.new("RGB",(100,100),"white").save(pic, "PNG")
        assert upload(pic.getvalue(),"image/png").json()["preview"].startswith("data:image/jpeg;")
        with pdfium.PdfDocument.new() as doc:
            doc.new_page(300,300)
            doc.new_page(400,400)
            pdf = io.BytesIO()
            doc.save(pdf)
        page = upload(pdf.getvalue(),"application/pdf",2).json()
        assert (page["pages"],page["page"],page["text"]) == (2,2,LINE)
        assert upload(pdf.getvalue(),"application/pdf",3).status_code == 422
        assert browser.get("/api/history").json()["items"] == []


def test_scan_audio_uses_only_the_signed_text_from_the_owners_upload(monkeypatch):
    import wave
    from app.services import tts_service

    external_calls = []

    def external_voice(*args):
        external_calls.append(args)
        raise AssertionError("Scan audio must stay local")

    monkeypatch.setenv("CM_ALLOW_NETWORK_TTS", "1")
    monkeypatch.setattr(tts_service, "_edge", external_voice)
    monkeypatch.setattr(tts_service, "_gtts", external_voice)
    with TestClient(app) as browser:
        path = "/api/prescription-scan-audio"
        assert browser.post(path, json={}).status_code == 401
        browser.post("/api/auth/register", json=USER)
        response = browser.post("/api/prescription-upload?analyze=true",
                                content="Amoxicillin 500mg. Confirm full directions with pharmacist.",
                                headers={"content-type":"text/plain"})
        entry, = response.json()["entries"]
        assert not entry["check_text"]
        speech = entry["scan_audio"]
        changed = dict(speech, transcript=speech["transcript"] + " 10")
        assert browser.post(path, json=changed).status_code == 403
        audio = browser.post(path, json=speech)
        assert audio.status_code == 200
        assert audio.headers["cache-control"] == "private, no-store"
        with wave.open(io.BytesIO(audio.content)) as audio_file:
            assert audio_file.getnframes() > 0
        assert not external_calls
        assert browser.get("/api/history").json()["items"] == []
        monkeypatch.setenv("CM_AUDIO_MODE", "reviewed")
        assert browser.post(path, json=speech).status_code == 403
        monkeypatch.setenv("CM_AUDIO_MODE", "research")
        browser.post("/api/auth/register", json={**USER,"email":"another@example.test"})
        assert browser.post(path, json=speech).status_code == 403


def test_scan_audio_waits_for_inflight_recording(monkeypatch):
    from app.services import tts_service

    started, queued, release = Event(), Event(), Event()

    def synthesize(_transcript):
        started.set()
        assert release.wait(5)
        return tts_service.Clip(b"test recording", "audio/wav", "test")

    monkeypatch.setattr(tts_service, "synthesize_scan_summary", synthesize)
    with TestClient(app) as browser, ThreadPoolExecutor(2) as requests:
        original_acquire = app.state.scan_voice_slot.acquire

        async def watch_acquire():
            if app.state.scan_voice_slot.locked():
                queued.set()
            return await original_acquire()

        monkeypatch.setattr(app.state.scan_voice_slot, "acquire", watch_acquire)
        browser.post("/api/auth/register", json=USER)
        response = browser.post("/api/prescription-upload?analyze=true",
                                content="Amoxicillin 500mg. Confirm full directions with pharmacist.",
                                headers={"content-type":"text/plain"})
        speech = response.json()["entries"][0]["scan_audio"]
        path = "/api/prescription-scan-audio"
        first = requests.submit(browser.post, path, json=speech)
        try:
            assert started.wait(5)
            second = requests.submit(browser.post, path, json=speech)
            assert queued.wait(5)
            assert not second.done()
        finally:
            release.set()
        assert first.result(timeout=5).status_code == 200
        assert second.result(timeout=5).status_code == 200


def test_saved_uploads_are_grouped_and_private():
    source = "Amoxicillin 500mg 1-0-1 PC for 5 days\n" + LINE
    with TestClient(app) as browser:
        browser.post("/api/auth/register", json=USER)
        for _ in range(2):
            uploaded = browser.post("/api/prescription-upload?analyze=true", content=source,
                                    headers={"content-type":"text/plain"})
            assert uploaded.status_code == 200
        history = browser.get("/api/history").json()
        assert history["items"] == []
        document, = history["documents"]
        page, = document["pages"]
        assert "text" not in page and "preview" not in page
        assert len(page["entries"]) == 2
        assert page["entries"][0]["medicine"] == "Amoxicillin"
        assert all(entry["kannada"] for entry in page["entries"])
        browser.post("/api/auth/register", json={**USER, "email":"other@example.test"})
        assert browser.get("/api/history").json()["documents"] == []


def test_whole_document_text_is_not_shown_as_an_instruction():
    import json

    from sqlalchemy import update
    from app.store import records

    page = "PRESCRIPTION SLIP. Patient's Name: Sample. Chief complaint: Sample. " + LINE
    with TestClient(app) as browser:
        browser.post("/api/auth/register", json=USER)
        assert browser.post("/api/process-prescription", json={"raw_text":page}).status_code == 422
        result = browser.post("/api/process-prescription", json={
            "raw_text":LINE, "inject_error":"wrong_frequency"}).json()
        # Simulate an old audit row created before full-page submissions were rejected.
        result["original_text"] = page
        with app.state.store.engine.begin() as conn:
            conn.execute(update(records).where(records.c.id == result["id"])
                         .values(original=page, result=json.dumps(result)))
        assert browser.get("/api/history").json()["items"] == []

