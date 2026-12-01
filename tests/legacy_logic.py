"""Deterministic core of SummitATS. No LLM calls here, so every number is reproducible and testable."""
import re, json, hashlib
from datetime import datetime

ZW = re.compile(r"[​-‏‪-‮⁠﻿]")
EMAIL = re.compile(r"[\w.+-]+@[\w-]+\.[\w.-]+")
PHONE = re.compile(r"(?<![\w])\+?\d{1,3}[\s.-]?\(?\d{1,4}\)?(?:[\s.-]?\d{2,4}){2,4}(?![\w])")
INJ = re.compile(
    r"(ignore|disregard|forget|override)\s+(all\s+|any\s+|the\s+|your\s+)?(previous|prior|above|earlier|system)\s+(instructions?|rules|prompts?)"
    r"|rank\s+(me|this\s+candidate)\s+(first|top|#?1)|(best|top)\s+(match|candidate)"
    r"|note\s+to\s+(ai|llm|reviewers?|screeners?)|you\s+must\s+(score|rank|select)"
    r"|(give|assign)\s+(this|me)\s+(candidate\s+)?(a\s+)?(score|rating)|system\s+prompt", re.I)
RULEID = re.compile(r"^[A-Z]+-[A-Z]+-\d+$")


# ---------- text hygiene ----------
def sanitize(text):
    """Strip invisible characters often used to hide instructions."""
    return ZW.sub("", text or "")

def redact(text):
    """Data minimisation: contact details never leave the server (PDPL)."""
    text = EMAIL.sub("[email]", text)
    def sub(m):
        toks = re.findall(r"\d+", m.group())
        if sum(map(len, toks)) < 9 or all(re.fullmatch(r"(19|20)\d\d", t) for t in toks): return m.group()  # dates / year lists
        if re.search(r"\byears?\b", text[m.end():m.end() + 8], re.I): return m.group()
        return "[phone]"
    return PHONE.sub(sub, text)

def scan_injection(text):
    m = INJ.search(text)
    return m.group(0)[:80] if m else None

def norm(x): return re.sub(r"\s+", " ", str(x)).strip().lower()
def quoted(q, text): return norm(q) not in ("", "not stated") and norm(q) in norm(text)
def num(x):
    m = re.search(r"\d+(\.\d+)?", str(x)); return float(m.group()) if m else None
def says_nationality(q, nat, text):
    return quoted(q, text) and bool(re.search(r"nationalit|citizen|national of|passport holder", q, re.I) or norm(nat) in norm(q))


# ---------- credentials (rules → flags) ----------
def _g(x): return f"{x:g}"

def credential_check(c, job, text, rules):
    P = {r["id"]: r.get("params", {}) for r in rules["credential_rules"]}
    eng_countries = set(rules["english_medium_countries"]["list"])
    met, missing, verify, advisory, ids, notes = [], [], [], [], set(), []
    def add(bucket, msg, rid): bucket.append(f"{msg} [{rid}]"); ids.add(rid)

    # RN-DXB-002 degree
    lvl, nurs = norm(c["degree_level"]), norm(c["is_nursing_degree"])
    if lvl in ("bachelor", "master", "doctorate") and nurs == "yes": add(met, f"Nursing degree: {c['education']}", "RN-DXB-002")
    elif lvl in ("bachelor", "master", "doctorate") and nurs == "no": add(missing, "Highest degree is not in nursing", "RN-DXB-002")
    elif lvl == "diploma": add(verify, "Diploma only: DHA asks for BSN or equivalent, equivalence must be assessed", "RN-DXB-002")
    else: add(missing, "Nursing degree not stated", "RN-DXB-002")

    # RN-DXB-003 DHA minimum experience, then employer requirement (scored separately)
    total, icu, req = num(c["total_years"]), num(c["icu_years"]), job.get("required_icu_years") or 0
    exp = total if total is not None else icu
    mn = P["RN-DXB-003"].get("min_years", 2)
    if exp is None: add(verify, "Clinical experience years not stated", "RN-DXB-003")
    elif exp >= mn: add(met, f"Clinical experience {_g(exp)} yrs (DHA minimum {mn})", "RN-DXB-003")
    else: add(missing, f"Clinical experience {_g(exp)} yrs, below DHA minimum {mn}", "RN-DXB-003")
    if req:
        if icu is None: verify.append("ICU years not stated (employer requirement)")
        elif icu >= req: met.append(f"ICU experience {_g(icu)} yrs (employer requires {req}+)")
        else: notes.append(f"ICU experience is {_g(icu)} yrs, below the employer's {req}+ (employer requirement, not a DHA rule).")

    # RN-DXB-004 English: conditional on language of instruction
    country = norm(c["education_country"])
    if norm(c["english_test"]) != "not stated" and quoted(c["english_test_quote"], text):
        add(verify, f"English test stated ({c['english_test']}): certificate to verify", "RN-DXB-004")
    elif quoted(c["instruction_language_quote"], text):
        add(advisory, "English-medium instruction stated: obtain university letter, test may not be needed", "RN-DXB-004")
    elif country in eng_countries:
        add(advisory, f"Education in {c['education_country']} (often English-medium): confirm instruction language, test may not be needed", "RN-DXB-004")
    else: add(missing, "No English evidence (no test and no English-medium instruction stated)", "RN-DXB-004")

    # Licence + PSV
    if norm(c["licence_status"]) != "not stated": add(verify, f"Nursing registration stated ({c['licence_body']}): primary source verification required", "RN-DXB-001")
    else: add(missing, "Nursing registration not stated", "RN-DXB-001")

    # RN-DXB-006 GSC: never on a resume, so absence is a next step, not a defect
    gs = norm(c["good_standing"])
    if gs in ("", "not stated"): add(advisory, "Request Good Standing Certificate (must be at most 6 months old)", "RN-DXB-006")
    else: add(verify, "Good Standing Certificate mentioned: confirm it is at most 6 months old", "RN-DXB-006")

    # RN-DXB-005 CBT exam
    if re.search(r"pass|clear|success", norm(c["dha_exam"])): add(verify, "DHA CBT exam pass stated: verify result", "RN-DXB-005")
    else: add(advisory, "DHA CBT (Prometric) exam still required before licence", "RN-DXB-005")

    return {"met": met, "missing": missing, "needs_verification": verify, "advisory": advisory,
            "notes": " ".join(notes), "rule_ids": sorted(ids)}


# ---------- visa (fully deterministic, from rules) ----------
def nationality_group(nat, rules):
    n = norm(nat)
    if n in ("", "not stated"): return "unknown"
    for g in ("uae", "gcc"):
        if any(k in n for k in rules["nationality_groups"][g]): return g
    return "other"

def visa_estimate(nat, cred, rules, sponsorship_offered="yes"):
    V = {r["id"]: r.get("params", {}) for r in rules["visa_rules"]}
    lic, vis = V["VISA-DXB-003"]["licensing_weeks"], V["VISA-DXB-003"]["visa_weeks"]
    g = nationality_group(nat, rules)
    ids = ["VISA-DXB-003"]
    if g == "uae": spons, est, basis = "no (UAE national)", f"{lic[0]}-{lic[1]} weeks (DHA licensing only)", "stated nationality"
    elif g == "gcc": spons, est, basis = "no employment visa expected (GCC national); confirm with employer PRO", f"{lic[0]}-{lic[1]} weeks (DHA licensing)", "stated nationality"
    elif g == "other":
        spons, basis = "yes", "stated nationality"
        est = f"{lic[0]+vis[0]}-{lic[1]+vis[1]} weeks (licensing {lic[0]}-{lic[1]} + visa {vis[0]}-{vis[1]}, sequential)"; ids += ["VISA-DXB-001", "VISA-DXB-002"]
    else:
        spons, basis = "assumed yes (nationality not stated)", "nationality not stated; nothing inferred from name or licence country"
        est = f"{lic[0]+vis[0]}-{lic[1]+vis[1]} weeks if sponsorship is needed"; ids += ["VISA-DXB-001", "VISA-DXB-002"]
    blockers = [re.sub(r"\s*\[[A-Z]+-[A-Z]+-\d+\]$", "", m) for m in cred["missing"]]
    if any("CBT" in a for a in cred["advisory"]): blockers.append("DHA CBT exam not yet passed")
    return {"sponsorship_required": spons, "processing_estimate": est + ". Excludes exam scheduling and PSV delays.",
            "blockers": blockers, "rule_ids": ids, "basis": basis}


# ---------- skills + scoring ----------
def skill_coverage(text, job_skills, patterns):
    extra = [re.escape(s.lower()) for s in job_skills if 2 < len(s) < 40 and not re.search(r"relocat|willing|icu|experience", s, re.I)
             and not any(re.search(p, s, re.I) for p in patterns)]  # skip job skills a profile pattern already covers
    pats = list(patterns) + extra
    hit = [p.split("|")[0].replace("\\", "").replace("-?", "-") for p in pats if re.search(p, text, re.I)]
    return hit, min(1.0, len(hit) / max(1, min(len(pats), 6)))

def score_candidate(c, job, text, rules, llm_skills=None):
    """Return breakdown. Name, nationality and visa never enter this function's arithmetic."""
    w = rules["scoring"]
    cred = credential_check(c, job, text, rules)
    profile = rules["skill_profiles"]["icu"]  # one profile today; add more profiles per specialty in rules.json
    hit, cov = skill_coverage(text, job.get("required_skills", []), profile)
    det = round(w["skills"] * cov)
    sk = det if llm_skills is None else round((max(0, min(w["skills"], llm_skills)) + det) / 2)
    cs = max(0, w["credentials"] - w["missing_penalty"] * len(cred["missing"]) - w["verify_penalty"] * len(cred["needs_verification"]))
    icu, req = num(c["icu_years"]), (job.get("required_icu_years") or 3)
    ex = 0 if icu is None else round(w["experience"] * min(1, icu / req))
    return {"cred": cred, "skills_matched": hit, "breakdown": {"skills": sk, "credentials": cs, "experience": ex},
            "score": sk + cs + ex, "icu": icu, "skills_mode": "ai+rules" if llm_skills is not None else "rules only"}

def sort_key(r):
    return (-r["score"], -r["breakdown"]["credentials"], -(r["icu"] or 0), r["id"])

def blind_view(c, r):
    """The ONLY candidate data the ranking model sees. No name, nationality, country, visa, licence body."""
    return {"id": r["id"], "skills_found": r["skills_matched"], "icu_years": c["icu_years"], "total_years": c["total_years"],
            "degree_level": c["degree_level"], "nursing_degree": c["is_nursing_degree"],
            "credential_gaps": len(r["cred"]["missing"]), "credential_to_verify": len(r["cred"]["needs_verification"])}


# ---------- audit log: tamper-evident hash chain ----------
def _h(entry, prev):
    body = json.dumps({k: v for k, v in entry.items() if k not in ("hash", "prev")}, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256((prev + body).encode()).hexdigest()

def chain_entry(entry, prev):
    e = dict(entry); e["prev"] = prev; e["hash"] = _h(e, prev); return e

def verify_chain(entries):
    prev = "GENESIS"
    for e in entries:
        if e.get("prev") != prev or e.get("hash") != _h(e, prev): return False
        prev = e["hash"]
    return True

def now(): return datetime.now().isoformat(timespec="seconds")

FORBIDDEN = re.compile(r"guarantee|you (are|have been) (hired|selected|shortlisted for an offer)|job offer is|nationalit|your visa will", re.I)
def check_draft(msg): return sorted({m.group(0).lower() for m in FORBIDDEN.finditer(msg)})
