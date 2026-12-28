"""Apply requests the owner sent from the web app."""
import re
from datetime import datetime, timezone

from .localdb import execute, rows, table_columns

MAX_PRICE = 100_000_000


def _admin_id(conn):
    found = rows(conn, "SELECT id FROM users WHERE role = 'admin' ORDER BY id LIMIT 1")
    if not found:
        raise ValueError("no admin user in the shop database")
    return found[0]["id"]


def _log(conn, admin, text, action):
    name = rows(conn, "SELECT username FROM users WHERE id = %s", (admin,))[0]["username"]
    execute(conn, "INSERT INTO activity_log (user_id, username, action, details) VALUES (%s, %s, %s, %s)",
            (admin, name, action, text))


def set_price(conn, payload):
    item_id = int(payload["item_local_id"])
    new = round(float(payload["new_price"]), 2)
    if not 0 < new < MAX_PRICE:
        raise ValueError("price is out of range")
    found = rows(conn, "SELECT item_name, selling_price FROM items WHERE id = %s", (item_id,))
    if not found:
        raise ValueError("item not found")
    old = float(found[0]["selling_price"])
    if old == new:
        return "price was already " + f"{new:.2f}"
    admin = _admin_id(conn)
    execute(conn, "UPDATE items SET selling_price = %s WHERE id = %s", (new, item_id))
    cols = table_columns(conn, "price_change_history")
    fields = ["item_id", "old_price", "new_price", "change_type", "change_value", "changed_by"]
    values = [item_id, old, new, "value", round(new - old, 2), admin]
    if "field_name" in cols:
        fields.append("field_name")
        values.append("selling_price")
    execute(conn, f"INSERT INTO price_change_history ({', '.join(fields)}) VALUES ({', '.join(['%s'] * len(fields))})", values)
    _log(conn, admin, f"{found[0]['item_name']}: price {old:.2f} to {new:.2f} (set from owner phone)", "Price changed")
    return f"price changed from {old:.2f} to {new:.2f}"


def approve_cashier(conn, payload):
    cid = int(payload["cashier_local_id"])
    found = rows(conn, "SELECT username, is_active FROM users WHERE id = %s AND role = 'cashier'", (cid,))
    if not found:
        raise ValueError("cashier not found")
    if "is_archived" in table_columns(conn, "users"):
        if rows(conn, "SELECT is_archived FROM users WHERE id = %s", (cid,))[0]["is_archived"]:
            raise ValueError("cashier is archived, restore it at the shop")
    if found[0]["is_active"]:
        return "cashier was already active"
    admin = _admin_id(conn)
    execute(conn, "UPDATE users SET is_active = 1 WHERE id = %s", (cid,))
    _log(conn, admin, f"{found[0]['username']} approved from owner phone", "Cashier approved")
    return "cashier approved"


NAME_OK = re.compile(r"^[A-Za-z][A-Za-z0-9_.]{2,29}$")


def create_cashier(conn, payload):
    """Add a cashier with no password. The cashier chooses one at the till on first login."""
    name = str(payload.get("username", "")).strip()
    if not NAME_OK.match(name):
        raise ValueError("use 3 to 30 letters, numbers, dots or underscores, starting with a letter")
    if rows(conn, "SELECT id FROM users WHERE LOWER(username) = LOWER(%s)", (name,)):
        raise ValueError("that name is already used")
    execute(conn, "INSERT INTO users (username, password_hash, role, is_active, must_set_password) "
                  "VALUES (%s, %s, 'cashier', 1, 1)", (name, "!"))
    _log(conn, _admin_id(conn), f"{name} added from owner phone, waiting for first login", "Cashier added")
    return f"{name} added. They choose a password at the till."


def suspend_cashier(conn, payload):
    cid = int(payload["cashier_local_id"])
    found = rows(conn, "SELECT username, is_active FROM users WHERE id = %s AND role = 'cashier'", (cid,))
    if not found:
        raise ValueError("cashier not found")
    if not found[0]["is_active"]:
        return "cashier was already suspended"
    execute(conn, "UPDATE users SET is_active = 0 WHERE id = %s", (cid,))
    _log(conn, _admin_id(conn), f"{found[0]['username']} suspended from owner phone", "Cashier suspended")
    return "cashier suspended"


HANDLERS = {"set_price": set_price, "approve_cashier": approve_cashier,
            "create_cashier": create_cashier, "suspend_cashier": suspend_cashier}


def process(conn, cloud, shop_id):
    pending = cloud.select("commands", f"shop_id=eq.{shop_id}&status=eq.pending&order=created_at.asc&limit=50")
    for cmd in pending:
        try:
            handler = HANDLERS[cmd["kind"]]
            result, status = handler(conn, cmd["payload"]), "done"
            conn.commit()
        except Exception as exc:  # report every failure back to the owner
            conn.rollback()
            result, status = str(exc)[:200], "failed"
        cloud.update("commands", f"id=eq.{cmd['id']}", {
            "status": status, "result": result,
            "done_at": datetime.now(timezone.utc).isoformat(),
        })
    return len(pending)
