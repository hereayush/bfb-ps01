import json, re, collections

path = "../ps01-paycheque-finder/sample/cases.jsonl"
with open(path, encoding="utf-8") as f:
    cases = [json.loads(line) for line in f if line.strip()]

def pattern(t):
    return t["mode"] + " | " + re.sub(r"\d+", "#", t["narration"])[:50]

for c in cases:
    tx = c["transactions"]
    truth = c.get("truth", {})
    print("=" * 70)
    print(c["case_id"], "| months:", c["months_available"],
          "| TRUTH income:", truth.get("true_monthly_income"),
          "| TRUTH EMI:", truth.get("existing_emi"))

    for direction in ("credit", "debit"):
        groups = collections.defaultdict(list)
        for t in tx:
            if t["direction"] == direction:
                groups[pattern(t)].append(t["amount"])
        print(f"\n  {direction.upper()}S (count, total, min-max):")
        for key, amts in sorted(groups.items(), key=lambda kv: -sum(kv[1])):
            print(f"    {len(amts):3d}x  total {sum(amts):9.0f}  "
                  f"range {min(amts):.0f}-{max(amts):.0f}   {key}")

    months = sorted({t["date"][:7] for t in tx})
    print("\n  MONTH-BY-MONTH credits / debits:")
    for m in months:
        cr = sum(t["amount"] for t in tx if t["date"][:7] == m and t["direction"] == "credit")
        db = sum(t["amount"] for t in tx if t["date"][:7] == m and t["direction"] == "debit")
        print(f"    {m}  credits {cr:9.0f}   debits {db:9.0f}")