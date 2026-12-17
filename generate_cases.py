import argparse
import calendar
import json
import os
import random

KINDS = ["rider", "shop", "tailor", "labourer", "freelancer", "salaried"]
LENDERS = ["SMALL FINANCE LTD", "MICRO CREDIT CO", "RURAL FINSERV", "CITY CAPITAL"]
NAMES = [
    "RAHUL KUMAR", "SUNITA DEVI", "AMIT SHARMA", "MOHD ASIF", "PRIYA SINGH",
    "RAMESH YADAV", "ANITA VERMA", "VIKASH GUPTA", "NEHA PATEL", "SURESH NAIR",
]
CUSTOMERS = [
    "RAVI K", "POOJA M", "DEEPAK S", "KAVITA R", "MANOJ T",
    "9812345678@YBL", "8765432109@OKICICI", "9988776655@PAYTM", "ARJUN D", "MEENA B",
]
EMPLOYERS = [
    "STAFFING AGENCY", "CITY LOGISTICS", "SAFAL SERVICES",
    "BRIGHT FACILITIES", "BAJAJ FINSERV OPS", "APEX FINANCE SOLUTIONS",
]
PLATFORMS = ["FOOD DELIVERY PAYOUT", "RIDE PARTNER PAYOUT", "GROCERY DELIVERY PAYOUT"]
NOISE = [
    ("AUTO FARE", 20, 450), ("TEA STALL", 20, 320), ("KIRANA STORE", 20, 630),
    ("VEG VENDOR", 20, 360), ("PETROL PUMP", 20, 450), ("MEDICAL HALL", 20, 450),
    ("MOBILE RECHARGE", 20, 450),
]

# Credits that are NOT income. Some wordings are deliberately sneaky.
LOAN_NARR = [
    "IMPS/INSTANT CASH APP/LOAN CREDIT", "UPI/MONEYTAP/loan disbursal",
    "NEFT/QUICKRUPEE FINSERV/proceeds", "UPI/EASYLOAN/payout",
]
SELF_NARR = ["NEFT/OWN ACCOUNT/transfer", "IMPS/SELF/xfer", "UPI/OWN SAVINGS/move"]
REFUND_NARR = ["UPI/FLIPKART/refund", "UPI/AMAZON PAY/order cancelled", "UPI/BILLDESK/reversal"]
SUPPLIER_NARR = [
    "NEFT/DISTRIBUTOR REFUND/stock return", "NEFT/WHOLESALER/credit note",
    "IMPS/SUPPLIER/adjustment",
]
NON_EMI_AUTOPAY = [
    ("NACH DR/HDFC MF SIP", 500, 2000),
    ("ECS/LIC INSURANCE POLICY", 600, 2500),
    ("NACH/BESCOM ELECTRICITY BILL", 400, 1800),
]
TRAPS = ["loan", "friend", "self", "refund"]
PEAK_MONTHS = (9, 10, 11)


def tx(y, m, d, amount, direction, mode, narration):
    return {
        "date": f"{y:04d}-{m:02d}-{d:02d}",
        "amount": round(amount, 2),
        "direction": direction,
        "mode": mode,
        "narration": narration,
    }


def day_in(rng, y, m, max_day=None):
    hi = min(max_day, calendar.monthrange(y, m)[1]) if max_day else calendar.monthrange(y, m)[1]
    return rng.randint(1, max(1, hi))


def split(rng, total, parts):
    weights = [rng.uniform(0.6, 1.4) for _ in range(parts)]
    s = sum(weights)
    return [total * w / s for w in weights]


def mode_of(narration):
    return narration.split("/")[0]


def income_credits(rng, kind, income, y, m, style, peak, max_day=None):
    out = []
    last = min(max_day, calendar.monthrange(y, m)[1]) if max_day else calendar.monthrange(y, m)[1]
    scale = (last / calendar.monthrange(y, m)[1]) if max_day else 1.0

    if kind == "rider":
        total = income * rng.uniform(0.88, 1.12) * scale
        parts = max(1, round(4 * scale))
        for w, amt in enumerate(split(rng, total, parts), start=1):
            out.append(tx(y, m, min(7 * w, last), amt, "credit", "IMPS", f"IMPS/{style}/WEEK{w}"))
    elif kind == "shop":
        total = income * rng.uniform(0.92, 1.08) * scale
        cnt = max(2, round(rng.randint(8, 14) * scale))
        for amt in split(rng, total, cnt):
            cust = rng.choice(CUSTOMERS) if rng.random() < 0.7 else "QR SALE"
            out.append(tx(y, m, day_in(rng, y, m, max_day), amt, "credit", "UPI", f"UPI/{cust}/merchant"))
        if rng.random() < 0.75 and not max_day:
            narr = rng.choice(SUPPLIER_NARR)
            out.append(tx(y, m, day_in(rng, y, m, max_day), income * rng.uniform(0.4, 0.9),
                          "credit", mode_of(narr), narr))
    elif kind == "tailor":
        mult = rng.uniform(2.0, 2.4) if peak else rng.uniform(0.9, 1.1)
        total = income * mult * scale
        cnt = max(2, round(rng.randint(6, 12) * scale))
        for amt in split(rng, total * 0.55, cnt):
            cust = rng.choice(CUSTOMERS) if rng.random() < 0.65 else "CUSTOMER"
            out.append(tx(y, m, day_in(rng, y, m, max_day), amt, "credit", "UPI", f"UPI/{cust}/stitching"))
        out.append(tx(y, m, day_in(rng, y, m, max_day), total * 0.45, "credit", "CASH", "CASH DEPOSIT/BRANCH"))
    elif kind == "labourer":
        total = income * rng.uniform(0.9, 1.4) * scale
        cnt = max(1, round(rng.randint(3, 5) * scale))
        for amt in split(rng, total, cnt):
            out.append(tx(y, m, day_in(rng, y, m, max_day), amt, "credit", "UPI", "UPI/FARM LABOUR CONTRACTOR/wages"))
    elif kind == "freelancer":
        for amt in split(rng, income * 0.4 * scale, max(1, round(rng.randint(3, 5) * scale))):
            cust = rng.choice(CUSTOMERS) if rng.random() < 0.5 else "TUITION FEE"
            out.append(tx(y, m, day_in(rng, y, m, max_day), amt, "credit", "UPI", f"UPI/{cust}/tuition fee"))
        for amt in split(rng, income * 0.4 * rng.uniform(0.5, 1.5) * scale, rng.randint(1, 2)):
            out.append(tx(y, m, day_in(rng, y, m, max_day), amt, "credit", "UPI", "UPI/FREELANCE CLIENT/invoice"))
        for amt in split(rng, income * 0.2 * rng.uniform(0.5, 1.5) * scale, max(1, round(rng.randint(2, 4) * scale))):
            out.append(tx(y, m, day_in(rng, y, m, max_day), amt, "credit", "UPI", "UPI/SHOP HELPER/wages"))
    elif kind == "salaried":
        salary = round(income * 0.9, -2)
        sal_day = min(rng.randint(1, 5), last)
        out.append(tx(y, m, sal_day, salary, "credit", "NEFT", f"NEFT/{style}/SALARY"))
        for amt in split(rng, income * 0.1 * rng.uniform(0.5, 1.5) * scale, max(1, round(rng.randint(2, 5) * scale))):
            out.append(tx(y, m, day_in(rng, y, m, max_day), amt, "credit", "UPI", "UPI/WEEKEND RIDES/payout"))
    return out


def trap_credits(rng, trap, y, m, max_day=None):
    out = []
    if trap == "loan":
        narr = rng.choice(LOAN_NARR)
        out.append(tx(y, m, day_in(rng, y, m, max_day), rng.randrange(3000, 15001, 500),
                      "credit", mode_of(narr), narr))
    elif trap == "friend":
        for _ in range(rng.randint(1, 2)):
            note = rng.choice(["gift", "sent", "for rent", "dinner"])
            out.append(tx(y, m, day_in(rng, y, m, max_day), rng.randrange(500, 8001, 100),
                          "credit", "UPI", f"UPI/{rng.choice(NAMES)}/{note}"))
    elif trap == "self":
        narr = rng.choice(SELF_NARR)
        out.append(tx(y, m, day_in(rng, y, m, max_day), rng.randrange(5000, 25001, 500),
                      "credit", mode_of(narr), narr))
    elif trap == "refund":
        narr = rng.choice(REFUND_NARR)
        out.append(tx(y, m, day_in(rng, y, m, max_day), rng.randrange(200, 3001, 50),
                      "credit", mode_of(narr), narr))
    return out


def build_case(rng, idx, seed):
    kind = KINDS[idx % len(KINDS)]
    n = rng.choice([1, 2, 2, 3, 4, 4, 5, 6, 6])
    if kind == "shop":
        income = round(rng.uniform(15000, 45000), -2)
    else:
        income = round(rng.uniform(7000, 35000), -2)
    start = rng.randint(0, 5)
    months = [(2026 + (start + i) // 12, (start + i) % 12 + 1) for i in range(n)]
    has_off_peak = any(m not in PEAK_MONTHS for _, m in months)

    style = rng.choice(PLATFORMS) if kind == "rider" else rng.choice(EMPLOYERS)

    rent = max(500, round(income * rng.uniform(0.12, 0.30), -2)) if rng.random() < 0.85 else 0
    has_emi = rng.random() < 0.5
    emi = max(500, round(income * rng.uniform(0.06, 0.30), -2)) if has_emi else 0
    # In ~20% of multi-month EMI cases, EMI starts mid-window (active in later months).
    emi_start_idx = rng.randint(1, n - 1) if (has_emi and n >= 3 and rng.random() < 0.2) else 0

    lender = rng.choice(LENDERS)
    v = rng.random()
    if v < 0.55:
        emi_narr, emi_mode = f"ACH D- {lender}-EMI-{idx:03d}", "OTHER"
    elif v < 0.75:
        emi_narr, emi_mode = f"NACH DR {lender} LOAN REPAY", "OTHER"
    elif v < 0.90:
        emi_narr, emi_mode = f"ECS/{lender}/INSTALMENT", "OTHER"
    else:
        emi_narr, emi_mode = f"UPI/{lender}/AUTOPAY EMI", "UPI"

    has_sip_or_bill = rng.random() < 0.35
    sip_narr, sip_lo, sip_hi = rng.choice(NON_EMI_AUTOPAY)
    sip_amt = round(rng.uniform(sip_lo, sip_hi), -2)

    # Partial latest month in ~15% of multi-month cases (data stops mid-month).
    partial_last = (n >= 3 and rng.random() < 0.15)

    traps = rng.sample(TRAPS, k=rng.choice([0, 0, 1, 1, 2]))

    txs = []
    for m_idx, (y, m) in enumerate(months):
        max_day = rng.randint(10, 15) if (partial_last and m_idx == n - 1) else None
        month_tx = income_credits(rng, kind, income, y, m, style, m in PEAK_MONTHS and has_off_peak, max_day=max_day)
        for trap in traps:
            if rng.random() < 0.6:
                month_tx += trap_credits(rng, trap, y, m, max_day=max_day)
        if rent and (not max_day or max_day >= 5):
            month_tx.append(tx(y, m, rng.randint(1, 5), rent, "debit", "UPI", "UPI/HOUSE RENT/landlord@okaxis"))
        if has_emi and m_idx >= emi_start_idx:
            emi_day = min(rng.randint(5, 10), max_day) if max_day else rng.randint(5, 10)
            month_tx.append(tx(y, m, emi_day, emi, "debit", emi_mode, emi_narr))
        if has_sip_or_bill and (not max_day or max_day >= 12):
            month_tx.append(tx(y, m, rng.randint(8, 12), sip_amt, "debit", "OTHER", sip_narr))
        need = max(0, (8 if max_day else 15) - len(month_tx)) + rng.randint(0, 6)
        for _ in range(need):
            label, lo, hi = rng.choice(NOISE)
            month_tx.append(tx(y, m, day_in(rng, y, m, max_day), rng.uniform(lo, hi), "debit", "UPI",
                               f"UPI/{label}/{rng.randint(100000, 999999)}"))
        txs += month_tx
    txs.sort(key=lambda t: t["date"])

    total_credits = sum(t["amount"] for t in txs if t["direction"] == "credit")
    if income * n > 1.5 * total_credits:      # README validity rule
        return None
    return {
        "case_id": f"S{seed}-{kind}-{idx:03d}",
        "months_available": n,
        "transactions": txs,
        "truth": {"true_monthly_income": int(income), "existing_emi": int(emi)},
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=100)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    rng = random.Random(args.seed)
    cases, seen = [], set()
    while len(cases) < args.n:
        case = build_case(rng, len(cases), args.seed)
        if case is None:
            continue
        key = json.dumps(case["transactions"])
        if key in seen:
            continue
        seen.add(key)
        cases.append(case)

    folder = os.path.dirname(args.out)
    if folder:
        os.makedirs(folder, exist_ok=True)
    with open(args.out, "w", encoding="utf-8") as f:
        for case in cases:
            f.write(json.dumps(case) + "\n")
    print(f"wrote {len(cases)} cases to {args.out}")


if __name__ == "__main__":
    main()
