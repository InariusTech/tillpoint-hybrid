"""End of day cash up for a cashier.

Expected cash = the cash left in the till last time + cash taken in sales since then.
Sales made before split payments existed have no payment rows and count as cash.
"""
from datetime import datetime, timedelta

CASH_OF_SALE = """
    CASE WHEN EXISTS (SELECT 1 FROM sale_payments x WHERE x.sale_id = s.id)
         THEN COALESCE((SELECT SUM(c.amount) FROM sale_payments c WHERE c.sale_id = s.id AND c.method = 'cash'), 0)
         ELSE s.grand_total END"""


def _method_total(cur, method, cashier_id, since):
    cur.execute(
        f"""SELECT COALESCE(SUM(p.amount), 0) AS n FROM sale_payments p
            JOIN sales s ON s.id = p.sale_id
            WHERE p.method = %s AND s.cashier_id = %s AND s.sale_date > %s AND s.voided = 0""",
        (method, cashier_id, since))
    return float(cur.fetchone()['n'])


def summary(db, cashier_id):
    db.connect()
    cur = db.cursor
    try:
        cur.execute("SELECT closed_at, leftover FROM cash_ups WHERE cashier_id = %s "
                    "ORDER BY closed_at DESC, id DESC LIMIT 1", (cashier_id,))
        last = cur.fetchone()
        if last:
            since, opening = last['closed_at'], float(last['leftover'] or 0)
        else:
            cur.execute("SELECT MIN(sale_date) AS first FROM sales WHERE cashier_id = %s", (cashier_id,))
            first = cur.fetchone()['first']
            if isinstance(first, str):
                first = datetime.fromisoformat(first)
            since, opening = None, 0.0
            if first is not None:
                since = first.replace(microsecond=0) - timedelta(seconds=1)
        if since is None:
            return {'since': None, 'opening': 0.0, 'sales_count': 0, 'cash_sales': 0.0,
                    'pos_total': 0.0, 'transfer_total': 0.0, 'expected': 0.0}
        cur.execute(
            f"""SELECT COUNT(*) AS n, COALESCE(SUM({CASH_OF_SALE}), 0) AS cash
                FROM sales s WHERE s.cashier_id = %s AND s.sale_date > %s AND s.voided = 0""",
            (cashier_id, since))
        row = cur.fetchone()
        cash_sales = float(row['cash'])
        return {
            'since': since, 'opening': opening, 'sales_count': int(row['n']),
            'cash_sales': cash_sales,
            'pos_total': _method_total(cur, 'pos', cashier_id, since),
            'transfer_total': _method_total(cur, 'transfer', cashier_id, since),
            'expected': round(opening + cash_sales, 2),
        }
    finally:
        db.close()


def close_cash_up(db, cashier_id, counted, leftover=0.0, note=""):
    counted, leftover = round(float(counted), 2), round(float(leftover), 2)
    if counted < 0 or leftover < 0:
        raise ValueError("Amounts cannot be negative.")
    if leftover > counted:
        raise ValueError("You cannot leave more in the till than you counted.")
    info = summary(db, cashier_id)
    difference = round(counted - info['expected'], 2)
    db.connect()
    try:
        db.cursor.execute(
            """INSERT INTO cash_ups (cashier_id, opening, expected, counted, difference, leftover, note)
               VALUES (%s, %s, %s, %s, %s, %s, %s)""",
            (cashier_id, info['opening'], info['expected'], counted, difference, leftover, note[:255]))
        db.conn.commit()
    except Exception:
        db.conn.rollback()
        raise
    finally:
        db.close()
    info.update(counted=counted, difference=difference, leftover=leftover)
    return info
