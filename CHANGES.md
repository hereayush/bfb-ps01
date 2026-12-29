# Estimator hardening (on top of branch `vcd`)

Found by `stress_cases.py`: tricky cases written independently of `generate_cases.py`.
`vcd` scored 100 on its own sets but ~70 on these. All changes are in `run.py`.

| Weakness | Fix |
|---|---|
| Salary-advance apps counted as salary (`EARLYSALARY`, "salary advance") | Salary cue is whole-word; loan/advance cues are checked first and win |
| Loan apps with no "loan" in the narration (`KREDITBEE`, `NAVI`...) | Whole-word list of instant-loan apps; a bare "advance" is not income |
| Real EMIs missed: `LIC HOUSING FINANCE EMI`, `PARENT CAPITAL`, `CURRENT FINANCE` | Non-EMI words (SIP, LIC, RENT, WATER, GYM...) match whole words only; EMI/LOAN/REPAY always win |
| Honest customers dropped: `SELFIE STUDIO`, `LOANWALA TRADERS`, `NAVIN K` | Whole-word cues; on a clear business UPI credit only the purpose is checked, not the payer name |
| Closed loans counted as active EMI | EMI is active only if paid in the latest month, or not yet due when the data stops |
| 1-month file: round loan credit over IMPS/NEFT counted | Round-number filter now covers all modes except CASH |
| Family transfers (`pocket money`, `allowance`, `support`) counted | Added to personal-transfer cues; a salary or business purpose is not cancelled by a stray word |

Re-run: `python stress_cases.py --repo . --out stress.jsonl --seed 7` then
`python stress_report.py --repo . --cases stress.jsonl`.

## Second wave (`stress_cases2.py`, probed first, all failed before the fix)

| Weakness | Fix |
|---|---|
| Employer switch mid-window: each salary source in 3/6 months, all dropped, income 0 | Salary credits pooled as a class for the 60% recurrence test |
| Gig platform switch mid-window: same failure for weekly payouts | `PAYOUT` credits pooled the same way |
| Newer loan apps (`SMARTCOIN`, `DHANI`, `RUPEEK`), spaced `EARLY SALARY APP` | Added to the whole-word loan-app list |
| `WAGE` (singular) from a finance employer dropped by the `FINANCE` cue | Salary cues now include `WAGE`/`REMUNERATION` |
| Supplier pass-through worded `stock payment` (no refund word) counted | `SUPPLIER`/`DISTRIBUTOR`/`WHOLESALER` credits excluded unless salary/business-UPI |
| Insurance claim / FD maturity on a thin file counted | `CLAIM`/`MATURITY` added to non-income cues |
| EMI as `AUTO DEBIT`/`STANDING INSTRUCTION` to a `LENDING` company missed | Added autopay phrases and `LENDING` as an EMI-strong word |
| Two loans, same lender, one closed: EMI overstated (median of combined months) | EMI grouping keeps short loan suffixes (`EMI-101` vs `EMI-102`); only 6+ digit refs normalised |

Also fixed: `explain.py` reason key renamed to match `run.py`
(`thin_file_unverified_round_credit`) and `report/decision_memo.md` aligned
with the shipped logic. Left as documented limits (memo section 5): stale
income after a job loss and peak-only windows.

Re-run: `python stress_cases2.py --repo . --out stress2.jsonl --seed 11` then
`python stress_report.py --repo . --cases stress2.jsonl`.
