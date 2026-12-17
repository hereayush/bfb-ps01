"""Generate a one-screen bilingual (English & Hindi) explanation for PS-01 Paycheque Finder."""

import argparse
import html
import json
import os

import run

REASON_TEXT = {
    "salary_or_payroll": (
        "Counted: recurring salary / payroll credit",
        "शामिल: नियमित वेतन / पेरोल आय",
    ),
    "income_candidate": (
        "Counted: recurring work / business / gig credit",
        "शामिल: नियमित काम / व्यवसाय / गिग आय",
    ),
    "non_income_keyword": (
        "Ignored: refund, loan disbursal, or self-transfer",
        "छोड़ा गया: रिफंड, लोन राशि या स्वयं का ट्रांसफर",
    ),
    "financial_or_transfer_keyword": (
        "Ignored: non-salary financial or internal transfer",
        "छोड़ा गया: गैर-वेतन वित्तीय या आंतरिक ट्रांसफर",
    ),
    "p2p_personal_transfer": (
        "Ignored: personal / friend P2P transfer",
        "छोड़ा गया: मित्र या व्यक्तिगत ट्रांसफर",
    ),
    "thin_file_unverified_round_upi": (
        "Ignored (thin-data safety): isolated round-amount UPI transfer",
        "छोड़ा गया (कम डेटा सुरक्षा): बिना कार्य विवरण वाला एकमुश्त यूपीआई ट्रांसफर",
    ),
    "non_recurring_credit": (
        "Ignored: did not repeat across enough months",
        "छोड़ा गया: पर्याप्त महीनों में नियमित रूप से नहीं दिखा",
    ),
}

THIN_MESSAGES = {
    "single_month": (
        "THIN-DATA MODE (1 Month Available): We CAN observe current-month inflows and active EMI debits, "
        "and flag obvious loans/refunds/P2P gifts. We CANNOT confirm cross-month income stability or "
        "seasonal swings, so a 10% safety haircut and wider lower bound (60%) are applied.",
        "कम डेटा मोड (केवल 1 महीने का विवरण): हम इस महीने की आय और सक्रिय ईएमआई देख सकते हैं, "
        "तथा लोन/रिफंड/व्यक्तिगत ट्रांसफर को अलग कर सकते हैं। लेकिन हम कई महीनों की स्थिरता या मौसमी "
        "उतार-चढ़ाव की पुष्टि नहीं कर सकते, इसलिए 10% सुरक्षा कटौती और 60% न्यूनतम सीमा लागू की गई है।",
    ),
    "two_months": (
        "THIN-DATA MODE (2 Months Available): We CAN check basic 2-month repeatability and active EMIs. "
        "We CANNOT rule out short-term seasonal spikes, so a 10% safety haircut and 60% lower bound apply.",
        "कम डेटा मोड (2 महीने का विवरण): हम 2 महीनों की दोहराव वाली आय और ईएमआई जांच सकते हैं। "
        "लेकिन मौसमी उतार-चढ़ाव को पूरी तरह नहीं आंका जा सकता, इसलिए 10% सुरक्षा कटौती लागू है।",
    ),
    "partial_latest_month": (
        "PARTIAL-DATA MODE (Latest Month Stops Partway): The final month appears incomplete and was excluded "
        "from the monthly baseline so mid-month truncation does not artificially lower your income. "
        "We CANNOT verify full-month earnings for that partial month.",
        "आंशिक डेटा मोड (अंतिम महीना अधूरा): अंतिम महीने का डेटा अधूरा प्रतीत होता है, इसलिए औसत आय कम "
        "न दिखे इसके लिए इसे आधार गणना से अलग रखा गया है। उस अधूरे महीने की पूरी आय की पुष्टि नहीं की जा सकती।",
    ),
    "no_transactions": (
        "NO TRANSACTIONS AVAILABLE: Cannot estimate income or repayment capacity from an empty statement.",
        "कोई लेन-देन उपलब्ध नहीं: खाली विवरण से आय या ईएमआई क्षमता का अनुमान नहीं लगाया जा सकता।",
    ),
}


def _tx_rows(items, is_emi=False):
    if not items:
        return '<tr><td colspan="4" class="muted">None / कोई नहीं</td></tr>'
    rows = []
    for item in items[:12]:
        t = item if is_emi else item[0]
        tag = None if is_emi else item[1]
        if is_emi:
            en, hi = "Active recurring EMI debit", "सक्रिय नियमित ईएमआई कटौती"
        else:
            en, hi = REASON_TEXT.get(tag, (tag, tag))
        rows.append(
            f"<tr>"
            f"<td>{html.escape(t['date'])}</td>"
            f"<td class='num'>₹{t['amount']:,.0f}</td>"
            f"<td><code>{html.escape(t['narration'])}</code></td>"
            f"<td><span class='en'>{html.escape(en)}</span><br><span class='hi'>{html.escape(hi)}</span></td>"
            f"</tr>"
        )
    if len(items) > 12:
        rows.append(
            f"<tr><td colspan='4' class='muted'>+{len(items) - 12} more transactions / और {len(items) - 12} लेन-देन</td></tr>"
        )
    return "\n".join(rows)


def render_html(analysis):
    cid = html.escape(str(analysis["case_id"]))
    stable = analysis["stable_monthly_income"]
    lower = analysis["income_lower_bound"]
    emi = analysis["existing_emi"]
    max_emi = analysis["max_emi"]
    months = analysis["months_available"]
    reason_key = analysis["thin_reason"]

    if reason_key in THIN_MESSAGES:
        thin_en, thin_hi = THIN_MESSAGES[reason_key]
        banner_cls = "banner warn"
    else:
        thin_en = (
            f"FULL-DATA MODE ({months} Months): Sufficient history to verify recurring income sources, "
            "filter one-off spikes (40th-percentile baseline), and confirm active EMIs."
        )
        thin_hi = (
            f"पूर्ण डेटा मोड ({months} महीने): नियमित आय स्रोतों की जांच, एकमुश्त उछाल को छांटने "
            "(40वां प्रतिशतक आधार) और सक्रिय ईएमआई की पुष्टि के लिए पर्याप्त विवरण उपलब्ध है।"
        )
        banner_cls = "banner ok"

    counted_total = sum(t["amount"] for t, _ in analysis["counted_transactions"])
    ignored_total = sum(t["amount"] for t, _ in analysis["ignored_transactions"])

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Paycheque Finder · {cid}</title>
<style>
  body {{ font-family: system-ui, -apple-system, sans-serif; margin: 0; padding: 16px; background: #f6f8fa; color: #1f2328; }}
  .wrap {{ max-width: 1100px; margin: 0 auto; background: #fff; border: 1px solid #d0d7de; border-radius: 10px; padding: 20px; }}
  .top {{ display: flex; justify-content: space-between; align-items: center; flex-wrap: wrap; gap: 10px; border-bottom: 1px solid #eaeef2; padding-bottom: 12px; }}
  h1 {{ font-size: 18px; margin: 0; }}
  .sub {{ font-size: 13px; color: #57606a; }}
  .cards {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(200px, 1fr)); gap: 12px; margin: 14px 0; }}
  .card {{ background: #f6f8fa; border: 1px solid #d0d7de; border-radius: 8px; padding: 12px; }}
  .card .lbl {{ font-size: 12px; color: #57606a; }}
  .card .val {{ font-size: 22px; font-weight: 700; margin-top: 4px; color: #0969da; }}
  .banner {{ padding: 12px 14px; border-radius: 8px; margin: 12px 0; font-size: 13px; line-height: 1.45; }}
  .banner.warn {{ background: #fff8c5; border: 1px solid #d4a72c; }}
  .banner.ok {{ background: #dafbe1; border: 1px solid #2da44e; }}
  .grid {{ display: grid; grid-template-columns: 1fr 1fr; gap: 14px; margin-top: 12px; }}
  @media (max-width: 850px) {{ .grid {{ grid-template-columns: 1fr; }} }}
  h2 {{ font-size: 14px; margin: 8px 0; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 12px; }}
  th, td {{ border-bottom: 1px solid #eaeef2; padding: 6px 8px; text-align: left; vertical-align: top; }}
  th {{ background: #f6f8fa; font-weight: 600; }}
  .num {{ text-align: right; white-space: nowrap; font-weight: 600; }}
  .hi {{ color: #4b5563; }}
  .muted {{ color: #6e7781; text-align: center; }}
  code {{ font-size: 11px; background: #f0f2f4; padding: 1px 4px; border-radius: 4px; }}
</style>
</head>
<body>
<div class="wrap">
  <div class="top">
    <div>
      <h1>PS-01 Paycheque Finder · Income &amp; Affordability Summary / आय और ऋण पात्रता सारांश</h1>
      <div class="sub">Case ID: <strong>{cid}</strong> &nbsp;|&nbsp; Months Available / उपलब्ध महीने: <strong>{months}</strong></div>
    </div>
    <div class="sub">28% Conservative EMI Rule / 28% सुरक्षित ईएमआई नियम</div>
  </div>

  <div class="cards">
    <div class="card">
      <div class="lbl">Stable Monthly Income<br>स्थिर मासिक आय</div>
      <div class="val">₹{stable:,.0f}</div>
    </div>
    <div class="card">
      <div class="lbl">Conservative Lower Bound<br>न्यूनतम सुरक्षित आय</div>
      <div class="val">₹{lower:,.0f}</div>
    </div>
    <div class="card">
      <div class="lbl">Existing Monthly EMI<br>मौजूदा मासिक ईएमआई</div>
      <div class="val">₹{emi:,.0f}</div>
    </div>
    <div class="card">
      <div class="lbl">Recommended Max EMI<br>अधिकतम अनुशंसित ईएमआई</div>
      <div class="val">₹{max_emi:,.0f}</div>
    </div>
  </div>

  <div class="{banner_cls}">
    <div><strong>English:</strong> {html.escape(thin_en)}</div>
    <div style="margin-top:6px;"><strong>हिन्दी:</strong> {html.escape(thin_hi)}</div>
  </div>

  <div class="grid">
    <div>
      <h2>Relied-Upon Income Transactions / आय में शामिल लेन-देन (Total ₹{counted_total:,.0f})</h2>
      <table>
        <thead><tr><th>Date</th><th class="num">Amount</th><th>Narration</th><th>Reason / कारण</th></tr></thead>
        <tbody>{_tx_rows(analysis["counted_transactions"])}</tbody>
      </table>
    </div>
    <div>
      <h2>Ignored Credits &amp; Active EMIs / छोड़े गए क्रेडिट और सक्रिय ईएमआई (Ignored ₹{ignored_total:,.0f})</h2>
      <table>
        <thead><tr><th>Date</th><th class="num">Amount</th><th>Narration</th><th>Reason / कारण</th></tr></thead>
        <tbody>{_tx_rows(analysis["ignored_transactions"])}</tbody>
      </table>
      <h2 style="margin-top:14px;">Active EMI Debits / सक्रिय ईएमआई कटौतियाँ</h2>
      <table>
        <thead><tr><th>Date</th><th class="num">Amount</th><th>Narration</th><th>Reason / कारण</th></tr></thead>
        <tbody>{_tx_rows(analysis["emi_transactions"], is_emi=True)}</tbody>
      </table>
    </div>
  </div>
</div>
</body>
</html>
"""


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True)
    ap.add_argument("--case_id", default=None)
    ap.add_argument("--output", default="report/explanation.html")
    args = ap.parse_args()

    with open(args.input, encoding="utf-8") as f:
        cases = [json.loads(line) for line in f if line.strip()]

    target = None
    if args.case_id:
        for c in cases:
            if c["case_id"] == args.case_id:
                target = c
                break
    if target is None:
        # Pick a representative thin-data or partial-month case if available, else first case.
        for c in cases:
            if c.get("months_available", 0) == 1:
                target = c
                break
        if target is None:
            target = cases[0]

    analysis = run.analyze_case(target)
    folder = os.path.dirname(args.output)
    if folder:
        os.makedirs(folder, exist_ok=True)
    with open(args.output, "w", encoding="utf-8") as f:
        f.write(render_html(analysis))
    print(f"wrote explanation for {target['case_id']} to {args.output}")


if __name__ == "__main__":
    main()
