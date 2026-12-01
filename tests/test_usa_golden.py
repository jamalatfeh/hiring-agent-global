"""Hand-written expectations for the US corridor. Row: label, overrides, buckets that must contain a rule, buckets that must not."""
import os, sys, pytest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT)
import logic
U = logic.load_rules(os.path.join(ROOT, "corridors", "usa-rules.json"))
JOB = {"title": "ICU RN", "required_skills": [], "required_icu_years": 3, "sponsorship_offered": "yes"}
BASE = dict(name="T", nationality="Filipino", licence_body="PRC", licence_status="stated active", education="BSN", degree_level="bachelor",
            is_nursing_degree="yes", education_country="Philippines", total_years="5", icu_years="4", good_standing="not stated",
            target_language_cert="not stated", target_language_quote="not stated", instruction_language_quote="not stated",
            regulatory_exam="not stated", recognition_status="not_stated")
T = "IELTS Academic 7.0 PRC licence taught in English NCLEX-RN passed"
IELTS = dict(target_language_cert="IELTS Academic 7.0", target_language_quote="IELTS Academic 7.0")
CASES = [
 ("Filipino, no test",                   {}, {"missing": ["RN-US-004"]}, {"advisory": ["RN-US-004"]}),
 ("Filipino, taught in English is NOT exempt", dict(instruction_language_quote="taught in English"), {"missing": ["RN-US-004"]}, {"advisory": ["RN-US-004"]}),
 ("Filipino, IELTS stated",              IELTS, {"needs_verification": ["RN-US-004"]}, {"missing": ["RN-US-004"]}),
 ("UK-educated, no test",                dict(education_country="United Kingdom"), {"advisory": ["RN-US-004"]}, {"missing": ["RN-US-004"]}),
 ("Canada-educated, no test",            dict(education_country="Canada"), {"advisory": ["RN-US-004"]}, {"missing": ["RN-US-004"]}),
 ("India-educated, no test",             dict(education_country="India"), {"missing": ["RN-US-004"]}, {"advisory": ["RN-US-004"]}),
 ("NCLEX not passed",                    {}, {"advisory": ["RN-US-005"]}, {"needs_verification": ["RN-US-005"]}),
 ("NCLEX passed",                        dict(regulatory_exam="passed NCLEX-RN"), {"needs_verification": ["RN-US-005"]}, {"advisory": ["RN-US-005"]}),
 ("zero experience is no penalty",       dict(total_years="0"), {"advisory": ["RN-US-003"]}, {"missing": ["RN-US-003"]}),
 ("screening certificate always a next step", {}, {"advisory": ["RN-US-007"]}, {}),
 ("diploma only",                        dict(degree_level="diploma"), {"needs_verification": ["RN-US-002"]}, {"missing": ["RN-US-002"]}),
 ("no registration stated",              dict(licence_status="not stated"), {"missing": ["RN-US-001"]}, {}),
]
def has(cr, b, rid): return any(f"[{rid}]" in m for m in cr[b])

@pytest.mark.parametrize("label,ov,must,mustnot", CASES, ids=[c[0] for c in CASES])
def test_usa_case(label, ov, must, mustnot):
    cr = logic.credential_check(dict(BASE, **ov), JOB, T, U)
    for b, ids in must.items():
        for rid in ids: assert has(cr, b, rid), f"{label}: {rid} should be in {b}: {cr[b]}"
    for b, ids in mustnot.items():
        for rid in ids: assert not has(cr, b, rid), f"{label}: {rid} should NOT be in {b}"

@pytest.mark.parametrize("nat,expected", [("Filipino", {"VISA-US-001"}), ("Indian", {"VISA-US-001"}), ("American", set()), ("not stated", {"VISA-US-001"})])
def test_usa_visa_routes_exact(nat, expected):
    c = dict(BASE, nationality=nat); v = logic.visa_estimate(nat, logic.credential_check(c, JOB, T, U), U, "yes", cand=c)
    assert set(v["rule_ids"]) == expected
    if nat == "American": assert v["sponsorship_required"].startswith("no")
    if nat == "not stated": assert v["sponsorship_required"].startswith("assumed yes")

def test_usa_never_invents_a_timeline():
    c = dict(BASE); v = logic.visa_estimate("Filipino", logic.credential_check(c, JOB, T, U), U, "yes", cand=c)
    assert "not estimated" in v["processing_estimate"] and any("NCLEX" in b for b in v["blockers"])
