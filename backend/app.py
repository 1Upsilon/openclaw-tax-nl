"""OpenClaw Tax NL — Dutch Tax Advisor API."""

from __future__ import annotations
import os
import json
from fastapi import FastAPI, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse
from pydantic import BaseModel
from typing import Optional

from backend.tax_engine import (
    Box1Input, Box2Input, Box3Input, TaxResult,
    calculate_total_tax, calculate_box1, calculate_box2, calculate_box3,
    calculate_marginal_rate, TAX_RATES,
)
from backend.degiro import parse_degiro_csv

OPENROUTER_KEY = os.getenv("OPENROUTER_API_KEY", "")
MIMO_MODEL = "xiaomi/mimo-v2-pro"

app = FastAPI(title="OpenClaw Tax NL", version="0.1.0")
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_credentials=True, allow_methods=["*"], allow_headers=["*"])


# ── Models ────────────────────────────────────────────────────

class TaxInput(BaseModel):
    year: int = 2025
    is_partner: bool = False
    box1: dict = {}
    box2: dict = {}
    box3: dict = {}

class AdviceRequest(BaseModel):
    question: str
    tax_result: Optional[dict] = None

class TimingAdvice(BaseModel):
    action: str  # sell, buy, hold
    target_date: str
    reasoning: str
    estimated_saving: float = 0.0


# ── Routes ────────────────────────────────────────────────────

@app.get("/api/health")
async def health():
    return {"status": "ok", "version": "0.1.0", "tax_years": list(TAX_RATES.keys())}

@app.post("/api/calculate")
async def calculate_tax(body: TaxInput):
    """Calculate total tax liability."""
    box1 = Box1Input(**body.box1) if body.box1 else Box1Input()
    box2 = Box2Input(**body.box2) if body.box2 else Box2Input()
    box3 = Box3Input(**body.box3) if body.box3 else Box3Input()

    result = calculate_total_tax(box1, box2, box3, body.year, body.is_partner)

    return {
        "year": body.year,
        "is_partner": body.is_partner,
        "box1": result.box1,
        "box2": result.box2,
        "box3": result.box3,
        "total_tax": result.total_tax,
        "effective_rate": result.effective_rate,
        "marginal_rate": result.marginal_rate,
        "calculation_steps": result.calculation_steps,
        "disclaimer": "This is not certified tax advice. Consult a tax professional.",
    }

@app.post("/api/marginal-rate")
async def marginal_rate(income: float = 0, additional: float = 1.0, year: int = 2025, box: int = 1):
    """Calculate marginal tax rate."""
    return calculate_marginal_rate(income, additional, year, box)

@app.post("/api/advice/timing/sell")
async def timing_sell(
    portfolio_value: float,
    current_date: str = "2025-06-01",
    year: int = 2025,
    unrealized_gains: float = 0,
):
    """Advice on when to sell stocks relative to Box 3 peildatum."""
    month = int(current_date.split("-")[1]) if "-" in current_date else 6

    if month <= 10:
        # Sell before Jan 1 to reduce Box 3 assets at peildatum
        return TimingAdvice(
            action="sell",
            target_date=f"{year}-12-31",
            reasoning=f"Selling before Dec 31 reduces your Box 3 taxable wealth on the peildatum (Jan 1, {year+1}). "
                      f"Portfolio value of €{portfolio_value:,.0f} would be reduced, lowering your wealth tax.",
            estimated_saving=round(portfolio_value * 0.33 * 0.0604 * 0.36, 2),  # investment portion * return * tax rate
        )
    else:
        return TimingAdvice(
            action="hold",
            target_date=f"{year+1}-01-02",
            reasoning=f"You're past October. Selling now still counts toward this year's peildatum. "
                      f"Hold until Jan 2 to avoid affecting the current year's wealth tax.",
        )

@app.post("/api/advice/timing/buy")
async def timing_buy(
    purchase_amount: float,
    current_date: str = "2025-06-01",
    year: int = 2025,
):
    """Advice on when to buy property/investments relative to peildatum."""
    month = int(current_date.split("-")[1]) if "-" in current_date else 6

    if month <= 9:
        return TimingAdvice(
            action="buy",
            target_date=f"{year}-01-01",
            reasoning=f"Buying before Dec 31 means the asset (and any debt) is included in Box 3 at peildatum. "
                      f"If buying with debt, the net effect may be beneficial (debt reduces taxable wealth).",
        )
    else:
        return TimingAdvice(
            action="buy",
            target_date=f"{year}-12-31",
            reasoning="Buying late in the year still affects the current year's peildatum. Consider waiting until "
                      "early next year if you want to delay the Box 3 impact.",
        )

@app.post("/api/advice/dga")
async def dga_optimization(
    total_compensation: float = 100000,
    year: int = 2025,
):
    """Optimize DGA salary vs dividend split."""
    rates = TAX_RATES[year]
    min_salary = 56000  # 2025 minimum DGA salary

    best_salary = min_salary
    best_dividend = total_compensation - best_salary
    best_tax = float("inf")

    for salary_pct in range(40, 101, 5):
        salary = max(min_salary, total_compensation * salary_pct / 100)
        dividend = total_compensation - salary
        if dividend < 0:
            continue

        b1_tax = calculate_box1(Box1Input(salary=salary), year)["net_tax"]
        b2_tax = calculate_box2(Box2Input(dga_salary=salary, dividend_received=dividend), year)["tax"]
        total = b1_tax + b2_tax

        if total < best_tax:
            best_tax = total
            best_salary = salary
            best_dividend = dividend

    return {
        "total_compensation": total_compensation,
        "optimal_salary": round(best_salary, 2),
        "optimal_dividend": round(best_dividend, 2),
        "estimated_total_tax": round(best_tax, 2),
        "estimated_saving_vs_100pct_salary": round(
            calculate_box1(Box1Input(salary=total_compensation), year)["net_tax"] - best_tax, 2),
        "reasoning": f"Optimal split: {round(best_salary/total_compensation*100)}% salary, "
                     f"{round(best_dividend/total_compensation*100)}% dividend. "
                     f"Box 1 tax on salary + Box 2 tax on dividend.",
    }

@app.post("/api/advice/tax-loss-harvesting")
async def tax_loss_harvesting(
    unrealized_losses: float,
    unrealized_gains: float,
    portfolio_value: float,
    current_date: str = "2025-06-01",
    year: int = 2025,
):
    """Tax-loss harvesting advice for Box 3."""
    month = int(current_date.split("-")[1]) if "-" in current_date else 6

    return {
        "unrealized_losses": unrealized_losses,
        "unrealized_gains": unrealized_gains,
        "advice": (
            f"In the Netherlands (Box 3), losses are NOT deductible against other income. "
            f"However, selling losing positions before Dec 31 reduces your portfolio value "
            f"at peildatum (Jan 1), which lowers your Box 3 wealth tax. "
            f"Estimated saving: €{round(unrealized_losses * 0.33 * 0.0604 * 0.36, 2)} "
            f"(from reduced investment portion in fictional return calculation)."
        ),
        "sell_before": f"{year}-12-31" if month <= 10 else f"{year+1}-12-31",
    }

@app.post("/api/degiro/upload")
async def upload_degiro(file: UploadFile = File(...), peildatum: str = "01-01"):
    """Parse DeGiro annual statement."""
    content = (await file.read()).decode("utf-8", errors="replace")
    report = parse_degiro_csv(content, peildatum)
    return report.summary

@app.post("/api/advice")
async def get_advice(body: AdviceRequest):
    """LLM-powered tax advice using xiaomi/mimo-v2-pro via OpenRouter."""
    if not OPENROUTER_KEY:
        return {"advice": "LLM advice unavailable. Set OPENROUTER_API_KEY to enable.", "model": MIMO_MODEL}

    import httpx
    system_prompt = """You are a Dutch tax advisor. Provide clear, practical tax advice based on Dutch tax law (2024-2025).
Always:
- Show calculations step by step
- Mention relevant rules and thresholds
- Recommend consulting a tax professional for final decisions
- Be specific about dates and amounts
Never:
- Give advice that could be illegal
- Guarantee outcomes
- Omit the disclaimer that this is not certified tax advice"""

    user_prompt = f"Question: {body.question}\n\n"
    if body.tax_result:
        user_prompt += f"Current tax calculation results:\n{json.dumps(body.tax_result, indent=2)}\n\n"

    try:
        async with httpx.AsyncClient(timeout=30) as client:
            resp = await client.post(
                "https://openrouter.ai/api/v1/chat/completions",
                headers={"Authorization": f"Bearer {OPENROUTER_KEY}", "Content-Type": "application/json"},
                json={"model": MIMO_MODEL, "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ], "max_tokens": 1500, "temperature": 0.3},
            )
            resp.raise_for_status()
            data = resp.json()
            advice_text = data["choices"][0]["message"]["content"]
            return {"advice": advice_text, "model": MIMO_MODEL}
    except Exception as e:
        return {"advice": f"LLM request failed: {e}", "model": MIMO_MODEL}

@app.get("/api/tax-rates/{year}")
async def get_tax_rates(year: int):
    """Get tax rates for a specific year."""
    if year not in TAX_RATES:
        return {"error": f"Year {year} not available. Available: {list(TAX_RATES.keys())}"}
    return TAX_RATES[year]


# ── Web UI ────────────────────────────────────────────────────

@app.get("/", response_class=HTMLResponse)
async def web_ui():
    return """<!DOCTYPE html><html><head><meta charset="utf-8"><title>OpenClaw Tax NL</title>
<style>*{box-sizing:border-box;margin:0;padding:0}body{font-family:system-ui;max-width:900px;margin:0 auto;padding:24px;background:#f9fafb}
h1{font-size:28px;margin-bottom:8px}h2{font-size:20px;margin:24px 0 12px;border-bottom:2px solid #e5e7eb;padding-bottom:8px}
.card{background:#fff;border:1px solid #e5e7eb;border-radius:8px;padding:16px;margin:12px 0}
label{display:block;font-size:14px;font-weight:600;margin:4px 0}input,select{width:100%;padding:8px;border:1px solid #d1d5db;border-radius:6px;margin-bottom:8px}
button{background:#1e3a5f;color:#fff;border:none;padding:10px 20px;border-radius:6px;cursor:pointer;font-size:14px}
button:hover{background:#2563eb}.result{background:#f0fdf4;border:1px solid #86efac;border-radius:8px;padding:16px;margin:16px 0}
.step{font-size:13px;color:#6b7280;margin:4px 0;padding:4px 8px;background:#f9fafb;border-radius:4px}
.metric{display:inline-block;margin:0 16px 0 0}.metric-value{font-size:28px;font-weight:700}
.metric-label{font-size:12px;color:#6b7280}.disclaimer{background:#fef3c7;border:1px solid #fbbf24;border-radius:8px;padding:12px;margin:16px 0;font-size:13px}
</style></head><body>
<h1>🇳🇱 OpenClaw Tax NL</h1>
<p>Dutch personal tax calculator — 2024 & 2025 rates</p>
<div class="disclaimer">⚠️ This is not certified tax advice. All calculations are indicative. Consult a licensed tax advisor (belastingadviseur) for final decisions.</div>

<h2>Box 1: Income from Work</h2>
<div class="card">
<label>Salary (bruto)</label><input id="salary" type="number" value="60000">
<label>Freelance Income</label><input id="freelance" type="number" value="0">
<label>Other Work Income</label><input id="other" type="number" value="0">
<label>Self-employed?</label><select id="selfemp"><option value="no">No</option><option value="yes">Yes (1225+ hours)</option></select>
</div>

<h2>Box 1: Home Ownership</h2>
<div class="card">
<label>Homeowner?</label><select id="homeowner"><option value="no">No</option><option value="yes">Yes</option></select>
<label>WOZ Value</label><input id="woz" type="number" value="0">
<label>Mortgage Interest Paid</label><input id="mortgage" type="number" value="0">
</div>

<h2>Box 2: Substantial Shareholding</h2>
<div class="card">
<label>DGA Salary</label><input id="dga" type="number" value="0">
<label>Dividend Received</label><input id="dividend" type="number" value="0">
</div>

<h2>Box 3: Savings & Investments</h2>
<div class="card">
<label>Savings (Dec 31)</label><input id="savings" type="number" value="50000">
<label>Investments (Dec 31)</label><input id="investments" type="number" value="0">
<label>Crypto (Dec 31)</label><input id="crypto" type="number" value="0">
<label>Real Estate (other, WOZ)</label><input id="realestate" type="number" value="0">
<label>Debts</label><input id="debts" type="number" value="0">
<label>Green Investments</label><input id="green" type="number" value="0">
<label>Partner?</label><select id="partner"><option value="no">No</option><option value="yes">Yes</option></select>
</div>

<h2>Tax Year</h2>
<div class="card">
<label>Year</label><select id="year"><option value="2025">2025</option><option value="2024">2024</option></select>
</div>

<button onclick="calculate()">Calculate Tax</button>

<div id="result"></div>

<script>
async function calculate() {
    const body = {
        year: parseInt(document.getElementById('year').value),
        is_partner: document.getElementById('partner').value === 'yes',
        box1: {
            salary: +document.getElementById('salary').value,
            freelance_income: +document.getElementById('freelance').value,
            other_work_income: +document.getElementById('other').value,
            is_self_employed: document.getElementById('selfemp').value === 'yes',
            hours_self_employed: document.getElementById('selfemp').value === 'yes' ? 1225 : 0,
            is_home_owner: document.getElementById('homeowner').value === 'yes',
            home_wow: +document.getElementById('woz').value,
            mortgage_interest_paid: +document.getElementById('mortgage').value,
        },
        box2: {
            dga_salary: +document.getElementById('dga').value,
            dividend_received: +document.getElementById('dividend').value,
        },
        box3: {
            savings: +document.getElementById('savings').value,
            investments: +document.getElementById('investments').value,
            crypto: +document.getElementById('crypto').value,
            real_estate_other: +document.getElementById('realestate').value,
            debts: +document.getElementById('debts').value,
            green_investments: +document.getElementById('green').value,
            is_partner: document.getElementById('partner').value === 'yes',
        },
    };
    const res = await fetch('/api/calculate', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify(body)});
    const d = await res.json();
    let html = '<div class="result">';
    html += '<div class="metric"><div class="metric-value">€' + d.total_tax.toLocaleString() + '</div><div class="metric-label">Total Tax</div></div>';
    html += '<div class="metric"><div class="metric-value">' + d.effective_rate + '%</div><div class="metric-label">Effective Rate</div></div>';
    html += '<div class="metric"><div class="metric-value">' + d.marginal_rate + '%</div><div class="metric-label">Marginal Rate</div></div>';
    html += '<h3>Box 1: €' + d.box1.net_tax.toLocaleString() + '</h3>';
    html += '<h3>Box 2: €' + d.box2.tax.toLocaleString() + '</h3>';
    html += '<h3>Box 3: €' + d.box3.tax.toLocaleString() + '</h3>';
    html += '<h3>Calculation Steps</h3>';
    d.calculation_steps.forEach(s => {
        html += '<div class="step"><strong>' + s.name + '</strong>: ' + s.formula + ' → €' + s.result.toLocaleString();
        if (s.explanation) html += ' <em>(' + s.explanation + ')</em>';
        html += '</div>';
    });
    html += '</div>';
    document.getElementById('result').innerHTML = html;
}
</script>
</body></html>"""

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8300)
