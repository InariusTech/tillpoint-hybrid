"""Split payments: work out what was paid by cash, POS and transfer, and the change.

Rules
  * POS and transfer are always exact amounts (the customer cannot get change from them).
  * Cash covers the rest of the bill. If more cash is handed over, the extra is change.
"""
from decimal import Decimal, ROUND_HALF_UP

METHODS = ('cash', 'pos', 'transfer')
METHOD_LABELS = {'cash': 'Cash', 'pos': 'POS', 'transfer': 'Transfer'}


class PaymentError(Exception):
    """The amounts do not add up (message is safe to show the cashier)."""


def money(value):
    try:
        return Decimal(str(value or 0).replace(',', '').strip() or 0).quantize(Decimal('0.01'), ROUND_HALF_UP)
    except Exception:
        raise PaymentError("Enter amounts as numbers only.")


def plan_payment(total, cash=0, pos=0, transfer=0):
    total, cash, pos, transfer = money(total), money(cash), money(pos), money(transfer)
    if total <= 0:
        raise PaymentError("The total must be more than zero.")
    if min(cash, pos, transfer) < 0:
        raise PaymentError("Amounts cannot be negative.")
    non_cash = pos + transfer
    if non_cash > total:
        raise PaymentError("POS and transfer together are more than the total.")
    cash_due = total - non_cash
    if cash < cash_due:
        raise PaymentError(f"Still to pay: {cash_due - cash:,.2f}")
    applied = [(m, a) for m, a in (('cash', cash_due), ('pos', pos), ('transfer', transfer)) if a > 0]
    return {
        'payments': [(m, float(a)) for m, a in applied],
        'tendered': float(cash + pos + transfer),
        'change': float(cash - cash_due),
        'cash_due': float(cash_due),
    }


def describe(payments):
    """'Cash 2,000.00, POS 800.00' for receipts."""
    return ", ".join(f"{METHOD_LABELS.get(m, m)} {a:,.2f}" for m, a in payments)
