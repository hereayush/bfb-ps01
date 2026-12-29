# PS-01 Paycheque Finder

Team ID: TB-098

## How to run

```bash
pip install -r requirements.txt
python run.py --input cases.jsonl --output predictions.csv
```

To evaluate on local synthetic datasets:

```bash
python evaluate.py --cases testcases/cases.jsonl
python evaluate.py --cases dev_cases.jsonl
```

To generate the one-screen Hindi & English explanation (with thin-data mode):

```bash
python explain.py --input testcases/cases.jsonl --output report/explanation.html
```

## What we built
- `Stress Test` : stress_cases.py and stress_report.py generate tricky cases independent of the main generator.
- `Stress Test 2` : stress_cases2.py adds the second-wave misses (employer/platform switches, newer loan apps, supplier pass-throughs, auto-debit EMIs, two-loans-one-closed); report with stress_report.py.

- **`run.py` (Estimator):** Zero-dependency Python estimator that separates earned income from loans, refunds, supplier pass-throughs, self-transfers, and P2P gifts; groups customer-agnostic UPI merchant/gig inflows; enforces a 60% cross-month recurrence rule and 40th-percentile baseline; detects active EMIs while ignoring SIP/utility `NACH`/`ECS` debits; and applies thin-file and partial-month safeguards.
- **`generate_cases.py` & `testcases/cases.jsonl`:** Synthetic generator and 100-case evaluation set covering 6 borrower personas (`rider`, `shop`, `tailor`, `labourer`, `freelancer`, `salaried`) with rotating customer UPI IDs, festive peaks, mid-window EMIs, non-EMI autopays, fintech salaries, and partial/thin histories.
- **`explain.py` & `report/explanation.html`:** Standalone one-screen bilingual (Hindi & English) explanation showing relied-upon vs. ignored transactions, active EMIs, and explicit thin-data/partial-month conclusions.
- **`report/decision_memo.md` & `report/summary.md`:** Two-page decision memo (including the 28% affordability rule justification and failure modes) and executive summary.

## Data, models and tools used

- No external datasets, pretrained models, or third-party ML libraries are used (`requirements.txt` requires only Python 3 standard library).
- Synthetic transactions follow the PS-01 starter-kit ReBIT Account Aggregator-inspired JSONL schema.
