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
