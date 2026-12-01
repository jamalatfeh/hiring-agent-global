import json, glob, os, queue, threading, time
import app, logic

exp = json.load(open("samples/expected.json"))
resumes = [(os.path.basename(p), open(p, encoding="utf-8").read()) for p in sorted(glob.glob("samples/resume_*.txt"))]
runs = []

for i in range(3):
    app.RUNS[f"e{i}"] = {"log": [], "lock": threading.Lock(), "t": time.time()}
    q = queue.Queue()
    t0 = time.time()
    app.pipeline(f"e{i}", open("samples/job.txt").read(), resumes, "en", q)
    ev = None
    while (e := q.get()) is not None:
        if e["type"] == "result": 
            ev = e
    if ev:
        runs.append((ev, time.time() - t0))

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
    print(f"Ranking identical across {len(runs)} runs: {len(set(orders)) == 1}")
    print(f"Audit chain intact: {all(logic.verify_chain(app.RUNS[f'e{i}']['log']) for i in range(len(runs)))}")