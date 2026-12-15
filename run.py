import argparse
import csv
import json
import math
import re
import statistics

# Credits whose narration has these words are not earnings.
NOT_INCOME_WORDS = [
    "REFUND", "REVERSAL", "RETURN", "CASHBACK", "CANCEL",
    "LOAN", "DISBURS", "INTEREST", "PROCEEDS", "FINSERV", "FINANCE",
    "CREDIT NOTE", "ADJUSTMENT",
    "SELF", "OWN ACCOUNT", "OWN SAVINGS", "TRANSFER", "XFER",
]
# Debits with these words look like loan instalments.
EMI_WORDS = ["EMI", "INSTAL", "REPAY", "NACH", "ECS", "ACH D"]

EMI_SHARE = 0.28          # max EMI as a share of stable income
THIN_MONTHS = 2           # 1-2 months of data counts as "thin"
THIN_HAIRCUT = 0.9        # be more careful when data is thin
LOWER_FACTOR = 0.7        # lower bound = stable income x this
LOWER_FACTOR_THIN = 0.6
RECUR_SHARE = 0.6         # a source must show up in this share of months
TYPICAL_MONTH = 0.4       # use the 40th-percentile month (a little below the middle)


def source_key(t):
    """Same payer / same wording -> same key (digits ignored)."""
    return re.sub(r"\d+", "#", t["narration"].upper()).strip()


def looks_like_income(t):
    if t["direction"] != "credit":
        return False
    text = t["narration"].upper()
    return not any(word in text for word in NOT_INCOME_WORDS)


def is_emi(t):
    if t["direction"] != "debit":
        return False
    text = t["narration"].upper()
    return any(word in text for word in EMI_WORDS)


def estimate(case):
    tx = case["transactions"]
    months = sorted({t["date"][:7] for t in tx})
    n = len(months)

    candidates = [t for t in tx if looks_like_income(t)]

    # Real income repeats: keep a source only if it shows up in most months.
    months_seen = {}
    for t in candidates:
        months_seen.setdefault(source_key(t), set()).add(t["date"][:7])
    need = max(1, math.ceil(RECUR_SHARE * n))

    income = {m: 0.0 for m in months}
    emi = {m: 0.0 for m in months}
    for t in candidates:
        if len(months_seen[source_key(t)]) >= need:
            income[t["date"][:7]] += t["amount"]
    for t in tx:
        if is_emi(t):
            emi[t["date"][:7]] += t["amount"]

    thin = n <= THIN_MONTHS
    vals = sorted(income.values())
    pos = TYPICAL_MONTH * (len(vals) - 1)
    low = int(pos)
    high = min(low + 1, len(vals) - 1)
    stable = vals[low] + (vals[high] - vals[low]) * (pos - low)
    if thin:
        stable *= THIN_HAIRCUT
    lower = stable * (LOWER_FACTOR_THIN if thin else LOWER_FACTOR)
    existing_emi = statistics.median(emi.values())
    max_emi = EMI_SHARE * stable
    return stable, lower, existing_emi, max_emi


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True)
    parser.add_argument("--output", required=True)
    args = parser.parse_args()

    with open(args.input, encoding="utf-8") as f:
        cases = [json.loads(line) for line in f if line.strip()]

    with open(args.output, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["case_id", "stable_monthly_income",
                         "income_lower_bound", "existing_emi", "max_emi"])
        for case in cases:
            stable, lower, existing_emi, max_emi = estimate(case)
            writer.writerow([case["case_id"], f"{stable:.2f}", f"{lower:.2f}",
                             f"{existing_emi:.2f}", f"{max_emi:.2f}"])


if __name__ == "__main__":
    main()