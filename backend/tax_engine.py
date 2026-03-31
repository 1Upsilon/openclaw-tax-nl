"""Dutch Tax Calculation Engine — 2024 and 2025 rates.

All calculations are deterministic and auditable.
Every number shows its formula and inputs.

DISCLAIMER: This is not certified tax advice. Consult a tax professional.
"""

from __future__ import annotations
from dataclasses import dataclass, field, asdict
from typing import Optional
from enum import Enum

# ═══════════════════════════════════════════════════════════════
# TAX YEAR RATES
# ═══════════════════════════════════════════════════════════════

TAX_RATES = {
    2024: {
        # Box 1: Income tax brackets
        "box1_brackets": [75518, 75518],  # 36.97% up to 75518, 49.50% above
        "box1_rates": [0.3697, 0.4950],
        # Box 1: Deductions
        "algemene_heffingskorting_max": 3362,
        "algemene_heffingskorting_afbouw": 0.06107,
        "algemene_heffingskorting_afbouw_start": 24812,
        "arbeidskorting_max": 5052,
        "arbeidskorting_afbouw": 0.03337,
        "arbeidskorting_afbouw_start": 39959,
        "arbeidskorting_inbouw_start": 11491,
        "arbeidskorting_opbouw": 0.08425,
        # Box 1: Eigenwoningforfait
        "eigenwoningforfait_pct": 0.0035,  # For homes up to 1,200,000
        "eigenwoningforfait_pct_high": 0.0235,  # Above 1,200,000
        "eigenwoningforfait_threshold": 1200000,
        # Box 2: Substantial shareholding
        "box2_rate": 0.2450,  # 24.50% (combined)
        "box2_brackets": [67000],
        "box2_rates": [0.2450, 0.3300],
        # Box 3: Wealth tax
        "box3_vrijstelling": 57000,
        "box3_vrijstelling_partner": 114000,
        "box3_spaardeel_pct": 0.67,  # 67% savings
        "box3_beleggingsdeel_pct": 0.33,  # 33% investments
        "box3_spaarrendement": 0.0101,  # 1.01% fictional return
        "box3_beleggingsrendement": 0.0604,  # 6.04% fictional return
        "box3_belasting_pct": 0.36,  # 36% tax on fictional return
        "box3_groene_vrijstelling": 71406,  # Green investment exemption
        # Other
        "heffingvrij_vermogen": 57000,
        "zelfstandigenaftrek": 5030,
        "startersaftrek": 2123,
        "mkb_winstvrijstelling_pct": 0.14,
    },
    2025: {
        "box1_brackets": [76817, 76817],
        "box1_rates": [0.3582, 0.4950],
        "algemene_heffingskorting_max": 3362,
        "algemene_heffingskorting_afbouw": 0.06107,
        "algemene_heffingskorting_afbouw_start": 26312,
        "arbeidskorting_max": 5599,
        "arbeidskorting_afbouw": 0.03337,
        "arbeidskorting_afbouw_start": 41414,
        "arbeidskorting_inbouw_start": 11905,
        "arbeidskorting_opbouw": 0.08425,
        "eigenwoningforfait_pct": 0.0035,
        "eigenwoningforfait_pct_high": 0.0235,
        "eigenwoningforfait_threshold": 1200000,
        "box2_brackets": [67800],
        "box2_rates": [0.2450, 0.3300],
        "box3_vrijstelling": 57000,
        "box3_vrijstelling_partner": 114000,
        "box3_spaardeel_pct": 0.67,
        "box3_beleggingsdeel_pct": 0.33,
        "box3_spaarrendement": 0.0120,
        "box3_beleggingsrendement": 0.0604,
        "box3_belasting_pct": 0.36,
        "box3_groene_vrijstelling": 75146,
        "heffingvrij_vermogen": 57000,
        "zelfstandigenaftrek": 5030,
        "startersaftrek": 2123,
        "mkb_winstvrijstelling_pct": 0.14,
    },
}

# ═══════════════════════════════════════════════════════════════
# DATA MODELS
# ═══════════════════════════════════════════════════════════════

@dataclass
class CalculationStep:
    """Auditable calculation step showing formula and inputs."""
    name: str
    formula: str
    inputs: dict
    result: float
    explanation: str = ""

@dataclass
class Box1Input:
    # Income
    salary: float = 0.0
    freelance_income: float = 0.0
    other_work_income: float = 0.0
    # Home ownership
    home_wow: float = 0.0  # WOZ value
    mortgage_interest_paid: float = 0.0
    eigenwoningforfait_override: Optional[float] = None
    is_homeowner: bool = False
    # Deductions
    pension_contributions: float = 0.0
    giftenaftrek: float = 0.0
    zorgkosten: float = 0.0
    studiekosten: float = 0.0
    # Self-employed
    is_self_employed: bool = False
    hours_self_employed: int = 0  # Min 1225 for zelfstandigenaftrek
    is_starter: bool = False

@dataclass
class Box2Input:
    dga_salary: float = 0.0  # Minimum DGA salary
    dividend_received: float = 0.0
    shareholding_pct: float = 0.0  # % of shares
    share_value: float = 0.0  # Value of shares

@dataclass
class Box3Input:
    savings: float = 0.0
    investments: float = 0.0
    crypto: float = 0.0
    other_assets: float = 0.0
    debts: float = 0.0
    green_investments: float = 0.0
    is_partner: bool = False
    real_estate_other: float = 0.0  # Second property WOZ value
    real_estate_debt: float = 0.0  # Mortgage on second property

@dataclass
class TaxResult:
    box1: dict = field(default_factory=dict)
    box2: dict = field(default_factory=dict)
    box3: dict = field(default_factory=dict)
    total_tax: float = 0.0
    effective_rate: float = 0.0
    marginal_rate: float = 0.0
    calculation_steps: list[CalculationStep] = field(default_factory=list)

# ═══════════════════════════════════════════════════════════════
# BOX 1: INCOME FROM WORK AND HOME OWNERSHIP
# ═══════════════════════════════════════════════════════════════

def calculate_box1(box1: Box1Input, year: int = 2025, is_partner: bool = False) -> dict:
    """Calculate Box 1 tax. Returns dict with breakdown and steps."""
    rates = TAX_RATES[year]
    steps = []

    # 1. Total taxable income
    total_income = box1.salary + box1.freelance_income + box1.other_work_income
    steps.append(CalculationStep("Total work income", "salary + freelance + other",
                                 {"salary": box1.salary, "freelance": box1.freelance_income, "other": box1.other_work_income},
                                 total_income))

    # 2. Eigenwoningforfait (imputed rental value)
    ewf = 0.0
    if box1.is_homeowner and box1.home_wow > 0:
        if box1.eigenwoningforfait_override is not None:
            ewf = box1.eigenwoningforfait_override
        elif box1.home_wow <= rates["eigenwoningforfait_threshold"]:
            ewf = box1.home_wow * rates["eigenwoningforfait_pct"]
        else:
            ewf = rates["eigenwoningforfait_threshold"] * rates["eigenwoningforfait_pct"]
            ewf += (box1.home_wow - rates["eigenwoningforfait_threshold"]) * rates["eigenwoningforfait_pct_high"]
        steps.append(CalculationStep("Eigenwoningforfait", "WOZ × rate",
                                     {"WOZ": box1.home_wow, "rate": f"{rates['eigenwoningforfait_pct']*100:.2f}%"},
                                     ewf, f"Imputed rental value of home (WOZ: €{box1.home_wow:,.0f})"))

    # 3. Mortgage interest deduction
    mortgage_deduction = min(box1.mortgage_interest_paid, total_income + ewf)
    steps.append(CalculationStep("Mortgage interest deduction", "min(interest_paid, income+ewf)",
                                 {"interest_paid": box1.mortgage_interest_paid, "income_plus_ewf": total_income + ewf},
                                 mortgage_deduction))

    # 4. Net taxable income
    taxable = total_income + ewf - mortgage_deduction - box1.pension_contributions

    # Self-employed deductions
    if box1.is_self_employed and box1.hours_self_employed >= 1225:
        taxable -= rates["zelfstandigenaftrek"]
        steps.append(CalculationStep("Zelfstandigenaftrek", "fixed amount",
                                     {"hours": box1.hours_self_employed}, rates["zelfstandigenaftrek"],
                                     "Self-employed deduction (min 1225 hours)"))
        if box1.is_starter:
            taxable -= rates["startersaftrek"]
            steps.append(CalculationStep("Startersaftrek", "fixed amount", {},
                                         rates["startersaftrek"], "Starter deduction"))

    # MKB winstvrijstelling
    if box1.freelance_income > 0:
        mkb_deduction = box1.freelance_income * rates["mkb_winstvrijstelling_pct"]
        taxable -= mkb_deduction
        steps.append(CalculationStep("MKB winstvrijstelling", "freelance_income × 14%",
                                     {"freelance_income": box1.freelance_income, "rate": "14%"},
                                     mkb_deduction, "SME profit exemption"))

    # Personal deductions (giftenaftrek, zorgkosten, studiekosten)
    personal_deductions = box1.giftenaftrek + box1.zorgkosten + box1.studiekosten
    taxable -= personal_deductions
    if personal_deductions > 0:
        steps.append(CalculationStep("Personal deductions", "giften + zorgkosten + studiekosten",
                                     {"giften": box1.giftenaftrek, "zorgkosten": box1.zorgkosten, "studiekosten": box1.studiekosten},
                                     personal_deductions))

    taxable = max(0, taxable)

    # 5. Calculate tax on brackets
    tax = 0.0
    remaining = taxable
    for i, bracket in enumerate(rates["box1_brackets"]):
        if remaining <= 0:
            break
        taxable_in_bracket = min(remaining, bracket)
        bracket_tax = taxable_in_bracket * rates["box1_rates"][i]
        tax += bracket_tax
        remaining -= taxable_in_bracket
        steps.append(CalculationStep(f"Box 1 bracket {i+1}", f"min(remaining, {bracket:,.0f}) × {rates['box1_rates'][i]*100:.2f}%",
                                     {"remaining": remaining + taxable_in_bracket, "bracket": bracket, "rate": f"{rates['box1_rates'][i]*100:.2f}%"},
                                     bracket_tax, f"Tax on first €{bracket:,.0f} at {rates['box1_rates'][i]*100:.1f}%"))

    if remaining > 0:
        last_rate = rates["box1_rates"][-1]
        bracket_tax = remaining * last_rate
        tax += bracket_tax
        steps.append(CalculationStep("Box 1 remaining", f"remaining × {last_rate*100:.2f}%",
                                     {"remaining": remaining, "rate": f"{last_rate*100:.2f}%"},
                                     bracket_tax))

    # 6. Heffingskortingen (tax credits)
    # Algemene heffingskorting
    if taxable <= rates["algemene_heffingskorting_afbouw_start"]:
        ahk = rates["algemene_heffingskorting_max"]
    else:
        ahk = max(0, rates["algemene_heffingskorting_max"] -
                  (taxable - rates["algemene_heffingskorting_afbouw_start"]) * rates["algemene_heffingskorting_afbouw"])
    steps.append(CalculationStep("Algemene heffingskorting", "max - (income - start) × afbouw",
                                 {"max": rates["algemene_heffingskorting_max"], "income": taxable, "afbouw_start": rates["algemene_heffingskorting_afbouw_start"]},
                                 ahk, "General tax credit"))

    # Arbeidskorting
    work_income = total_income
    if work_income < rates["arbeidskorting_inbouw_start"]:
        ak = work_income * rates["arbeidskorting_opbouw"]
    elif work_income <= rates["arbeidskorting_afbouw_start"]:
        ak = rates["arbeidskorting_max"]
    else:
        ak = max(0, rates["arbeidskorting_max"] -
                 (work_income - rates["arbeidskorting_afbouw_start"]) * rates["arbeidskorting_afbouw"])
    steps.append(CalculationStep("Arbeidskorting", "income-based sliding credit",
                                 {"work_income": work_income}, ak, "Labour tax credit"))

    # Apply credits
    total_credits = ahk + ak
    final_tax = max(0, tax - total_credits)

    return {
        "taxable_income": round(taxable, 2),
        "gross_tax": round(tax, 2),
        "algemene_heffingskorting": round(ahk, 2),
        "arbeidskorting": round(ak, 2),
        "total_credits": round(total_credits, 2),
        "eigenwoningforfait": round(ewf, 2),
        "mortgage_deduction": round(mortgage_deduction, 2),
        "net_tax": round(final_tax, 2),
        "steps": [asdict(s) for s in steps],
    }

# ═══════════════════════════════════════════════════════════════
# BOX 2: SUBSTANTIAL SHAREHOLDING (DGA)
# ═══════════════════════════════════════════════════════════════

def calculate_box2(box2: Box2Input, year: int = 2025) -> dict:
    """Calculate Box 2 tax on substantial shareholding."""
    rates = TAX_RATES[year]
    steps = []

    total_income = box2.dga_salary + box2.dividend_received
    steps.append(CalculationStep("Box 2 total income", "dga_salary + dividend",
                                 {"dga_salary": box2.dga_salary, "dividend": box2.dividend_received},
                                 total_income))

    # Tax on brackets
    tax = 0.0
    remaining = total_income
    for i, bracket in enumerate(rates["box2_brackets"]):
        if remaining <= 0:
            break
        taxable_in_bracket = min(remaining, bracket)
        bracket_tax = taxable_in_bracket * rates["box2_rates"][i]
        tax += bracket_tax
        remaining -= taxable_in_bracket

    if remaining > 0:
        tax += remaining * rates["box2_rates"][-1]

    steps.append(CalculationStep("Box 2 tax", "bracket calculation",
                                 {"income": total_income, "rates": rates["box2_rates"]}, tax))

    # Optimal split suggestion
    total_comp = box2.dga_salary + box2.dividend_received
    if total_comp > 0:
        optimal_salary = min(rates["box2_brackets"][0] if rates["box2_brackets"] else 67000, total_comp * 0.6)
        optimal_dividend = total_comp - optimal_salary
        steps.append(CalculationStep("Optimal split suggestion", "salary=60% or bracket1, dividend=rest",
                                     {"optimal_salary": optimal_salary, "optimal_dividend": optimal_dividend},
                                     0, "Tax-optimal DGA salary/dividend split"))

    return {
        "total_income": round(total_income, 2),
        "tax": round(tax, 2),
        "dga_salary": box2.dga_salary,
        "dividend": box2.dividend_received,
        "shareholding_pct": box2.shareholding_pct,
        "steps": [asdict(s) for s in steps],
    }

# ═══════════════════════════════════════════════════════════════
# BOX 3: SAVINGS AND INVESTMENTS (WEALTH TAX)
# ═══════════════════════════════════════════════════════════════

def calculate_box3(box3: Box3Input, year: int = 2025) -> dict:
    """Calculate Box 3 wealth tax (vermogensrendementsheffing)."""
    rates = TAX_RATES[year]
    steps = []

    # 1. Total assets
    total_assets = box3.savings + box3.investments + box3.crypto + box3.other_assets + box3.real_estate_other
    steps.append(CalculationStep("Total assets", "savings + investments + crypto + other + real_estate",
                                 {"savings": box3.savings, "investments": box3.investments,
                                  "crypto": box3.crypto, "other": box3.other_assets,
                                  "real_estate": box3.real_estate_other}, total_assets))

    # 2. Green investment exemption
    green_exempt = min(box3.green_investments, rates["box3_groene_vrijstelling"])
    total_assets -= green_exempt
    if green_exempt > 0:
        steps.append(CalculationStep("Green investment exemption", "min(green, exemption)",
                                     {"green": box3.green_investments, "exemption": rates["box3_groene_vrijstelling"]},
                                     green_exempt))

    # 3. Deduct debts
    net_assets = max(0, total_assets - box3.debts - box3.real_estate_debt)
    steps.append(CalculationStep("Net assets after debts", "assets - debts - real_estate_debt",
                                 {"assets": total_assets, "debts": box3.debts, "real_estate_debt": box3.real_estate_debt},
                                 net_assets))

    # 4. Vrijstelling (tax-free allowance)
    vrijstelling = rates["box3_vrijstelling_partner"] if box3.is_partner else rates["box3_vrijstelling"]
    taxable_wealth = max(0, net_assets - vrijstelling)
    steps.append(CalculationStep("Vrijstelling", "tax-free allowance",
                                 {"vrijstelling": vrijstelling, "is_partner": box3.is_partner},
                                 vrijstelling, f"Heffingvrij vermogen: €{vrijstelling:,.0f}"))

    if taxable_wealth <= 0:
        return {
            "total_assets": round(net_assets + green_exempt, 2),
            "taxable_wealth": 0,
            "tax": 0,
            "effective_rate": 0,
            "steps": [asdict(s) for s in steps],
        }

    # 5. Fictional return calculation (new 2024+ system)
    # Asset allocation: savings portion + investment portion
    savings_portion = taxable_wealth * rates["box3_spaardeel_pct"]
    investment_portion = taxable_wealth * rates["box3_beleggingsdeel_pct"]

    # Apply to crypto/investments (use actual composition if available)
    actual_investments = box3.investments + box3.crypto + box3.real_estate_other
    actual_savings = box3.savings
    actual_total = actual_savings + actual_investments
    if actual_total > 0:
        savings_ratio = actual_savings / actual_total
        savings_portion = taxable_wealth * savings_ratio
        investment_portion = taxable_wealth * (1 - savings_ratio)

    fictional_return_savings = savings_portion * rates["box3_spaarrendement"]
    fictional_return_investments = investment_portion * rates["box3_beleggingsrendement"]
    total_fictional_return = fictional_return_savings + fictional_return_investments

    steps.append(CalculationStep("Fictional return (savings)", f"savings_portion × {rates['box3_spaarrendement']*100:.2f}%",
                                 {"savings_portion": round(savings_portion, 2), "rate": f"{rates['box3_spaarrendement']*100:.2f}%"},
                                 round(fictional_return_savings, 2)))
    steps.append(CalculationStep("Fictional return (investments)", f"investment_portion × {rates['box3_beleggingsrendement']*100:.2f}%",
                                 {"investment_portion": round(investment_portion, 2), "rate": f"{rates['box3_beleggingsrendement']*100:.2f}%"},
                                 round(fictional_return_investments, 2)))

    # 6. Tax on fictional return
    tax = total_fictional_return * rates["box3_belasting_pct"]
    steps.append(CalculationStep("Box 3 tax", f"fictional_return × {rates['box3_belasting_pct']*100:.0f}%",
                                 {"fictional_return": round(total_fictional_return, 2), "rate": f"{rates['box3_belasting_pct']*100:.0f}%"},
                                 round(tax, 2), "Vermogensrendementsheffing"))

    effective_rate = (tax / taxable_wealth * 100) if taxable_wealth > 0 else 0

    return {
        "total_assets": round(net_assets + green_exempt, 2),
        "green_exemption": round(green_exempt, 2),
        "net_assets": round(net_assets, 2),
        "vrijstelling": round(vrijstelling, 2),
        "taxable_wealth": round(taxable_wealth, 2),
        "savings_portion": round(savings_portion, 2),
        "investment_portion": round(investment_portion, 2),
        "fictional_return_savings": round(fictional_return_savings, 2),
        "fictional_return_investments": round(fictional_return_investments, 2),
        "total_fictional_return": round(total_fictional_return, 2),
        "tax": round(tax, 2),
        "effective_rate": round(effective_rate, 4),
        "steps": [asdict(s) for s in steps],
    }

# ═══════════════════════════════════════════════════════════════
# TOTAL TAX CALCULATION
# ═══════════════════════════════════════════════════════════════

def calculate_total_tax(box1: Box1Input, box2: Box2Input, box3: Box3Input,
                        year: int = 2025, is_partner: bool = False) -> TaxResult:
    """Calculate total Dutch tax liability across all boxes."""
    b1 = calculate_box1(box1, year, is_partner)
    b2 = calculate_box2(box2, year)
    b3 = calculate_box3(box3, year)

    total_tax = b1["net_tax"] + b2["tax"] + b3["tax"]
    total_income = b1["taxable_income"] + b2["total_income"]
    effective_rate = (total_tax / total_income * 100) if total_income > 0 else 0

    # Marginal rate
    marginal_rate = 0.0
    if b1["taxable_income"] > 0:
        rates = TAX_RATES[year]
        if b1["taxable_income"] > (rates["box1_brackets"][0] if rates["box1_brackets"] else 0):
            marginal_rate = rates["box1_rates"][-1] * 100
        else:
            marginal_rate = rates["box1_rates"][0] * 100

    return TaxResult(
        box1=b1, box2=b2, box3=b3,
        total_tax=round(total_tax, 2),
        effective_rate=round(effective_rate, 2),
        marginal_rate=round(marginal_rate, 2),
        calculation_steps=b1["steps"] + b2["steps"] + b3["steps"],
    )

# ═══════════════════════════════════════════════════════════════
# MARGINAL RATE CALCULATOR
# ═══════════════════════════════════════════════════════════════

def calculate_marginal_rate(current_income: float, additional_euro: float = 1.0,
                            year: int = 2025, box: int = 1) -> dict:
    """Calculate the tax cost of earning one more euro."""
    if box == 1:
        base = Box1Input(salary=current_income)
        extra = Box1Input(salary=current_income + additional_euro)
    else:
        base = Box3Input(savings=current_income)
        extra = Box3Input(savings=current_income + additional_euro)

    base_tax = calculate_box1(base, year)["net_tax"] if box == 1 else calculate_box3(base, year)["tax"]
    extra_tax = calculate_box1(extra, year)["net_tax"] if box == 1 else calculate_box3(extra, year)["tax"]

    marginal_tax = extra_tax - base_tax
    marginal_rate = (marginal_tax / additional_euro) * 100

    return {
        "current_income": current_income,
        "additional_amount": additional_euro,
        "base_tax": round(base_tax, 2),
        "extra_tax": round(extra_tax, 2),
        "marginal_tax": round(marginal_tax, 2),
        "marginal_rate_pct": round(marginal_rate, 2),
    }
