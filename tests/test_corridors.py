"""Run from the project root:  python -m pytest tests/test_corridors.py -q
1. Golden regression: the new engine must give the SAME answers as the original DHA logic.
2. Every corridor file loads and passes schema validation.
3. Corridor behaviour tests (Germany, UK, GCC, Canada, Australia)."""
import os, sys, json, copy, itertools, pytest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT); sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import logic, legacy_logic as old

RULES = logic.load_all(ROOT)
DHA = RULES["uae"]
OLD_DHA = json.load(open(os.path.join(ROOT, "dha-rules.json"), encoding="utf-8"))

def cand(**kw):
    c = dict(name="Test", nationality="not stated", nationality_quote="not stated", country_of_residence="x",
             licence_body="PRC", licence_country="Philippines", licence_status="stated active", licence_quote="PRC licence",
             english_test="not stated", english_test_quote="not stated",   # legacy aliases, kept for the golden tests
             target_language_cert="not stated", target_language_quote="not stated",   # canonical fields
             instruction_language_quote="not stated",
             education="BSN", degree_level="bachelor", is_nursing_degree="yes", education_country="Philippines",
             total_years="5", icu_years="4", relocation="not stated", good_standing="not stated", dha_exam="not stated", skills=[])
    c.update(kw); return c

JOB = {"title": "ICU RN", "required_skills": ["ventilator care", "CRRT"], "required_icu_years": 3, "sponsorship_offered": "yes"}
TEXT = "PRC licence IELTS 7.5 ventilator sepsis ABG critical care BLS taught in English at the university"

VARIANTS = [
    dict(), dict(degree_level="diploma"), dict(degree_level="bachelor", is_nursing_degree="no"), dict(degree_level="not stated"),
    dict(total_years="1"), dict(total_years="not stated", icu_years="2"), dict(total_years="not stated", icu_years="not stated"),
    dict(english_test="IELTS 7.5", english_test_quote="IELTS 7.5"), dict(instruction_language_quote="taught in English at the university"),
    dict(education_country="Egypt"), dict(education_country="India"), dict(licence_status="not stated"),
    dict(good_standing="Good standing certificate issued"), dict(dha_exam="passed the DHA exam"), dict(dha_exam="failed"),
    dict(icu_years="1"), dict(icu_years="not stated"),
]
NATS = ["not stated", "Emirati", "Saudi", "Kuwaiti", "Filipino", "Indian", "Nigerian", "Egyptian", "British"]

@pytest.mark.parametrize("v", VARIANTS)
def test_golden_credentials_and_score(v):
    c = cand(**v)
    a, b = old.credential_check(c, JOB, TEXT, OLD_DHA), logic.credential_check(c, JOB, TEXT, DHA)
    for k in ("met", "missing", "needs_verification", "advisory", "notes", "rule_ids"): assert a[k] == b[k], k
    sa, sb = old.score_candidate(c, JOB, TEXT, OLD_DHA), logic.score_candidate(c, JOB, TEXT, DHA)
    assert sa["score"] == sb["score"] and sa["breakdown"] == sb["breakdown"] and sa["skills_matched"] == sb["skills_matched"]

@pytest.mark.parametrize("nat,v", list(itertools.product(NATS, VARIANTS)))
def test_golden_visa(nat, v):
    c = cand(**v)
    ca, cb = old.credential_check(c, JOB, TEXT, OLD_DHA), logic.credential_check(c, JOB, TEXT, DHA)
    assert old.visa_estimate(nat, ca, OLD_DHA, "yes") == logic.visa_estimate(nat, cb, DHA, "yes")
    # legacy callers that build `cred` by hand (no blockers_extra) must still get the CBT blocker
    assert old.visa_estimate(nat, ca, OLD_DHA, "yes") == logic.visa_estimate(nat, ca, DHA, "yes")

def test_romanian_is_not_omani():   # legacy substring bug: "oman" matched inside "romanian"
    assert old.nationality_group("Romanian", OLD_DHA) == "gcc"
    assert logic.nationality_group("Romanian", DHA) == "other"
    assert logic.nationality_group("Omani", DHA) == "gcc"

# ---------- structure ----------
def test_all_corridors_load():
    assert set(RULES) == {"uae", "saudi", "qatar", "germany", "uk", "canada", "australia", "usa"}
    for f in os.listdir(os.path.join(ROOT, "corridors")):
        if f.endswith(".json"): json.load(open(os.path.join(ROOT, "corridors", f), encoding="utf-8"))

def test_validator_rejects_none_licensing_weeks():
    bad = copy.deepcopy(RULES["uk"]); bad["visa_rules"][0]["params"] = {"licensing_weeks": None}
    with pytest.raises(logic.RulesError, match="licensing_weeks"): logic.validate_rules(bad, "bad")

def test_validator_rejects_verified_rule_with_root_domain():
    bad = copy.deepcopy(RULES["canada"]); r = bad["visa_rules"][0]
    r.update(last_verified="2026-11-01", verified_by="X", source_type="official", source_url="https://www.canada.ca"); r.pop("todo")
    with pytest.raises(logic.RulesError, match="root domain"): logic.validate_rules(bad, "bad")

@pytest.mark.parametrize("cid", [c for c in RULES if c != "uae"])
def test_validator_requires_exempt_groups_in_new_files(cid):
    bad = copy.deepcopy(RULES[cid]); del bad["nationality_groups"]["exempt_groups"]
    with pytest.raises(logic.RulesError, match="exempt_groups"): logic.validate_rules(bad, "bad")

def test_validator_requires_cefr_for_non_english():
    bad = copy.deepcopy(RULES["germany"])
    for r in bad["credential_rules"]:
        if r.get("check_type") == "language": r["params"].pop("full_license_cefr")
    with pytest.raises(logic.RulesError, match="full_license_cefr"): logic.validate_rules(bad, "bad")

def test_validator_rejects_requires_recognition_status_without_flag():
    bad = copy.deepcopy(RULES["germany"])
    bad["corridor"]["uses_recognition_status"] = False
    with pytest.raises(logic.RulesError, match="uses_recognition_status"):
        logic.validate_rules(bad, "bad")

def test_no_silent_skill_profile_fallback():
    with pytest.raises(KeyError, match="specialty"): logic.score_candidate(cand(), dict(JOB, specialty="theatre"), TEXT, DHA)

SIGNED = json.load(open(os.path.join(ROOT, "tests", "signed-off.json"), encoding="utf-8"))

@pytest.mark.parametrize("cid", list(RULES))
def test_verified_means_signed_off_in_signed_off_json(cid):
    signed = set(SIGNED.get(cid, []))
    for x in RULES[cid]["credential_rules"] + RULES[cid]["visa_rules"]:
        if x["id"] in signed: assert x["last_verified"] and x["verified_by"], f"{x['id']} is listed as signed off but has no last_verified/verified_by"
        else: assert not x["last_verified"], f"{x['id']} is marked verified but is not in tests/signed-off.json"

# ---------- Germany ----------
G = RULES["germany"]
def gcred(**kw): return logic.credential_check(cand(**kw), JOB, TEXT, G)





# ---------- UK / English corridors ----------
def test_uk_education_country_never_exempts_but_dha_heuristic_gives_advisory_only():
    cr = logic.credential_check(cand(education_country="Philippines"), JOB, TEXT.replace("taught in English", ""), RULES["uk"])
    assert any("[RN-UK-004]" in m for m in cr["missing"])
    assert not any("[RN-UK-004]" in m for m in cr["advisory"])   # a fall-through to the heuristic would tell a nurse with no test she may not need one
    cr2 = logic.credential_check(cand(education_country="Philippines"), JOB, TEXT.replace("taught in English", ""), RULES["uae"])
    assert any("[RN-DXB-004]" in m for m in cr2["advisory"])      # DHA heuristic unchanged

def test_uk_and_ie_exempt():
    cr = logic.credential_check(cand(), JOB, TEXT, RULES["uk"])
    assert logic.visa_estimate("Irish", cr, RULES["uk"], "yes")["sponsorship_required"].startswith("no")
    assert logic.visa_estimate("Filipino", cr, RULES["uk"], "yes")["sponsorship_required"] == "yes"

# ---------- GCC / Canada / Australia ----------
@pytest.mark.parametrize("cid,own,other", [("saudi", "Saudi", "Kuwaiti"), ("qatar", "Qatari", "Emirati"), ("canada", "Canadian", "Filipino"), ("australia", "New Zealander", "Indian")])
def test_exempt_vs_sponsored(cid, own, other):
    R_ = RULES[cid]; cr = logic.credential_check(cand(), JOB, TEXT, R_)
    assert logic.visa_estimate(own, cr, R_, "yes")["sponsorship_required"].startswith("no")
    assert logic.visa_estimate(other, cr, R_, "yes")["sponsorship_required"] == "yes"

@pytest.mark.parametrize("cid", ["saudi", "qatar", "uk", "canada", "australia", "germany"])
def test_no_corridor_invents_a_timeline(cid):
    cr = logic.credential_check(cand(), JOB, TEXT, RULES[cid])
    assert "not estimated" in logic.visa_estimate("Filipino", cr, RULES[cid], "yes")["processing_estimate"]

@pytest.mark.parametrize("cid", [c for c in RULES])
def test_scoring_ignores_nationality_and_name(cid):
    R_ = RULES[cid]
    a = logic.score_candidate(cand(name="A", nationality="Filipino"), JOB, TEXT, R_)
    b = logic.score_candidate(cand(name="Z", nationality="German"), JOB, TEXT, R_)
    assert a["score"] == b["score"]

@pytest.mark.parametrize("cid", [c for c in RULES])
def test_exam_blocker_surfaces(cid):
    R_ = RULES[cid]; c = cand(recognition_status="defizitbescheid")
    cr = logic.credential_check(c, JOB, TEXT, R_)
    assert logic.visa_estimate("Filipino", cr, R_, "yes", cand=c)["blockers"]


# ---------- hardening (second review) ----------
def test_load_rejects_truncated_json_file(tmp_path):
    src = open(os.path.join(ROOT, "corridors", "uk-rules.json"), encoding="utf-8").read()
    (tmp_path / "common.json").write_text(open(os.path.join(ROOT, "corridors", "common.json"), encoding="utf-8").read(), encoding="utf-8")
    (tmp_path / "bad.json").write_text(src[:len(src) // 2], encoding="utf-8")
    with pytest.raises(json.JSONDecodeError): logic.load_rules(str(tmp_path / "bad.json"))

def test_validator_rejects_non_english_heuristic_exemption():
    bad = copy.deepcopy(RULES["germany"])
    for r in bad["credential_rules"]:
        if r.get("check_type") == "language": r["params"]["exemption_policy"] = "heuristic"
    with pytest.raises(logic.RulesError, match="exemption_policy"): logic.validate_rules(bad, "bad")



@pytest.mark.parametrize("cid", ["canada", "australia"])
def test_heuristic_corridors_give_advisory_not_missing(cid):
    cr = logic.credential_check(cand(education_country="Philippines"), JOB, TEXT.replace("taught in English", ""), RULES[cid])
    rid = {"canada": "RN-CA-004", "australia": "RN-AU-004"}[cid]
    assert any(rid in m for m in cr["advisory"]) and not any(rid in m for m in cr["missing"])

def test_canonical_language_field_wins_over_legacy_alias():
    c = cand(english_test="IELTS 6", english_test_quote="IELTS 6", target_language_cert="IELTS 7.5", target_language_quote="IELTS 7.5")
    cr = logic.credential_check(c, JOB, TEXT, RULES["uk"])
    assert any("IELTS 7.5" in m for m in cr["needs_verification"])


def test_every_rules_file_parses():
    import glob
    files = [os.path.join(ROOT, "dha-rules.json")] + glob.glob(os.path.join(ROOT, "corridors", "*.json"))
    assert len(files) >= 9
    for f in files: json.load(open(f, encoding="utf-8"))

def test_legacy_cred_without_blockers_extra_still_gets_cbt_blocker():
    cred = {"missing": [], "advisory": ["DHA CBT (Prometric) exam still required before licence [RN-DXB-005]"], "rule_ids": ["RN-DXB-005"]}
    assert any("CBT" in b for b in logic.visa_estimate("Filipino", cred, DHA, "yes")["blockers"])



def test_instruction_quote_exempts_flag_defaults_on():
    c = cand(instruction_language_quote="taught in English at the university", education_country="Philippines")
    assert any("[RN-DXB-004]" in m for m in logic.credential_check(c, JOB, TEXT, DHA)["advisory"])
    assert any("[RN-US-004]" in m for m in logic.credential_check(c, JOB, TEXT, RULES["usa"])["missing"])