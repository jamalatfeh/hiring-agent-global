"""UAE corridor eval: pairwise rank agreement vs samples/expected.json.
Needs samples/{job.txt, resume_*.txt, expected.json} and a live LLM key.
Run from anywhere: paths are resolved relative to this file."""
import json, glob, os, queue, threading, time
import app, logic

BASE = os.path.dirname(os.path.abspath(__file__))
S = lambda name: os.path.join(BASE, "samples", name)

TOTAL_RUNS = 2

exp = json.load(open(S("expected.json"), encoding="utf-8"))
resumes = [(os.path.basename(p), open(p, encoding="utf-8").read())
           for p in sorted(glob.glob(S("resume_*.txt")))]
if not resumes:
    raise SystemExit(f"No resumes found in {os.path.dirname(S(''))}. Need at least samples/resume_*.txt and samples/job.txt.")

runs = []
for i in range(TOTAL_RUNS):
    app.RUNS[f"e{i}"] = {"log": [], "lock": threading.Lock(), "t": time.time()}
    q = queue.Queue()
    t0 = time.time()
    app.pipeline(f"e{i}", open(S("job.txt"), encoding="utf-8").read(), resumes, "en", q)
    ev = None
    while (e := q.get()) is not None:
        if e["type"] == "result":
            ev = e
    if ev:
        runs.append((ev, time.time() - t0))
    else:
        errs = [e for e in app.RUNS[f"e{i}"]["log"] if e.get("status") == "failed"]
        print(f"Run e{i} failed: {errs[-1]['output'] if errs else 'no error entry in log'}")

ok = 0
tot = 0
orders = []

for ev, secs in runs:
    names = [c["cand"]["name"] for c in ev["candidates"]]
    orders.append(tuple(names))
    print(f"{secs:.0f}s  rank_mode={ev['rank_mode']}  order={names}")
    for a, b in exp["pairs"]:
        tot += 1
        if a in names and b in names:
            ok += names.index(a) < names.index(b)

if runs:
    flag = all([c["cand"]["name"] for c in ev["candidates"] if c["injection"]] == exp["injection_flagged"] for ev, _ in runs)
    print(f"\nPairwise agreement with expert expectations: {ok}/{tot} = {100*ok/tot:.0f}%")
    print(f"Injection detection correct in all runs: {flag}")
    print(f"Ranking identical across {len(runs)}/{TOTAL_RUNS} completed runs: {len(set(orders)) == 1}")
    print(f"Audit chain intact: {all(logic.verify_chain(app.RUNS[f'e{i}']['log']) for i in range(len(runs)))}")
    if len(runs) < TOTAL_RUNS:
        print(f"\nWARNING: only {len(runs)}/{TOTAL_RUNS} runs completed. The baseline is incomplete; re-run before saving it.")
else:
    print("No completed runs. Check the /screen path or the model key (see the log above).")