#!/usr/bin/env python3
"""Deterministic evaluation of one already-extracted candidate. No network, no LLM.

The agent (Claude) reads the resume and fills the candidate JSON; this script applies the corridor rules.
  python evaluate_candidate.py --corridor germany --job job.json --cand cand.json --text resume.txt
Works from the project (rules in ../ and ../corridors) and from an exported skill (rules in ../references).
"""
import argparse, json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
for d in (HERE, os.path.dirname(HERE)):
    if os.path.exists(os.path.join(d, "logic.py")): sys.path.insert(0, d)
import logic

def rules_dir():
    for d in (os.path.join(os.path.dirname(HERE), "references"), os.path.dirname(HERE)):
        if os.path.isdir(d) and (any(f.endswith("-rules.json") for f in os.listdir(d)) or os.path.isdir(os.path.join(d, "corridors"))): return d
    raise SystemExit("rules files not found")

def evaluate(corridor, job, cand, text, cid="C1"):
    rules = logic.load_all(rules_dir())
    if corridor not in rules: raise SystemExit(f"unknown corridor {corridor!r}; available: {sorted(rules)}")
    r = rules[corridor]
    text = logic.sanitize(text)
    hit = logic.scan_injection(text)
    if hit: return {"id": cid, "stopped": True, "reason": f"instruction-like text found in resume: {hit!r}. Scoring stopped; send to a human."}
    text = logic.redact(text)
    res = logic.score_candidate(cand, job, text, r); res["id"] = cid
    v = logic.visa_estimate(cand.get("nationality", "not stated"), res["cred"], r, job.get("sponsorship_offered", "yes"), cand=cand)
    unv = [x["id"] for x in r["credential_rules"] + r["visa_rules"] if not x.get("last_verified")]
    return {"id": cid, "corridor": corridor, "score": res["score"], "breakdown": res["breakdown"],
            "met_flags": res["cred"].get("met", []), "missing": res["cred"]["missing"], "needs_verification": res["cred"]["needs_verification"],
            "advisory": res["cred"]["advisory"], "visa": v, "unverified_rule_ids": unv,
            "label": "Unverified - Confirm with regulator" if unv else "all rules verified",
            "blind_view": logic.blind_view(cand, res)}

if __name__ == "__main__":
    a = argparse.ArgumentParser()
    a.add_argument("--corridor", required=True); a.add_argument("--job", required=True); a.add_argument("--cand", required=True); a.add_argument("--text", required=True)
    a.add_argument("--id", default="C1")
    x = a.parse_args()
    ld = lambda p: json.load(open(p, encoding="utf-8"))
    print(json.dumps(evaluate(x.corridor, ld(x.job), ld(x.cand), open(x.text, encoding="utf-8").read(), x.id), indent=2, ensure_ascii=False))
