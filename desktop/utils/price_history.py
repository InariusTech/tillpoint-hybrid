"""Records every change to an item's selling price or cost price."""


def record_price_changes(cursor, item_id, admin_id, old_cost, new_cost, old_selling, new_selling):
    """Insert one history row for each price that really changed.
    Uses the caller's cursor so it is saved in the same transaction as the item update."""
    for field, old, new in (("cost_price", old_cost, new_cost),
                            ("selling_price", old_selling, new_selling)):
        if old is None or new is None:
            continue
        old, new = round(float(old), 2), round(float(new), 2)
        if old == new:
            continue
        cursor.execute(
            """INSERT INTO price_change_history
                   (item_id, old_price, new_price, change_type, change_value, changed_by, field_name)
               VALUES (%s, %s, %s, 'value', %s, %s, %s)""",
            (item_id, old, new, round(new - old, 2), admin_id, field))
