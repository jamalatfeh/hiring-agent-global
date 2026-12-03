"""Deterministic core of SummitATS. No LLM calls here, so every number is reproducible and testable.

v2: the engine is corridor-driven. Each destination (UAE, Saudi Arabia, Qatar, Germany, UK, Canada, Australia)
is a rules file. The engine reads each rule's `check_type` and `params`; nothing about a country is hard-coded here.
Legacy RN-DXB-* rules without a check_type still work (see LEGACY_CHECK_MAP), and every public function keeps its
old signature, so the existing DHA tests and eval.py run unchanged.
"""
import re, json, os, hashlib
from datetime import datetime
from urllib.parse import urlparse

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
    """Data minimisation: contact details never leave the server (PDPL / GDPR)."""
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


# ---------- rules: loading and validation (fail loudly at startup, never silently at score time) ----------
class RulesError(ValueError): pass

CHECK_TYPES = {"licence", "degree", "min_experience", "language", "good_standing", "regulatory_exam", "recognition", "advisory"}
# Fixed evaluation order = the order the DHA logic always used, so bucket order is unchanged for DHA.
CHECK_ORDER = ["degree", "min_experience", "language", "licence", "good_standing", "regulatory_exam", "recognition", "advisory"]
LEGACY_CHECK_MAP = {"RN-DXB-001": "licence", "RN-DXB-002": "degree", "RN-DXB-003": "min_experience",
                    "RN-DXB-004": "language", "RN-DXB-005": "regulatory_exam", "RN-DXB-006": "good_standing"}
CEFR = ["A1", "A2", "B1", "B2", "C1", "C2"]
REQUIRES_KEYS = {"recognition_status", "nationality_contains"}
RECOGNITION = {"not_started", "defizitbescheid", "anerkennungsbescheid", "not_stated"}

def check_type_of(rule):
    return rule.get("check_type") or LEGACY_CHECK_MAP.get(rule["id"])

def validate_rules(rules, name="rules"):
    """Raise RulesError listing every problem. Run on load and in CI."""
    errs = []
    def e(m): errs.append(f"{name}: {m}")
    for k in ("scoring", "skill_profiles", "nationality_groups", "credential_rules", "visa_rules"):
        if k not in rules: e(f"missing top-level key '{k}'")
    if errs: raise RulesError("\n".join(errs))
    if not isinstance(rules["skill_profiles"].get("icu"), list): e("skill_profiles.icu must be a list")
    ng = rules["nationality_groups"]
    modern = "corridor" in rules
    if modern:
        for k in ("id", "name", "region", "regulator_short", "target_language", "data_protection"):
            if not rules["corridor"].get(k): e(f"corridor.{k} is required")
        if not isinstance(rules["corridor"].get("uses_recognition_status", False), bool): e("corridor.uses_recognition_status must be true or false")
        # A visa rule that filters on recognition_status needs the extraction step to fill that field.
        # If the flag is false or missing, extraction returns "not_stated" for every candidate and the rule never fires.
        if any((r.get("params") or {}).get("requires", {}).get("recognition_status") for r in rules.get("visa_rules", [])):
            if not rules["corridor"].get("uses_recognition_status"):
                e("a visa rule requires recognition_status, so corridor.uses_recognition_status must be true")
        ex = ng.get("exempt_groups")
        if not isinstance(ex, list): e("nationality_groups.exempt_groups must be a list (it may be empty)")
        else:
            for g in ex:
                if g not in ng: e(f"exempt group '{g}' has no keyword list")
    seen = set()
    for kind in ("credential_rules", "visa_rules"):
        for r in rules[kind]:
            rid = r.get("id", "?")
            for k in ("id", "topic", "requirement", "regulator", "source_type", "source_url", "last_verified", "verified_by"):
                if k not in r: e(f"{rid}: missing '{k}'")
            if rid in seen: e(f"{rid}: duplicate id")
            seen.add(rid)
            if not RULEID.match(str(rid)): e(f"{rid}: id must look like XX-YY-123")
            p = r.get("params", {})
            if r.get("last_verified"):
                if not r.get("verified_by"): e(f"{rid}: verified rule needs verified_by")
                if r.get("source_type") != "official": e(f"{rid}: only an official source can be marked verified")
                if urlparse(str(r.get("source_url", ""))).path in ("", "/"): e(f"{rid}: verified rule needs the specific page, not a root domain")
                if r.get("todo"): e(f"{rid}: verified rule still has a todo")
            if kind == "credential_rules":
                ct = check_type_of(r)
                if ct not in CHECK_TYPES: e(f"{rid}: unknown or missing check_type {ct!r}")
                if ct == "min_experience" and not isinstance(p.get("min_years", 2 if rid in LEGACY_CHECK_MAP else None), (int, float)): e(f"{rid}: min_experience needs numeric params.min_years")
                if ct == "language":
                    tl = p.get("target_language", "English")
                    if p.get("exemption_policy", "heuristic") not in ("heuristic", "none"): e(f"{rid}: exemption_policy must be heuristic or none")
                    if not isinstance(p.get("instruction_quote_exempts", True), bool): e(f"{rid}: instruction_quote_exempts must be true or false")
                    if tl != "English":
                        if p.get("exemption_policy", "heuristic") != "none": e(f"{rid}: non-English corridors must set exemption_policy 'none' (English-medium education is not an exemption)")
                        if p.get("full_license_cefr") not in CEFR: e(f"{rid}: non-English corridor needs params.full_license_cefr (A1-C2)")
                        if p.get("entry_pathway_min_cefr") not in (None, *CEFR): e(f"{rid}: entry_pathway_min_cefr must be A1-C2")
                if ct == "advisory" and not p.get("msg"): e(f"{rid}: advisory rule needs params.msg")
            else:
                for key in ("licensing_weeks", "visa_weeks"):
                    if key in p:
                        v = p[key]
                        if not (isinstance(v, list) and len(v) == 2 and all(isinstance(x, (int, float)) for x in v) and v[0] <= v[1]):
                            e(f"{rid}: params.{key} must be [min, max] numbers")
                for k, v in (p.get("requires") or {}).items():
                    if k not in REQUIRES_KEYS: e(f"{rid}: unknown requires key '{k}'")
                    elif not isinstance(v, list) or not v: e(f"{rid}: requires.{k} must be a non-empty list")
    if errs: raise RulesError("\n".join(errs))
    return rules

def load_rules(path):
    """Load one rules file, merge shared defaults from the file named in "common" (same folder), validate."""
    with open(path, encoding="utf-8") as f: rules = json.load(f)
    if "common" in rules:
        with open(os.path.join(os.path.dirname(os.path.abspath(path)), rules["common"]), encoding="utf-8") as f: base = json.load(f)
        for k, v in base.items():
            rules.setdefault(k, v)
    return validate_rules(rules, os.path.basename(path))

def load_all(base_dir):
    """{corridor_id: rules}. The original dha-rules.json stays in the project root; new corridors live in corridors/."""
    # Works for the project layout (dha-rules.json in the root, others in corridors/) and for the flat skill export (references/).
    files = {os.path.abspath(p) for p in glob_json(base_dir) if p.endswith("-rules.json")}
    files |= {os.path.abspath(p) for p in glob_json(os.path.join(base_dir, "corridors")) if not p.endswith("common.json")}
    out = {}
    for p in sorted(files):
        r = load_rules(p); cid = r.get("corridor", {}).get("id", "uae")
        if cid in out: raise RulesError(f"duplicate corridor id {cid} in {p}")
        out[cid] = r
    return out

def glob_json(d):
    return [os.path.join(d, f) for f in sorted(os.listdir(d)) if f.endswith(".json")] if os.path.isdir(d) else []

def short_name(rules): return rules.get("corridor", {}).get("regulator_short", "DHA")


# ---------- credentials (rules → flags) ----------
def _g(x): return f"{x:g}"

def _cefr(text):
    m = re.findall(r"\b([ABC][12])\b", str(text).upper())
    return max(m, key=CEFR.index) if m else None

def credential_check(c, job, text, rules):
    short = short_name(rules)
    eng_countries = set(rules.get("english_medium_countries", {}).get("list", []))
    met, missing, verify, advisory, ids, notes, blockers = [], [], [], [], set(), [], []
    def add(bucket, msg, rid): bucket.append(f"{msg} [{rid}]"); ids.add(rid)
    g = lambda k: c.get(k) or "not stated"

    rules_by_type = {t: [] for t in CHECK_ORDER}
    for r in rules["credential_rules"]:
        rules_by_type[check_type_of(r)].append(r)

    for ctype in CHECK_ORDER:
        for r in rules_by_type[ctype]:
            rid, p = r["id"], r.get("params", {})

            if ctype == "degree":
                lvl, nurs = norm(g("degree_level")), norm(g("is_nursing_degree"))
                if lvl in ("bachelor", "master", "doctorate") and nurs == "yes": add(met, f"Nursing degree: {c.get('education', '')}", rid)
                elif lvl in ("bachelor", "master", "doctorate") and nurs == "no": add(missing, "Highest degree is not in nursing", rid)
                elif lvl == "diploma": add(verify, p.get("diploma_msg", f"Diploma only: {short} asks for BSN or equivalent, equivalence must be assessed"), rid)
                else: add(missing, "Nursing degree not stated", rid)

            elif ctype == "min_experience":
                total, icu = num(c.get("total_years")), num(c.get("icu_years"))
                exp = total if total is not None else icu
                mn = p.get("min_years", 2)
                hard = not p.get("advisory_only")          # advisory_only: below-minimum is a next step, not a penalty
                if exp is None: add(verify, "Clinical experience years not stated", rid)
                elif exp >= mn: add(met, f"Clinical experience {_g(exp)} yrs ({short} minimum {mn})", rid)
                elif hard: add(missing, f"Clinical experience {_g(exp)} yrs, below {short} minimum {mn}", rid)
                else: add(advisory, f"Clinical experience {_g(exp)} yrs: {p.get('msg', 'confirm the regulator or sponsor experience expectation')}", rid)

            elif ctype == "language":
                tl = p.get("target_language", "English"); pol = p.get("exemption_policy", "heuristic")
                legacy = tl == "English"   # old english_test fields may only satisfy an English requirement
                def pick(new, old_):   # canonical field wins unless it is empty or "not stated"; legacy alias only for English
                    return new if new and norm(new) != "not stated" else ((old_ if legacy else None) or new or "")
                cert = pick(c.get("target_language_cert"), c.get("english_test")) or "not stated"
                cq = pick(c.get("target_language_quote"), c.get("english_test_quote"))
                have = norm(cert) != "not stated" and quoted(cq, text)
                if tl == "English":
                    if have: add(verify, f"English test stated ({cert}): certificate to verify", rid)
                    elif pol == "heuristic" and p.get("instruction_quote_exempts", True) and quoted(c.get("instruction_language_quote", ""), text):
                        add(advisory, "English-medium instruction stated: obtain university letter, test may not be needed", rid)
                    elif pol == "heuristic" and norm(g("education_country")) in eng_countries:
                        add(advisory, f"Education in {c.get('education_country')} (often English-medium): confirm instruction language, test may not be needed", rid)
                    elif pol == "none" and quoted(c.get("instruction_language_quote", ""), text):
                        add(advisory, f"English-medium instruction stated: {short} grants exemptions only through its own route, confirm with the regulator", rid)
                    else: add(missing, "No English evidence (no test and no English-medium instruction stated)", rid)
                else:
                    full, entry = p["full_license_cefr"], p.get("entry_pathway_min_cefr")
                    if have:
                        lv = _cefr(cert)
                        if lv is None: add(verify, f"{tl} certificate stated ({cert}) but level not readable: confirm level", rid)
                        elif CEFR.index(lv) >= CEFR.index(full): add(verify, f"{tl} {lv} stated: certificate to verify", rid)
                        elif entry and CEFR.index(lv) >= CEFR.index(entry): add(advisory, f"{tl} {lv} stated: meets the entry pathway only, {full} needed for the licence", rid)
                        else: add(missing, f"{tl} {lv} stated: below the {entry or full} minimum", rid)
                    else: add(missing, f"No {tl} language evidence stated (needs {entry or full} to enter, {full} for the licence)", rid)

            elif ctype == "licence":
                if norm(g("licence_status")) != "not stated": add(verify, f"Nursing registration stated ({c.get('licence_body', '')}): primary source verification required", rid)
                else: add(missing, "Nursing registration not stated", rid)

            elif ctype == "good_standing":   # never on a resume, so absence is a next step, not a defect
                gs = norm(c.get("good_standing") or "")
                age = p.get("max_age_months", 6)
                if gs in ("", "not stated"): add(advisory, f"Request Good Standing Certificate (must be at most {age} months old)", rid)
                else: add(verify, f"Good Standing Certificate mentioned: confirm it is at most {age} months old", rid)

            elif ctype == "regulatory_exam":
                only = p.get("only_if_recognition")
                if only and norm(g("recognition_status")).replace(" ", "_") not in only: continue
                raw_exam = c.get("regulatory_exam") or c.get("dha_exam") or ""
                if re.search(r"pass|clear|success", norm(raw_exam)): add(verify, p.get("pass_msg", "DHA CBT exam pass stated: verify result"), rid)
                else:
                    add(advisory, p.get("todo_msg", "DHA CBT (Prometric) exam still required before licence"), rid)
                    blockers.append(p.get("blocker", "DHA CBT exam not yet passed"))

            elif ctype == "recognition":
                st = norm(g("recognition_status")).replace(" ", "_")
                st = st if st in RECOGNITION else "not_stated"
                auth = p.get("authority", "the state recognition authority")
                if st == "anerkennungsbescheid": add(verify, f"Full recognition decision stated: verify the document with {auth}", rid)
                elif st == "defizitbescheid":
                    add(advisory, f"Partial recognition stated: a compensation measure (adaptation course or knowledge exam) is still required", rid)
                    blockers.append("Recognition incomplete (compensation measure required)")
                elif st == "not_started":
                    add(advisory, f"Recognition not started: candidate must apply to {auth}; the decision may require an adaptation course or a knowledge exam", rid)
                    blockers.append("Recognition of qualification not started")
                else: add(advisory, "Recognition status not stated: ask the candidate", rid)

            elif ctype == "advisory":
                add(advisory, p["msg"], rid)

        if ctype == "min_experience":   # employer requirement, scored separately; never a regulator rule
            icu, req = num(c.get("icu_years")), job.get("required_icu_years") or 0
            if req:
                if icu is None: verify.append("ICU years not stated (employer requirement)")
                elif icu >= req: met.append(f"ICU experience {_g(icu)} yrs (employer requires {req}+)")
                else: notes.append(f"ICU experience is {_g(icu)} yrs, below the employer's {req}+ (employer requirement, not a {short} rule).")

    return {"met": met, "missing": missing, "needs_verification": verify, "advisory": advisory,
            "notes": " ".join(notes), "rule_ids": sorted(ids), "blockers_extra": blockers}


# ---------- visa (fully deterministic, from rules) ----------
def nationality_group(nat, rules):
    """Longest matching keyword wins; whole words only ('romanian' must not match 'oman')."""
    n = norm(nat)
    if n in ("", "not stated"): return "unknown"
    best = None
    for grp, kws in rules["nationality_groups"].items():
        if grp == "exempt_groups": continue
        for k in kws:
            if re.search(r"(?<![a-z])" + re.escape(k.lower()) + r"(?![a-z])", n) and (best is None or len(k) > best[0]): best = (len(k), grp)
    return best[1] if best else "other"

def _applies(rule, cand, nat):
    req = (rule.get("params") or {}).get("requires")
    if not req: return True
    if "recognition_status" in req and cand is None: return False   # cannot evaluate: never show two competing pathways
    if "recognition_status" in req and norm(cand.get("recognition_status") or "not stated").replace(" ", "_") not in req["recognition_status"]: return False
    if "nationality_contains" in req and not any(k in norm(nat) for k in req["nationality_contains"]): return False
    return True

def visa_estimate(nat, cred, rules, sponsorship_offered="yes", cand=None):
    short = short_name(rules)
    ng = rules["nationality_groups"]
    exempt = set(ng["exempt_groups"]) if "exempt_groups" in ng else ({"uae", "gcc"} if "corridor" not in rules else set())
    v_rules = rules["visa_rules"]
    time_rule = next((r for r in v_rules if "licensing_weeks" in r.get("params", {})), None)
    others = [r for r in v_rules if r is not time_rule and _applies(r, cand, nat)]
    lic = time_rule["params"]["licensing_weeks"] if time_rule else None
    vis = time_rule["params"].get("visa_weeks") if time_rule else None
    seq = (f"{lic[0]+vis[0]}-{lic[1]+vis[1]} weeks (licensing {lic[0]}-{lic[1]} + visa {vis[0]}-{vis[1]}, sequential)" if lic and vis
           else f"{lic[0]}-{lic[1]} weeks (licensing)" if lic else "not estimated for this corridor (no sourced timeline rule)")
    lic_only = f"{lic[0]}-{lic[1]} weeks ({short} licensing only)" if lic else "not estimated for this corridor (no sourced timeline rule)"
    g = nationality_group(nat, rules)
    ids = [time_rule["id"]] if time_rule else []
    st = norm((cand or {}).get("recognition_status") or "not stated").replace(" ", "_")
    route_pending = any((r.get("params") or {}).get("requires", {}).get("recognition_status") for r in v_rules) and (cand is None or st in ("not_stated", "not_started"))
    if g in exempt:
        ids_ex = ids
        if g == "uae": spons, est = "no (UAE national)", lic_only
        elif g == "gcc": spons, est = "no employment visa expected (GCC national); confirm with employer PRO", lic_only.replace("licensing only", "licensing")
        else: spons, est = f"no work visa expected ({g} national or free-movement rights); confirm with the employer", lic_only
        basis = "stated nationality"
    elif g != "unknown":   # any stated nationality outside the exempt groups needs sponsorship
        spons, basis, est = "yes", "stated nationality", seq; ids += [r["id"] for r in others]
    else:
        spons, basis = "assumed yes (nationality not stated)", "nationality not stated; nothing inferred from name or licence country"
        est = f"{lic[0]+vis[0]}-{lic[1]+vis[1]} weeks if sponsorship is needed" if (lic and vis) else seq; ids += [r["id"] for r in others]
    blockers = [re.sub(r"\s*\[[A-Z]+-[A-Z]+-\d+\]$", "", m) for m in cred["missing"]]
    if route_pending and g not in exempt: blockers.append("Visa route cannot be determined until the recognition outcome is known")
    extra = cred.get("blockers_extra")
    if extra is None:   # cred built by hand or by older code: fall back to the legacy scan
        if any("CBT" in a for a in cred["advisory"]): blockers.append("DHA CBT exam not yet passed")
    else: blockers += extra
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
    specialty = job.get("specialty") or "icu"
    profile = rules["skill_profiles"].get(specialty)
    if profile is None:   # fail loudly: a silent fallback to another profile is a scoring bug
        raise KeyError(f"No skill_profiles entry for specialty={specialty!r}; available: {list(rules['skill_profiles'])}")
    hit, cov = skill_coverage(text, job.get("required_skills", []), profile)
    det = round(w["skills"] * cov)
    sk = det if llm_skills is None else round((max(0, min(w["skills"], llm_skills)) + det) / 2)
    cs = max(0, w["credentials"] - w["missing_penalty"] * len(cred["missing"]) - w["verify_penalty"] * len(cred["needs_verification"]))
    icu, req = num(c.get("icu_years")), (job.get("required_icu_years") or 3)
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
OVERCLAIM = re.compile(r"\b(great|strong|perfect|ideal|excellent)\s+(fit|match|candidate)\b", re.I)
def check_draft(msg, next_steps=None, has_gaps=False):
    """Return a list of review warnings for a drafted outreach email.
    The next_steps heuristic is a cheap 'the model dropped a bullet' guard, not a guarantee.
    has_gaps: the candidate has a missing credential or a low score, so praise of fit is flagged."""
    warns = sorted({m.group(0).lower() for m in FORBIDDEN.finditer(msg)})
    if has_gaps and OVERCLAIM.search(msg):
        warns.append("overstates fit despite credential gaps or a low score")
    if next_steps and len(msg) < 50 * len(next_steps):
        warns.append("draft may be missing some next steps")
    return warns