import json, collections

path = "../ps01-paycheque-finder/sample/cases.jsonl"
with open(path, encoding="utf-8") as f:
    cases = [json.loads(line) for line in f if line.strip()]

for c in cases:
    tx = c["transactions"]
    credits = [t for t in tx if t["direction"] == "credit"]
    debits = [t for t in tx if t["direction"] == "debit"]
    total_credit = sum(t["amount"] for t in credits)
    truth = c.get("truth", {})
    print("=" * 60)
    print(c["case_id"], "| months:", c["months_available"], "| transactions:", len(tx))
    print("total credits:", round(total_credit), "| per month:", round(total_credit / c["months_available"]))
    print("TRUTH income:", truth.get("true_monthly_income"), "| existing EMI:", truth.get("existing_emi"))
    print("credit narrations:")
    for text, n in collections.Counter(t["narration"][:45] for t in credits).most_common(8):
        print("   ", n, "x", text)
    print("debit narrations:")
    for text, n in collections.Counter(t["narration"][:45] for t in debits).most_common(5):
        print("   ", n, "x", text)