# PS-01 Paycheque Finder — Decision Memo

## 1. What We Counted as Income and Why
Self-employed and gig-economy borrowers earn in waves rather than a single 1st-of-the-month salary. Our estimator in `run.py` identifies recurring earned cashflows across five patterns:
- **Explicit Payroll / Wages:** Credits containing `SALARY`, `PAYROLL`, `WAGES`, `STIPEND`, or `SALARIED` are counted as earned income even when the employer name contains financial terms (e.g., `BAJAJ FINSERV OPS`, `APEX FINANCE SOLUTIONS`), preventing false exclusions of fintech/NBFC employees.
- **Platform & Gig Payouts:** Weekly or periodic IMPS/UPI payouts from delivery, ride-hailing, and staffing platforms, normalized across week/month tags (`WEEK1`–`WEEK4`, `JAN`–`DEC`) so multi-week payouts group into a single recurring source.
- **Merchant, Tailor & Freelance Inflows:** Customer UPI/QR payments often arrive from different customer names or VPAs every day. We group UPI credits by work purpose (`STITCHING`, `MERCHANT`, `INVOICE`, `WAGES`, `PAYOUT`, etc.) and fall back to a high-frequency small-ticket UPI stream (`<= ₹5,000`, `>= 4` credits/month) so varied customer names are not dropped by strict string matching.
- **Cross-Month Recurrence & Conservative Baseline:** A source is only counted if it appears in at least `60%` of observed months (`ceil(0.6 * months)`). To avoid over-lending on festive or peak-season months (e.g., tailors during Sept–Nov), we take the **40th-percentile** monthly total rather than the mean or median.

## 2. What We Deliberately Ignored
Counting pass-through or borrowed money as income causes over-lending (penalized 3× harder than under-lending). We explicitly exclude:
- **Loans, Disbursals & Proceeds:** Credits containing `LOAN`, `DISBURS`, `PROCEEDS`, or non-salary `FINSERV`/`FINANCE` keywords.
- **Refunds, Reversals & Supplier Pass-Throughs:** `REFUND`, `REVERSAL`, `RETURN`, `CASHBACK`, `CANCEL`, `CREDIT NOTE`, `ADJUSTMENT` (e.g., kirana/shop distributor stock returns that look large but are not profit).
- **Self-Transfers & P2P Gifts/Splits:** `SELF`, `OWN ACCOUNT`, `OWN SAVINGS`, `XFER`, plus UPI P2P personal notes (`GIFT`, `FOR RENT`, `DINNER`, `LUNCH`, `PARTY`, `FRIEND`, `BORROW`, `SPLIT`, `BHAI`, `HELP`, or trailing `/SENT`), using whole-word matching so legitimate work narrations like `SHOP HELPER` are preserved.
- **Non-EMI Autopays:** When estimating `existing_emi`, we exclude `NACH`/`ECS` debits for `SIP`, `MUTUAL FUND`, `INSURANCE`, `LIC`, `ELECTRICITY`, `WATER`, `BROADBAND`, and `RENT` so investments and utility bills are not mistaken for debt obligations.

## 3. Affordability Rule Justification
We set `max_emi = 0.28 * stable_monthly_income` (28% of estimated stable income) and `income_lower_bound = 0.70 * stable_monthly_income` (`0.60 * stable_monthly_income` for thin files). Under the evaluation metric, over-lending (`max_emi > 0.40 * true_income`) carries a 3× penalty compared to under-lending (`max_emi < 0.20 * true_income`), while `0.30 * true_income` is the centre of the safe lending band. Choosing `0.28` rather than `0.30` builds in a small asymmetric safety buffer against noisy months—keeping `max_emi` safely below `0.40 * true_income` whenever `estimate <= 1.42 * truth`, while remaining well above `0.20 * true_income` unless income is underestimated by more than 28%.

## 4. Thin-Data & Partial-Month Handling
When `months_available <= 2`, cross-month repeatability cannot be fully verified. We apply a **10% safety haircut** (`0.9x`), widen the lower bound to **60%**, and on 1-month histories filter out isolated round-amount (`>= ₹2,000`, multiples of `₹500`) UPI transfers lacking work cues. When the final month stops mid-month (max day `<= 20` and credits `< 65%` of prior-month median), we exclude that partial month from the baseline so mid-month truncation does not depress stable income, and surface explicit Hindi/English caveats in `explain.py`.

## 5. Where Our Estimator Can Still Fail
- **Disguised Informal Loans:** A 1-month statement containing an unlabelled P2P credit of an odd (non-round) amount with no personal note cannot be distinguished from a genuine freelance/cash-job payout without multi-month history.
- **Unlabelled Cash-Only Earners:** Borrowers who receive irregular cash deposits with generic narrations (`CASH DEPOSIT`) and no UPI trail can be under-estimated if deposits occur in fewer than 60% of months.
- **Unmarked EMIs:** A loan repaid via a plain person-to-person UPI transfer (`UPI/NAME/pay`) without `EMI`, `LOAN`, `AUTOPAY`, `NACH`, or `ECS` cues will not be captured in `existing_emi`.
- Loan or salary-advance apps that aren't in the keyword list can still pass as income on 1-month files.
- "Existing EMI" counts only loans still running at the end of the statement, so closed loans are ignored.