---
title: Vaani Kannada Medication Assistant
emoji: 💊
colorFrom: green
colorTo: blue
sdk: docker
app_port: 7860
pinned: false
short_description: AMR-aware medication instructions in Kannada (Group 23)
---

# Medication Instruction Assistant · Kannada

Group 23’s local research application accepts a prescription upload or a typed English instruction. After the user reviews the English, Vaani produces formal and everyday Kannada and checks both before synthesizing speech. A changed or unresolved critical detail blocks speech and produces a FHIR R4 DetectedIssue. Each account has its own prescription history. Synthetic clinical notes and the H2 benchmark are available under Research tools.

## Start the application

Use Python 3.10 or newer with a wheel available for your platform, and Node.js 20 or newer. The Windows commands below start the API and Vite in two PowerShell terminals from this project directory. Model weights and external speech credentials are optional.

**Terminal 1 — FastAPI and SQLite**

```powershell
py -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
Set-Location backend
..\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

**Terminal 2 — React**

```powershell
Set-Location frontend
npm.cmd ci
npm.cmd run dev -- --host 127.0.0.1 --port 5173
```

Open **http://127.0.0.1:5173**. The frontend proxies `/api` to FastAPI. Interactive API documentation is at **http://127.0.0.1:8000/docs**. Start both services on loopback for the local review. On Linux/macOS substitute `python3 -m venv .venv`, `.venv/bin/python`, `cd` and `npm` for their PowerShell equivalents.

For the improved offline Kannada research voice on a fresh installation, run these commands once from the project root. The installer downloads the pinned original safetensors weights and verifies their published checksum. Review the publisher’s CC BY-NC 4.0 terms for your intended use. [Kannada MMS model card](https://huggingface.co/facebook/mms-tts-kan)

```powershell
.\.venv\Scripts\python.exe -m pip install -r backend\requirements-voice.txt
.\.venv\Scripts\python.exe backend\tools\install_voice.py
```

### A two-minute demonstration

For a single-server local installation, run `npm.cmd ci` and `npm.cmd run build` in `frontend` first, then start FastAPI with the Terminal 1 command. FastAPI serves the built interface at **http://127.0.0.1:8000/** alongside its API. Vite is required only while developing the frontend.

1. Choose **Create account** or **Sign in** and upload a prescription (PDF, JPG, PNG or UTF-8 TXT, up to 8 MB). Medicine cards appear as each page is read. Inspect the Kannada and English alongside the original. For a typed demonstration, choose **Type or paste**, enter **Take 1 tablet twice daily after food for 5 days** and select **Process instruction**.
2. Expand **Research controls**, enable **Simulate translation error**, choose the frequency change and process the same sentence again. Read the observed three/day against the original two/day. The medication player disappears. Open the individual instruction under **My prescriptions**, then expand **Technical details** for the DetectedIssue.
3. Load the amoxicillin preset. Observe the AWaRe group. A bilingual stewardship message requires clinical and Kannada approval tied to its exact content. The bundled draft has neither signature.
4. Open the notes explorer. Inspect a BRAT drug mention and its attribute links, compare predicted spans, then send a discharge medication line to the Assistant. Unsupported clinical fragments are preserved for pharmacist review.
5. Run the H2 benchmark. The dashboard scores the fixed cases from disk by calling the checker. It also reports the rules-only comparison and false alarms on controls.

Choose **My profile** under your name to edit your display name or save a default listening speed. Each player opens at that speed. Use **Speed · ವೇಗ** to adjust the current recording to 1×, 0.85× or 0.7×. **Replay · ಮತ್ತೆ ಕೇಳಿ** plays the recording from the start after the server rechecks access.

The reader processes all pages automatically and puts the Kannada instructions first on each card. When a row is incomplete, it shows the readable schedule and flags the details that need checking. Select **Listen in Kannada · ಕನ್ನಡದಲ್ಲಿ ಕೇಳಿ** on a card, then **Play audio** when the recording is ready. The scan summary says what needs checking first. The total dispensed quantity has its own label. Expand **Original and English** or select **View original page** to compare with the source. A supported complete entry offers **ಕನ್ನಡದಲ್ಲಿ ಕೇಳಿ · I checked this entry** for checked instruction audio. **Edit selected text** is available for manual corrections.

## Capstone upgrade (December 2026)

The workspace now has five numbered research tabs: **1 Prescription Assistant**, **2 n2c2 Clinical Notes**, **3 H2 Safety Benchmark Lab**, **4 Bilingual Dataset & Glossary** and **5 FHIR R4 & Audit Logs**. The UI uses a slate/teal clinical palette with Inter and Noto Sans Kannada.

| Area | What was added |
|---|---|
| Shorthand | `0-0-1`, `1-0-0`, any 3- or 4-slot pattern (`1-1-1-1`, `2-0-2`), `STAT` (FHIR `priority: stat`, `repeat.count: 1`), "hold/stop the medicine", "stop taking X", "in the morning", Augmentin/co-amoxiclav. Unequal slots such as `1-0-2` go to the pharmacist. |
| FHIR | `medicationCodeableConcept` carries a project code, the WHO ATC code and a WHO AWaRe extension. Route has a SNOMED CT route code; tablet/capsule doses use HL7 `v3-orderableDrugForm`. DetectedIssue adds v3-ActCode, `severity` and `identifiedDateTime`, and is persisted in its own SQLite table `detected_issues` (`GET /api/detected-issues`). Verified SNOMED CT *product* codes need a licensed terminology server and are not guessed. |
| Safety gate | New `wrong_action` demo injection (take ↔ hold/stop). Back-translation reads STAT and the medicine-reference phrase. |
| AMR | Category-specific bilingual Access/Watch/Reserve messages based on NCDC/ICMR guidance in `data/amr_messages.json`. In research mode (`CM_AUDIO_MODE=research`, the default) they are shown and spoken, labeled *research draft, review pending*. In reviewed mode only signed releases are used. |
| Translation | Optional Bhashini ULCA (`CM_ALLOW_NETWORK_TRANSLATION=1`, `BHASHINI_INFERENCE_URL`, `BHASHINI_API_KEY`, `BHASHINI_SERVICE_ID`). Any IndicTrans2/Bhashini output is used only if the Kannada reader verifies both registers; otherwise the offline glossary rendering is returned. No provider failure raises. |
| Datasets | `python backend/tools/build_datasets.py` writes `data/bilingual_corpus_500.json` (500 verified English, formal and everyday Kannada pairs) and `data/h2_adversarial_benchmark.json` (500 controls + 1,000 corruptions: 200 each of wrong dose, wrong frequency, flipped meal timing, wrong duration, negated action). |
| Benchmark | `POST /api/run-benchmark?suite=adversarial` (default) or `suite=template`. Reports catch rate, false-alarm rate, precision, recall, F1, per-category catches and rules-only vs semantic-only matrices; each run is logged to SQLite (`GET /api/benchmark-runs`). Current result: 1000/1000 caught, 0/500 false alarms; rules alone catch 800 (negation is caught only by back-translation). Controls come from the same bounded grammar the checker reads, so these figures do not predict performance on free-form translations. |
| n2c2 | The corpus is extracted from `n2c2_2018_track2_505.zip` if `data/n2c2_2018_track2_demo_505/` is missing. Each discharge medication line shows the extractor's Drug/Strength/Form/Dosage/Frequency/Route/Duration next to the `.ann` labels, with one-click testing. |
| Library | `GET /api/glossary` (373 terms) and `GET /api/bilingual-corpus` with search and AWaRe filters. |

Windows note: if pytest cannot write to the default temp folder, run `pytest --basetemp <writable folder>`.

## Quick start

Double-click `start.bat` (or run `powershell -ExecutionPolicy Bypass -File .\start.ps1`), then open
http://127.0.0.1:8000. The script builds the UI on first run, serves API + UI on one port, and
warns if the port is taken (`.\start.ps1 -Port 8001`). The Kannada voice loads in the background
for ~30 s after start; spoken clauses are cached in `backend/runtime/tts-cache`.

## Proposal coverage (Group_23 slide deck)

| Slide item | Where |
|---|---|
| H1 comprehension, H3 schedule, H4 AMR awareness | Tab 6 *H1·H3·H4 Pilot Study*: randomized arm (English text vs Kannada audio), 4 safety-checked prescriptions, schedule grid, AMR pre/post quiz; two-proportion z-test (H1, H3) and exact McNemar (H4); practice runs excluded; `/api/study/*` |
| H2 safety check, ~1,000 wrong translations | Tab 3 benchmark, `/api/run-benchmark` |
| FHIR MedicationRequest + Dosage, DetectedIssue | Tab 5; DetectedIssue table in SQLite |
| India ABDM FHIR R4 Prescription record | Tab 5 → *ABDM Prescription record*; `GET /api/fhir-bundle/{id}` (document Bundle, Composition SNOMED 440545006, NRCeS profiles; synthetic Patient/Practitioner; not run through the official validator; no live ABDM link) |
| IndicTrans2 / Bhashini translation | `INDICTRANS2_MODEL_DIR`; Bhashini with `CM_ALLOW_NETWORK_TRANSLATION=1` + `BHASHINI_*` |
| Indic Parler-TTS / Bhashini speech | `INDIC_PARLER_MODEL_DIR` (+ `PARLER_SPEAKER` = Anu, Chetan, Suresh or Vidya); Bhashini TTS with `CM_ALLOW_NETWORK_TTS=1` + `BHASHINI_INFERENCE_URL`, `BHASHINI_API_KEY`, `BHASHINI_TTS_SERVICE_ID`; offline Kannada MMS by default |
| 500 + 500 + 500 dataset, 300–400 glossary | Tab 4; `data/` |
| n2c2 2018 | Tab 2 |
| WHO AWaRe + NCDC/ICMR AMR message | AWaRe card; `CM_AUDIO_MODE=reviewed` speaks only clinician-approved messages |

Not covered (as the deck states): handwriting input, a live ABDM link, IndicTTS / IndicVoices-R
speech-quality evaluation (needs the datasets and listeners), and studies with people before ethics approval.

## Runtime behavior

- **English and Kannada.** The default CPU path uses a bounded English instruction parser, 370 draft glossary entries and two Kannada registers. An optional local IndicTrans2 checkpoint uses GPU inference. Unhandled words, conflicting instructions or multiple drugs lead to review. Raw input remains available.
- **Safety.** An independently implemented Kannada reader checks numbers, dose units, product strength, frequency, meal timing, course, action, PRN conditions and route. It reads the finished candidate. Local semantic back-translation is deterministic. A separately configured multilingual NLI model adds a bidirectional entailment check. Its unavailability prevents a pass in that configuration.
- **FHIR.** Named demo inputs can produce a read-only MedicationRequest using explicitly fictional order context. Anonymous/incomplete inputs get a Dosage preview. A block generates a DetectedIssue without attaching an unsafe translation. The service has no ABDM connection and never places an order.
- **Speech.** The default research mode can play real synthesized audio after text verification. Research playback is labeled. Human listening approval and intelligibility are separate from text matching. Reviewed playback mode requires enrollment of the exact audio. Online speech providers receive the cleared Kannada text only when explicitly enabled.
- **Education.** The AWaRe reference comprises all 268 entries in the 2025 WHO classification sheet. An exact product lookup returns the recorded group. Route-specific and ambiguous matches need care. Clinical advice comes only from an eligible, current reviewed message release. Source guidance and review records live in `data/amr_messages.json`. [WHO classification](https://www.who.int/publications/i/item/B09489) · [NCDC community resource, p. 1](https://ncdc.mohfw.gov.in/wp-content/uploads/2024/04/What-can-the-community-do-for-AMR-containment.pdf)
- **Files and OCR.** PDFium reads embedded English text. Local RapidOCR reads photos, scans and rendered tables. Table extraction uses the position of words under column headers. Uploaded medicine cards are saved to the signed-in account in **My prescriptions**. The original file, page images and whole-page text stay in memory. The saved cards include Kannada details, any review flags and access to Kannada audio. OCR and row detection can miss entries or misread handwriting. Verify the results against the original.
- **Account storage.** SQLite holds salted scrypt password hashes, hashed seven-day session tokens and account-owned instructions and audio. Sign-out revokes the current token. Existing anonymous demo records remain unattributed. This release has local registration and sign-in. Email verification, account recovery, a patient data retention policy and institutional clinical review are still needed for a public patient deployment. Use synthetic instructions for evaluation.

## Optional models and content release

Set environment variables in the API terminal before starting Uvicorn. With the research voice installed, the app uses local Kannada MMS with pauses between clauses and explicit spoken forms for supported numbers. An unrecognized character or number selects another voice for the entire instruction. The base installation uses a slower-paced eSpeak NG Kannada voice.

| Variable | Effect |
|---|---|
| `INDICTRANS2_MODEL_DIR` | Local enrolled `ai4bharat/indictrans2-en-indic-1B` checkpoint. Install its compatible PyTorch, Transformers and IndicTransToolkit dependencies in a GPU-capable environment. If loading fails, the response identifies the glossary fallback. |
| `KANNADA_NLI_MODEL_DIR` | Local multilingual entailment classifier with an entailment label, e.g. mDeBERTa-v3-base-mnli-xnli. Requires PyTorch and Transformers. A configured classifier that cannot load or agree in both directions blocks the result. The current threshold is an engineering setting, awaiting bilingual calibration. |
| `INDIC_PARLER_MODEL_DIR`, `PARLER_STYLE_TOKENIZER_DIR` | Local Indic Parler-TTS model and optional local description-tokenizer directory. Install the Parler-TTS runtime and a suitable PyTorch build. The provider retains the exact approved transcript and uses a separate fixed Kannada voice description. |
| `CM_MMS_MODEL_DIR` | Override the local Kannada MMS model directory, normally `backend/runtime/mms-kan`. Voice downloads only occur through the separate installation command. |
| `CM_ALLOW_NETWORK_TTS=1` | Enable external speech requests for the verified transcript using Edge TTS or gTTS after local neural providers. Without this opt-in the request stays on the host. Offline eSpeak NG remains available as a fallback. |
| `CM_RUNTIME_DIR`, `CM_SECURE_COOKIE=1` | Choose the SQLite storage directory; use the Secure cookie setting for HTTPS deployments. |
| `CM_AUDIO_MODE=reviewed`, `CM_AUDIO_REVIEWS` | Require an active entry in the local review-manifest JSON array for each exact text/recording/purpose/provider combination. With an empty manifest, checked instructions can be synthesized privately and their audio withheld from playback. |

For model setup, accept the publishers' access conditions, select a compatible Python/GPU environment, pin the specific downloaded revisions, and point the variables at those local directories. The default installation does not download model weights on a request. [IndicTrans2 instructions](https://huggingface.co/ai4bharat/indictrans2-en-indic-1B) · [Indic Parler-TTS instructions](https://huggingface.co/ai4bharat/indic-parler-tts) · [NLI model card](https://huggingface.co/MoritzLaurer/mDeBERTa-v3-base-mnli-xnli)

**Audio review.** An authorized operator can run `python -m app.review_clip RECORD_ID --purpose instruction --out review.wav` from `backend` (use `.mp3` for an MP3 recording). It creates a new private file and prints a pending manifest entry. Have two different Kannada listeners independently transcribe the clip before seeing the expected words. Have the clinician check all critical facts and pronunciation. Only after actual approval, the operator records clinical_reviewer, the two names in kannada_listeners, an ISO expires date and `state:"approved"` for the unchanged entry in the protected `CM_AUDIO_REVIEWS` file. Remove the entry to revoke it. Treat the file as trusted operator configuration. A public browser cannot approve content.

**AMR review.** The bundled message is a draft based on NCDC's community poster. Edit it only under local content control. After review, assign its version, scope and ISO expiry. From `backend`, compute the content digest with `app.services.amr_engine.message_digest` on that exact record. Each real reviewer attests to this digest in `clinical_review` or `kannada_review` with fields `reviewer`, `date` and `sha256`. Set `state` to `approved` only when both reviews exist. A wording change, expiration or withdrawal suppresses the message; clip approval is additional in reviewed speech mode.

## Data and evaluation

| Artifact | What it measures |
|---|---|
| `data/n2c2_2018_track2_demo_505/` | Uploaded synthetic English replication, 303 train and 202 test notes. All 83,869 spans match LF-normalized text and all 59,810 directed edges resolve. The notes and labels do not establish real-world accuracy. |
| `data/kannada_medical_glossary.json` | Project-authored bilingual terminology for constrained translation. Clinical and regional language review remains pending. |
| `data/who_aware_antibiotics.json` | WHO 2025 group, ATC identifier, source sheet/row and workbook digest. This is classification data. |
| `data/synthetic_benchmark.json` | 500 distinct source instructions, one control and one altered Kannada per source. Four balanced error categories. Independent generator, fixed seed, synthetic labels. No real patients or clinician-adjudicated translations. |

The note explorer's span baseline learns term surfaces from train and matches them on unseen synthetic notes. The typed instruction parser separately handles shorthand and structured clinical constraints. The H2 suite measures detection of its four constructed changes. It cannot establish performance on naturally translated instructions, listener comprehension or clinical safety. See [the reviewed design](SYSTEM_DESIGN.md) for the human-reviewed collection and H1–H4 study plans.

## Repeat the checks

```powershell
Set-Location backend
..\.venv\Scripts\python.exe -m pytest -q
..\.venv\Scripts\python.exe -c "from app.services.benchmark import run_benchmark; print(run_benchmark())"
..\.venv\Scripts\python.exe -c "from app.services.corpus_evaluation import extraction_metrics; print(extraction_metrics())"
Set-Location ..\frontend
npm.cmd run lint
npm.cmd run build
```

To regenerate the synthetic benchmark from its independent templates, run `python backend/tools/build_benchmark.py` from the project root. The benchmark API returns its fixture digest. Replacing templates or models requires a new evaluation run.

## Review ownership

| Gate | Owner and evidence |
|---|---|
| 0 · Contracts | Engineering Manager — Pydantic request, extracted representation, FHIR subset, decision and response contracts in `backend/app/schemas.py`. |
| 1 · Corpus and FHIR | Agent 1 — full split inspection, span/edge validation, contextual FHIR projection, issue resources and focused tests. |
| 2 · Extraction and translation | Agent 2 — four preset round trips, unsupported input handling, distinct strength/dose and glossary integrity tests. |
| 3 · Safety and AMR | Agent 3 — real decision outcomes, targeted perturbations, meaning-changing actions, release expiry/checksums, benchmark denominators. |
| 4 · API and speech | Agent 4 — SQLite session lifecycle, exact-text speech gating, provider behavior, no-audio blocked responses and guarded replay. |
| 5 · React | Agent 5 — four working views, error handling and playback control, TypeScript, ESLint and Vite. |
| 6 · Integration | Engineering Manager — backend suite, actual HTTP and browser flows, audio bytes, production build and limits documented below. |

## Verification on this workstation

| Check | Observed result |
|---|---|
| Backend | 89 pytest cases passed, including upload history and account isolation, whole-page submission detection, medication parsing, transcript authorization and queued recording requests. |
| Frontend | ESLint with zero warnings, strict TypeScript, and the Vite production build passed on Node 20.18.1. |
| Browser | Chromium exercised automatic medicine cards, the original-page viewer, a two-page scan, multiple medicines, Kannada playback, account history, mobile navigation and error blocking. |
| Kannada voice | The original MMS safetensors checkpoint produced 16 kHz audio locally for three synthetic inputs, including the 500 mg and 650 mg presets. A separate original-recording listening review is still required to establish pronunciation and intelligibility. Existing audio retains the voice used when it was generated. |
| H2 synthetic regression | TP 500, TN 500, FP 0, FN 0. The checker identified the intended field in 125/125 cases for each of dose, frequency, meal and duration. Rules alone scored identically. No measured hybrid advantage on this template suite. |
| English extraction baseline | 202 held-out synthetic test notes. Exact span/type micro precision 69.25%, recall 95.54%, F1 80.30%. Dosage F1 was 41.12%; the corpus baseline often labels unrelated numbers as dosage. |
| FHIR | HL7 Validator CLI 7.0.10 checked a generated MedicationRequest declaring the ABDM 6.5.0 profile and a generated R4 DetectedIssue. It reported zero errors, four warnings and one informational finding. Both resources lack optional XHTML narratives. With remote terminology disabled, the validator could not verify the language and time-unit codes. Resolution of references against a live ABDM system remains untested. The separate structure checks rejected a missing requester and a string-valued frequency. |

To repeat the browser check with the frontend running, install Playwright in the project environment, install its Chromium browser with `python -m playwright install chromium`, and run `python backend/tools/browser_smoke.py` from the root. For the built FastAPI-served UI add `--url http://127.0.0.1:8000`. An installed Chrome executable may instead be supplied with `--browser`.

To repeat FHIR validation, download the [HL7 R4 JSON schema ZIP](https://hl7.org/fhir/R4/fhir.schema.json.zip), the [ABDM 6.5.0 MedicationRequest profile JSON](https://nrces.in/ndhm/fhir/r4/StructureDefinition-MedicationRequest.json) and the [HL7 Validator CLI JAR](https://github.com/hapifhir/org.hl7.fhir.core/releases/tag/7.0.10). With Java 17 and Python's `jsonschema` installed, run the following from `backend`, substituting your three download paths. The first Java invocation downloads the public implementation-guide packages. Instance validation runs locally. The JSON report contains an OperationOutcome for each example.

```powershell
..\.venv\Scripts\python.exe -m tools.check_fhir_structure PATH_TO_R4_SCHEMA_ZIP PATH_TO_ABDM_PROFILE_JSON --examples runtime/fhir-validation/examples
java -jar PATH_TO_VALIDATOR_CLI_JAR runtime/fhir-validation/examples -version 4.0.1 -ig 'ndhm.in#6.5.0' -tx n/a -output runtime/fhir-validation/full-outcome.json
```

The offline translation/checker and speech provider were exercised end to end. The optional IndicTrans2, Indic Parler-TTS, multilingual NLI and external speech services were not exercised with real weights or remote requests. Kannada wording, audio intelligibility and clinical content still require human review. The shipped release is suitable for a local project demonstration with synthetic instructions.
