import json, glob

files = sorted(glob.glob("corridors/*.json") + ["dha-rules.json"])
bad = 0
for p in files:
    try:
        json.load(open(p, encoding="utf-8"))
        print(f"OK    {p}")
    except json.JSONDecodeError as e:
        bad += 1
        print(f"FAIL  {p}: line {e.lineno} col {e.colno}: {e.msg}")

print(f"\n{len(files) - bad}/{len(files)} files parse")