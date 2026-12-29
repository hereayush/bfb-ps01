import argparse
import csv
import json
import math
import re
import statistics

def _words(*phrases):
    """Whole-word matcher, so 'SELF' does not fire on 'SELFIE STUDIO' or 'LOAN' on 'LOANWALA'."""
    return re.compile(r"\b(?:" + "|".join(phrases) + r")\b")


# Explicit salary / work-income cues (override ambiguous employer words like FINSERV/FINANCE).
# Whole-word, so 'EARLYSALARY' (a loan app) is not mistaken for a salary.
SALARY_RE = _words("SALARY", "PAYROLL", r"WAGES?", "STIPEND", "SALARIED", "REMUNERATION")

# Credits that are borrowed money, whatever else the narration says. Checked on the full text.
LOAN_RE = _words(
    r"\w*LOANS?", r"DISBURS\w*", "PROCEEDS", r"SALARY ADVANCE", r"ADVANCE SALARY", r"SAL ADV\w*",
    "PAYDAY", "INSTANT CASH", "QUICK CASH", "CREDIT ?LINE", "EASY CASH",
    # common instant-loan apps (no 'loan' in their narrations)
    "KREDITBEE", "STASHFIN", "MONEYTAP", "MONEYVIEW", "NAVI", "PAYSENSE", "LAZYPAY", "KISSHT",
    "FIBE", "EARLYSALARY", "FLEXSALARY", "CASHE", "ZESTMONEY", "TRUEBALANCE", "MPOKKET",
    "FATAKPAY", "RAPIDMONEY", "QUICKRUPEE", "MONEYTAP", "SLICE", "UNICARDS", r"KREDIT\w*",
    r"EARLY ?SALARY APP", "SMARTCOIN", "DHANI", "RUPEEK", "KRAZYBEE", "PAYMEINDIA", "BNPL",
)

# Refunds, reversals and own-account moves. Checked on the whole narration, except that on a
# UPI credit with a clear business purpose ('/merchant', '/stitching' ...) only the purpose is
# checked, because the payer's name ('SELFIE STUDIO', 'RETURN GIFT CORNER') is not the reason
# for the payment.
REFUND_RE = _words(
    r"REFUND\w*", r"REVERS\w*", r"RETURN(?:S|ED)?", "CASHBACK", r"CANCEL\w*",
    "CREDIT NOTE", "ADJUSTMENT", "SELF", "OWN ACCOUNT", "OWN SAVINGS", "XFER",
    r"CLAIM\w*", "MATURITY",
    "ADVANCE",   # a bare 'advance' is usually a salary/cash advance; 'advance for stitching' keeps its business purpose
    r"CHQ RETURN", r"BOUNCE\w*",
)
SUPPLIER_RE = _words("SUPPLIER", "DISTRIBUTOR", "WHOLESALER")
BUSINESS_PURPOSE_RE = _words(
    "STITCHING", "TAILOR", "QR", "SALE", "MERCHANT", "SHOP", "TUITION", "FEE", "WAGES",
    "INVOICE", "FREELANCE", "RIDES", "DELIVERY", "REPAIR", "SALON", "KIRANA",
)

# Ambiguous financial/transfer cues: exclude unless accompanied by strong salary/work cues.
WEAK_NOT_INCOME_RE = _words(
    "FINSERV", "FINANCE", "INTEREST", "TRANSFER", "CAPITAL", "MICRO CREDIT", "MICROFINANCE",
    "NBFC", "FINCORP", "FINANCIERS",
)

# Personal / family transfers (gifts, splits, pocket money ...) are not earned income.
P2P_NOTE_RE = _words(
    "GIFT", "FOR RENT", "DINNER", "LUNCH", "PARTY", "FRIEND", "BORROW", "SPLIT", "BHAI", "HELP",
    "SUPPORT", "POCKET MONEY", "ALLOWANCE", "FAMILY", "FATHER", "MOTHER", "PAPA", "MAMA",
    "BROTHER", "SISTER", "WIFE", "HUSBAND", "BHAIYA", "DIDI", "REMITTANCE",
)

# Business / gig / work purpose tokens in UPI narrations.
WORK_PURPOSE_WORDS = (
    "STITCHING", "TAILOR", "QR", "SALE", "MERCHANT", "SHOP",
    "TUITION", "FEE", "WAGES", "INVOICE", "FREELANCE", "PAYOUT",
    "RIDES", "DELIVERY", "REPAIR", "SALON", "KIRANA", "WORK",
)

# Debits that look like loan instalments vs. non-loan autopays (SIPs, utilities, insurance).
EMI_DEFINITE_RE = _words("EMI", r"\w*LOANS?", "REPAY", "REPAYMENT")      # always a loan payment
EMI_STRONG_WORDS = ("INSTAL", "FINSERV", "FINANCE", "CAPITAL", "MICRO CREDIT", "LENDING")
AUTOPAY_WORDS = ("NACH", "ECS", "ACH D", "AUTOPAY", "MANDATE", "AUTO DEBIT", "STANDING INSTRUCTION")
# Whole words: 'LIC' must not match 'PUBLIC', 'RENT' must not match 'PARENT' or 'CURRENT'.
NON_EMI_AUTOPAY_RE = _words(
    "SIP", "MUTUAL FUND", "MF", "INSURANCE", "LIC", "POLICY", "PREMIUM",
    "ELECTRICITY", "WATER", "BROADBAND", "JIO", "AIRTEL", "DTH",
    "RENT", "NETFLIX", "SPOTIFY", "GYM",
)

EMI_SHARE = 0.28          # max EMI as a share of stable income (28% conservative affordability cap)
THIN_MONTHS = 2           # 1-2 months of data counts as "thin"
THIN_HAIRCUT = 0.9        # conservative haircut when history is thin
LOWER_FACTOR = 0.7        # lower bound = stable income x this
LOWER_FACTOR_THIN = 0.6
RECUR_SHARE = 0.6         # a source must show up in this share of months
TYPICAL_MONTH = 0.4       # 40th-percentile month (protects against seasonal spikes)
SMALL_UPI_MAX = 5000.0    # threshold for bucketing high-frequency small-ticket UPI merchant inflows
SMALL_UPI_MIN_COUNT = 4   # min credits in a month to treat small UPI inflows as a merchant stream


def _has_any(text, words):
    return any(w in text for w in words)


def classify_credit(t):
    """Return (is_income_candidate, reason_tag)."""
    if t.get("direction") != "credit" or t.get("amount", 0) <= 0:
        return False, "not_credit"
    text = t.get("narration", "").upper()
    parts = [p.strip() for p in text.split("/")]
    last_part = parts[-1] if parts else ""

    # Borrowed money is never income, even when the narration also says SALARY (salary-advance apps).
    if LOAN_RE.search(text):
        return False, "non_income_keyword"

    # Refunds / own-account moves. On a clearly business UPI credit, judge by the purpose only.
    is_business_upi = t.get("mode") == "UPI" and len(parts) >= 3 and BUSINESS_PURPOSE_RE.search(last_part)
    if REFUND_RE.search(last_part if is_business_upi else text):
        return False, "non_income_keyword"

    # Explicit salary/wages/payroll overrides ambiguous employer words like FINSERV/FINANCE.
    is_salary_like = bool(SALARY_RE.search(text))
    if not is_salary_like and not is_business_upi and SUPPLIER_RE.search(text):
        return False, "supplier_passthrough"
    if not is_salary_like and not is_business_upi and WEAK_NOT_INCOME_RE.search(text):
        return False, "financial_or_transfer_keyword"

    # P2P / family notes (e.g. UPI/NAME/gift, UPI/NAME/sent, UPI/NAME/pocket money).
    # A real salary or a clear business purpose is not cancelled by a stray word like HELP or PARTY.
    if not is_salary_like and not is_business_upi:
        if P2P_NOTE_RE.search(text) or (t.get("mode") == "UPI" and last_part == "SENT"):
            return False, "p2p_personal_transfer"

    return True, ("salary_or_payroll" if is_salary_like else "income_candidate")


def is_emi(t):
    """Return True if debit looks like a loan EMI rather than a SIP, utility, or rent autopay."""
    if t.get("direction") != "debit" or t.get("amount", 0) <= 0:
        return False
    text = t.get("narration", "").upper()
    if EMI_DEFINITE_RE.search(text):          # 'LIC HOUSING FINANCE EMI' is a loan, not an insurance premium
        return True
    if NON_EMI_AUTOPAY_RE.search(text):
        return False
    if _has_any(text, EMI_STRONG_WORDS):
        return True
    return _has_any(text, AUTOPAY_WORDS)


def source_key(t):
    """Group recurring income from the same payer or business stream, ignoring customer-name/date noise."""
    text = re.sub(r"\d+", "#", t.get("narration", "").upper()).strip()
    text = re.sub(r"\bWEEK#+\b", "WEEK#", text)
    text = re.sub(r"\b(JAN|FEB|MAR|APR|MAY|JUN|JUL|AUG|SEP|OCT|NOV|DEC)\b", "MON", text)

    parts = [p.strip() for p in text.split("/")]
    if t.get("mode") == "UPI" and len(parts) >= 3:
        purpose = parts[-1]
        if _has_any(purpose, WORK_PURPOSE_WORDS):
            return f"UPI/*/{purpose}"
    return text


def _detect_partial_latest_month(tx, months):
    """Detect if the latest month is truncated mid-month with abnormally low credits."""
    if len(months) < 2:
        return False
    last_m = months[-1]
    last_days = [int(t["date"][8:10]) for t in tx if t["date"][:7] == last_m and len(t["date"]) >= 10]
    if not last_days or max(last_days) > 20:
        return False
    prev_credits = [
        sum(t["amount"] for t in tx if t["date"][:7] == m and t["direction"] == "credit")
        for m in months[:-1]
    ]
    last_credit = sum(t["amount"] for t in tx if t["date"][:7] == last_m and t["direction"] == "credit")
    med_prev = statistics.median(prev_credits) if prev_credits else 0.0
    return med_prev > 0 and last_credit < 0.65 * med_prev


def _compute_existing_emi(tx, months):
    """Monthly EMI that is still running at the end of the statement.

    A loan counts as active if it was paid in the latest month, or if the latest month has not
    reached its usual due day yet (the data stops mid-month). A loan that stopped being paid
    earlier is treated as closed, so it does not reduce what the borrower can afford.
    """
    emi_txs = [t for t in tx if is_emi(t)]
    if not emi_txs or not months:
        return 0.0, []

    latest_m = months[-1]
    prev_m = months[-2] if len(months) >= 2 else None
    latest_days = [int(t["date"][8:10]) for t in tx if t["date"][:7] == latest_m and len(t["date"]) >= 10]
    last_day_seen = max(latest_days) if latest_days else 31

    by_source = {}
    for t in emi_txs:
        # Keep short loan suffixes (EMI-101 vs EMI-102 are different loans); only long
        # digit runs are variable reference numbers.
        key = re.sub(r"\d{6,}", "#", t.get("narration", "").upper()).strip()
        month_map = by_source.setdefault(key, {})
        month_map.setdefault(t["date"][:7], [0.0, []])
        month_map[t["date"][:7]][0] += t["amount"]
        month_map[t["date"][:7]][1].append(int(t["date"][8:10]) if len(t["date"]) >= 10 else 1)

    total_emi = 0.0
    for key, month_map in by_source.items():
        amounts = [v[0] for v in month_map.values()]
        if latest_m in month_map:
            active = True
        elif prev_m in month_map:
            # not paid yet this month: still active only if its usual due day is after the data ends
            usual_day = statistics.median(month_map[prev_m][1])
            active = usual_day > last_day_seen
        else:
            active = False
        if active:
            total_emi += statistics.median(amounts)
    return total_emi, emi_txs


def analyze_case(case):
    """Estimate income, bounds, and EMIs, and return an explainability breakdown."""
    raw_tx = case.get("transactions", [])
    tx = [t for t in raw_tx if t.get("amount", 0) > 0 and t.get("date")]
    tx_months = sorted({t["date"][:7] for t in tx})
    n_avail = case.get("months_available") or len(tx_months)
    n = max(len(tx_months), n_avail)

    if not tx or n == 0:
        return {
            "case_id": case.get("case_id", ""),
            "stable_monthly_income": 0.0,
            "income_lower_bound": 0.0,
            "existing_emi": 0.0,
            "max_emi": 0.0,
            "months_available": n_avail,
            "is_thin": True,
            "is_partial_latest_month": False,
            "thin_reason": "no_transactions",
            "counted_transactions": [],
            "ignored_transactions": [],
            "emi_transactions": [],
        }

    # Identify months with high-frequency small UPI inflows (merchant/gig pattern).
    small_upi_counts = {}
    for t in tx:
        if t.get("direction") == "credit" and t.get("mode") == "UPI" and t["amount"] <= SMALL_UPI_MAX:
            ok, _ = classify_credit(t)
            if ok:
                m = t["date"][:7]
                small_upi_counts[m] = small_upi_counts.get(m, 0) + 1
    small_upi_months = {m for m, cnt in small_upi_counts.items() if cnt >= SMALL_UPI_MIN_COUNT}

    candidates = []
    ignored = []
    for t in tx:
        if t.get("direction") != "credit":
            continue
        ok, tag = classify_credit(t)
        if ok:
            candidates.append((t, tag))
        else:
            ignored.append((t, tag))

    # On 1-month files nothing can be checked for repetition, so be careful with large round-number
    # credits (typical of loan top-ups and personal transfers) that carry no salary or work cue.
    # Cash deposits are left alone: round cash is normal for cash earners.
    if n == 1 and len(candidates) > 1:
        filtered = []
        for t, tag in candidates:
            text = t.get("narration", "").upper()
            is_isolated_round = (
                t.get("mode") != "CASH"
                and t["amount"] >= 2000
                and t["amount"] % 500 == 0
                and not _has_any(text, WORK_PURPOSE_WORDS)
                and not SALARY_RE.search(text)
            )
            if is_isolated_round:
                ignored.append((t, "thin_file_unverified_round_credit"))
            else:
                filtered.append((t, tag))
        if filtered:
            candidates = filtered

    # Recurrence filter: keep sources appearing in at least RECUR_SHARE of observed months.
    eff_months = len(tx_months)
    need = max(1, math.ceil(RECUR_SHARE * eff_months))
    months_seen = {}
    for t, _ in candidates:
        key = source_key(t)
        months_seen.setdefault(key, set()).add(t["date"][:7])

    # Fallback bucket for varied-customer small-ticket UPI inflows that didn't match by exact key.
    small_stream_months = set()
    for t, _ in candidates:
        key = source_key(t)
        if (
            len(months_seen[key]) < need
            and t.get("mode") == "UPI"
            and t["amount"] <= SMALL_UPI_MAX
            and t["date"][:7] in small_upi_months
        ):
            small_stream_months.add(t["date"][:7])

    # Pooled recurrence for job/platform switches: a borrower who changes employer or gig
    # platform mid-window has no single source in 60% of months, but salary (or platform
    # payout) credits as a class recur. Pool those two classes for the recurrence test.
    salary_months = {t["date"][:7] for t, _ in candidates if SALARY_RE.search(t.get("narration", "").upper())}
    payout_months = {t["date"][:7] for t, _ in candidates if "PAYOUT" in t.get("narration", "").upper()}

    income_by_month = {m: 0.0 for m in tx_months}
    counted = []
    for t, tag in candidates:
        key = source_key(t)
        in_small_stream = (
            t.get("mode") == "UPI"
            and t["amount"] <= SMALL_UPI_MAX
            and t["date"][:7] in small_upi_months
            and len(small_stream_months) >= need
        )
        text_u = t.get("narration", "").upper()
        in_pooled_stream = (
            (SALARY_RE.search(text_u) and len(salary_months) >= need)
            or ("PAYOUT" in text_u and len(payout_months) >= need)
        )
        if len(months_seen[key]) >= need or in_small_stream or in_pooled_stream:
            income_by_month[t["date"][:7]] += t["amount"]
            counted.append((t, tag))
        else:
            ignored.append((t, "non_recurring_credit"))

    is_partial = _detect_partial_latest_month(tx, tx_months)
    eval_months = tx_months[:-1] if (is_partial and len(tx_months) >= 2) else tx_months
    vals = sorted(income_by_month[m] for m in eval_months)

    # Pad missing months with 0.0 if months_available > observed months.
    while len(vals) < n_avail and not is_partial:
        vals.insert(0, 0.0)

    thin = n_avail <= THIN_MONTHS
    pos = TYPICAL_MONTH * (len(vals) - 1)
    low = int(pos)
    high = min(low + 1, len(vals) - 1)
    stable = vals[low] + (vals[high] - vals[low]) * (pos - low)
    if thin:
        stable *= THIN_HAIRCUT

    lower = stable * (LOWER_FACTOR_THIN if thin else LOWER_FACTOR)
    existing_emi, emi_txs = _compute_existing_emi(tx, tx_months)
    max_emi = EMI_SHARE * stable

    thin_reason = None
    if n_avail == 1:
        thin_reason = "single_month"
    elif thin:
        thin_reason = "two_months"
    elif is_partial:
        thin_reason = "partial_latest_month"

    return {
        "case_id": case.get("case_id", ""),
        "stable_monthly_income": stable,
        "income_lower_bound": lower,
        "existing_emi": existing_emi,
        "max_emi": max_emi,
        "months_available": n_avail,
        "is_thin": thin or is_partial,
        "is_partial_latest_month": is_partial,
        "thin_reason": thin_reason,
        "counted_transactions": counted,
        "ignored_transactions": ignored,
        "emi_transactions": emi_txs,
    }


def estimate(case):
    res = analyze_case(case)
    return (
        res["stable_monthly_income"],
        res["income_lower_bound"],
        res["existing_emi"],
        res["max_emi"],
    )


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
