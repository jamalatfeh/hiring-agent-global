# Corridor go-live checklist

One block per corridor. A corridor is customer-ready only when every box is ticked. Lawyer and developer work from this same file.

Sign-off is a data change: in the same commit, set `last_verified` and `verified_by` on the rule and list its id under the corridor in `tests/signed-off.json`. `test_verified_means_signed_off_in_signed_off_json` fails if either one is done without the other.

## Germany (corridors/germany-rules.json)

- [ ] Counsel reviewed every rule: RN-DE-001, RN-DE-002, RN-DE-003, RN-DE-004, RN-DE-005, RN-DE-006, RN-DE-007, VISA-DE-001, VISA-DE-002, VISA-DE-003
- [ ] Each `source_url` deep-links the exact official page, not a root domain
- [ ] `source_type` official, `last_verified` and `verified_by` set, `todo` removed
- [ ] Validator passes (`python -c "import logic; logic.load_all('.')"`)
- [ ] End-to-end run with at least 3 real resumes; no entry in `missing` that should be `advisory`
- [ ] Data-protection wording (GDPR) approved by counsel
- [ ] VISA-DE-001 / VISA-DE-002 fork checked against a real Anerkennungsbescheid and a real Defizitbescheid
- [ ] German level thresholds (B1 entry, B2 licence) and accepted certificates confirmed
- [ ] Processing-time rule added only if an official source exists

## United Kingdom (NMC) (corridors/uk-rules.json)

- [ ] Counsel reviewed every rule: RN-UK-001, RN-UK-002, RN-UK-003, RN-UK-004, RN-UK-005, RN-UK-006, VISA-UK-001
- [ ] Each `source_url` deep-links the exact official page, not a root domain
- [ ] `source_type` official, `last_verified` and `verified_by` set, `todo` removed
- [ ] Validator passes (`python -c "import logic; logic.load_all('.')"`)
- [ ] End-to-end run with at least 3 real resumes; no entry in `missing` that should be `advisory`
- [ ] Data-protection wording (UK GDPR) approved by counsel
- [ ] English-exemption policy confirmed against the regulator's current rules
- [ ] Processing-time rule added only if an official source exists

## Canada (NNAS and provincial regulators) (corridors/canada-rules.json)

- [ ] Counsel reviewed every rule: RN-CA-001, RN-CA-002, RN-CA-003, RN-CA-004, RN-CA-005, RN-CA-006, VISA-CA-001
- [ ] Each `source_url` deep-links the exact official page, not a root domain
- [ ] `source_type` official, `last_verified` and `verified_by` set, `todo` removed
- [ ] Validator passes (`python -c "import logic; logic.load_all('.')"`)
- [ ] End-to-end run with at least 3 real resumes; no entry in `missing` that should be `advisory`
- [ ] Data-protection wording (PIPEDA and provincial privacy law) approved by counsel
- [ ] One province chosen for this rule set
- [ ] English-exemption policy confirmed against the regulator's current rules
- [ ] Processing-time rule added only if an official source exists

## Australia (NMBA / AHPRA) (corridors/australia-rules.json)

- [ ] Counsel reviewed every rule: RN-AU-001, RN-AU-002, RN-AU-003, RN-AU-004, RN-AU-005, RN-AU-006, VISA-AU-001
- [ ] Each `source_url` deep-links the exact official page, not a root domain
- [ ] `source_type` official, `last_verified` and `verified_by` set, `todo` removed
- [ ] Validator passes (`python -c "import logic; logic.load_all('.')"`)
- [ ] End-to-end run with at least 3 real resumes; no entry in `missing` that should be `advisory`
- [ ] Data-protection wording (Australian Privacy Act) approved by counsel
- [ ] English-exemption policy confirmed against the regulator's current rules
- [ ] Processing-time rule added only if an official source exists

## Saudi Arabia (SCFHS) (corridors/saudi-rules.json)

- [ ] Counsel reviewed every rule: RN-SA-001, RN-SA-002, RN-SA-003, RN-SA-004, RN-SA-005, RN-SA-006, VISA-SA-001
- [ ] Each `source_url` deep-links the exact official page, not a root domain
- [ ] `source_type` official, `last_verified` and `verified_by` set, `todo` removed
- [ ] Validator passes (`python -c "import logic; logic.load_all('.')"`)
- [ ] End-to-end run with at least 3 real resumes; no entry in `missing` that should be `advisory`
- [ ] Data-protection wording (Saudi PDPL) approved by counsel
- [ ] Processing-time rule added only if an official source exists

## Qatar (health regulator) (corridors/qatar-rules.json)

- [ ] Counsel reviewed every rule: RN-QA-001, RN-QA-002, RN-QA-003, RN-QA-004, RN-QA-005, RN-QA-006, VISA-QA-001
- [ ] Each `source_url` deep-links the exact official page, not a root domain
- [ ] `source_type` official, `last_verified` and `verified_by` set, `todo` removed
- [ ] Validator passes (`python -c "import logic; logic.load_all('.')"`)
- [ ] End-to-end run with at least 3 real resumes; no entry in `missing` that should be `advisory`
- [ ] Data-protection wording (Qatar PDPL) approved by counsel
- [ ] Processing-time rule added only if an official source exists

## UAE (Dubai, DHA) (dha-rules.json)

- [ ] Counsel reviewed every rule: RN-DXB-001, RN-DXB-002, RN-DXB-003, RN-DXB-004, RN-DXB-005, RN-DXB-006, VISA-DXB-001, VISA-DXB-002, VISA-DXB-003
- [ ] Each `source_url` deep-links the exact official page, not a root domain
- [ ] `source_type` official, `last_verified` and `verified_by` set, `todo` removed
- [ ] Validator passes (`python -c "import logic; logic.load_all('.')"`)
- [ ] End-to-end run with at least 3 real resumes; no entry in `missing` that should be `advisory`
- [ ] Data-protection wording (UAE PDPL) approved by counsel
- [ ] RN-DXB-003, RN-DXB-004 and VISA-DXB-003 still unverified: replace the secondary source with an official DHA page
- [ ] Processing-time rule added only if an official source exists

## United States (state boards and CGFNS) (corridors/usa-rules.json)

- [ ] Counsel reviewed every rule: RN-US-001, RN-US-002, RN-US-003, RN-US-004, RN-US-005, RN-US-006, RN-US-007, VISA-US-001
- [ ] Each `source_url` deep-links the exact official page, not a root domain
- [ ] `source_type` official, `last_verified` and `verified_by` set, `todo` removed
- [ ] Validator passes (`python -c "import logic; logic.load_all('.')"`)
- [ ] End-to-end run with at least 3 real resumes; no entry in `missing` that should be `advisory`
- [ ] Target state board chosen: licensing and NCLEX authorization differ by state; the file is generic until you pick one
- [ ] VisaScreen exemption list checked (Philippine education is not exempt) and the English test thresholds confirmed
- [ ] VISA-US-001: Schedule A Group I / Visa Bulletin wording checked by immigration counsel; no wait time is shown, by design
- [ ] US nationality and citizenship-status handling approved by employment counsel (the score ignores both; the visa card uses nationality only to say whether sponsorship is needed)
- [ ] AI-hiring-tool rules checked for the states and cities where candidates are screened (for example New York City Local Law 144 bias audit and notice duties)
- [ ] Data-protection wording approved (US state privacy laws vary by state)
- [ ] Processing-time rule added only if an official source exists

