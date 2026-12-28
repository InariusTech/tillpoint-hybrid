"""Hold a sale while the customer goes to fetch something, then bring it back."""
import json
from datetime import datetime

KEYS = ('item_id', 'item_name', 'quantity', 'unit_price', 'total_price')


def hold_sale(db, cashier_id, customer, items, label=""):
    if not items:
        raise ValueError("There is nothing to hold.")
    label = (label or "").strip() or datetime.now().strftime("%H:%M")
    if customer:
        label = f"{label} {customer['name']}"
    data = json.dumps([{k: i[k] for k in KEYS} for i in items])
    db.connect()
    try:
        db.cursor.execute(
            "INSERT INTO held_sales (cashier_id, customer_id, label, items_json) VALUES (%s, %s, %s, %s)",
            (cashier_id, customer['id'] if customer else None, label[:100], data))
        db.conn.commit()
        return db.cursor.lastrowid
    except Exception:
        db.conn.rollback()
        raise
    finally:
        db.close()


def list_held(db, cashier_id):
    db.connect()
    try:
        db.cursor.execute("SELECT id, label, items_json, created_at FROM held_sales "
                          "WHERE cashier_id = %s ORDER BY id", (cashier_id,))
        out = []
        for r in db.cursor.fetchall():
            items = json.loads(r['items_json'])
            out.append({'id': r['id'], 'label': r['label'], 'created_at': r['created_at'],
                        'lines': len(items), 'total': sum(float(i['total_price']) for i in items)})
        return out
    finally:
        db.close()


def count_held(db, cashier_id):
    return len(list_held(db, cashier_id))


def recall_held(db, held_id, cashier_id):
    """Returns (customer or None, items, notes) and removes the held sale.
    Names and prices are refreshed from the inventory, so a price change while the sale was
    on hold is applied."""
    db.connect()
    cur = db.cursor
    try:
        cur.execute("SELECT customer_id, items_json FROM held_sales WHERE id = %s AND cashier_id = %s",
                    (held_id, cashier_id))
        row = cur.fetchone()
        if not row:
            raise ValueError("That held sale is no longer there.")
        customer = None
        if row['customer_id']:
            cur.execute("SELECT * FROM customers WHERE id = %s", (row['customer_id'],))
            customer = cur.fetchone()
        items, notes = [], []
        for i in json.loads(row['items_json']):
            cur.execute("SELECT item_name, selling_price, quantity FROM items WHERE id = %s", (i['item_id'],))
            now = cur.fetchone()
            if not now:
                notes.append(f"'{i['item_name']}' is no longer in the inventory and was left out.")
                continue
            price = float(now['selling_price'])
            if abs(price - float(i['unit_price'])) > 0.005:
                notes.append(f"'{now['item_name']}' price changed to {price:,.2f}.")
            if now['quantity'] < i['quantity']:
                notes.append(f"Only {now['quantity']} of '{now['item_name']}' left in stock.")
            items.append({'item_id': i['item_id'], 'item_name': now['item_name'], 'quantity': i['quantity'],
                          'unit_price': price, 'total_price': round(price * i['quantity'], 2)})
        cur.execute("DELETE FROM held_sales WHERE id = %s", (held_id,))
        db.conn.commit()
        return customer, items, notes
    except Exception:
        db.conn.rollback()
        raise
    finally:
        db.close()


def discard_held(db, held_id, cashier_id):
    db.connect()
    try:
        db.cursor.execute("DELETE FROM held_sales WHERE id = %s AND cashier_id = %s", (held_id, cashier_id))
        db.conn.commit()
    finally:
        db.close()
