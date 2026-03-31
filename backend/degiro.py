"""DeGiro annual statement parser.

Parses DeGiro CSV exports to extract dividends, capital gains,
and portfolio value for tax reporting.
"""

from __future__ import annotations
import csv
import io
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional


@dataclass
class DeGiroTransaction:
    date: str
    time: str
    product: str
    isin: str
    description: str
    transaction_type: str  # BUY, SELL, DIVIDEND, DEPOSIT, WITHDRAWAL, etc.
    quantity: float
    price: float
    amount: float
    currency: str
    fx_rate: float
    amount_eur: float
    fee: float
    total_eur: float


@dataclass
class DeGiroReport:
    transactions: list[DeGiroTransaction] = field(default_factory=list)
    dividends: list[DeGiroTransaction] = field(default_factory=list)
    capital_gains: float = 0.0
    portfolio_value_peildatum: float = 0.0  # January 1st value
    total_dividends_eur: float = 0.0
    total_fees_eur: float = 0.0
    dividend_tax_withheld: float = 0.0  # Foreign dividend tax
    summary: dict = field(default_factory=dict)


def parse_degiro_csv(csv_text: str, peildatum: str = "01-01") -> DeGiroReport:
    """Parse DeGiro annual statement CSV.

    DeGiro exports use semicolon-separated values with these columns:
    Datum,Tijd,Product,ISIN,Omschrijving,FX,Mutatie,,Saldo,,Order Id
    """
    report = DeGiroReport()
    reader = csv.reader(io.StringIO(csv_text), delimiter=";")
    header = next(reader, None)

    records = []
    for row in reader:
        if len(row) < 8:
            continue
        try:
            date = row[0].strip()
            time = row[1].strip() if len(row) > 1 else ""
            product = row[2].strip() if len(row) > 2 else ""
            isin = row[3].strip() if len(row) > 3 else ""
            description = row[4].strip() if len(row) > 4 else ""

            # Parse amount
            amount_str = row[5].replace(",", ".").replace(" ", "") if len(row) > 5 else "0"
            currency = row[6].strip() if len(row) > 6 else "EUR"
            amount = float(amount_str) if amount_str else 0.0

            # FX rate
            fx_str = row[7].replace(",", ".").replace(" ", "") if len(row) > 7 else "1.0"
            fx_rate = float(fx_str) if fx_str else 1.0

            # EUR amount
            amount_eur_str = row[8].replace(",", ".").replace(" ", "") if len(row) > 8 else "0"
            amount_eur = float(amount_eur_str) if amount_eur_str else 0.0

            # Determine transaction type from description
            desc_lower = description.lower()
            if "dividend" in desc_lower or "div." in desc_lower:
                tx_type = "DIVIDEND"
            elif "aankoop" in desc_lower or "koop" in desc_lower or "buy" in desc_lower:
                tx_type = "BUY"
            elif "verkoop" in desc_lower or "sell" in desc_lower:
                tx_type = "SELL"
            elif "storting" in desc_lower or "deposit" in desc_lower:
                tx_type = "DEPOSIT"
            elif "opname" in desc_lower or "withdrawal" in desc_lower:
                tx_type = "WITHDRAWAL"
            elif "kosten" in desc_lower or "fee" in desc_lower:
                tx_type = "FEE"
            elif "belasting" in desc_lower or "tax" in desc_lower:
                tx_type = "TAX"
            else:
                tx_type = "OTHER"

            tx = DeGiroTransaction(
                date=date, time=time, product=product, isin=isin,
                description=description, transaction_type=tx_type,
                quantity=0, price=0, amount=amount,
                currency=currency, fx_rate=fx_rate,
                amount_eur=amount_eur, fee=0, total_eur=amount_eur,
            )

            records.append(tx)

            if tx_type == "DIVIDEND":
                report.dividends.append(tx)
                report.total_dividends_eur += abs(amount_eur)
            elif tx_type == "FEE":
                report.total_fees_eur += abs(amount_eur)
            elif tx_type == "TAX":
                report.dividend_tax_withheld += abs(amount_eur)

            # Check for peildatum (January 1st portfolio)
            if date.startswith(peildatum):
                report.portfolio_value_peildatum += abs(amount_eur)

        except (ValueError, IndexError) as e:
            continue

    report.transactions = records

    # Calculate capital gains (simplified: SELL - BUY for matching products)
    buy_map = {}
    for tx in records:
        if tx.transaction_type == "BUY":
            buy_map[tx.product] = buy_map.get(tx.product, 0) + abs(tx.amount_eur)
        elif tx.transaction_type == "SELL":
            cost = buy_map.get(tx.product, 0)
            report.capital_gains += abs(tx.amount_eur) - cost

    report.summary = {
        "total_transactions": len(records),
        "total_dividends": round(report.total_dividends_eur, 2),
        "capital_gains": round(report.capital_gains, 2),
        "total_fees": round(report.total_fees_eur, 2),
        "dividend_tax_withheld": round(report.dividend_tax_withheld, 2),
        "portfolio_value_peildatum": round(report.portfolio_value_peildatum, 2),
        "unique_products": len(set(tx.product for tx in records if tx.product)),
    }

    return report
