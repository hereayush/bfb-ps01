"""Generate a 3D motion glassmorphic bilingual (English & Hindi) UI for PS-01 Paycheque Finder."""

import argparse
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
    "thin_file_unverified_round_credit": (
        "Ignored (thin-data safety): isolated round-amount UPI transfer",
        "छोड़ा गया (कम डेटा सुरक्षा): बिना कार्य विवरण वाला एकमुश्त यूपीआई ट्रांसफर",
    ),
    "supplier_passthrough": (
        "Ignored: supplier / distributor pass-through, not earned income",
        "छोड़ा गया: आपूर्तिकर्ता / वितरक पास-थ्रू, अर्जित आय नहीं",
    ),
    "non_recurring_credit": (
        "Ignored: did not repeat across enough months",
        "छोड़ा गया: पर्याप्त महीनों में नियमित रूप से नहीं दिखा",
    ),
}

THIN_DETAILS = {
    "single_month": {
        "badge_en": "THIN-DATA MODE · 1 MONTH",
        "badge_hi": "कम डेटा मोड · 1 महीना",
        "can_en": "Observe current-month work/business inflows, active EMI debits, and filter obvious loans, refunds, and P2P gifts.",
        "can_hi": "इस महीने की आय, सक्रिय ईएमआई देख सकते हैं और स्पष्ट लोन, रिफंड व व्यक्तिगत ट्रांसफर हटा सकते हैं।",
        "cannot_en": "Confirm multi-month income repeatability or seasonal swings. A 10% safety haircut and 60% lower bound are applied.",
        "cannot_hi": "कई महीनों की स्थिरता या मौसमी उतार-चढ़ाव की पुष्टि नहीं कर सकते। 10% सुरक्षा कटौती और 60% न्यूनतम सीमा लागू है।",
    },
    "two_months": {
        "badge_en": "THIN-DATA MODE · 2 MONTHS",
        "badge_hi": "कम डेटा मोड · 2 महीने",
        "can_en": "Check basic 2-month repeatability across sources and verify active EMI obligations.",
        "can_hi": "2 महीनों की दोहराव वाली आय और सक्रिय ईएमआई की जांच कर सकते हैं।",
        "cannot_en": "Rule out short-term seasonal spikes across a full cycle. A 10% safety haircut and 60% lower bound apply.",
        "cannot_hi": "पूरे चक्र के मौसमी उतार-चढ़ाव को पूरी तरह नहीं आंका जा सकता। 10% सुरक्षा कटौती लागू है।",
    },
    "partial_latest_month": {
        "badge_en": "PARTIAL-DATA MODE · LATEST MONTH INCOMPLETE",
        "badge_hi": "आंशिक डेटा मोड · अंतिम महीना अधूरा",
        "can_en": "Estimate baseline income from earlier complete months and detect active EMIs without mid-month distortion.",
        "can_hi": "पिछले पूर्ण महीनों से स्थिर आय का अनुमान और सक्रिय ईएमआई की पहचान कर सकते हैं।",
        "cannot_en": "Verify full-month earnings for the truncated final month (excluded from the percentile baseline).",
        "cannot_hi": "अधूरे अंतिम महीने की पूरी आय की पुष्टि नहीं की जा सकती (इसे गणना से अलग रखा गया है)।",
    },
    "no_transactions": {
        "badge_en": "NO DATA · EMPTY STATEMENT",
        "badge_hi": "डेटा उपलब्ध नहीं · खाली विवरण",
        "can_en": "Nothing — no transactions were provided in this statement.",
        "can_hi": "कुछ नहीं — इस विवरण में कोई लेन-देन उपलब्ध नहीं है।",
        "cannot_en": "Estimate monthly income, lower bound, or EMI repayment capacity.",
        "cannot_hi": "मासिक आय, न्यूनतम सीमा या ईएमआई क्षमता का अनुमान नहीं लगाया जा सकता।",
    },
}


def _serialize_analysis(analysis):
    reason_key = analysis["thin_reason"]
    if reason_key in THIN_DETAILS:
        status = dict(THIN_DETAILS[reason_key])
        status["is_warn"] = True
    else:
        m = analysis["months_available"]
        status = {
            "is_warn": False,
            "badge_en": f"FULL-DATA MODE · {m} MONTHS",
            "badge_hi": f"पूर्ण डेटा मोड · {m} महीने",
            "can_en": "Verify recurring income sources across months, filter seasonal spikes (40th-percentile baseline), and confirm active EMIs.",
            "can_hi": "कई महीनों के नियमित आय स्रोत, मौसमी उछाल (40वां प्रतिशतक आधार) और सक्रिय ईएमआई की पुष्टि कर सकते हैं।",
            "cannot_en": "Predict sudden future job loss or unlabelled cash-only earnings outside the bank statement.",
            "cannot_hi": "भविष्य में अचानक आय रुकने या बैंक के बाहर नकद कमाई का अनुमान नहीं लगाया जा सकता।",
        }

    def fmt_tx(items, is_emi=False):
        out = []
        for item in items:
            t = item if is_emi else item[0]
            tag = None if is_emi else item[1]
            if is_emi:
                en, hi = "Active recurring EMI debit", "सक्रिय नियमित ईएमआई कटौती"
            else:
                en, hi = REASON_TEXT.get(tag, (tag, tag))
            out.append({
                "date": t["date"],
                "amount": t["amount"],
                "mode": t.get("mode", ""),
                "narration": t["narration"],
                "en": en,
                "hi": hi,
            })
        return out

    return {
        "case_id": analysis["case_id"],
        "months_available": analysis["months_available"],
        "stable": round(analysis["stable_monthly_income"], 2),
        "lower": round(analysis["income_lower_bound"], 2),
        "emi": round(analysis["existing_emi"], 2),
        "max_emi": round(analysis["max_emi"], 2),
        "status": status,
        "counted": fmt_tx(analysis["counted_transactions"]),
        "ignored": fmt_tx(analysis["ignored_transactions"]),
        "emis": fmt_tx(analysis["emi_transactions"], is_emi=True),
    }


def render_html(analyses):
    payload = json.dumps([_serialize_analysis(a) for a in analyses], ensure_ascii=False)
    return f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>PS-01 Paycheque Finder · 3D Motion Explainer</title>
<style>
  :root {{
    --bg: #050814;
    --glass: rgba(17, 25, 46, 0.68);
    --glass-hi: rgba(30, 41, 72, 0.78);
    --border: rgba(255, 255, 255, 0.11);
    --ink: #f8fafc;
    --muted: #94a3b8;
    --cyan: #22d3ee;
    --indigo: #818cf8;
    --emerald: #34d399;
    --amber: #fbbf24;
    --rose: #fb7185;
  }}
  * {{ box-sizing: border-box; }}
  body {{
    margin: 0; padding: 22px; min-height: 100vh;
    font-family: 'Segoe UI', system-ui, -apple-system, sans-serif;
    background: var(--bg); color: var(--ink);
    overflow-x: hidden; position: relative;
  }}
  /* Ambient 3D floating light orbs */
  .orb {{
    position: fixed; border-radius: 50%; filter: blur(90px); opacity: 0.38;
    pointer-events: none; z-index: 0; animation: floatOrb 14s ease-in-out infinite alternate;
  }}
  .orb.a {{ width: 420px; height: 420px; background: radial-gradient(circle, #4f46e5, transparent 70%); top: -110px; left: -90px; }}
  .orb.b {{ width: 380px; height: 380px; background: radial-gradient(circle, #06b6d4, transparent 70%); bottom: -120px; right: -80px; animation-delay: -5s; }}
  .orb.c {{ width: 280px; height: 280px; background: radial-gradient(circle, #10b981, transparent 70%); top: 38%; left: 45%; opacity: 0.2; animation-delay: -9s; }}
  @keyframes floatOrb {{
    0% {{ transform: translate3d(0, 0, 0) scale(1); }}
    100% {{ transform: translate3d(35px, -28px, 0) scale(1.12); }}
  }}
  @keyframes riseIn {{
    from {{ opacity: 0; transform: translate3d(0, 18px, 0) scale(0.985); }}
    to {{ opacity: 1; transform: translate3d(0, 0, 0) scale(1); }}
  }}

  .shell {{
    position: relative; z-index: 1; max-width: 1260px; margin: 0 auto;
    background: linear-gradient(160deg, rgba(15, 23, 42, 0.85), rgba(9, 13, 28, 0.92));
    border: 1px solid var(--border); border-radius: 22px;
    backdrop-filter: blur(22px);
    box-shadow: 0 30px 80px rgba(0, 0, 0, 0.6), inset 0 1px 0 rgba(255, 255, 255, 0.12);
    overflow: hidden; animation: riseIn 0.6s cubic-bezier(0.22, 1, 0.36, 1) both;
  }}

  .topbar {{
    padding: 18px 26px; display: flex; justify-content: space-between; align-items: center;
    flex-wrap: wrap; gap: 14px; border-bottom: 1px solid var(--border);
    background: linear-gradient(90deg, rgba(79, 70, 229, 0.16), rgba(6, 182, 212, 0.08));
  }}
  .brand h1 {{
    margin: 0; font-size: 19px; font-weight: 800; letter-spacing: -0.02em;
    background: linear-gradient(90deg, #fff, #a5f3fc); -webkit-background-clip: text; -webkit-text-fill-color: transparent;
  }}
  .brand p {{ margin: 4px 0 0; font-size: 12.5px; color: var(--muted); }}
  .controls {{ display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }}
  select {{
    background: rgba(15, 23, 42, 0.9); color: #fff; border: 1px solid rgba(255,255,255,0.16);
    border-radius: 10px; padding: 7px 12px; font-size: 12.5px; cursor: pointer; outline: none;
  }}
  .seg {{
    display: inline-flex; background: rgba(5, 8, 20, 0.8);
    border: 1px solid var(--border); border-radius: 10px; padding: 3px;
  }}
  .seg button {{
    background: transparent; color: var(--muted); border: 0; padding: 6px 12px;
    font-size: 12px; border-radius: 7px; cursor: pointer; font-weight: 700;
    transition: all 0.25s cubic-bezier(0.22, 1, 0.36, 1);
  }}
  .seg button.active {{
    background: linear-gradient(135deg, #4f46e5, #06b6d4); color: #fff;
    box-shadow: 0 4px 14px rgba(6, 182, 212, 0.35);
  }}

  .body {{ padding: 22px 26px; }}

  /* 3D Perspective KPI Deck */
  .kpis {{
    display: grid; grid-template-columns: repeat(4, 1fr); gap: 16px;
    perspective: 1100px;
  }}
  @media (max-width: 920px) {{ .kpis {{ grid-template-columns: repeat(2, 1fr); }} }}
  .kpi {{
    position: relative; background: var(--glass); border: 1px solid var(--border);
    border-radius: 16px; padding: 16px 18px;
    transform-style: preserve-3d;
    transition: transform 0.22s cubic-bezier(0.22, 1, 0.36, 1), box-shadow 0.22s ease, border-color 0.22s ease;
    box-shadow: 0 14px 30px rgba(0, 0, 0, 0.35), inset 0 1px 0 rgba(255, 255, 255, 0.12);
    overflow: hidden;
  }}
  .kpi::before {{
    content: ""; position: absolute; inset: 0; border-radius: 16px; pointer-events: none;
    background: radial-gradient(320px circle at var(--mx, 50%) var(--my, 0%), rgba(255,255,255,0.14), transparent 55%);
    opacity: 0; transition: opacity 0.25s;
  }}
  .kpi:hover::before {{ opacity: 1; }}
  .kpi:hover {{ border-color: rgba(255,255,255,0.28); box-shadow: 0 22px 44px rgba(0, 0, 0, 0.55); }}
  .kpi .lbl {{ font-size: 11.5px; color: var(--muted); font-weight: 600; transform: translateZ(14px); line-height: 1.4; }}
  .kpi .val {{ font-size: 27px; font-weight: 800; margin-top: 8px; letter-spacing: -0.02em; transform: translateZ(26px); }}
  .kpi.c1 .val {{ color: var(--cyan); text-shadow: 0 0 22px rgba(34, 211, 238, 0.35); }}
  .kpi.c2 .val {{ color: var(--emerald); text-shadow: 0 0 22px rgba(52, 211, 153, 0.35); }}
  .kpi.c3 .val {{ color: var(--amber); text-shadow: 0 0 22px rgba(251, 191, 36, 0.3); }}
  .kpi.c4 .val {{ color: var(--indigo); text-shadow: 0 0 22px rgba(129, 140, 248, 0.35); }}

  /* Affordability 3D Bar */
  .bar-card {{
    margin-top: 16px; background: var(--glass); border: 1px solid var(--border);
    border-radius: 14px; padding: 14px 18px;
  }}
  .bar-head {{ display: flex; justify-content: space-between; font-size: 12px; color: var(--muted); margin-bottom: 10px; font-weight: 600; }}
  .bar-track {{
    height: 12px; background: rgba(255, 255, 255, 0.07); border-radius: 999px;
    overflow: hidden; display: flex; box-shadow: inset 0 2px 6px rgba(0,0,0,0.6);
  }}
  .bar-emi {{
    background: linear-gradient(90deg, #f59e0b, #fbbf24); height: 100%;
    transition: width 0.65s cubic-bezier(0.22, 1, 0.36, 1);
    box-shadow: 0 0 14px rgba(251, 191, 36, 0.5);
  }}
  .bar-headroom {{
    background: linear-gradient(90deg, #10b981, #22d3ee); height: 100%;
    transition: width 0.65s cubic-bezier(0.22, 1, 0.36, 1);
    box-shadow: 0 0 14px rgba(34, 211, 238, 0.45);
  }}

  /* Thin-Data Banner */
  .status {{
    margin-top: 16px; border-radius: 14px; padding: 15px 18px; border: 1px solid;
    backdrop-filter: blur(12px);
  }}
  .status.warn {{ background: rgba(245, 158, 11, 0.10); border-color: rgba(251, 191, 36, 0.45); }}
  .status.ok {{ background: rgba(16, 185, 129, 0.10); border-color: rgba(52, 211, 153, 0.4); }}
  .badge {{
    display: inline-block; font-size: 11px; font-weight: 800; padding: 4px 10px;
    border-radius: 999px; letter-spacing: 0.04em; margin-bottom: 10px;
    background: rgba(255, 255, 255, 0.1); color: #fff;
  }}

  .two-col {{ display: grid; grid-template-columns: 1fr 1fr; gap: 16px; }}
  @media (max-width: 920px) {{ .two-col {{ grid-template-columns: 1fr; }} }}

  .panel {{
    margin-top: 16px; background: var(--glass); border: 1px solid var(--border);
    border-radius: 16px; overflow: hidden;
    box-shadow: 0 14px 32px rgba(0, 0, 0, 0.35);
  }}
  .panel-hd {{
    padding: 12px 16px; border-bottom: 1px solid var(--border);
    background: rgba(255, 255, 255, 0.03);
    display: flex; justify-content: space-between; align-items: center;
    font-size: 13px; font-weight: 700;
  }}
  .pill {{ font-size: 11px; padding: 3px 9px; border-radius: 999px; font-weight: 700; }}
  .pill.ok {{ background: rgba(16, 185, 129, 0.18); color: var(--emerald); }}
  .pill.bad {{ background: rgba(244, 63, 94, 0.18); color: var(--rose); }}

  .tbl-wrap {{ max-height: 290px; overflow-y: auto; }}
  table {{ width: 100%; border-collapse: collapse; font-size: 12px; }}
  th, td {{ padding: 9px 11px; border-bottom: 1px solid rgba(255, 255, 255, 0.05); text-align: left; vertical-align: top; }}
  th {{ position: sticky; top: 0; background: #0f172a; color: var(--muted); font-size: 10.5px; text-transform: uppercase; letter-spacing: 0.05em; z-index: 2; }}
  tr:hover td {{ background: rgba(255, 255, 255, 0.03); }}
  .num {{ text-align: right; font-weight: 700; white-space: nowrap; color: #f8fafc; }}
  code {{
    font-family: ui-monospace, SFMono-Regular, Consolas, monospace; font-size: 11px;
    background: rgba(255, 255, 255, 0.08); padding: 2px 6px; border-radius: 5px; color: #cbd5e1;
  }}
  .hi-txt {{ color: #cbd5e1; font-size: 11.5px; }}
  .lang-en .hi-only, .lang-hi .en-only {{ display: none; }}
</style>
</head>
<body class="lang-both">
<div class="orb a"></div><div class="orb b"></div><div class="orb c"></div>

<div class="shell">
  <div class="topbar">
    <div class="brand">
      <h1>PS-01 Paycheque Finder · <span class="en-only">Income &amp; Affordability Explainer</span> <span class="hi-only">आय और ऋण पात्रता</span></h1>
      <p id="subline"></p>
    </div>
    <div class="controls">
      <select id="caseSelect" aria-label="Select case"></select>
      <div class="seg" role="group" aria-label="Language">
        <button data-lang="both" class="active">Both / दोनों</button>
        <button data-lang="en">English</button>
        <button data-lang="hi">हिन्दी</button>
      </div>
    </div>
  </div>

  <div class="body">
    <div class="kpis">
      <div class="kpi c1" data-tilt>
        <div class="lbl"><span class="en-only">Stable Monthly Income</span><span class="hi-only">स्थिर मासिक आय</span></div>
        <div class="val" id="vStable"></div>
      </div>
      <div class="kpi c2" data-tilt>
        <div class="lbl"><span class="en-only">Conservative Lower Bound</span><span class="hi-only">न्यूनतम सुरक्षित आय</span></div>
        <div class="val" id="vLower"></div>
      </div>
      <div class="kpi c3" data-tilt>
        <div class="lbl"><span class="en-only">Existing Monthly EMI</span><span class="hi-only">मौजूदा मासिक ईएमआई</span></div>
        <div class="val" id="vEmi"></div>
      </div>
      <div class="kpi c4" data-tilt>
        <div class="lbl"><span class="en-only">Max Recommended EMI (28%)</span><span class="hi-only">अधिकतम अनुशंसित ईएमआई (28%)</span></div>
        <div class="val" id="vMax"></div>
      </div>
    </div>

    <div class="bar-card">
      <div class="bar-head">
        <span><span class="en-only">EMI Affordability Share of Income</span><span class="hi-only">आय में ईएमआई अनुपात</span></span>
        <span id="barPct"></span>
      </div>
      <div class="bar-track">
        <div class="bar-emi" id="barEmi"></div>
        <div class="bar-headroom" id="barMax"></div>
      </div>
    </div>

    <div class="status" id="statusBox">
      <div class="badge" id="statusBadge"></div>
      <div class="two-col" style="font-size:12.5px; line-height:1.55;">
        <div>
          <strong>✓ <span class="en-only">What we CAN conclude:</span><span class="hi-only">हम क्या निष्कर्ष निकाल सकते हैं:</span></strong><br>
          <span class="en-only" id="canEn"></span><br class="en-only">
          <span class="hi-only hi-txt" id="canHi"></span>
        </div>
        <div>
          <strong>⚠ <span class="en-only">What we CANNOT conclude:</span><span class="hi-only">हम क्या पुष्टि नहीं कर सकते:</span></strong><br>
          <span class="en-only" id="cannotEn"></span><br class="en-only">
          <span class="hi-only hi-txt" id="cannotHi"></span>
        </div>
      </div>
    </div>

    <div class="two-col">
      <div class="panel">
        <div class="panel-hd">
          <span><span class="en-only">Relied-Upon Income</span> <span class="hi-only">आय में शामिल लेन-देन</span></span>
          <span class="pill ok" id="countedBadge"></span>
        </div>
        <div class="tbl-wrap">
          <table>
            <thead><tr><th>Date</th><th class="num">Amount</th><th>Narration</th><th>Reason / कारण</th></tr></thead>
            <tbody id="countedBody"></tbody>
          </table>
        </div>
      </div>

      <div class="panel">
        <div class="panel-hd">
          <span><span class="en-only">Ignored Credits &amp; Active EMIs</span> <span class="hi-only">छोड़े गए क्रेडिट व ईएमआई</span></span>
          <span class="pill bad" id="ignoredBadge"></span>
        </div>
        <div class="tbl-wrap">
          <table>
            <thead><tr><th>Date</th><th class="num">Amount</th><th>Narration</th><th>Reason / कारण</th></tr></thead>
            <tbody id="otherBody"></tbody>
          </table>
        </div>
      </div>
    </div>
  </div>
</div>

<script>
const CASES = {payload};
const inr = v => '₹' + Math.round(v).toLocaleString('en-IN');

function animateVal(el, target) {{
  const start = performance.now();
  const dur = 480;
  function step(now) {{
    const p = Math.min(1, (now - start) / dur);
    const ease = 1 - Math.pow(1 - p, 3);
    el.textContent = inr(target * ease);
    if (p < 1) requestAnimationFrame(step);
  }}
  requestAnimationFrame(step);
}}

function renderRows(list, emptyText) {{
  if (!list.length) return `<tr><td colspan="4" style="text-align:center;color:#94a3b8;">${{emptyText}}</td></tr>`;
  return list.slice(0, 40).map(x => `
    <tr>
      <td style="white-space:nowrap;">${{x.date}}</td>
      <td class="num">${{inr(x.amount)}}</td>
      <td><code>${{x.narration}}</code></td>
      <td><span class="en-only">${{x.en}}</span><br class="en-only"><span class="hi-only hi-txt">${{x.hi}}</span></td>
    </tr>`).join('');
}}

function showCase(idx) {{
  const c = CASES[idx];
  document.getElementById('subline').innerHTML = `Case <strong>${{c.case_id}}</strong> · ${{c.months_available}} month(s) analysed`;
  animateVal(document.getElementById('vStable'), c.stable);
  animateVal(document.getElementById('vLower'), c.lower);
  animateVal(document.getElementById('vEmi'), c.emi);
  animateVal(document.getElementById('vMax'), c.max_emi);

  const emiPct = c.stable > 0 ? Math.min(100, (c.emi / c.stable) * 100) : 0;
  const maxPct = c.stable > 0 ? Math.min(100 - emiPct, Math.max(0, ((c.max_emi - c.emi) / c.stable) * 100)) : 0;
  document.getElementById('barEmi').style.width = emiPct.toFixed(1) + '%';
  document.getElementById('barMax').style.width = maxPct.toFixed(1) + '%';
  document.getElementById('barPct').textContent = `Existing EMI: ${{emiPct.toFixed(0)}}% · Max EMI Cap: 28%`;

  const sb = document.getElementById('statusBox');
  sb.className = 'status ' + (c.status.is_warn ? 'warn' : 'ok');
  document.getElementById('statusBadge').innerHTML = `<span class="en-only">${{c.status.badge_en}}</span> <span class="hi-only">· ${{c.status.badge_hi}}</span>`;
  document.getElementById('canEn').textContent = c.status.can_en;
  document.getElementById('canHi').textContent = c.status.can_hi;
  document.getElementById('cannotEn').textContent = c.status.cannot_en;
  document.getElementById('cannotHi').textContent = c.status.cannot_hi;

  const sumCounted = c.counted.reduce((a, b) => a + b.amount, 0);
  const sumIgnored = c.ignored.reduce((a, b) => a + b.amount, 0);
  document.getElementById('countedBadge').textContent = `${{c.counted.length}} tx · ${{inr(sumCounted)}}`;
  document.getElementById('ignoredBadge').textContent = `${{c.ignored.length}} ignored (${{inr(sumIgnored)}}) · ${{c.emis.length}} EMI`;

  document.getElementById('countedBody').innerHTML = renderRows(c.counted, 'No recurring income / कोई नियमित आय नहीं');
  document.getElementById('otherBody').innerHTML = renderRows([...c.emis, ...c.ignored], 'None / कोई नहीं');
}}

/* Interactive 3D tilt + specular light follow */
document.querySelectorAll('[data-tilt]').forEach(card => {{
  card.addEventListener('mousemove', e => {{
    const r = card.getBoundingClientRect();
    const x = (e.clientX - r.left) / r.width;
    const y = (e.clientY - r.top) / r.height;
    card.style.setProperty('--mx', (x * 100).toFixed(1) + '%');
    card.style.setProperty('--my', (y * 100).toFixed(1) + '%');
    const rx = (0.5 - y) * 10;
    const ry = (x - 0.5) * 12;
    card.style.transform = `rotateX(${{rx.toFixed(2)}}deg) rotateY(${{ry.toFixed(2)}}deg) translateZ(6px)`;
  }});
  card.addEventListener('mouseleave', () => {{
    card.style.transform = 'rotateX(0deg) rotateY(0deg) translateZ(0px)';
  }});
}});

const sel = document.getElementById('caseSelect');
CASES.forEach((c, i) => {{
  const opt = document.createElement('option');
  opt.value = i;
  opt.textContent = `${{c.case_id}} (${{c.months_available}}m · ${{c.status.is_warn ? 'Thin/Partial' : 'Full'}})`;
  sel.appendChild(opt);
}});
sel.addEventListener('change', e => showCase(Number(e.target.value)));

document.querySelectorAll('.seg button').forEach(btn => {{
  btn.addEventListener('click', () => {{
    document.querySelectorAll('.seg button').forEach(b => b.classList.remove('active'));
    btn.classList.add('active');
    document.body.className = 'lang-' + btn.dataset.lang;
  }});
}});

showCase(0);
</script>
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

    selected = []
    if args.case_id:
        selected = [c for c in cases if c["case_id"] == args.case_id]
    else:
        thin_1m = next((c for c in cases if c.get("months_available") == 1), None)
        partial = next((c for c in cases if run.analyze_case(c)["is_partial_latest_month"]), None)
        full = next((c for c in cases if c.get("months_available", 0) >= 5 and not run.analyze_case(c)["is_partial_latest_month"]), None)
        for item in (thin_1m, partial, full):
            if item and item not in selected:
                selected.append(item)
        if not selected and cases:
            selected = [cases[0]]

    analyses = [run.analyze_case(c) for c in selected]
    folder = os.path.dirname(args.output)
    if folder:
        os.makedirs(folder, exist_ok=True)
    with open(args.output, "w", encoding="utf-8") as f:
        f.write(render_html(analyses))
    print(f"wrote explanation ({len(analyses)} case(s)) to {args.output}")


if __name__ == "__main__":
    main()
