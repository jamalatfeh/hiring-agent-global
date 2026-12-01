"""Hand-written expectations for the German corridor (not snapshots). If one fails after a refactor, the behaviour changed.
Each row: overrides to the base candidate, then {bucket: [rule ids that must be in it]} and {bucket: [rule ids that must NOT be in it]}."""
import os, sys, pytest
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT)
import logic
G = logic.load_rules(os.path.join(ROOT, "corridors", "germany-rules.json"))
JOB = {"title": "ICU RN", "required_skills": [], "required_icu_years": 3, "sponsorship_offered": "yes"}
BASE = dict(name="T", nationality="Filipino", licence_body="PRC", licence_status="stated active", education="BSN", degree_level="bachelor",
            is_nursing_degree="yes", education_country="Philippines", total_years="5", icu_years="4", good_standing="not stated",
            target_language_cert="not stated", target_language_quote="not stated", instruction_language_quote="not stated",
            regulatory_exam="not stated", recognition_status="not_stated")
T = "Goethe B2 Goethe B1 Goethe A2 PRC licence taught in English"
B2 = dict(target_language_cert="Goethe B2", target_language_quote="Goethe B2")
B1 = dict(target_language_cert="Goethe B1", target_language_quote="Goethe B1")
A2 = dict(target_language_cert="Goethe A2", target_language_quote="Goethe A2")
CASES = [
 ("no german at all",            {}, {"missing": ["RN-DE-004"]}, {}),
 ("english test is not german",  dict(target_language_cert="IELTS 7.5", target_language_quote="IELTS 7.5"), {"missing": ["RN-DE-004"]}, {"needs_verification": ["RN-DE-004"]}),
 ("english-medium school",       dict(instruction_language_quote="taught in English"), {"missing": ["RN-DE-004"]}, {"advisory": ["RN-DE-004"]}),
 ("B2",                          B2, {"needs_verification": ["RN-DE-004"]}, {"missing": ["RN-DE-004"]}),
 ("B1 entry only",               B1, {"advisory": ["RN-DE-004"]}, {"missing": ["RN-DE-004"]}),
 ("A2 below entry",              A2, {"missing": ["RN-DE-004"]}, {"advisory": ["RN-DE-004"]}),
 ("full recognition",            dict(recognition_status="anerkennungsbescheid", **B2), {"needs_verification": ["RN-DE-005"]}, {"advisory": ["RN-DE-006"]}),
 ("partial recognition",         dict(recognition_status="defizitbescheid", **B2), {"advisory": ["RN-DE-005", "RN-DE-006"]}, {"missing": ["RN-DE-005"]}),
 ("partial, exam passed",        dict(recognition_status="defizitbescheid", regulatory_exam="passed the Kenntnispruefung", **B2), {"needs_verification": ["RN-DE-006"]}, {"advisory": ["RN-DE-006"]}),
 # Exam rule RN-DE-006 is deliberately NOT shown before a Defizitbescheid; the RN-DE-005 advisory text tells the recruiter an exam may follow.
 ("recognition unknown",         {}, {"advisory": ["RN-DE-005"]}, {"missing": ["RN-DE-005"], "advisory": ["RN-DE-006"]}),
 ("recognition not started",     dict(recognition_status="not_started"), {"advisory": ["RN-DE-005"]}, {"advisory": ["RN-DE-006"]}),
 ("zero experience is no penalty", dict(total_years="0"), {"advisory": ["RN-DE-003"]}, {"missing": ["RN-DE-003"]}),
 ("diploma only",                dict(degree_level="diploma"), {"needs_verification": ["RN-DE-002"]}, {"missing": ["RN-DE-002"]}),
 ("degree not nursing",          dict(is_nursing_degree="no"), {"missing": ["RN-DE-002"]}, {"met": ["RN-DE-002"]}),
 ("no registration stated",      dict(licence_status="not stated"), {"missing": ["RN-DE-001"]}, {}),
 ("good standing mentioned",     dict(good_standing="Certificate of good standing 2026"), {"needs_verification": ["RN-DE-007"]}, {"advisory": ["RN-DE-007"]}),
]
def has(cr, bucket, rid): return any(f"[{rid}]" in m for m in cr[bucket])

@pytest.mark.parametrize("label,ov,must,mustnot", CASES, ids=[c[0] for c in CASES])
def test_germany_case(label, ov, must, mustnot):
    cr = logic.credential_check(dict(BASE, **ov), JOB, T, G)
    for b, ids in must.items():
        for rid in ids: assert has(cr, b, rid), f"{label}: {rid} should be in {b}: {cr[b]}"
    for b, ids in mustnot.items():
        for rid in ids: assert not has(cr, b, rid), f"{label}: {rid} should NOT be in {b}"

ROUTES = [
 ("Filipino, full",    "Filipino", "anerkennungsbescheid", {"VISA-DE-001", "VISA-DE-003"}),
 ("Filipino, partial", "Filipino", "defizitbescheid",      {"VISA-DE-002", "VISA-DE-003"}),
 ("Indian, full",      "Indian",   "anerkennungsbescheid", {"VISA-DE-001"}),
 ("Indian, partial",   "Indian",   "defizitbescheid",      {"VISA-DE-002"}),
 ("Filipino, unknown", "Filipino", "not_stated",           {"VISA-DE-003"}),
 ("German national",   "German",   "anerkennungsbescheid", set()),   # no visa rule (free movement); the recognition rule still shows through the credential check
]
@pytest.mark.parametrize("label,nat,rec,expected", ROUTES, ids=[r[0] for r in ROUTES])
def test_germany_visa_routes_exact(label, nat, rec, expected):
    c = dict(BASE, nationality=nat, recognition_status=rec)
    v = logic.visa_estimate(nat, logic.credential_check(c, JOB, T, G), G, "yes", cand=c)
    assert set(v["rule_ids"]) == expected     # exact set: a new rule leaking in without a requires filter fails here


# ---- moved from test_corridors.py: one file per corridor ----
@pytest.mark.parametrize("rec,fragment", [("not_stated", "ask the candidate"), ("not_started", "knowledge exam")])
def test_germany_recognition_unknown_states_emit_specific_advisory(rec, fragment):
    cr = logic.credential_check(dict(BASE, recognition_status=rec), JOB, T, G)
    assert any("[RN-DE-005]" in m and fragment in m for m in cr["advisory"]), cr["advisory"]

def test_germany_exam_only_after_defizitbescheid_and_dmw_only_for_filipino():
    full = dict(BASE, recognition_status="anerkennungsbescheid"); part = dict(BASE, recognition_status="defizitbescheid")
    assert not has(logic.credential_check(full, JOB, T, G), "advisory", "RN-DE-006") and has(logic.credential_check(part, JOB, T, G), "advisory", "RN-DE-006")
    ind = dict(full, nationality="Indian")
    assert "VISA-DE-003" not in logic.visa_estimate("Indian", logic.credential_check(ind, JOB, T, G), G, "yes", cand=ind)["rule_ids"]

def gcred(**kw): return logic.credential_check(dict(BASE, **kw), JOB, T, G)

def test_germany_eu_national_needs_no_visa():
    cr = gcred()
    for nat in ("German", "Polish", "Romanian", "Swiss"):
        assert logic.visa_estimate(nat, cr, G, "yes")["sponsorship_required"].startswith("no"), nat
    assert logic.visa_estimate("Filipino", cr, G, "yes")["sponsorship_required"] == "yes"

def test_germany_visa_without_cand_shows_neither_path_and_a_blocker():
    v = logic.visa_estimate("Filipino", gcred(), G, "yes")          # legacy call, no cand=
    assert not ({"VISA-DE-001", "VISA-DE-002"} & set(v["rule_ids"]))
    assert any("until the recognition outcome is known" in b for b in v["blockers"])

def test_germany_unknown_recognition_shows_neither_path_and_a_blocker():
    c = dict(BASE); v = logic.visa_estimate("Filipino", logic.credential_check(c, JOB, T, G), G, "yes", cand=c)
    assert not ({"VISA-DE-001", "VISA-DE-002"} & set(v["rule_ids"]))
    assert any("until the recognition outcome is known" in b for b in v["blockers"])
    # and the credential half of the story: the recruiter is told to ask
    assert any("[RN-DE-005]" in m and "ask the candidate" in m for m in logic.credential_check(c, JOB, T, G)["advisory"])

def test_germany_legacy_visa_call_uses_the_nationality_string():
    # Legacy callers (no cand=) still pass nat, so the DMW rule follows nationality; recognition-dependent routes are hidden.
    assert "VISA-DE-003" in logic.visa_estimate("Filipino", gcred(), G, "yes")["rule_ids"]
    assert "VISA-DE-003" not in logic.visa_estimate("Indian", gcred(), G, "yes")["rule_ids"]
