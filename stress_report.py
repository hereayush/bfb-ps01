"""Per-scenario report using the repo's own run.estimate and the official scoring rules."""
import argparse, collections, importlib.util, json, sys
ap = argparse.ArgumentParser(); ap.add_argument("--repo", required=True); ap.add_argument("--cases", required=True)
a = ap.parse_args(); sys.path.insert(0, a.repo)
import run
cases = [json.loads(l) for l in open(a.cases, encoding="utf-8") if l.strip()]
S = collections.defaultdict(lambda: dict(n=0, over=0, under=0, uncov=0, emi=0, ids=[]))
for c in cases:
    st, lo, emi, mx = run.estimate(c); t = c["truth"]["true_monthly_income"]
    sc = c["truth"].get("scenario", c["case_id"].split("-")[1]); r = S[sc]; r["n"] += 1
    if mx > 0.4 * t: r["over"] += 1; r["ids"].append((c["case_id"], "OVER", round(st / t, 2)))
    if mx < 0.2 * t: r["under"] += 1; r["ids"].append((c["case_id"], "UNDER", round(st / t, 2)))
    if t < lo: r["uncov"] += 1
    if abs(emi - c["truth"]["existing_emi"]) > 1: r["emi"] += 1; r["ids"].append((c["case_id"], "EMI", round(emi), c["truth"]["existing_emi"]))
N = len(cases); O = sum(r["over"] for r in S.values()); U = sum(r["under"] for r in S.values())
print(f"{'scenario':24s} cases over under notcov emi_wrong")
for k, r in S.items(): print(f"{k:24s} {r['n']:5d} {r['over']:4d} {r['under']:5d} {r['uncov']:6d} {r['emi']:9d}")
print(f"TOTAL cases={N} over={O} under={U}  score~{max(0,100-300*O/N-100*U/N):.1f} (coverage/degradation not included)")
if "-v" in sys.argv: pass
for k, r in S.items():
    for i in r["ids"][:3]: print("  ", k, i)
