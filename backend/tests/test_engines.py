"""IndicTrans2 CPU processing, Bhashini auto-config, Parler worker voice, local.env, providers."""
import httpx
import pytest
from account_client import AccountClient as TestClient

from app import local_env, main
from app.services import translator
from app.services import tts_service as tts


def test_light_processor_formats_indictrans2_input():
    p = translator._LightProcessor()
    [prepared] = p.preprocess_batch(["Take 1 tablet, twice daily."], src_lang="eng_Latn", tgt_lang="kan_Knda")
    assert prepared.startswith("eng_Latn kan_Knda ") and "tablet , twice" in prepared
    assert p.postprocess_batch(["ಒಂದು ಮಾತ್ರೆ , ದಿನಕ್ಕೆ ಎರಡು ಬಾರಿ ."], lang="kan_Knda") == ["ಒಂದು ಮಾತ್ರೆ, ದಿನಕ್ಕೆ ಎರಡು ಬಾರಿ."]


def test_model_name():
    assert translator._model_name("D:/m/indictrans2-en-indic-dist-200M") == "IndicTrans2 200M (distilled)"
    assert translator._model_name("D:/m/indictrans2-en-indic-1B") == "IndicTrans2 1B"


def test_bhashini_pipeline_config_flow(monkeypatch):
    translator.bhashini_service.cache_clear()
    monkeypatch.setenv("BHASHINI_USER_ID", "user")
    monkeypatch.setenv("BHASHINI_ULCA_API_KEY", "ulca")
    seen = {}

    def fake_post(url, json, headers, timeout):
        seen.update(url=url, headers=headers, body=json)
        return httpx.Response(200, request=httpx.Request("POST", url), json={
            "pipelineInferenceAPIEndPoint": {"callbackUrl": "https://infer.example/compute",
                                             "inferenceApiKey": {"name": "Authorization", "value": "secret"}},
            "pipelineResponseConfig": [{"config": [{"serviceId": "svc-kn"}]}]})

    monkeypatch.setattr(httpx, "post", fake_post)
    assert translator.bhashini_configured()
    assert translator.bhashini_service("translation", "en", "kn") == (
        "https://infer.example/compute", "Authorization", "secret", "svc-kn")
    assert seen["headers"] == {"userID": "user", "ulcaApiKey": "ulca"}
    assert seen["body"]["pipelineTasks"][0]["config"]["language"] == {"sourceLanguage": "en", "targetLanguage": "kn"}
    translator.bhashini_service.cache_clear()


def test_parler_worker_voice_preferred_and_cached(monkeypatch, tmp_path):
    monkeypatch.setenv("CM_TTS_CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.setenv("PARLER_WORKER_URL", "http://127.0.0.1:9")
    monkeypatch.setattr(tts, "_espeak", lambda text: tts.Clip(b"x", "audio/wav", "espeak"))
    calls = []

    def fake_post(url, json, timeout):
        calls.append(json)
        return httpx.Response(200, request=httpx.Request("POST", url), content=b"RIFF" + b"\0" * 80)

    monkeypatch.setattr(httpx, "post", fake_post)
    assert tts._synthesize("ಪರೀಕ್ಷೆ").provider == "espeak"  # default voice is MMS/eSpeak
    monkeypatch.setenv("CM_TTS_VOICE", "parler")
    monkeypatch.setenv("PARLER_SPEAKER", "Suresh")
    clip = tts._synthesize("ಪರೀಕ್ಷೆ")
    assert clip.provider == "Indic Parler-TTS · Suresh" and calls == [{"text": "ಪರೀಕ್ಷೆ", "speaker": "Suresh"}]
    assert tts._synthesize("ಪರೀಕ್ಷೆ").data == clip.data and len(calls) == 1  # disk cache


def test_parler_worker_failure_falls_back(monkeypatch):
    monkeypatch.setenv("PARLER_WORKER_URL", "http://127.0.0.1:9")
    monkeypatch.setenv("CM_TTS_VOICE", "parler")
    monkeypatch.setattr(tts, "_espeak", lambda text: tts.Clip(b"x", "audio/wav", "espeak"))
    monkeypatch.setattr(tts, "_parler_worker", lambda text: (_ for _ in ()).throw(httpx.ConnectError("down")))
    assert tts._synthesize("ಪರೀಕ್ಷೆ").provider == "espeak"


def test_local_env_does_not_override(monkeypatch, tmp_path):
    path = tmp_path / "local.env"
    path.write_text("# c\nCM_TEST_A=one\nCM_TEST_B='two'\nEMPTY=\n", encoding="utf-8")
    monkeypatch.delenv("CM_NO_LOCAL_ENV")
    monkeypatch.setenv("CM_TEST_B", "kept")
    monkeypatch.delenv("CM_TEST_A", raising=False)
    assert local_env.load(path) == {"CM_TEST_A": "one"}
    import os
    assert os.environ["CM_TEST_B"] == "kept"
    monkeypatch.delenv("CM_TEST_A")


def test_providers_endpoint():
    with TestClient(main.app) as client:
        data = client.get("/api/providers").json()
    assert data["voice"] == "mms"
    names = [e["name"] for e in data["translation"]]
    assert names[-1].startswith("Offline glossary") and data["translation"][-1]["active"]
    assert "secret" not in str(data)


# ---- IndicTrans2 output handling ----

def test_devanagari_output_is_mapped_to_kannada():
    assert translator.devanagari_to_kannada("दिनक्कॆ ऎरडु बारि, 5 दिनगळवरॆगॆ।") == "ದಿನಕ್ಕೆ ಎರಡು ಬಾರಿ, 5 ದಿನಗಳವರೆಗೆ।"


def test_drug_placeholder_is_restored_or_rejected():
    from app.services.nlp_pipeline import extract, simplify
    rx = extract("Amoxicillin 500mg 1-0-1 PC x 5d")
    english = simplify(rx)
    sent = []
    good = translator._protect_drug(rx, english, lambda s: sent.append(s) or "< ID1 > ತೆಗೆದುಕೊಳ್ಳಿ.")
    assert "<ID1>" in sent[0] and "Amoxicillin" not in sent[0]
    assert good == translator._kn("Amoxicillin") + " ತೆಗೆದುಕೊಳ್ಳಿ."
    with pytest.raises(translator.UnverifiedOutput):
        translator._protect_drug(rx, english, lambda s: "ಬೇರೆ ಔಷಧ ತೆಗೆದುಕೊಳ್ಳಿ.")


IT2_AMOX = ("{drug} ( ಶಕ್ತಿ 500 ಮಿಗ್ರಾಂ ), ಪ್ರತಿ ಡೋಸ್ಗೆ 1, ದಿನಕ್ಕೆ ಎರಡು ಬಾರಿ, ಬೆಳಿಗ್ಗೆ ಮತ್ತು ರಾತ್ರಿ, "
            "ಆಹಾರದ ನಂತರ, 5 ದಿನಗಳವರೆಗೆ ತೆಗೆದುಕೊಳ್ಳಿ.")


@pytest.mark.parametrize("mode", ["wrong_dose", "wrong_frequency", "wrong_meal_timing", "wrong_duration", "wrong_action"])
def test_checker_reads_indictrans2_phrasing_and_catches_errors(mode):
    from app.services.nlp_pipeline import extract, simplify
    from app.services.safety_checker import check, inject
    rx = extract("Amoxicillin 500mg 1-0-1 PC x 5d")
    english = simplify(rx)
    good = IT2_AMOX.format(drug=translator._kn("Amoxicillin"))
    assert check(rx, english, good).passed
    corrupted = inject(good, mode)
    assert corrupted != good and not corrupted.endswith(good)  # edited in place, not a prepended cue
    assert not check(rx, english, corrupted).passed


def test_once_daily_and_particle():
    from app.services.nlp_pipeline import extract, simplify
    from app.services.safety_checker import check, inject
    rx = extract("Azithromycin 500mg OD AC x 3d")
    english = simplify(rx)
    good = (translator._kn("Azithromycin") + " ( ಶಕ್ತಿ 500 ಮಿಗ್ರಾಂ ) ಅನ್ನು ದಿನಕ್ಕೆ ಒಮ್ಮೆ, ಆಹಾರದ ಮೊದಲು, "
            "3 ದಿನಗಳವರೆಗೆ ತೆಗೆದುಕೊಳ್ಳಿ.")
    assert check(rx, english, good).passed
    assert "ದಿನಕ್ಕೆ ಎರಡು ಬಾರಿ" in inject(good, "wrong_frequency")
    assert not check(rx, english, inject(good, "wrong_frequency")).passed


def test_hold_mistranslation_is_always_blocked():
    """IndicTrans2 rendered "Hold Doxycycline" as "hold onto Doxycycline" (the deck's JAMA example)."""
    from app.services.nlp_pipeline import extract, simplify
    from app.services.safety_checker import check
    rx = extract("Hold Doxycycline")
    candidate = translator._kn("Doxycycline") + " ಅನ್ನು ಹಿಡಿದುಕೊಳ್ಳಿ."
    result = check(rx, simplify(rx), candidate)
    assert not result.passed


@pytest.mark.parametrize("source,candidate", [
    ("Cefuroxime 250mg 1-0-1 after food x 30 days",
     "{d} ( ಸಾಮರ್ಥ್ಯ 250 ಮಿಗ್ರಾಂ ), ಪ್ರತಿ ಡೋಸ್ಗೆ 1, ದಿನಕ್ಕೆ ಎರಡು ಬಾರಿ, ಬೆಳಿಗ್ಗೆ ಮತ್ತು ರಾತ್ರಿ, ಆಹಾರದ ನಂತರ, 30 ದಿನಗಳವರೆಗೆ ತೆಗೆದುಕೊಳ್ಳಿ."),
    ("Diclofenac 50mg 2 tablets three times daily before food x 3d",
     "{d} ( ಶಕ್ತಿ 50 ಮಿಗ್ರಾಂ ), 2 ಮಾತ್ರೆಗಳನ್ನು, ದಿನಕ್ಕೆ ಮೂರು ಬಾರಿ, ಆಹಾರದ ಮೊದಲು, 3 ದಿನಗಳವರೆಗೆ ತೆಗೆದುಕೊಳ್ಳಿ."),
    ("Metformin 1000mg 1-1-1 after food x 7d",
     "{d} ( ಶಕ್ತಿ 1000 ಮಿಗ್ರಾಂ ), ಪ್ರತಿ ಡೋಸ್ಗೆ 1, ದಿನಕ್ಕೆ ಮೂರು ಬಾರಿ, ಬೆಳಿಗ್ಗೆ, ಮಧ್ಯಾಹ್ನ ಮತ್ತು ರಾತ್ರಿ, ಆಹಾರದ ನಂತರ, 7 ದಿನಗಳವರೆಗೆ ತೆಗೆದುಕೊಳ್ಳಿ."),
    ("Omeprazole 20mg 1 cap OD HS x 6 days",
     "{d} ( ಶಕ್ತಿ 20 ಮಿಗ್ರಾಂ ), 1 ಕ್ಯಾಪ್ಸುಲ್, ದಿನಕ್ಕೆ ಒಮ್ಮೆ, ಮಲಗುವ ಸಮಯದಲ್ಲಿ, 6 ದಿನಗಳವರೆಗೆ ತೆಗೆದುಕೊಳ್ಳಿ."),
])
def test_dev_set_phrasings_pass_and_a_dropped_daypart_is_caught(source, candidate):
    from app.services.nlp_pipeline import extract, simplify
    from app.services.safety_checker import check
    rx = extract(source)
    english = simplify(rx)
    text = candidate.format(d=translator._kn(rx.drug_name))
    assert check(rx, english, text).passed
    if "ಮಧ್ಯಾಹ್ನ ಮತ್ತು" in text:  # dropping "afternoon" from the list must be detected
        assert not check(rx, english, text.replace("ಬೆಳಿಗ್ಗೆ, ಮಧ್ಯಾಹ್ನ ಮತ್ತು", "ಬೆಳಿಗ್ಗೆ ಮತ್ತು")).passed


def test_unlisted_brand_is_transliterated_and_swaps_are_caught():
    from app.services.transliterate import spoken_name, to_kannada
    from app.services.safety_checker import read_kannada
    assert to_kannada("LCZ") == "\u0c8e\u0cb2\u0ccd \u0cb8\u0cbf \u0c9c\u0cc6\u0ca1\u0ccd"
    good = spoken_name("Sinarest") + ", 1 \u0cae\u0cbe\u0ca4\u0ccd\u0cb0\u0cc6, \u0ca4\u0cc6\u0c97\u0cc6\u0ca6\u0cc1\u0c95\u0cca\u0cb3\u0ccd\u0cb3\u0cbf."
    assert read_kannada(good)[0]["drug_name"] == "Sinarest"
    # Kannada and Latin halves disagree: never accepted as the medicine name.
    swapped = good.replace("(Sinarest)", "(Cipmox)")
    assert read_kannada(swapped)[0]["drug_name"] != "Cipmox"
