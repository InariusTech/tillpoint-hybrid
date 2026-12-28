"""
Saving a sale safely.

All steps happen in ONE database transaction:
  * the cashier's account must still be active (not suspended or archived)
  * the stock rows are locked, so two cashiers cannot sell the same last item
  * the cost price at the moment of sale is saved with every sale line
  * how the customer paid (cash, POS, transfer) is saved with the sale
If anything fails, nothing is saved.
"""


class SaleError(Exception):
    """A sale could not be completed (message is safe to show the cashier)."""


def save_sale(db, invoice_id, customer_id, cashier_id, items, subtotal, grand_total, payment, change,
              payments=None):
    """payments is a list of (method, amount) that adds up to grand_total.
    With no list, the whole sale is saved as cash."""
    if payments is None:
        payments = [('cash', grand_total)]
    if abs(sum(float(a) for _, a in payments) - float(grand_total)) > 0.005:
        raise SaleError("The payments do not add up to the total. The sale was not saved.")
    db.connect()
    cur = db.cursor
    try:
        cur.execute("SELECT is_active, is_archived FROM users WHERE id = %s", (cashier_id,))
        user = cur.fetchone()
        if not user or user['is_active'] != 1 or user.get('is_archived', 0) == 1:
            raise SaleError("This account has been suspended. The sale was not saved.")

        cur.execute(
            """INSERT INTO sales (invoice_id, customer_id, cashier_id, subtotal, discount,
                                  grand_total, amount_paid, change_given)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s)""",
            (invoice_id, customer_id, cashier_id, subtotal, 0, grand_total, payment, change))
        sale_id = cur.lastrowid
        for method, amount in payments:
            cur.execute("INSERT INTO sale_payments (sale_id, method, amount) VALUES (%s, %s, %s)",
                        (sale_id, method, amount))

        # Lock items in a fixed order so two cashiers can never block each other forever
        for item in sorted(items, key=lambda i: i['item_id']):
            cur.execute("SELECT item_name, cost_price, quantity FROM items WHERE id = %s FOR UPDATE",
                        (item['item_id'],))
            stock = cur.fetchone()
            if not stock:
                raise SaleError(f"'{item['item_name']}' no longer exists in the inventory.")
            if stock['quantity'] < item['quantity']:
                raise SaleError(f"Not enough stock for '{stock['item_name']}'. "
                                f"Only {stock['quantity']} left.")
            cur.execute(
                """INSERT INTO sale_items (sale_id, item_id, item_name, quantity, unit_price,
                                           total_price, cost_price, cost_is_estimate)
                   VALUES (%s, %s, %s, %s, %s, %s, %s, 0)""",
                (sale_id, item['item_id'], item['item_name'], item['quantity'],
                 item['unit_price'], item['total_price'], stock['cost_price']))
            cur.execute("UPDATE items SET quantity = quantity - %s WHERE id = %s",
                        (item['quantity'], item['item_id']))

        if customer_id:
            cur.execute("UPDATE customers SET total_purchases = total_purchases + %s WHERE id = %s",
                        (grand_total, customer_id))

        cur.execute("SELECT username FROM users WHERE id = %s", (cashier_id,))
        cashier_name = cur.fetchone()['username']
        db.conn.commit()
        return sale_id, cashier_name
    except Exception:
        try:
            db.conn.rollback()
        except Exception:
            pass
        raise
    finally:
        db.close()
