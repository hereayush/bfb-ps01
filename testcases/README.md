# How we built our test cases

We generated `testcases/cases.jsonl` (100 distinct cases, 1–6 months each) using `generate_cases.py` across six self-employed and informal borrower personas: `rider`, `shop`, `tailor`, `labourer`, `freelancer`, and `salaried`.

## Realism & Edge Cases Tested
- **Varied UPI Customer Names & VPAs:** `shop`, `tailor`, and `freelancer` inflows arrive from rotating customer names and UPI VPAs (`9812345678@YBL`, `RAVI K`, etc.), reflecting real merchant/service statements rather than identical strings.
- **Seasonal Waves & Peak Months:** `tailor` incomes spike 2.0–2.4× during festive months (Sep–Nov) when off-peak months are also present, testing whether estimators avoid over-lending on peak-only averages.
- **Disguised Non-Income Traps:** Credits include instant-loan app disbursals (`EASYLOAN/payout`, `QUICKRUPEE FINSERV/proceeds`), supplier stock-return refunds for shops, self-transfers, and friend P2P transfers (`gift`, `sent`, `for rent`, `dinner`).
- **Finance-Sector Salaries vs. Loans:** Some `salaried` borrowers work at `BAJAJ FINSERV OPS` or `APEX FINANCE SOLUTIONS`, catching estimators that blindly blacklist `FINSERV`/`FINANCE`.
- **Realistic Debits & EMIs:** Includes `ACH D`, `NACH DR`, `ECS`, and `UPI AUTOPAY` EMIs—some starting mid-window—alongside non-EMI `NACH`/`ECS` debits (mutual fund SIPs, LIC insurance, electricity bills) and daily UPI kirana/petrol/tea noise.
- **Thin & Partial Histories:** Includes 1–2 month thin files and ~15% multi-month cases where the latest month stops mid-month (days 10–15).

Every case is verified distinct and checked against the schema validity rule (`true_monthly_income * months <= 1.5 * total_credits`).
