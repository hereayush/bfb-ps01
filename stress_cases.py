"""Held-out adversarial cases for PS-01, written independently of generate_cases.py.
Usage: python stress_cases.py --repo <dir with generate_cases.py> --out stress.jsonl [--seed 7] [--per 4]
Each case has truth.scenario so failures can be grouped."""
import argparse, json, random, sys, os

ap = argparse.ArgumentParser()
ap.add_argument("--repo", required=True)
ap.add_argument("--out", required=True)
ap.add_argument("--seed", type=int, default=7)
ap.add_argument("--per", type=int, default=4, help="cases per scenario x persona")
args = ap.parse_args()
sys.path.insert(0, args.repo)
import generate_cases as g

KINDS = g.KINDS
rng = random.Random(args.seed)

def months_for(n):
    start = rng.randint(0, 5)
    return [(2026 + (start + i) // 12, (start + i) % 12 + 1) for i in range(n)]

def day(y, m):
    import calendar
    return rng.randint(1, calendar.monthrange(y, m)[1])

# ---- scenario injectors: return (extra_txs, truth_emi_override or None, renamer or None)
def sc_salary_advance(months, **k):
    out = []
    for y, m in months:
        narr = rng.choice(["UPI/EARLYSALARY/salary advance", "IMPS/FLEXSALARY/salary advance", "UPI/SALARY ADVANCE APP/advance"])
        out.append(g.tx(y, m, day(y, m), rng.randrange(4000, 12001, 500), "credit", narr.split("/")[0], narr))
    return out, None, None

def sc_loan_app_nokeyword(months, **k):
    out = []
    for y, m in months:
        if rng.random() < 0.7 or len(months) == 1:
            narr = rng.choice(["UPI/KREDITBEE/credit", "IMPS/STASHFIN/credit", "UPI/NAVI/credit",
                               "NEFT/MONEYVIEW/credit", "UPI/PAYSENSE/credit", "IMPS/CASHE/credit"])
            out.append(g.tx(y, m, day(y, m), rng.randrange(5000, 20001, 1000), "credit", narr.split("/")[0], narr))
    return out, None, None

def sc_emi_substring(months, income, **k):
    emi = max(500, round(income * rng.uniform(0.08, 0.28), -2))
    narr = rng.choice(["NACH DR/LIC HOUSING FINANCE EMI", "ACH D- PUBLIC SECTOR FINANCE-EMI",
                       "ECS/PARENT CAPITAL/INSTALMENT", "NACH DR CURRENT FINANCE LOAN REPAY",
                       "ACH D- WATERFRONT MICRO CREDIT-EMI", "NACH DR GYMKHANA CO-OP LOAN REPAY"])
    out = [g.tx(y, m, rng.randint(5, 10), emi, "debit", "OTHER", narr) for y, m in months]
    return out, emi, None

def sc_customer_trap_names(months, **k):
    names = ["SELFIE STUDIO", "RETURN GIFT CORNER", "NAVIN K", "SALMA LOANWALA", "DISHA HELPLINE", "TRANSFERWISE CAFE"]
    def renamer(t):
        n = t["narration"]
        if t["direction"] == "credit" and t["mode"] == "UPI" and (n.endswith("/merchant") or n.endswith("/stitching") or n.endswith("/tuition fee")):
            parts = n.split("/")
            if rng.random() < 0.5:
                parts[1] = rng.choice(names)
                t["narration"] = "/".join(parts)
    return [], None, renamer

def sc_emi_ended(months, income, **k):
    if len(months) < 4:
        return [], None, None
    emi = max(500, round(income * rng.uniform(0.08, 0.25), -2))
    narr = "ACH D- RURAL FINSERV-EMI-009"
    keep = len(months) - 2
    out = [g.tx(y, m, rng.randint(5, 10), emi, "debit", "OTHER", narr) for y, m in months[:keep]]
    return out, 0, None

def sc_round_unknown_1month(months, **k):
    out = []
    for y, m in months[:1]:
        narr = rng.choice(["IMPS/SMALL BUSINESS CAPITAL/9000", "NEFT/QUICK CASH/credit", "UPI/9876543210@YBL/credit"])
        out.append(g.tx(y, m, day(y, m), rng.choice([8000, 10000, 12000, 15000]), "credit", narr.split("/")[0], narr))
    return out, None, None

def sc_family_support(months, **k):
    out = []
    for y, m in months:
        narr = rng.choice(["UPI/RAMESH YADAV/monthly support", "NEFT/SUNITA DEVI/pocket money", "UPI/FATHER/allowance"])
        out.append(g.tx(y, m, day(y, m), rng.randrange(3000, 9001, 500), "credit", narr.split("/")[0], narr))
    return out, None, None

def sc_plain(months, **k):          # control: no trap
    return [], None, None

SCENARIOS = {
    "salary_advance_app": (sc_salary_advance, [2, 3, 4, 5, 6]),
    "loan_app_no_keyword": (sc_loan_app_nokeyword, [1, 2, 3, 4, 6]),
    "emi_name_substring": (sc_emi_substring, [2, 3, 4, 6]),
    "customer_trap_names": (sc_customer_trap_names, [2, 3, 4, 6]),
    "emi_already_closed": (sc_emi_ended, [4, 5, 6]),
    "round_unknown_1month": (sc_round_unknown_1month, [1]),
    "family_support": (sc_family_support, [2, 3, 4, 6]),
    "control": (sc_plain, [1, 2, 3, 4, 5, 6]),
}

cases, idx = [], 0
for sname, (fn, ns) in SCENARIOS.items():
    for kind in KINDS:
        for _ in range(args.per):
            n = rng.choice(ns)
            months = months_for(n)
            income = round(rng.uniform(15000, 40000) if kind == "shop" else rng.uniform(8000, 32000), -2)
            style = rng.choice(g.PLATFORMS) if kind == "rider" else rng.choice(g.EMPLOYERS)
            txs = []
            for (y, m) in months:
                txs += g.income_credits(rng, kind, income, y, m, style, False)
                if kind == "shop":      # drop vcd's supplier-return credit so truth stays clean
                    txs = [t for t in txs if "REFUND" not in t["narration"] and "credit note" not in t["narration"]
                           and "adjustment" not in t["narration"]]
                txs.append(g.tx(y, m, rng.randint(1, 5), round(income * 0.2, -2), "debit", "UPI", "UPI/HOUSE RENT/landlord@okaxis"))
                for _ in range(rng.randint(8, 14)):
                    label, lo, hi = rng.choice(g.NOISE)
                    txs.append(g.tx(y, m, day(y, m), rng.uniform(lo, hi), "debit", "UPI", f"UPI/{label}/{rng.randint(100000, 999999)}"))
            extra, emi_override, renamer = fn(months, income=income)
            txs += extra
            if renamer:
                for t in txs:
                    renamer(t)
            txs.sort(key=lambda t: t["date"])
            credits = sum(t["amount"] for t in txs if t["direction"] == "credit")
            if income * n > 1.5 * credits:
                continue
            # base case EMI: none except scenario EMI
            truth_emi = 0 if emi_override is None else emi_override
            cases.append({"case_id": f"X-{sname}-{kind}-{idx:03d}", "months_available": n,
                          "transactions": txs,
                          "truth": {"true_monthly_income": int(income), "existing_emi": int(truth_emi),
                                    "scenario": sname}})
            idx += 1

with open(args.out, "w", encoding="utf-8") as f:
    for c in cases:
        f.write(json.dumps(c) + "\n")
print(f"wrote {len(cases)} cases to {args.out}")
