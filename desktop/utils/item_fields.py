"""Optional item details: expiry date, reorder level and category."""
from datetime import date, datetime

DATE_HELP = "Expiry date must look like 2027-03-31 (year-month-day)."


def parse_optional(expiry="", reorder="", category=""):
    """Blank means 'not set'. Raises ValueError with a message the admin can read."""
    out = {'expiry_date': None, 'reorder_level': None, 'category': None}
    expiry, reorder, category = (expiry or "").strip(), (reorder or "").strip(), (category or "").strip()
    if expiry:
        try:
            out['expiry_date'] = datetime.strptime(expiry, "%Y-%m-%d").date()
        except ValueError:
            raise ValueError(DATE_HELP)
    if reorder:
        try:
            level = int(reorder)
        except ValueError:
            raise ValueError("Reorder level must be a whole number.")
        if level < 0:
            raise ValueError("Reorder level cannot be negative.")
        out['reorder_level'] = level
    if category:
        out['category'] = category[:60]
    return out


def expiry_status(expiry, today=None, soon_days=30):
    """'expired', 'soon' or '' for display."""
    if not expiry:
        return ""
    today = today or date.today()
    if isinstance(expiry, datetime):
        expiry = expiry.date()
    if expiry < today:
        return "expired"
    return "soon" if (expiry - today).days <= soon_days else ""


def is_low(item, default_threshold):
    """An item with its own reorder level is low at or under that level.
    Other items are low when they fall under the shop wide threshold."""
    level = item.get('reorder_level')
    if level is not None:
        return item['quantity'] <= level
    return item['quantity'] < default_threshold
