"""
Duplicate product detection.

Looks at the barcode, the product name, the brand (first word) and the size.
Different sizes or variants are NOT treated as duplicates:
    "Peak Milk 400g"  vs  "Peak Milk 400 g"   -> duplicate
    "Peak Milk 400g"  vs  "Peak Milk 900g"    -> different product (size differs)
"""

import re
from difflib import SequenceMatcher

_UNIT_MAP = {
    'kg': 'kg', 'kgs': 'kg', 'g': 'g', 'gm': 'g', 'gms': 'g', 'gram': 'g', 'grams': 'g', 'mg': 'mg',
    'ml': 'ml', 'cl': 'cl', 'l': 'l', 'ltr': 'l', 'ltrs': 'l', 'lt': 'l', 'litre': 'l', 'litres': 'l',
    'liter': 'l', 'liters': 'l', 'oz': 'oz', 'lb': 'lb', 'lbs': 'lb',
    'pc': 'pc', 'pcs': 'pc', 'piece': 'pc', 'pieces': 'pc', 'pack': 'pack', 'packs': 'pack',
    'carton': 'carton', 'cartons': 'carton', 'sachet': 'sachet', 'sachets': 'sachet',
}
_SIZE_RE = re.compile(r'(\d+(?:[.,]\d+)?)\s*(' + '|'.join(sorted(_UNIT_MAP, key=len, reverse=True)) + r')\b')


def parse_name(name):
    """Return (brand, base_tokens, sizes) for a product name."""
    text = (name or "").lower().replace("&", " and ")

    def fix(m):
        return f" {m.group(1).replace(',', '.')}{_UNIT_MAP[m.group(2)]} "

    text = _SIZE_RE.sub(fix, text)
    text = re.sub(r"[^a-z0-9. ]+", " ", text)
    tokens = [t.strip(".") for t in text.split() if t.strip(".")]
    sizes = {t for t in tokens if re.fullmatch(r"\d+(?:\.\d+)?[a-z]*", t) and re.search(r"\d", t)}
    base = [t for t in tokens if t not in sizes]
    brand = base[0] if base else ""
    return brand, base, sizes


def compare(name_a, name_b):
    """Return a reason string if the two names look like the same product, else None."""
    brand_a, base_a, sizes_a = parse_name(name_a)
    brand_b, base_b, sizes_b = parse_name(name_b)
    if not base_a or not base_b:
        return None

    if base_a == base_b and sizes_a == sizes_b:
        return "Same name"

    # A different size is a different product
    if sizes_a and sizes_b and sizes_a != sizes_b:
        return None

    ratio = SequenceMatcher(None, " ".join(base_a), " ".join(base_b)).ratio()

    # Different brand, and not just a typo of the same brand: not a duplicate
    if brand_a != brand_b and SequenceMatcher(None, brand_a, brand_b).ratio() < 0.75:
        return None

    set_a, set_b = set(base_a), set(base_b)
    shorter, longer = (set_a, set_b) if len(set_a) <= len(set_b) else (set_b, set_a)
    contained = len(shorter) >= 2 and shorter <= longer and len(longer) - len(shorter) <= 1

    if ratio >= 0.88 or contained:
        if bool(sizes_a) != bool(sizes_b):
            return "Very similar name (one of them has no size)"
        return "Very similar name"
    return None


def find_similar(db, name, barcode=None, exclude_id=None):
    """Return a list of existing items that may be the same product."""
    found = []
    db.connect()
    try:
        db.cursor.execute("SELECT id, barcode, item_name, quantity, selling_price FROM items")
        rows = db.cursor.fetchall()
    finally:
        db.close()

    barcode = (barcode or "").strip()
    for row in rows:
        if exclude_id is not None and row['id'] == exclude_id:
            continue
        if barcode and row['barcode'] == barcode:
            found.append({**row, 'reason': "Same barcode"})
            continue
        reason = compare(name, row['item_name'])
        if reason:
            found.append({**row, 'reason': reason})
    return found


def describe(matches, currency="", limit=6):
    """Plain text list of matches for a confirmation message."""
    lines = []
    for m in matches[:limit]:
        code = m['barcode'] or "no barcode"
        lines.append(f"  {m['item_name']}  ({code}, {m['quantity']} in stock, "
                     f"{currency}{float(m['selling_price']):,.2f})\n     Reason: {m['reason']}")
    if len(matches) > limit:
        lines.append(f"  ...and {len(matches) - limit} more")
    return "\n".join(lines)
