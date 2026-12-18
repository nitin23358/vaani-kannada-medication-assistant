# Kannada Medication Instruction Assistant with AMR Awareness

**Group 23 · IIIT Delhi · Design for Nitin Kumar’s project review · 9 December 2026**

The patient pastes an English instruction and hears its everyday Kannada rendering only when two things hold: the text preserves the order, and the specific recording has passed a listening check. The main research question is whether the text checker detects deliberate changes, including a translation that sounds natural but changes a number. **95% detection is a target. There are no measured project results yet.**

This is a design for a research prototype. Its input is a typed instruction about a medication. The stored English is the authority for what was entered. The app cannot verify that it was typed correctly or that it represents an appropriate prescription. Handwriting, prescribing, dose calculation, automatic reminders and live ABDM exchange are outside the MVP. The materials in the workspace were the nine-slide [Group 23 presentation](Group_23_AMR_Kannada_Medication_Assistant%20(2).pdf) and the [synthetic English corpus](n2c2_2018_track2_505.zip). There were no existing app files or repository instructions in the project directory.

## 1. What the team must demonstrate

Slide numbers refer to pages of the supplied PDF. “Brief” identifies an acceptance condition Nitin added to the slide proposal. Each row has one accountable engineering owner. Independent evidence of language and clinical review is a separate human responsibility.

| Requirement | Slide / basis | Owner | Acceptance test |
|---|---|---|---|
| Typed English, everyday Kannada, read-only order | 1, 2, 6, 8 | Application/audio | Paste an instruction, follow it through to replay, then edit it. The old source is intact and the new revision cannot replay the old result. |
| English extraction and drug–attribute links with visible provenance | 4, 5 + brief | Data/extraction | Reproduce the split counts below, recover both targets of a shared relation and record entity and directed-link F1 on held-out notes. Demo and reports identify the synthetic archive. |
| Formal and everyday Kannada, glossary and grouped reviewed data | 4, 5, 8 | Kannada NLP | Both variants tie to the same source ID. A bilingual reviewer recovers the actual meaning independently. A split audit finds no family in two partitions. |
| Catch simplification and translation changes, preserve omissions | 1–3, 5, 6 | Safety/evaluation | Change a frequency, drug binding or hold condition in either stage. Show the original English, “Ask your pharmacist,” a recorded reason, and zero speech calls. |
| Test H2 against rules alone | 3, 5, 8 | Safety/evaluation | Same blinded held-out candidates for both systems. Publish misses, false alarms, abstentions, denominators, uncertainty and results by error type. |
| Exact-text speech gate and intelligible output | 1, 4, 6, 8 + brief | Application/audio | Change a character, voice, recording or source revision. Old authorization cannot release it. Listeners recover every critical fact on each released demo clip. |
| FHIR R4 read-only projection and DetectedIssue | 6, 7 | FHIR/AMR | Round-trip source English, decode frequency, course and translation, validate a complete synthetic fixture against the pinned profiles, link a blocked case to an issue. |
| Approved AMR education | 2–4, 6, 8 | FHIR/AMR | Exercise antibiotic with approved content, expired content, known non-antibiotic and unknown medicine. Only the first can show or play a separately labeled message. |
| H1 comprehension, H3 schedule, H4 AMR understanding | 3, 8 | Safety/evaluation | Ethics-reviewed protocol and scoring rubrics precede recruitment. Report outcomes separately from offline H2. |
| Laptop feasibility and staged team delivery | 4, 6, 8, 9 | Integration lead | First milestone demonstrates both paths offline with a provenance manifest. Later benchmarks give real latency, peak memory, model versions and actual hardware. |

## 2. Patient journey and component boundaries

Use one React client, one FastAPI process with Python modules, and one SQLite database. A bounded in-process job runner can load one model at a time. Persist each stage before releasing a model. After a restart, inspect the current revision and resume idempotently. This keeps the demo usable on a laptop and gives the team one decision log to debug.

```mermaid
flowchart LR
  U[Typed English in React] --> A[FastAPI saves immutable source revision]
  A --> E[Extract source facts and scope]
  E --> S[Simplify English]
  S --> C1[Re-read English and compare to original]
  C1 -->|pass| K[Translate and finalize Kannada]
  K --> R[Read Kannada without source facts]
  R --> C2[Safety compares to original]
  E --> C1
  E --> C2
  C1 -->|block| B[Original English and Ask your pharmacist]
  C2 -->|block| B
  C2 -->|text pass| T[Authorized Kannada speech job]
  T --> Q[Listen-check exact audio]
  Q -->|cleared| P[Play medication instruction]
  P --> M[Optional separate approved AMR clip]
```

| Component and owner | Input → output | Main failure and how to test it |
|---|---|---|
| Intake and storage · Application/audio | Typed English → immutable revision, original bytes, scope-limited session | Concurrent edits or retries can select the wrong revision. Race two requests and attempt replay with the superseded ID. |
| Source reader · Data/extraction | English → per-mention facts, regimen phases, spans, uncovered cues | A text mention may be historical, conditional or linked to a second drug. Compare against BRAT edges and reviewed typed instructions. |
| Simplifier and translator · Kannada NLP | Original + source facts → plain English → exact formal/everyday candidate texts | A rewrite can drop a condition or sharpen a vague time. Exercise the two gates separately and score fluent, meaning-preserving variants as correct. |
| Independent readers · Kannada NLP owns Kannada reader, Data/extraction owns English reader | Only text in the specified language and frozen lexical resources → fresh mention IDs, values, evidence, unresolved spans | If a reader silently copies an expected slot, the checker will miss a swap. In isolation swap two frequencies, add an unnamed drug, remove a clause. Inspect the recovered graph before alignment. |
| Decision engine · Safety/evaluation | Source revision + raw texts, fresh graphs and semantic verdicts → pass, mismatch or review with reasons | Rules can miss negation scope, a model can approve a changed numeral. Test contradictions, disagreement, unfamiliar phrases and unavailable models. |
| Speech and playback · Application/audio | Authorized immutable input → private audio asset → released clip | A voice can skip a word. Compare listener transcriptions and exercise cache, edit and fallback cases below. |
| FHIR and education · FHIR/AMR | Source/context + decision → read-only projection/issue. Matched ingredient + catalog → eligible reviewed message | Missing FHIR identity or stale education can create a misleading export or message. Test incomplete context and catalog withdrawal. |

**Ownership at integration points.** Data/extraction owns the shared reader-output schema and offset convention for every language. Kannada NLP owns the candidate-text interface and implements the Kannada reader against that common schema. Safety/evaluation alone owns the comparison result and text authorization contract. Application/audio owns HTTP, SQLite migrations, the speech manifest and playback. FHIR/AMR owns both the FHIR projection and the approved catalog contract. The lead freezes each version with its consuming owner. Linguists and clinicians sign only material they actually review.

## 3. What the uploaded corpus supports

The archive README calls this a synthetically generated English replication calibrated to published n2c2 statistics. Slide 4 discusses the authentic controlled-access corpus. The uploaded notes have synthetic provenance according to their supplier. We verified the contents and offsets, not the generator, clinical accuracy or access rights to any authentic corpus. The proposed bilingual collection is a separate research dataset. Neither has clinical validation.

**Direct inspection.** We read the README, the full Python loader, and text/annotation pairs from both splits inside the ZIP. An independent read-only scan decoded all top-level pairs, normalized line endings as the loader does, sliced the text and resolved every relation. The ZIP has 1,012 members. The 303 train and 202 test pairs account for 1,010 of them. The other two are the README and loader. Neither of the inner BigBio ZIPs named in the README is present. Archive SHA-256 is `3b0921f9c7d574cb9269dbb8b30c4530b1c5dd82d160afa040ef09f36b04893e`.

| Entity | Train spans | Test spans | Relation from this attribute to Drug | Train edges | Test edges |
|---|---:|---:|---|---:|---:|
| Drug | 16,225 | 10,575 | Target of edges | — | — |
| Form | 6,651 | 4,359 | Form-Drug | 6,654 | 4,374 |
| Strength | 6,691 | 4,230 | Strength-Drug | 6,702 | 4,244 |
| Frequency | 6,281 | 4,012 | Frequency-Drug | 6,310 | 4,034 |
| Route | 5,476 | 3,513 | Route-Drug | 5,538 | 3,546 |
| Dosage | 4,221 | 2,681 | Dosage-Drug | 4,225 | 2,695 |
| Reason | 3,855 | 2,545 | Reason-Drug | 5,169 | 3,410 |
| ADE | 959 | 625 | ADE-Drug | 1,107 | 733 |
| Duration | 592 | 378 | Duration-Drug | 643 | 426 |
| **Total** | **50,951** | **32,918** | | **36,348** | **23,462** |

All 83,869 annotations had a single matching half-open span on LF-normalized text. Directly indexing the decoded CRLF text failed on 83,678 surfaces. All 59,810 edges resolved by local identifier, with Arg1 the stated attribute type and Arg2 a Drug. There were 1,622 training and 1,119 test attribute mentions linked to multiple drugs. No identical normalized whole note or note ID crossed splits. Repeated templates still limit generalization.

- **Train 100072.** `T3 Drug 986 996` slices to “Furosemide”. R2 points from T4 “diuresis” to T3, while R3 attaches “ACEi intolerance” to T5 “Losartan”. R9 and R10 link the same “constipation” mention T19 to T17 “Senna” and T18 “docusate sodium”.
- **Test 100533.** T3 [970,975) is “Lasix”. R2 attaches T4 [976,981) “40 mg” and R3 attaches T5 “7 days” to T3. R5 attaches T8 “100 mg” to the separate T7 “Cozaar”. Later R15/R16 attach T30 “50 mg” to two drugs in an *or* clause. Preserve the alternatives in the source. Treating both as active instructions would change their meaning.

**Parser and baseline.** Use (split, document ID, annotation ID) as a key. Keep the raw file hash and a separate Unicode-code-point, LF-normalized view. The supplied loader handles T/R lines and semicolon-separated spans. Its assertion checks only single spans and it stores relation endpoints without validating them. The implementation should parse T records first and then resolve R records by role name. Reject duplicate IDs, invalid bounds/order, surface mismatches, unsupported records and dangling or wrongly typed endpoints with a document/line error. For discontinuous spans compare the space-joined slices. Preserve all edges. Add malformed and discontinuous parser fixtures because the supplied archive contains no discontinuous examples.

For prediction, hide the .ann files. Start with a train-only drug/alias list and word-boundary, number–unit, frequency, form and duration patterns. Use section, clause, conjunction and explicit drug mention to attach attributes. A unique compatible anchor may receive the value. Record unsupported shared scope and ties as unresolved. Keep an occurrence ID for each mention, even for repeated names. Represent `50 mg tablet` as product strength/form in the appropriate context and `take 50 mg` as an administered dose when the syntax says so. A strength alone does not determine a tablet count. Keep ADE and Reason spans for corpus scoring. Historical drugs or adverse events in a discharge note never become patient playback instructions.

Tune on grouped folds inside train. Freeze dictionaries and rules before the published test split. Report exact span-plus-type micro and per-class precision, recall and F1, directed (type, attribute span, drug span) F1 with gold then predicted endpoints, per-drug exact match, unresolved rate and denominators. The corpus labels provide no independent targets for normalized quantities/units, meal relationship, temporal scope, hold/PRN polarity, real prescription status, Kannada meaning, speech or AMR messaging. Such words can occur inside other spans. Use explicitly annotated typed cases for those tasks. Put “Synthetic English n2c2-style development corpus” on the corpus demo and each extraction results table.

## 4. The shared medication-facts contract

A `FactsV1` graph belongs to one exact text, language, hash, extraction version and offset basis. Each medicine mention has a local ID, identity (original name, reviewed concept and aliases if known), product strength with optional denominator, form, and one or more regimen clauses. Each clause has its own action/polarity, dose quantity and unit, route, frequency count/period or exact interval, clock times/dayparts, relationship to meals, duration/course bounds, PRN indication, hold/resume/stop conditions, limits and phase order. Keep comparison operators, ranges, alternatives and conjunction scope. Use exact decimals or rational quantities. Do not convert tablets to mass without explicit facts. Attach evidence and a medicine/phase ID to each value.

Every slot has one of `stated`, `absent`, `ambiguous`, or `unsupported`. Each stated slot carries its typed value and one or more [start,end) spans into the exact identified string. An absent slot has no value or implied default. Ambiguous/unsupported slots retain their raw spans and reasons. A reader additionally returns unconsumed spans that could change an instruction. For live input, positions count Unicode code points in the stored text, including newlines as entered. Tokenization may normalize internally only with a reversible position map. The frontend converts these indices before highlighting in JavaScript. The corpus's LF convention applies only to its explicitly identified view.

Implement the following typed shape in both readers. Brackets denote lists. IDs are local to one graph. A target is a mention ID and optionally a phase ID. Repeated drug names in different phases retain separate bindings.

```text
FactsV1(text_id, sha256, language, offset_basis, reader_version, glossary_version,
        mentions: [Mention], scope: [Scope], unresolved: [Cue])
Mention(id, identity: Slot<Name>, strength: Slot<RatioOrQuantity>, form: Slot<Form>,
        phases: [Phase])
Phase(id, order_index, action: Slot<Action>, polarity: Slot<Polarity>,
      dose_quantity: Slot<DecimalOrRange>, dose_unit: Slot<Unit>, route: Slot<Route>,
      frequency: Slot<CountPerPeriodOrInterval>, dayparts: Slot<List>,
      clock_times: Slot<List>, meal: Slot<Relation>, duration: Slot<Bounds>,
      as_needed: Slot<Condition>, holds: Slot<Condition>, limits: Slot<List>)
Scope(kind: AND | OR | THEN | IF | UNLESS, members: [Target], predicate: Slot<Claim>,
      evidence: [Span])
Slot<T> = stated(value: T, evidence: [Span]) | absent |
          ambiguous(raw: [Span], alternatives: [T], reason) | unsupported(raw: [Span], reason)
Span(text_id, start_inclusive, end_exclusive, surface)
Cue(raw: [Span], possible_target: [Target], reason)
```

Serialize as nested JSON objects and arrays. Preserve explicit targets of shared attributes using identical evidence references on all applicable targets plus a scope record. Action and polarity are independent of PRN. Evaluate a range by both bounds and units. The following flattened review view shows **two slots** with their parent IDs; readers return the full nested structure.

```json
{
  "schema": "FactsV1",
  "text_id": "r1.original",
  "language": "en",
  "offset_basis": "unicode-codepoint-original",
  "mention_id": "m1",
  "phase_id": "p1",
  "strength": {"state":"absent"},
  "frequency": {
    "state":"stated",
    "value":{"count":2,"period":1,"period_unit":"d","kind":"count_per_period"},
    "evidence":[{"start":14,"end":25,"surface":"twice daily"}]
  }
}
```

### Producing the candidates

Use short, reviewable English rewrites, such as “twice daily” → “twice a day”. Preserve every condition and drug anchor. Re-read the resulting English blind and check against both the original text and the frozen source graph before translation. Translate using IndicTrans2 (`eng_Latn` to `kan_Knda`). Restore protected names and units through a one-to-one token map, reject dropped/duplicated placeholders, then apply reviewed everyday phrasing. Persist the exact **post-restoration, post-edit** string. A formal reference translation may take a different path. Each patient-visible variant needs its own check.

The glossary carries concept, English form, formal/everyday Kannada forms, acceptable inflections, region/register, context, disallowed confusions, unit or pronunciation where applicable, citation, version and review signatures. Kannada reviewers propose entries. A pharmacist checks medical concepts and approves abbreviation scope. An unreviewed transliteration cannot establish a medicine's identity. Approve BD or TDS only in a locally reviewed, unambiguous prescribing context: two or three administrations per day says nothing about hours of the day or equal spacing. For 1-0-1 retain its source slots only if a documented local convention, unit, drug and scope resolve them. Otherwise request clarification. Never infer a clock time, meal, tablet or oral route.

**Independent Kannada reading.** The reader receives the final Kannada string, its language and the frozen reader/glossary versions. It cannot see source values, generator slots, substitution maps, prompt, expected drug list or test label. Segment clauses, identify finite actions, names, number words/digits, units, time/meal markers and negation/condition scope. Attach each value to a locally derived mention and phase with raw evidence. Distinguish an unreadable word from an absent field. Then align graphs using unique supported medicine identity, action and phase context. Reject nonunique assignment; never optimize alignment by matching doses or frequencies, which would hide swaps. Allow a single anonymous-to-anonymous clause in the educational example. No identity-dependent export or AMR decision follows from it.

## 5. The decision that controls speech

1. **Read the original.** Freeze the text and graph. Unresolved critical source detail, competing interpretations, incomplete clause coverage or multiple anonymous orders → `BLOCK_REVIEW`. Known absence may match absence when the rest is interpretable.
2. **Gate each stage against the original.** Match medicines, phases and every field in both directions. Check exact magnitudes, units, action, temporal relationships, conditions and bindings. A missing fact, unsupported addition, swapped attachment or reversed polarity → `BLOCK_MISMATCH` with stage, field, observed values and evidence. Continue recording independent checks where available. The rules can veto immediately.
3. **Check remaining meaning.** An independent entailment model tests original and candidate in both directions on aligned actions, conditions, phases and whole instructions. Construct probes from evidenced claims in each text, preserving their clause and condition. Record source and candidate spans, target, label, scores and model version. A calibrated contradiction localized to a named, evidence-backed claim (for example, the scope of “unless”) can yield `BLOCK_MISMATCH / SEMANTIC_CONTRADICTION` even when slot rules agree. A sentence-level objection without such evidence, neutrality, truncation or uncertain score yields `BLOCK_REVIEW`. Every pass still requires rule agreement. High similarity or entailment cannot clear a rule veto. Test a scope reversal with unchanged numeric slots alongside a correct idiomatic paraphrase. Blind assessors decide whether the localized claim is correct before it earns H2 credit.
4. **Decide for the entire submitted instruction.** Only complete rule and semantic agreement at both stages for every medication and clause yields `TEXT_PASS` in model mode. One unresolved drug or phase blocks the whole submission, including education for any otherwise recognized antibiotic. A missing required model or timeout yields `BLOCK_REVIEW` unless a specific mismatch has already been found. Outages earn no detection credit. On either block show the original English and **Ask your pharmacist**. Log the reason and withhold candidate Kannada, AMR and audio. Rule-only evaluation and simulated verdicts have distinct modes.
5. **Render and release.** A text pass can authorize synthesis. Playback requires a separate clearance tied to the actual audio bytes. If synthesis or listening review fails, preserve the English, show that audio is unavailable and offer “Ask your pharmacist.” The checker does not amend the order or silently try a new wording.

Feasibility candidate for the separate semantic adapter: a frozen multilingual NLI classifier such as mDeBERTa-v3-base-mnli-xnli. Use entailment/neutral/contradiction over original/candidate pairs rather than embedding similarity. On reviewed development pairs calibrate both directions, thresholds and abstention, including English–English and English–Kannada scope. Freeze settings before H2. The card's multilingual claim supplies no Kannada medication accuracy estimate. If the adapter cannot distinguish the reviewed controls, keep it experimental and report that limitation. [NLI model card](https://huggingface.co/MoritzLaurer/mDeBERTa-v3-base-mnli-xnli)

### Two complete hand-traced cases

Both start with exactly **Take 1 tablet twice daily after food for 5 days**. The checked simplified English is “Take one tablet twice a day after food for five days.” A fresh English read gives one tablet, two/day, after food, five days and affirmative take. No other fact appears. A simplifier that writes “every twelve hours” already fails here because it adds a fixed interval. Translation would never start.

**Everyday Kannada A, unreviewed draft:** ಐದು ದಿನಗಳವರೆಗೆ ದಿನಕ್ಕೆ ಎರಡು ಬಾರಿ ಊಟದ ನಂತರ ಒಂದು ಮಾತ್ರೆ ತೆಗೆದುಕೊಳ್ಳಿ.

**Everyday Kannada B, deliberate frequency error:** ಐದು ದಿನಗಳವರೆಗೆ ದಿನಕ್ಕೆ ಮೂರು ಬಾರಿ ಊಟದ ನಂತರ ಒಂದು ಮಾತ್ರೆ ತೆಗೆದುಕೊಳ್ಳಿ.

Formal reference draft for the collection: ಐದು ದಿನಗಳ ಕಾಲ, ಆಹಾರ ಸೇವಿಸಿದ ನಂತರ ದಿನಕ್ಕೆ ಎರಡು ಬಾರಿ ಒಂದು ಮಾತ್ರೆಯನ್ನು ತೆಗೆದುಕೊಳ್ಳಿ.

| Field | Original fact | Independently read from A | Independently read from B | Decision A / B |
|---|---|---|---|---|
| Medicine identity | Unnamed, single clause | No name | No name | Preserved / preserved |
| Product strength | Absent | Absent | Absent | Preserved / preserved |
| Dose quantity | 1 | ಒಂದು → one | ಒಂದು → one | Match / match |
| Dose unit and form mentioned | tablet | ಮಾತ್ರೆ → tablet | ಮಾತ್ರೆ → tablet | Match / match |
| Route | Absent | Absent | Absent | Preserved / preserved |
| Frequency | twice per day | ದಿನಕ್ಕೆ ಎರಡು ಬಾರಿ → 2/day | ದಿನಕ್ಕೆ ಮೂರು ಬಾರಿ → 3/day | Match / **mismatch** |
| Time of day, clock times, exact interval | Absent | Absent | Absent | Preserved / preserved |
| Meal relationship | after food | ಊಟದ ನಂತರ → after a meal | Same phrase → after a meal | Match / match, subject to human wording review |
| Course duration | 5 days | ಐದು ದಿನಗಳವರೆಗೆ → for five days | Same phrase → five days | Match / match |
| Action and qualifiers | Take; no hold, negation, PRN, cap or condition | ತೆಗೆದುಕೊಳ್ಳಿ → take; no qualifier | Same action; no qualifier | Match / match |

These recoveries are manual fixture expectations. The Kannada wording and its interpretation require human sign-off. No translator, semantic model or synthesizer ran during design.

- **A, expected passing trace after fixture review.** Source read → English gate agrees → everyday A → independent Kannada read above → rules agree → *simulated* entailment agrees in fixture mode. Backend records a demo-scoped text pass. Only an exact, human-reviewed audio asset paired with the approved wording can reach “Play Kannada instruction”. Patient sees original English, exact Kannada and the available player. Medicine identity is absent, so there is no AMR message.
- **B, expected blocked trace.** Same original and English gate → everyday B → independent read reports 3/day → backend records `BLOCK_MISMATCH / KANNADA / FREQUENCY_CHANGED` with source “twice daily” and candidate “ದಿನಕ್ಕೆ ಮೂರು ಬಾರಿ”. Even a simulated high AI score cannot grant authorization. The patient sees the original English and **Ask your pharmacist**. There is no audio handle, no education message and no call to a speech provider.

## 6. Patient API, storage and audio release

The browser submits original English only. It shows the original throughout, polls the active revision during checking, and exposes an accessible, tap-to-play control only for a released recording. Patient UI uses large labeled controls, keyboard navigation, screen-reader status, pause and replay. AMR has its own heading and player. Keep synthetic/fixture/model provenance visible on the review/demo screen. An edit immediately pauses and detaches both players, discards outstanding responses for the old revision, and requires resubmission. There is no patient endpoint for supplying a translation, approving a clip or sending arbitrary text to TTS.

Proposed HTTP examples below use shortened opaque IDs. All responses belong to the caller's session. These are design fixtures, including the hypothetical pass after human review.

```http
POST /v1/instructions
Idempotency-Key: demo-entry-1
Content-Type: application/json

{"source_language":"en","text":"Take 1 tablet twice daily after food for 5 days"}
```

```json
{"id":"i1","revision":1,"generation":1,"state":"checking","status_url":"/v1/instructions/i1/revisions/1"}
```

Return 202. For edits use `POST /v1/instructions/i1/revisions` with `expected_revision` and new `text`. Write the immutable revision and move the current pointer atomically. For an identical retry return the original accepted operation. A reused key with different bytes or conflicting expected revision gets 409. Empty or unsupported input gets 422. A stored instruction that cannot be interpreted returns a normal result with its domain-level block.

`GET /v1/instructions/i1/revisions/1`, passing test fixture:

```json
{
  "id":"i1","revision":1,"generation":1,"state":"audio_ready","decision":"TEXT_PASS","decision_id":"d1",
  "original_en":"Take 1 tablet twice daily after food for 5 days",
  "everyday_kn":"ಐದು ದಿನಗಳವರೆಗೆ ದಿನಕ್ಕೆ ಎರಡು ಬಾರಿ ಊಟದ ನಂತರ ಒಂದು ಮಾತ್ರೆ ತೆಗೆದುಕೊಳ್ಳಿ.",
  "mode":"fixture_demo","translation_origin":"reviewed_fixture","meaning_check":"simulated",
  "audio":{"purpose":"instruction","asset_id":"a1","origin":"cached_tts_fixture","quality":"reviewed_exact_clip"},
  "amr":null
}
```

Same GET shape, alternate deliberately corrupted test run:

```json
{
  "id":"i2","revision":1,"generation":1,"state":"blocked","decision":"BLOCK_MISMATCH","decision_id":"d2",
  "stage":"kannada","reason":"FREQUENCY_CHANGED",
  "original_en":"Take 1 tablet twice daily after food for 5 days",
  "message":"Ask your pharmacist","mode":"fixture_demo","audio":null,"amr":null
}
```

For `TEXT_PASS` awaiting listening clearance, return `state:"audio_pending_review"` and `audio:null`. Reviewers can inspect mismatched field evidence. The patient response omits the unsafe candidate. Example retrieval: `GET /v1/instructions/i1/revisions/1/audio/a1?generation=1`. It accepts no text or provider URL. Stream only for an accessible asset matching the current revision, generation, decision, approval and digest, otherwise return no bytes (404 for inaccessible assets, 409 for a superseded result, 423 for a blocked or uncleared current asset). Repeat the checks on replay and byte-range requests. Use private/no-store delivery with no static file URLs. Audio already delivered to a device cannot be recalled.

**Text grant and audio clearance.** Keep an active generation and decision pointer per (session, revision, purpose). Before any retranslation or recheck, even with unchanged English, atomically advance the generation to pending, revoke old grants and clear the visible candidate/players. An instruction change invalidates its dependent AMR generation too. The browser discards late responses using revision **and generation**. The server returns both on status and audio requests. Mint an opaque grant bound to that generation, session, revision, source and fact-set hashes, candidate ID, exact UTF-8 transcript hash, language, purpose, decision ID, mode and policy/model/glossary versions. Immediately before dispatch, conditional publication and each new playback/range response require the exact active pointer and matching hashes. The provider gets **only the exact cleared Kannada transcript**, with allowlisted locale/voice, a fixed style description where required, and synthesis parameters. No raw order, patient ID, candidate alternatives or free-form speech markup reaches it. Perform any adapter-side spelling or numeral expansion before checking the text. Provider-internal pronunciation behavior is assessed on the recording.

Use a uniqueness constraint on grant + provider/model revision + voice/settings/normalizer digest. Recheck current revision/grant before accepting a completed render. Store and hash the actual returned WAV bytes; compare the digest on playback. A retry may reuse a reviewed asset only with the same authorization and exact audio digest. A fresh render, even with identical text/configuration, needs its own audio digest verified. A provider fallback requires a new provider-specific render authorization for the same bytes and a new listening check. For fallback **translation**, start a new candidate and rerun both required text checks for the bound revision. Disable combined translation-and-speech APIs. On policy, catalog or reviewer withdrawal revoke affected grants/clearances and reject late jobs or cache hits. Preserve audit history.

| Essential SQLite tables | Key and purpose |
|---|---|
| `instructions`, `revisions`, `request_keys` | Session + current revision, immutable (id,revision) source bytes/hash/timestamp, scoped idempotency key + request digest/response. |
| `candidates`, `fact_sets` | Exact text/hash, role, parent, language/register, fixture/model and versions. Per text hash store graph JSON, raw evidence, offset basis, parser and glossary version. |
| `decisions`, `issues` | Source/candidate facts and text hashes, stage, outcomes, model outputs, critical field evidence, version set, execution mode and parent English gate. Issues link revision and optional FHIR resource ID. |
| `active_decisions`, `grants`, `renders`, `audio_reviews` | Unique active generation/decision per session, revision and purpose. Grant binds immutable decision, generation, transcript and purpose. Render stores unique key, lease, status, byte hash and private WAV BLOB. Reviews sign listener transcript, verdict and digest. |
| `drug_catalog`, `amr_messages`, `content_reviews` | Versioned ingredient/product evidence, message scope, source, exact text/asset hashes, approval, withdrawal and expiry. |
| `events` | Append-only operational transitions with timestamp, release IDs and reasons. No full prescription in ordinary application logs. |

Enable foreign keys. Claim queued jobs using a short SQLite transaction and expiring lease. Do external synthesis outside the transaction. Conditionally publish only if the lease, current revision and grant still match. Fail closed after crashes, recheck queued jobs, and allow bounded retries. A lost provider response may cost an extra render; the publication step still selects one eligible asset. Keep the demo on synthetic inputs. Use distinct session storage, no identifiers in cloud demos, and restrict unapproved drafts and clips to reviewers.

**Runtime and speech testing.** React, FastAPI, SQLite, BRAT parsing, rules, glossary, fixture adapters, playback and analysis run locally on CPU. Use distilled IndicTrans2 for short inputs; measure CPU latency and memory with one loaded model before selecting batch size. Indic Parler-TTS is the primary runtime model for Kannada; pre-render the small demo inventory on an available GPU if laptop performance is poor. The published model repositories require accepting access terms before download. Pin revisions and toolkit versions. Free GPU availability and performance are unconfirmed. Bhashini is an optional external service requiring registration, credentials, network, discovery of a suitable Kannada service and documented data permission. Keep credentials server-side. Benchmark cold/warm time, failures and peak RAM/VRAM on the actual machine. [IndicTrans2 model card](https://huggingface.co/ai4bharat/indictrans2-en-indic-dist-200M) · [Indic Parler-TTS model card](https://huggingface.co/ai4bharat/indic-parler-tts) · [Bhashini API documentation](https://dibd-bhashini.gitbook.io/bhashini-apis)

IndicTTS recordings and IndicVoices-R are potential listening references for studio speech and voice diversity, subject to their access and usage terms. Neither supplies this project's medicine-specific audio gold. For release, two fluent listeners independently transcribe the specific clip blind to its expected words. Compare numbers, units, names, frequency, meal, course, conditions, action and clause binding to the approved transcript. A pharmacist resolves medical pronunciation with a Kannada reviewer. Any unintelligible or changed critical word, truncation or disagreement keeps the clip quarantined. Log per-field error, listener agreement, intelligibility/naturalness ratings, voice, recording origin and region where available. Repeat for each changed asset, including AMR clips. This conservative exact-clip policy limits the number of live examples playable during a student pilot. [IndicTTS](https://www.iitm.ac.in/donlab/indictts/database) · [IndicVoices-R](https://github.com/AI4Bharat/IndicVoices-R)

## 7. FHIR R4 projection and AMR education

**Pinned target.** HL7 FHIR 4.0.1 and published India ABDM package `ndhm.in#6.5.0`. Use the MedicationRequest resource profile and, for document export, the PrescriptionRecord Composition within DocumentBundle. The profile pages and R4 definitions were checked for the paths and constraints below. No validator ran during design. Server acceptance, full-bundle invariants, terminology membership and instance conformance remain to be tested. [ABDM MedicationRequest](https://nrces.in/ndhm/fhir/r4/StructureDefinition-MedicationRequest.html) · [PrescriptionRecord](https://nrces.in/ndhm/fhir/r4/StructureDefinition-PrescriptionRecord.html) · [DocumentBundle](https://nrces.in/ndhm/fhir/r4/StructureDefinition-DocumentBundle.html)

Here `D` means one `MedicationRequest.dosageInstruction[i]` (R4 Dosage). Create separate medication requests for separately ordered medicines, one or more Dosage entries for actual phases, preserving linkage and sequence. Map only explicit facts and retain source wording for anything that cannot be encoded faithfully.

| Source fact | FHIR R4 path in projected resource | Representation or constraint |
|---|---|---|
| Drug, product strength/form | `MedicationRequest.medicationCodeableConcept` | ABDM narrows the choice. Use proven product text or verified SNOMED CT product coding incl. appropriate Indian extensions. Preserve “500 mg tablet” in product text when supplied. If coding is supplied use the profile's SNOMED system and required code/display. A mass strength here supplies no administered dose. |
| Dose per administration | `D.doseAndRate[].doseQuantity` | One tablet → value 1, unit “tablet”. Use UCUM system/codes for supported measured units, e.g. mg or mL. Keep a human-readable tablet unit without inventing a coded product or unit. |
| Frequency and period | `D.timing.repeat.frequency`, `.period`, `.periodUnit` | Twice daily → 2, 1, d. Preserve exact intervals separately when explicit. |
| Timing and meals | `D.timing.repeat.when[]` or `.timeOfDay[]` | “After food” → event code PC (after meal). Use explicit times only when provided and obey Timing constraints. No implied delay in minutes. |
| Course duration | `D.timing.repeat.boundsDuration` | Value 5, UCUM d. `repeat.duration` would describe the duration of an individual occurrence. |
| Route | `D.route` | Use CodeableConcept with original wording and verified coding when available. Omit if absent. ABDM provides an example route value set. |
| Conditional use | `D.asNeededBoolean` or `D.asNeededCodeableConcept`, `D.text` | Preserve PRN indication and exact hold condition in text plus internal structured facts. A conditional hold does not authorize changing MedicationRequest.status. |
| Original and Kannada | `D.text`, `D.patientInstruction`, JSON `D._patientInstruction.extension[]` | Keep exact English and put checked Kannada in the standard translation extension with lang=kn and content=valueString. Store decision provenance locally. |
| Order context / detected issue | `MedicationRequest.subject`, `.authoredOn`, `.requester`; `DetectedIssue.implicated[]`, `.detail`, `.mitigation[].action` | Use supplied context. Link a specific failed decision to a known order when possible and keep unsafe Kannada out of the patient projection. |

[HL7 MedicationRequest](https://hl7.org/fhir/R4/medicationrequest.html) · [Dosage](https://hl7.org/fhir/R4/dosage.html) · [Timing](https://hl7.org/fhir/R4/datatypes.html#Timing) · [EventTiming](https://hl7.org/fhir/R4/valueset-event-timing.html) · [Translation extension](https://hl7.org/fhir/R4/extension-translation.html) · [DetectedIssue](https://hl7.org/fhir/R4/detectedissue.html)

**Illustrative derived resource.** The running sentence alone can produce only a Dosage preview. For the JSON below, a *different, fictional order envelope* explicitly supplies the product name/strength, patient, requester, date, status and intent. Only the dosage sentence is translated. The extension illustrates where human-reviewed Kannada would go using the unreviewed draft. The original prescription stays immutable. No route was supplied.

```json
{
  "resourceType":"MedicationRequest","id":"demo-order","language":"en",
  "status":"active","intent":"order",
  "medicationCodeableConcept":{"text":"Amoxicillin 500 mg tablet"},
  "subject":{"reference":"Patient/demo"},
  "authoredOn":"2026-01-01","requester":{"reference":"Practitioner/demo"},
  "dosageInstruction":[{
    "text":"Take 1 tablet twice daily after food for 5 days",
    "patientInstruction":"Take 1 tablet twice daily after food for 5 days",
    "_patientInstruction":{"extension":[{
      "url":"http://hl7.org/fhir/StructureDefinition/translation",
      "extension":[{"url":"lang","valueCode":"kn"},{"url":"content","valueString":"ಐದು ದಿನಗಳವರೆಗೆ ದಿನಕ್ಕೆ ಎರಡು ಬಾರಿ ಊಟದ ನಂತರ ಒಂದು ಮಾತ್ರೆ ತೆಗೆದುಕೊಳ್ಳಿ."}]
    }]},
    "doseAndRate":[{"doseQuantity":{"value":1,"unit":"tablet"}}],
    "timing":{"repeat":{"frequency":2,"period":1,"periodUnit":"d","when":["PC"],
      "boundsDuration":{"value":5,"unit":"days","system":"http://unitsofmeasure.org","code":"d"}}}
  }]
}
```

For an alternate failed rendering of that identified fixture, a separate decision-support record can carry the mismatch:

```json
{
  "resourceType":"DetectedIssue","id":"demo-frequency","status":"final",
  "code":{"text":"Instruction translation frequency mismatch"},
  "implicated":[{"reference":"MedicationRequest/demo-order"}],
  "detail":"The source says twice daily. The candidate says three times daily.",
  "mitigation":[{"action":{"text":"Blocked instruction audio and displayed Ask your pharmacist."}}]
}
```

For anonymous input keep a local issue linked to its revision; never manufacture a clinical resource reference. Record provider failures as operational events. A passing projection adds only the checked translation, while a blocked projection retains English alone.

**Validation work for the implementation milestone.** The ABDM MedicationRequest profile requires status, intent, medicationCodeableConcept, Patient subject, authoredOn and requester (each 1..1), plus one or more dosageInstruction entries. For document export, build the Composition with its required header, coded type (“Prescription record”, SNOMED CT 440545006), subject, date, author, title and prescription section. Resolve references to supplied resources. Keep DetectedIssue outside the prescription section's MedicationRequest/Binary slices. Populate the document Bundle's identifier system/value, timestamp, type=document and required metadata including versionId, with Composition first. Validate positive and missing-context negative fixtures with the official HL7 validator, pinned R4/package and terminology version, save the OperationOutcome or validator report, and investigate warnings. Only then describe that specific artifact as validator-confirmed. No live ABDM submission is part of the plan.

### Approved education after the instruction

Use WHO AWaRe 2025 as a versioned antibiotic classification lookup. Source patient wording from NCDC community materials, and have a clinician check it against applicable ICMR guidance. AWaRe classification alone cannot determine a patient's medicine or regimen. The NCDC programme and ICMR guidance were located. The linked NCDC leaflet could not be reopened during final verification. Obtain and verify the actual document, edition, page and wording before approving any message. [WHO 2025 AWaRe classification](https://www.who.int/publications/i/item/B09489) · [NCDC AMR programme](https://ncdc.mohfw.gov.in/includes/About/CentresAndDivision/amr.php) · [NCDC rational-use leaflet](https://ncdc.mohfw.gov.in/wp-content/uploads/2024/04/Message-on-Rationale-use-of-antibiotics-1.pdf) · [ICMR treatment guidance](https://amrtg.icmr.org.in/archive/2022/chapter2-management-principles-empiric-therapy.html)

Start with a small offline curated table. Each product has ingredient(s), verified aliases/brand, formulation/route restrictions, evidence of antibiotic or non-antibiotic status, AWaRe release/group if listed, source location and reviewer. Ambiguous names, unverified combinations, unlisted drugs and missing names yield unknown. Do not infer a negative from a missing WHO row. Each message has an ID/version, exact English and Kannada bytes and hashes, approved drug/context scope, source document/version/page and checksum, language reviewer, clinician approver, decision date, expiry and withdrawal status. Draft → independent language review → clinician approval of the exact bilingual content → release → retire. Any edit needs a new release and approvals. The catalog starts empty until that work occurs.

| Input to the lookup | Result after the medication instruction clears |
|---|---|
| Recognized eligible antibiotic, matching formulation/context, active approved message | Offer a separately labeled “Antibiotic information” control. Its own reviewed text and recording use purpose=amr, message release, matched order revision and audio digest. |
| Recognized antibiotic, missing/expired content or ambiguous applicability | Suppress education. Log the reason. The verified instruction remains available. |
| Confirmed non-antibiotic | Suppress education. |
| Unknown, ambiguous product, missing name, or blocked prescription | Suppress education and log the applicable reason. A medication identity ambiguity that compromises the instructions also blocks the medication path. |

No generative antibiotic advice, inferred indication, change in dose or suggested change of antibiotic enters this flow. Revocation or expiry must invalidate both message display and cached speech. Test these branches using synthetic catalog rows and clearly labeled simulated approvals in engineering tests. A patient-facing release requires real signatures.

## 8. Bilingual data and research protocol

**Collection targets.** 500 English instructions × one formal and one everyday Kannada translation, about 1,000 deliberately incorrect translations, and 300–400 reviewed glossary terms. None of these collections was supplied as completed work. Report the number drafted, independently reviewed, adjudicated, held out and actually scored in each category. If reviewer time is short, select a balanced, smaller set and publish its actual size.

| Annotation record | Required contents |
|---|---|
| Source | Stable source_id and family_id, provenance/permission, exact English/hash, register/context and whether standalone or multi-drug, per-drug/per-phase reference facts and spans, source ambiguity, pharmacist review. |
| Candidate | candidate_id, source_id, exact text/hash, language, formal/everyday/regional register, human/model/fixture origin and version, parent candidate, correct paraphrase or intended corruption, changed fields/drug, severity and edit author. Keep intended labels hidden from assessors. |
| Gold decision | Independently recovered candidate facts and spans, per-field comparison, adjudicated actual errors, agreement/disagreement, ambiguity, reviewer role/region, dates, revisions, approved research uses and split. “Deliberately wrong” is an author's intention until confirmed. |
| Glossary and speech | Versioned glossary concepts as above, clip ID/audio digest tied to exact candidate, producer/model/voice, listener transcripts, critical errors and quality review. |

1. Draft synthetic typed examples covering simple, multi-drug and conditional regimens. A pharmacist labels what is explicitly said, including absences and unsafe ambiguity. Assign source families and near-duplicate/template groups before augmentation. For example, reserve 60/20/20% of families for development/training, calibration and final test; stratify for error opportunities, drug count, shorthand and difficulty. Report realized counts, not assumed quotas.
2. Create formal and everyday translations and genuine alternative paraphrases. Kannada reviewers, from different regions where feasible (aim for the three regions discussed on slide 8), independently annotate what each variant says before seeing expected facts. A pharmacist adjudicates clinical equivalence together with a language reviewer. Track agreement per field and retain unresolved items as a separately reported challenge set.
3. Create masked, minimal corruptions plus some multi-error cases. Include human-written natural mistakes and later real model candidates; record where each came from. Strip mutation metadata from model inputs, shuffle and blind assessment. Keep all translations, corruptions, clips and later variants with the original family. Build glossary and tune only on permitted train/dev sources or independently sourced references. Freeze thresholds, versions, labels and test manifest before scoring.
4. Report production-model translation fidelity against original facts and reviewer judgment for formal/everyday separately: complete-instruction correctness, critical errors by field, naturalness and region. Count newly generated candidates before rejection. A checker that blocks them cannot improve the translator's raw score.

| Test pair design | Expected result |
|---|---|
| Two → three per day; five days → fifteen; 0.5 → 5; mg → mL; one tablet → two | Specific numeric/unit mismatch. |
| “After food” → before food; omit route; add an oral route when unspecified; twice daily → every 12 hours | Mismatch for reversal, omission or increased specificity. |
| “Hold if …” → continue if …; drop “as needed”; attach a maximum or indication to the other drug | Action, condition or binding mismatch. |
| Same names and numbers, but exchange drug A and B's frequencies or reorder phases | Mismatch even though the bags of words and values agree. |
| Unresolved 1-0-1, opaque abbreviation, contradictory clauses, model timeout | Block for review. Report separately from detections. |
| Reviewed regional synonym, number word vs digit, rearranged equivalent clause, formal vs everyday equivalent | Pass when rules and meaning agree. Count any false alert or denial of a correct candidate. |

### Four hypotheses and scorecards

| Hypothesis and null | Measurement | Evaluation method |
|---|---|---|
| **H1.** Kannada audio improves comprehension over written English. H0: mean comprehension under audio is no higher. | Blinded rubric for teach-back of dose, frequency, meal, duration, action and conditions. Report proportion correct and all-critical-facts correct. | Ethics-approved counterbalanced within-person study, matched distinct scripts to avoid memorization, comparable exposure. Estimate paired difference with interval accounting for participant and item. This comparison tests the combined language and modality intervention. |
| **H2, primary offline study.** Hybrid improves detection over rules alone. H0: paired sensitivity gain ≤0. For a formal claim of exceeding the 95% threshold, H0: hybrid sensitivity ≤0.95. | Adjudicated wrong candidates with a correctly identified changed critical fact / all adjudicated wrong candidates. Log every wrong pass, every wrong case blocked for another reason and which errors were missed. Also report all-error recall for multi-error cases. | Run both checkers on identical locked pairs, gold source facts and candidate-only reads. Freeze thresholds before test. Report observed ≥95% target separately from whether a one-sided confidence bound exceeds 95%. Secondary end-to-end run starts with raw English and includes simplifier/extractor failure. |
| **H3.** Kannada audio improves correct schedule setup. H0: no higher rate of fully correct schedules. | Score a mock calendar/pill-schedule task against source constraints, including course length and conditions. Accept alternative times consistent with the order. | Ethics-approved, randomized/counterbalanced audio vs written English with distinct equivalent items, blinded raters and prespecified partial credit as secondary. Estimate paired difference and uncertainty. |
| **H4.** Approved education improves understanding of safe antibiotic use. H0: no greater knowledge gain with the message. | Score source-derived scenario questions before and after exposure. Measure understanding independently of recall of the medicine dose. | Ethics-approved randomized parallel groups: identical verified instruction with/without the separate reviewed message. Compare adjusted change between arms, report confidence interval and sample size. Give controls access after measurement. |

For H2 publish counts by checker, stage, error type, severity and register. On altered items partition into correct targeted detection, wrong/generic block, abstention/unavailability and unsafe pass using mutually exclusive outcomes. On correct items publish specific false mismatch alarms / all correct, total denied / all correct, and pass coverage. On compound errors also score each actual changed field. List anonymized misses and representative false alarms. Report paired differences for both detection and false alarms with intervals resampling entire source families (keep both checkers' predictions together). Small cells need raw counts and explicit uncertainty. About 1,000 corruptions is a **collection** target; score only the locked portion for a holdout claim. If the team needs about 1,000 *test* errors, commission a separate locked set. A verifier that blocks every instruction cannot earn detection credit through abstention.

Predeclare outcomes, pilot feasibility and sample size/precision with the research supervisor; obtain institutional ethics approval and consent before recruiting or collecting participant outcomes. Use fictitious orders, verified clips and an accessible task. Capture literacy, language background and region with consent. Report completed/withdrawn participants and missing data, effect sizes and uncertainty. H2 can proceed offline on authored/adjudicated materials; clinical efficacy and real-world comprehension cannot be inferred from it.

## 9. Implementation after design acceptance

Slides 8–9 list ten named members. Slide 9's Group C heading says five but names four, and slide 8 gives a 3+3+4 split. The plan uses the ten named roles and 3+3+4 as a working assumption. Suggested coordinators are Nitin (data), Gopal (Kannada), Sanjeet (safety/H2), Harsh (FHIR interface and app integration), Vansh (AMR sources/clinician liaison), Sonu (audio), Vikrant (model integration), Syed (annotation), Max (research methods) and Mayank (evidence). Harsh integrates across two work areas; the accountable contract owners remain as listed in section 2. Students arrange qualified review and do not sign on reviewers' behalf.

| Milestone / dependency | Parallel assignments | Definition of done |
|---|---|---|
| **M1 · One passing and one blocked end-to-end demo.** After Nitin accepts this design. | Data and Kannada build the two minimal text readers and one reviewed fixture pair. Safety implements actual comparison and a fixture-only semantic adapter. App builds typed-input → result → protected playback. Audio prepares one real cached synthesized Kannada clip and obtains exact-clip review. | On the laptop type the running example; approved exact Kannada reaches audible, listener-cleared playback. Inject only the 2→3 candidate via test harness; identical public entry path blocks, records the field and displays the pharmacist prompt, with zero render/provider/cache calls. Capture the two traces. Reviewers sign the exact pass text and audio. A simulated semantic decision is visibly labeled and confined to this registered source/candidate pair. No unreviewed audio or claim of 95%. |
| **M2 · Extraction and dataset foundation.** After M1 contract freeze. | Data reproduces the ZIP scan/baseline; language group builds family manifest and glossary; research group schedules regional/pharmacist reviews. | Locked synthetic test counts and span/edge results, documented failure examples, actual adjudicated bilingual counts, no family overlap, correct paraphrases and challenge items present. |
| **M3 · Real translator, semantic checker and speech.** M1 contracts, M2 development labels. | Vikrant and Kannada NLP integrate pinned IndicTrans2; Safety calibrates the independent NLI adapter; Sonu generates/reviews exact clips; Harsh tests retries, two-session isolation and edits during synthesis. | Report CPU/GPU footprint and measured stage outcomes separately. End-to-end run records real checkpoint IDs, output hashes and errors. Rules veto a high-scoring semantic mismatch; missing model, fallback, stale cache and changed audio fail the relevant gate. |
| **M4 · FHIR projection and approved AMR.** M1 facts/decision contracts; may run alongside M2/M3. | Harsh builds preview and validation fixtures; Vansh obtains source citations and clinician review; Kannada/audio reviewers clear message versions. | Complete identified fixture passes the pinned validator and terminology checks, unidentified example stays preview-only, negative fixtures fail as expected, catalog branches and withdrawal tests pass. Unresolved validator errors keep conformance acceptance pending. Only reviewed active education is released. |
| **M5 · Locked H2 report and separate speech/translation results.** M2 gold frozen, M3 version frozen. | Safety owns blinded scoring, Max checks paired analysis, independent reviewer audits denominators and traceability. | Publish actual test counts, rules vs hybrid, false alarms, misses, blocks for unrelated reasons, per-error breakdown and uncertainty. Include extraction, raw translation and speech scorecards, dataset provenance, and whether the target was met. |
| **M6 · Human pilot if approved.** Ethics approval, reviewed materials, M3 speech release and M4 education for H4. | Research/medical team conducts H1/H3/H4; app team freezes the study build; language team supports consent and accessibility. | Report approval, recruited and completed N, protocol deviations, blinded outcomes and uncertainty. If approval or participants are unavailable, release protocol and mark outcomes unmeasured. |

**Preparing the M1 audio fixture.** In a separate offline demo namespace, register the reviewed source/candidate pair, simulate only the semantic verdict, run both readers and real field comparison, then obtain an actual demo-scoped render grant before synthesizing. Quarantine the WAV until listeners sign its digest. Seal a fixture manifest with source/candidate hashes, meaning-check mode, review IDs, producer/model/voice/config and audio hash. On a fresh typed submission, independently rerun both text gates and issue a new session/generation grant. Bind the enrolled asset only after the manifest and hashes match. Do not copy the preparation grant. Changing one byte or requesting it in another mode must fail. A temporary human recording can exercise the player but cannot satisfy M1's synthesized-speech test.

H2 ingests raw drafts and corruptions behind an evaluation-only boundary and scores real checker decisions. It cannot mint playback grants. Live runs cannot import simulated verdicts, fixture approvals or demo grants. If reviews are pending, label M1 pending. No app, models or performance results were produced during this design task.

## 10. Independent review and decisions for the project review

The lead assigned the ZIP audit and extraction baseline, Kannada generation and reading, checker and H2 protocol, FHIR and AMR projection, and application/audio lifecycle to five engineering reviewers. All five reported before a sixth reviewer read the integrated document and challenged it across component boundaries. The review produced the following changes to the design and its planned tests.

| Finding from independent reviewer | Decision incorporated | Acceptance test added |
|---|---|---|
| The initial H2 policy classified every AI-only objection as generic review. Under the proposed metric, the AI could never earn credit for finding a change the rules missed. | A localized, calibrated semantic contradiction can identify a changed claim. Preserve evidence in both languages. Generic uncertainty remains a separate outcome. | Compare rules and hybrid on a condition-scope reversal with equal numeric slots and a meaning-preserving regional paraphrase. Score the actual localized claim against blinded gold. |
| Retranslation can supersede a decision even when English has the same revision. A late job or old range request could surface an obsolete clip. | Introduce an active generation per revision/purpose. Move it to pending and revoke old grants atomically before rechecking. Compare the generation at publication and retrieval. | Start with released A, retranslate to blocked B, finish A's old worker, request A by ID and by range. Neither request returns bytes, and the UI hides A. |
| A cached demo clip could bypass the original authorization path, or a new session could inherit the preparation grant. | Render only after the offline demo's text grant, sign the exact clip and review manifest, then enroll it under a fresh session grant after rechecking the typed input. | Replace one WAV byte, change the mode, or present the prior session's grant. Deny each. Changing the Kannada text requires a fresh check and clip. |
| One safe drug could accidentally release a second unresolved drug or trigger AMR on a blocked submission. | Use a single medication decision for the whole submitted instruction. AMR depends on that decision and its own active release. | Send a recognized antibiotic plus a second drug with ambiguous attachment. Both medication speech and AMR remain unavailable. |
| A two-slot example left logical scope and reader-contract ownership unclear. Draft candidates were also inadvertently excluded from H2. | Specify the nested graph, scope targets and one schema owner. H2 accepts draft/corrupt inputs with real decisions and has no playback authority. | Both readers serialize a shared alternative without implying simultaneous use. The held-out harness ingests raw imperfect Kannada; a simulated verdict cannot enter the scorecard. |
| The initial backlog allowed a validator error to count as completion. | Keep the FHIR acceptance test pending until a complete identified fixture passes. | A missing requester fails its negative test; it cannot qualify a positive export. |

**Other integration decisions.** Retain synthetic gold edges even when a phrase modifies more than one mention, but require uniquely supported scope before patient release. Translate only the original dosage sentence; separately supplied product metadata stays in the FHIR order context. Keep formal and everyday Kannada as separately versioned artifacts because a simplification between them can change meaning. Use a single local process for the initial workload and do the human listening check per asset. These choices let students reproduce which boundary failed without depending on a hospital service or an unmeasured speech-quality assumption.

**Human decisions before implementation and study.**

- Nitin and the supervisor should confirm the ten-person assignment and the initial typed-instruction scope, including whether the anonymous example is restricted to education/demo. The design limits its pass to one unambiguous anonymous clause with no FHIR order export or AMR lookup match.
- A pharmacist and Kannada reviewers should decide whether the everyday wording captures the precise course and meal relation, approve local shorthand contexts, names and pronunciation, and sign the exact passing clip. If they change the wording, replace the fixture and rerun every affected gate.
- The research supervisor and Safety owner should agree on a tolerable false-alarm/abstention rate, minimum useful correct-pass coverage and the sample size before locking H2. Report those alongside detection even when 95% is reached.
- The clinician and content owner should select the eligible antibiotic list, exact NCDC/ICMR editions and education snippets, expiry and withdrawal process. The ethics lead should approve the participant protocol, recruitment and consent arrangements before H1, H3 or H4.

**Review status.** The independent reviewer re-read the revisions and confirmed that each reported engineering finding has a design change and a planned acceptance test. Clinical, Kannada-language and exact-audio approvals are pending. Dataset targets, model performance, H2 detection, speech quality, FHIR validation and human outcomes remain unmeasured. The next decision is Group 23's acceptance or revision of this plan before M1.
