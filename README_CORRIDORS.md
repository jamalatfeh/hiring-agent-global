# Hiring Agent v2: corridors

One engine, one rules file per destination. Nothing about a country is hard-coded in logic.py.

| Corridor id | Destination | File | Status |
|---|---|---|---|
| uae | UAE (Dubai, DHA) | dha-rules.json | 6 of 9 rules verified (tests/signed-off.json), 3 unverified |
| saudi | Saudi Arabia (SCFHS) | corridors/saudi-rules.json | DRAFT, all unverified |
| qatar | Qatar | corridors/qatar-rules.json | DRAFT, all unverified |
| germany | Germany | corridors/germany-rules.json | DRAFT, all unverified |
| uk | United Kingdom (NMC) | corridors/uk-rules.json | DRAFT, all unverified |
| canada | Canada | corridors/canada-rules.json | DRAFT, all unverified |
| australia | Australia | corridors/australia-rules.json | DRAFT, all unverified |
| usa | United States (state board / CGFNS) | corridors/usa-rules.json | DRAFT, all unverified. Generic: no single state chosen |

Kuwait, Oman, Bahrain, Ireland and other EU states are not included. Add a file; no code change is needed.

## Run
    python -m pytest tests -q            # 283 tests, no network, no API key
    python eval.py                       # UAE corridor only. There is no German eval yet: it needs resumes and expert pairwise expectations from you
    POST /screen  form field corridor=germany   # default is uae
    GET  /corridors                      # list, with unverified-rule counts

## What changed in the code
- logic.py: rules-driven. Each rule has `check_type` (licence, degree, min_experience, language, good_standing, regulatory_exam, recognition, advisory) and `params`. Legacy RN-DXB rules still work without it. Public function signatures are unchanged.
- Startup validation: `logic.load_all()` rejects malformed rules (for example a truncated `licensing_weeks`), a verified rule without an official deep link, a missing `exempt_groups`, and a non-English corridor without CEFR levels. The app will not start on bad rules.
- app.py: corridor selection, per-corridor consent text (UAE PDPL, GDPR, UK GDPR, PIPEDA, Australian Privacy Act, Saudi and Qatar PDPL), renamed Cand fields (`target_language_cert`, `regulatory_exam`, new `recognition_status`), extraction prompt built from the corridor.
- tests/: a golden regression that compares the new engine with the original logic across 200+ cases, plus corridor tests and an end-to-end smoke test with a stubbed model.

## Behaviour you should know about
- A German requirement is never satisfied by an English test.
- UK: education country is not an English exemption (DHA heuristic is unchanged).
- Germany: recognition status (full or partial) decides which visa rule is shown; the Philippine clearance rule shows only for Filipino candidates; EU/EEA/Swiss and German nationals show "no work visa expected".
- Regulator-minimum rules that cannot be read reliably from a resume (Canada and Australia practice hours, Germany experience, Saudi and Qatar experience) are advisory, never a score penalty.
- No new corridor has a processing-time rule. The estimate says "not estimated" until a source exists. No number was invented.
- Scoring still ignores name, nationality and visa.
- USA: instruction in English does not exempt anyone from the English test; only UK, Ireland, Canada, Australia, NZ and US education does (draft list). NCLEX is an advisory next step, and the visa card never states a wait time.
- Legacy callers of `visa_estimate` without `cand=` still get nationality-based rules (the Philippine clearance shows for "Filipino"), but recognition-dependent routes are hidden because they cannot be evaluated.

## Fixed along the way
- "Romanian" was classed as GCC because "oman" matched inside it. Nationality matching is now whole-word, longest keyword wins.

## Scoring and the model
The model writes the explanation. Its skills score changes the result only if you start the server with `BLEND_MODEL_SKILLS=1`. Default is off so scores stay reproducible, and the screen now says "rules score + AI explanation" instead of claiming "ai+rules". Decide whether you want the blend; it changes rankings and needs a new eval baseline.

Remove the duplicate rules.json; the app reads dha-rules.json only.

## Skill packaging (spec Section 6.3)
    python scripts/export_skill.py       # writes dist/summitats-hiring/ with SKILL.md, references/ (all rule files + example.md), scripts/ (logic.py, evaluate_candidate.py)
example.md is generated from the real engine. The Dubai Chamber's own SKILL.md format is not known until kickoff (Decision 22); adjust SKILL.md and the export script then.

## Before any corridor goes to a customer (full checklist: corridor-go-live.md)
1. Counsel checks each rule against the official page, deep-links source_url, then sets source_type official, last_verified and verified_by. The validator enforces this.
2. Run a real resume through each corridor end to end.
