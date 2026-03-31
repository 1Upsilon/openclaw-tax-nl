# 🇳🇱 OpenClaw Tax NL — Dutch Tax Advisor

Dutch personal tax calculator with LLM-powered advice. Covers Box 1 (income), Box 2 (DGA), Box 3 (wealth tax), and more.

## Features

- **Box 1**: Income from work, freelance, eigenwoningforfait, mortgage interest deduction, self-employed deductions
- **Box 2**: DGA salary/dividend optimization, substantial shareholding tax
- **Box 3**: Wealth tax (vermogensrendementsheffing), green investment exemption, crypto taxation
- **Heffingskortingen**: Algemene heffingskorting, arbeidskorting
- **Marginal rate calculator**: What does earning one more euro cost?
- **Timing advice**: When to sell/buy relative to peildatum (Jan 1)
- **Tax-loss harvesting**: Advice on realizing losses
- **DGA optimization**: Optimal salary/dividend split
- **DeGiro parser**: Upload DeGiro annual statements (CSV)
- **LLM advice**: Natural language explanations via xiaomi/mimo-v2-pro (OpenRouter)

## Tax Years

- ✅ 2025 rates
- ✅ 2024 rates

## Setup

```bash
pip install -r requirements.txt
# Optional: set OpenRouter key for LLM advice
export OPENROUTER_API_KEY=sk-or-...
# Run server
python -m backend.app
```

Server starts at http://localhost:8300

## API Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/` | GET | Web UI |
| `/api/calculate` | POST | Calculate total tax |
| `/api/marginal-rate` | POST | Marginal rate calculator |
| `/api/advice/timing/sell` | POST | When to sell stocks |
| `/api/advice/timing/buy` | POST | When to buy |
| `/api/advice/dga` | POST | DGA optimization |
| `/api/advice/tax-loss-harvesting` | POST | Tax-loss harvesting |
| `/api/advice` | POST | LLM-powered advice |
| `/api/degiro/upload` | POST | Parse DeGiro CSV |
| `/api/tax-rates/{year}` | GET | Get tax rates |

## Example

```python
import httpx

result = httpx.post("http://localhost:8300/api/calculate", json={
    "year": 2025,
    "is_partner": False,
    "box1": {"salary": 80000, "is_homeowner": True, "home_wow": 400000, "mortgage_interest_paid": 8000},
    "box2": {"dga_salary": 0, "dividend_received": 0},
    "box3": {"savings": 100000, "investments": 50000, "crypto": 10000},
}).json()

print(f"Total tax: €{result['total_tax']:,.2f}")
print(f"Effective rate: {result['effective_rate']}%")

# Every calculation step is auditable:
for step in result['calculation_steps']:
    print(f"  {step['name']}: {step['formula']} → €{step['result']:,.2f}")
```

## Tests

```bash
PYTHONPATH=. python3 -m pytest tests/ -v
```

## Disclaimer

⚠️ **This is not certified tax advice.** All calculations are indicative based on published tax rates. Consult a licensed tax advisor (belastingadviseur) for final decisions. The creators accept no liability for tax decisions made using this tool.

## License

MIT
