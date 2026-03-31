import sys, os
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from backend.tax_engine import Box1Input, Box2Input, Box3Input, calculate_box1, calculate_box2, calculate_box3, calculate_total_tax, calculate_marginal_rate, TAX_RATES

class TestBox1:
    def test_basic_salary(self):
        r = calculate_box1(Box1Input(salary=50000), 2025)
        assert r["net_tax"] > 0
        assert r["gross_tax"] > r["net_tax"]  # Credits reduce tax
        assert r["algemene_heffingskorting"] > 0
        assert r["arbeidskorting"] > 0

    def test_high_salary(self):
        r = calculate_box1(Box1Input(salary=150000), 2025)
        assert r["net_tax"] > 50000

    def test_homeowner(self):
        r = calculate_box1(Box1Input(salary=80000, is_homeowner=True, home_wow=400000, mortgage_interest_paid=8000), 2025)
        assert r["eigenwoningforfait"] > 0
        assert r["mortgage_deduction"] > 0

    def test_self_employed(self):
        r = calculate_box1(Box1Input(salary=0, freelance_income=60000, is_self_employed=True, hours_self_employed=1500), 2025)
        assert r["net_tax"] < calculate_box1(Box1Input(salary=60000), 2025)["net_tax"]

    def test_2024_rates(self):
        r24 = calculate_box1(Box1Input(salary=50000), 2024)
        r25 = calculate_box1(Box1Input(salary=50000), 2025)
        assert r24["net_tax"] != r25["net_tax"]  # Different rates

class TestBox2:
    def test_basic(self):
        r = calculate_box2(Box2Input(dga_salary=56000, dividend_received=20000), 2025)
        assert r["tax"] > 0
        assert r["total_income"] == 76000

class TestBox3:
    def test_below_threshold(self):
        r = calculate_box3(Box3Input(savings=30000), 2025)
        assert r["tax"] == 0  # Below vrijstelling

    def test_above_threshold(self):
        r = calculate_box3(Box3Input(savings=200000), 2025)
        assert r["tax"] > 0
        assert r["taxable_wealth"] == 200000 - 57000

    def test_with_investments(self):
        r = calculate_box3(Box3Input(savings=50000, investments=150000), 2025)
        assert r["tax"] > 0
        assert r["investment_portion"] > r["savings_portion"]

    def test_green_exemption(self):
        r_normal = calculate_box3(Box3Input(savings=200000), 2025)
        r_green = calculate_box3(Box3Input(savings=200000, green_investments=50000), 2025)
        assert r_green["tax"] < r_normal["tax"]

    def test_with_partner(self):
        r_single = calculate_box3(Box3Input(savings=150000), 2025)
        r_partner = calculate_box3(Box3Input(savings=150000, is_partner=True), 2025)
        assert r_partner["tax"] < r_single["tax"]  # Double vrijstelling

class TestTotalTax:
    def test_all_boxes(self):
        r = calculate_total_tax(
            Box1Input(salary=80000, is_homeowner=True, home_wow=400000, mortgage_interest_paid=8000),
            Box2Input(dga_salary=56000, dividend_received=20000),
            Box3Input(savings=100000, investments=50000),
            2025
        )
        assert r.total_tax > 0
        assert r.effective_rate > 0
        assert len(r.calculation_steps) > 10

class TestMarginalRate:
    def test_marginal(self):
        r = calculate_marginal_rate(50000, 1.0, 2025, 1)
        assert r["marginal_rate_pct"] > 0
        assert r["marginal_rate_pct"] < 100

class TestTaxRates:
    def test_both_years(self):
        assert 2024 in TAX_RATES
        assert 2025 in TAX_RATES
        assert TAX_RATES[2025]["box1_rates"][0] != TAX_RATES[2024]["box1_rates"][0]
