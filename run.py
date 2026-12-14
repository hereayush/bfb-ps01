import argparse
import csv
import json
import statistics

# Credits with these words are NOT income (refunds, loans, etc.)
NOT_INCOME_WORDS = ["REFUND", "REVERSAL", "RETURN", "CASHBACK",
                    "LOAN", "DISBURS", "INTEREST"]

EMI_SHARE = 0.28          # max EMI as a share of stable income
THIN_MONTHS = 2           # 1-2 months of data counts as "thin"
THIN_HAIRCUT = 0.9        # be more careful when data is thin
LOWER_FACTOR = 0.8        # lower bound = stable income x this
LOWER_FACTOR_THIN = 0.7


def is_income(t):
    if t["direction"] != "credit":
        return False
    text = t["narration"].upper()
    return not any(word in text for word in NOT_INCOME_WORDS)


def is_emi(t):
    return t["direction"] == "debit" and "EMI" in t["narration"].upper()


def estimate(case):
    tx = case["transactions"]
    months = sorted({t["date"][:7] for t in tx})
    income = {m: 0.0 for m in months}
    emi = {m: 0.0 for m in months}

    for t in tx:
        m = t["date"][:7]
        if is_income(t):
            income[m] += t["amount"]
        elif is_emi(t):
            emi[m] += t["amount"]

    thin = len(months) <= THIN_MONTHS
    stable = statistics.median(income.values())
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