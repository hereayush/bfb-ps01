"""Second held-out stress suite for PS-01: cases the first suites missed.

Written after auditing run.py's recurrence, EMI-grouping and keyword logic.
Each scenario was first probed against the estimator (most failed), then the
estimator was fixed; this file keeps them as durable regression coverage.

Usage: python stress_cases2.py --repo . --out stress2.jsonl [--seed 11] [--per 4]
Report: python stress_report.py --repo . --cases stress2.jsonl
"""
import argparse, calendar, json, random, sys

ap = argparse.ArgumentParser()
ap.add_argument("--repo", required=True)
ap.add_argument("--out", required=True)
ap.add_argument("--seed", type=int, default=11)
ap.add_argument("--per", type=int, default=4)
args = ap.parse_args()
sys.path.insert(0, args.repo)
import generate_cases as g

rng = random.Random(args.seed)


def months_for(n):
    start = rng.randint(0, 5)
    return [(2026 + (start + i) // 12, (start + i) % 12 + 1) for i in range(n)]


def day(y, m):
    return rng.randint(1, calendar.monthrange(y, m)[1])


def base_noise(months, income):
    """Rent + small spending debits, mirroring generate_cases without income."""
    txs = []
    for y, m in months:
        txs.append(g.tx(y, m, rng.randint(1, 5), round(income * 0.2, -2),
                        "debit", "UPI", "UPI/HOUSE RENT/landlord@okaxis"))
        for _ in range(rng.randint(8, 14)):
            label, lo, hi = rng.choice(g.NOISE)
            txs.append(g.tx(y, m, day(y, m), rng.uniform(lo, hi), "debit", "UPI",
                            f"UPI/{label}/{rng.randint(100000, 999999)}"))
    return txs


def salary_txs(months, income, employer_of):
    return [g.tx(y, m, rng.randint(1, 5), round(income, -2), "credit", "NEFT",
                 f"NEFT/{employer_of(i)}/SALARY")
            for i, (y, m) in enumerate(months)]


# ---- scenarios: return (txs, truth_emi) -------------------------------------

def sc_employer_switch(months, income):
    half = len(months) // 2
    txs = salary_txs(months, income,
                     lambda i: "ALPHA STAFFING" if i < half else "BETA LOGISTICS")
    return txs, 0


def sc_platform_switch(months, income):
    half = len(months) // 2
    txs = []
    for i, (y, m) in enumerate(months):
        plat = "FOOD DELIVERY PAYOUT" if i < half else "RIDE PARTNER PAYOUT"
        for w, amt in enumerate(g.split(rng, income, 4), start=1):
            txs.append(g.tx(y, m, min(7 * w, 28), amt, "credit", "IMPS",
                            f"IMPS/{plat}/WEEK{w}"))
    return txs, 0


def sc_new_loan_apps(months, income):
    txs = salary_txs(months, income, lambda i: "CITY LOGISTICS")
    for y, m in months:
        for app in ("SMARTCOIN", "DHANI", "RUPEEK"):
            narr = f"UPI/{app}/credit"
            txs.append(g.tx(y, m, day(y, m), rng.randrange(5000, 15001, 1000),
                            "credit", "UPI", narr))
    return txs, 0


def sc_early_salary_app_name(months, income):
    txs = salary_txs(months, income, lambda i: "CITY LOGISTICS")
    for y, m in months:
        txs.append(g.tx(y, m, day(y, m), rng.randrange(4000, 12001, 500),
                        "credit", "IMPS", "IMPS/EARLY SALARY APP/credit"))
    return txs, 0


def sc_wage_finance_employer(months, income):
    txs = [g.tx(y, m, rng.randint(1, 5), round(income, -2), "credit", "NEFT",
                "NEFT/APEX FINANCE SOLUTIONS/WAGE") for y, m in months]
    return txs, 0


def sc_supplier_passthrough(months, income):
    txs = salary_txs(months, income, lambda i: "CITY LOGISTICS")
    for y, m in months:
        txs.append(g.tx(y, m, day(y, m), round(income * 0.6, -2), "credit", "NEFT",
                        "NEFT/DISTRIBUTOR/stock payment"))
    return txs, 0


def sc_insurance_claim_thin(months, income):
    # Single month: a large odd-amount insurance claim must not become income.
    y, m = months[0]
    txs = salary_txs(months[:1], income, lambda i: "CITY LOGISTICS")
    txs.append(g.tx(y, m, day(y, m), 45750, "credit", "NEFT",
                    "NEFT/STAR HEALTH/INSURANCE CLAIM"))
    return txs, 0


def sc_emi_auto_debit(months, income):
    emi = max(500, round(income * rng.uniform(0.08, 0.25), -2))
    narr = rng.choice(["AUTO DEBIT/ABC LENDING/monthly debit",
                       "STANDING INSTRUCTION/XYZ LENDING/installment"])
    txs = salary_txs(months, income, lambda i: "CITY LOGISTICS")
    txs += [g.tx(y, m, rng.randint(5, 10), emi, "debit", "OTHER", narr)
            for y, m in months]
    return txs, emi


def sc_two_loans_one_closed(months, income):
    keep = max(500, round(income * rng.uniform(0.08, 0.15), -2))
    closed = max(500, round(income * rng.uniform(0.15, 0.25), -2))
    txs = salary_txs(months, income, lambda i: "CITY LOGISTICS")
    txs += [g.tx(y, m, rng.randint(5, 10), keep, "debit", "OTHER",
                 "ACH D- RURAL FINSERV-EMI-101") for y, m in months]
    txs += [g.tx(y, m, rng.randint(5, 10), closed, "debit", "OTHER",
                 "ACH D- RURAL FINSERV-EMI-102") for y, m in months[: len(months) // 2]]
    return txs, keep


def sc_control(months, income):
    return salary_txs(months, income, lambda i: "CITY LOGISTICS"), 0


SCENARIOS = {
    "employer_switch": (sc_employer_switch, [6]),
    "platform_switch": (sc_platform_switch, [6]),
    "new_loan_apps": (sc_new_loan_apps, [2, 3, 4, 6]),
    "early_salary_app_name": (sc_early_salary_app_name, [2, 3, 4, 6]),
    "wage_finance_employer": (sc_wage_finance_employer, [2, 3, 4, 6]),
    "supplier_passthrough": (sc_supplier_passthrough, [2, 3, 4, 6]),
    "insurance_claim_thin": (sc_insurance_claim_thin, [1]),
    "emi_auto_debit": (sc_emi_auto_debit, [2, 3, 4, 6]),
    "two_loans_one_closed": (sc_two_loans_one_closed, [4, 6]),
    "control2": (sc_control, [1, 2, 3, 4, 5, 6]),
}

cases, idx = [], 0
for sname, (fn, ns) in SCENARIOS.items():
    for _ in range(args.per):
        n = rng.choice(ns)
        months = months_for(n)
        income = round(rng.uniform(9000, 32000), -2)
        txs, truth_emi = fn(months, income)
        txs += base_noise(months, income)
        txs.sort(key=lambda t: t["date"])
        credits = sum(t["amount"] for t in txs if t["direction"] == "credit")
        if income * n > 1.5 * credits:
            continue
        cases.append({"case_id": f"Y-{sname}-{idx:03d}", "months_available": n,
                      "transactions": txs,
                      "truth": {"true_monthly_income": int(income),
                                "existing_emi": int(truth_emi), "scenario": sname}})
        idx += 1

with open(args.out, "w", encoding="utf-8") as f:
    for c in cases:
        f.write(json.dumps(c) + "\n")
print(f"wrote {len(cases)} cases to {args.out}")
