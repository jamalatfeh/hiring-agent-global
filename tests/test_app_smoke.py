"""End-to-end smoke test of app.py with a stubbed LLM (no network, no API key).  python -m pytest tests/test_app_smoke.py -q"""
import os, sys, json, types, queue, threading, time
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT)
# The stub replaces the `anthropic` package, so the app must use the Claude code path. If the shell has LLM=gemini
# (as when running eval.py against Gemini), the app would call the real Gemini API: slow, flaky and not a unit test.
os.environ["LLM"] = "claude"; os.environ.pop("BLEND_MODEL_SKILLS", None); os.environ.pop("RATE_SLEEP", None)

RESUME = ("Maria Santos\nRN, 6 years, ICU 4 years. Ventilator, CRRT, sepsis, central line, ABG, critical care, ACLS.\n"
          "BSN Nursing, University of Santo Tomas. PRC licence active. Goethe B2 certificate. Filipino citizen.\n") * 2

import pytest
OVERRIDE = {}

@pytest.fixture
def override():
    def set_(**kw): OVERRIDE.update(kw)
    yield set_
    OVERRIDE.clear()   # always cleaned, even if the test fails

def _reply(system, user):
    if "Extract the job fields" in system:
        return {"title": "ICU RN", "hospital": "Demo", "required_skills": ["ventilator"], "required_credentials": [], "required_icu_years": 3, "language": "English", "sponsorship_offered": "yes"}
    if "Extract the candidate fields" in system:
        return {"name": "Maria Santos", "nationality": "Filipino", "nationality_quote": "Filipino citizen", "country_of_residence": "not stated",
                "licence_body": "PRC", "licence_country": "Philippines", "licence_status": "stated active", "licence_quote": "PRC licence active",
                "target_language_cert": "Goethe B2", "target_language_quote": "Goethe B2 certificate", "instruction_language_quote": "not stated",
                "education": "BSN Nursing", "degree_level": "bachelor", "is_nursing_degree": "yes", "education_country": "Philippines",
                "total_years": "6", "icu_years": "4", "relocation": "not stated", "good_standing": "not stated", "regulatory_exam": "not stated",
                "recognition_status": "defizitbescheid", "skills": ["ventilator"], **OVERRIDE}
    if "Assess clinical skills" in system: return {"ranking": [{"id": "C1", "skills": 30, "explanation": "C1 has strong ICU skills."}]}
    return {"message": "Dear Maria, we invite you to continue the process. Please send your documents. [Recruiter name]"}

class _Msgs:
    def create(self, model, max_tokens, temperature, system, messages):
        return types.SimpleNamespace(content=[types.SimpleNamespace(text=json.dumps(_reply(system, messages[0]["content"])))])
sys.modules["anthropic"] = types.SimpleNamespace(Anthropic=lambda **k: types.SimpleNamespace(messages=_Msgs()))
import app, logic

def run(corridor):
    app.RUNS["t"] = {"log": [], "lock": threading.Lock(), "t": time.time()}; q = queue.Queue()
    app.pipeline("t", "ICU nurse needed", [("maria.txt", RESUME)], "en", q, corridor)
    ev = None
    while (e := q.get()) is not None:
        if e["type"] == "result": ev = e
        assert e["type"] != "error", e
    return ev

def test_every_corridor_runs_and_chain_is_intact():
    for cid in app.RULESETS:
        ev = run(cid); r = ev["candidates"][0]
        assert ev["corridor"]["id"] == cid and 0 <= r["score"] <= 100 and logic.verify_chain(app.RUNS["t"]["log"])
        assert r["unverified"] or cid == "uae"         # new corridors surface unverified rule ids
        assert ev["rank_mode"] == "rules score + AI explanation" and r["rank_mode"] == "rules + AI explanation"   # honest: the model wrote text, the score is rules-only

def test_germany_uses_extracted_recognition_and_language():
    r = run("germany")["candidates"][0]
    assert set(r["visa"]["rule_ids"]) == {"VISA-DE-002", "VISA-DE-003"}   # exact: nothing may leak in
    assert any("[RN-DE-004]" in m for m in r["cred"]["needs_verification"])

def test_http_corridors_and_guards():
    c = app.app.test_client()
    ids = {x["id"] for x in c.get("/corridors").get_json()}
    assert ids == set(app.RULESETS) and len(ids) == 8
    assert c.post("/screen", data={"corridor": "mars", "consent": "yes"}).status_code == 400
    r = c.post("/screen", data={"corridor": "germany"}); assert r.status_code == 400 and "GDPR" in r.get_json()["error"]

def test_ui_page_and_corridor_payload():
    c = app.app.test_client()
    html = c.get("/").get_data(as_text=True)
    assert 'id="corridor"' in html and "fd.append('corridor'" in html
    assert all("data_protection" in x for x in c.get("/corridors").get_json())


def test_b1_goes_to_advisory_through_the_whole_pipeline(override):
    override(target_language_cert="Goethe B1", target_language_quote="Goethe B2 certificate")   # quote exists in the resume; level is B1
    r = run("germany")["candidates"][0]
    assert any("[RN-DE-004]" in m and "entry pathway only" in m for m in r["cred"]["advisory"])

def test_blend_flag_uses_model_skills_and_says_so(monkeypatch):
    monkeypatch.setattr(app, "BLEND", True)      # restored automatically, whatever happens
    ev = run("uae")
    assert ev["rank_mode"] == "ai+rules" and ev["candidates"][0]["rank_mode"] == "ai+rules"

def test_blend_flag_with_model_failure_says_rules_only(monkeypatch):
    # BLEND on but the ranking call fails: the label must not claim the model contributed.
    monkeypatch.setattr(app, "BLEND", True)
    real = app.ask
    def flaky(system, user, model, mdl=None):
        if "Assess clinical skills" in system: raise RuntimeError("model down")
        return real(system, user, model, mdl)
    monkeypatch.setattr(app, "ask", flaky)
    ev = run("uae")
    assert ev["rank_mode"] == "rules only" and ev["candidates"][0]["rank_mode"] == "rules only"

def test_client_that_rejects_temperature_still_works(monkeypatch):
    # Seen on a real install: Messages.create() got an unexpected keyword argument 'temperature'
    calls = []
    class NoTemp:
        def create(self, model, max_tokens, system, messages):
            calls.append(1)
            return types.SimpleNamespace(content=[types.SimpleNamespace(text=json.dumps(_reply(system, messages[0]["content"])))])
    monkeypatch.setattr(app, "client", types.SimpleNamespace(messages=NoTemp()))
    ev = run("uae")
    assert ev["candidates"] and calls
