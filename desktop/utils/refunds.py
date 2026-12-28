"""Returns and refunds.

A return is saved as a negative sale: a new sales row with negative totals, negative sale
lines and a negative payment. Every report that adds up sales, cost and profit then
subtracts the return by itself, and the cash up takes cash refunds out of the till.

An admin must approve every return by typing their password.
"""
import time
import uuid

from utils.auth import verify_password
from utils.payments import METHODS


class ReturnError(Exception):
    """A return could not be saved (message is safe to show the cashier)."""


def approve_admin(db, username, password):
    """The admin's user row if the name and password are right, otherwise None."""
    db.connect()
    try:
        db.cursor.execute("SELECT id, username, password_hash FROM users WHERE username = %s AND role = 'admin' "
                          "AND is_active = 1", (username.strip(),))
        row = db.cursor.fetchone()
    finally:
        db.close()
    if row and verify_password(password, row['password_hash']):
        return {'id': row['id'], 'username': row['username']}
    return None


def recent_sales(db, limit=30):
    db.connect()
    try:
        db.cursor.execute("SELECT s.id, s.invoice_id, s.sale_date, s.grand_total, u.username AS cashier "
                          "FROM sales s JOIN users u ON u.id = s.cashier_id "
                          "WHERE s.return_of IS NULL AND s.voided = 0 ORDER BY s.id DESC LIMIT %s", (int(limit),))
        return db.cursor.fetchall()
    finally:
        db.close()


def find_sale(db, text):
    """Find a sale by its full invoice number, or by the last characters of it."""
    text = (text or "").strip()
    if not text:
        return None
    db.connect()
    try:
        db.cursor.execute("SELECT * FROM sales WHERE invoice_id = %s AND return_of IS NULL AND voided = 0", (text,))
        row = db.cursor.fetchone()
        if row:
            return row
        like = "%" + text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        db.cursor.execute("SELECT * FROM sales WHERE invoice_id LIKE %s AND return_of IS NULL AND voided = 0 "
                          "ORDER BY id DESC LIMIT 2", (like,))
        rows = db.cursor.fetchall()
        return rows[0] if len(rows) == 1 else None
    finally:
        db.close()


def returnable_lines(db, sale_id):
    db.connect()
    try:
        db.cursor.execute(
            """SELECT si.id, si.item_id, si.item_name, si.quantity AS sold, si.unit_price, si.cost_price,
                      si.cost_is_estimate,
                      COALESCE((SELECT -SUM(r.quantity) FROM sale_items r WHERE r.return_of_item = si.id), 0) AS returned
               FROM sale_items si WHERE si.sale_id = %s ORDER BY si.id""", (sale_id,))
        rows = db.cursor.fetchall()
    finally:
        db.close()
    for r in rows:
        r['returned'] = int(r['returned'])
        r['left'] = int(r['sold']) - r['returned']
    return rows


def process_return(db, sale_id, cashier_id, approver_id, picks, method, reason):
    """picks: list of {'sale_item_id', 'quantity', 'restock'}. Returns the saved return."""
    if method not in METHODS:
        raise ReturnError("Choose how the money is given back.")
    reason = (reason or "").strip()
    if not reason:
        raise ReturnError("Write the reason for the return.")
    picks = [p for p in picks if p['quantity'] > 0]
    if not picks:
        raise ReturnError("Choose at least one item to return.")

    db.connect()
    cur = db.cursor
    try:
        cur.execute("SELECT * FROM sales WHERE id = %s FOR UPDATE", (sale_id,))
        sale = cur.fetchone()
        if not sale or sale['return_of'] is not None or sale['voided']:
            raise ReturnError("That sale cannot be returned.")

        total, lines = 0.0, []
        for p in sorted(picks, key=lambda x: x['sale_item_id']):
            cur.execute("SELECT * FROM sale_items WHERE id = %s AND sale_id = %s", (p['sale_item_id'], sale_id))
            line = cur.fetchone()
            if not line:
                raise ReturnError("An item does not belong to this sale.")
            cur.execute("SELECT COALESCE(-SUM(quantity), 0) AS n FROM sale_items WHERE return_of_item = %s", (line['id'],))
            already = int(cur.fetchone()['n'])
            left = int(line['quantity']) - already
            if int(p['quantity']) > left:
                raise ReturnError(f"Only {left} of '{line['item_name']}' can still be returned.")
            amount = round(float(line['unit_price']) * int(p['quantity']), 2)
            total += amount
            lines.append((line, int(p['quantity']), amount, bool(p.get('restock', True))))
        total = round(total, 2)

        invoice_id = f"RET{time.strftime('%Y%m%d%H%M%S')}{uuid.uuid4().hex[:4].upper()}"
        cur.execute(
            """INSERT INTO sales (invoice_id, customer_id, cashier_id, subtotal, discount, grand_total,
                                  amount_paid, change_given, return_of, return_reason, approved_by)
               VALUES (%s, %s, %s, %s, 0, %s, %s, 0, %s, %s, %s)""",
            (invoice_id, sale['customer_id'], cashier_id, -total, -total, -total, sale_id, reason[:255], approver_id))
        return_id = cur.lastrowid
        for line, qty, amount, restock in lines:
            cur.execute(
                """INSERT INTO sale_items (sale_id, item_id, item_name, quantity, unit_price, total_price,
                                           cost_price, cost_is_estimate, return_of_item)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)""",
                (return_id, line['item_id'], line['item_name'], -qty, line['unit_price'], -amount,
                 line['cost_price'], line['cost_is_estimate'], line['id']))
            if restock:
                cur.execute("SELECT id FROM items WHERE id = %s FOR UPDATE", (line['item_id'],))
                if cur.fetchone():
                    cur.execute("UPDATE items SET quantity = quantity + %s WHERE id = %s", (qty, line['item_id']))
        cur.execute("INSERT INTO sale_payments (sale_id, method, amount) VALUES (%s, %s, %s)",
                    (return_id, method, -total))
        if sale['customer_id']:
            cur.execute("UPDATE customers SET total_purchases = total_purchases - %s WHERE id = %s",
                        (total, sale['customer_id']))
        db.conn.commit()
        return {'return_id': return_id, 'invoice_id': invoice_id, 'total': total, 'original': sale['invoice_id']}
    except Exception:
        try:
            db.conn.rollback()
        except Exception:
            pass
        raise
    finally:
        db.close()
