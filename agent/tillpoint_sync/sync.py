"""Copy shop data up to the cloud. Safe to run again and again."""
import json
import os
from datetime import datetime
from zoneinfo import ZoneInfo

from . import __version__
from .localdb import rows, table_columns

STATE_FILE = "sync_state.json"


def load_state(path):
    try:
        with open(path) as f:
            return json.load(f)
    except (OSError, ValueError):
        return {}


def save_state(path, state):
    tmp = path + ".tmp"
    with open(tmp, "w") as f:
        json.dump(state, f)
    os.replace(tmp, path)


class Syncer:
    def __init__(self, conn, cloud, shop_id, tz="Africa/Lagos", reorder_level=10, state_path=STATE_FILE):
        self.conn = conn
        self.cloud = cloud
        self.shop = shop_id
        self.tz = ZoneInfo(tz)
        self.reorder_level = reorder_level
        self.state_path = state_path
        self.state = load_state(state_path)

    # time and number helpers
    def ts(self, value):
        if value is None:
            return None
        if isinstance(value, str):
            value = datetime.fromisoformat(value)
        if value.tzinfo is None:
            value = value.replace(tzinfo=self.tz)
        return value.isoformat()

    @staticmethod
    def num(value):
        return None if value is None else float(value)

    def _after(self, key):
        return self.state.get(key, 0)

    def run_once(self):
        self.items()
        self.cashiers()
        self.customers()
        self.sales()
        self.activity()
        self.price_changes()
        self.cash_ups()
        self.cloud.upsert(
            "sync_state",
            [{"shop_id": self.shop, "last_seen": datetime.now(self.tz).isoformat(), "agent_version": __version__}],
            "shop_id",
        )
        save_state(self.state_path, self.state)

    # each method sends only what changed since last time
    def items(self):
        cols = table_columns(self.conn, "items")
        last = self.state.get("items_updated", "")
        data = rows(self.conn, "SELECT * FROM items ORDER BY updated_at, id")
        out, newest = [], last
        for r in data:
            stamp = self.ts(r.get("updated_at") or datetime(1970, 1, 1))
            if stamp < last:
                continue
            newest = max(newest, stamp)
            out.append({
                "shop_id": self.shop,
                "local_id": r["id"],
                "barcode": r.get("barcode"),
                "name": r["item_name"],
                "category": r.get("category") if "category" in cols else None,
                "cost_price": self.num(r["cost_price"]),
                "selling_price": self.num(r["selling_price"]),
                "quantity": r["quantity"] or 0,
                "reorder_level": r["reorder_level"] if "reorder_level" in cols and r.get("reorder_level") is not None else self.reorder_level - 1,  # shop wide rule is "under 10"; cloud rule is "at or under"
                "expiry_date": str(r["expiry_date"]) if "expiry_date" in cols and r.get("expiry_date") else None,
                "updated_at": stamp,
            })
        self.cloud.upsert("items", out, "shop_id,local_id")
        self.state["items_updated"] = newest

    def cashiers(self):
        cols = table_columns(self.conn, "users")
        out = []
        for r in rows(self.conn, "SELECT * FROM users WHERE role = 'cashier'"):
            out.append({
                "shop_id": self.shop,
                "local_id": r["id"],
                "username": r["username"],
                "is_active": bool(r.get("is_active", 1)),
                "is_archived": bool(r.get("is_archived", 0)) if "is_archived" in cols else False,
                "last_login": self.ts(r.get("last_login")) if "last_login" in cols else None,
            })
        self.cloud.upsert("cashiers", out, "shop_id,local_id")

    def customers(self):
        out = [{
            "shop_id": self.shop,
            "local_id": r["id"],
            "name": r["name"],
            "phone": r.get("phone_number"),
            "total_purchases": self.num(r.get("total_purchases")) or 0,
        } for r in rows(self.conn, "SELECT * FROM customers")]
        self.cloud.upsert("customers", out, "shop_id,local_id")

    def sales(self):
        after = self._after("sales_id")
        sale_rows = rows(self.conn, "SELECT * FROM sales WHERE id > %s ORDER BY id LIMIT 500", (after,))
        if not sale_rows:
            return
        ids = [r["id"] for r in sale_rows]
        marks = ",".join(["%s"] * len(ids))
        sale_cols = table_columns(self.conn, "sales")

        sales_out = [{
            "shop_id": self.shop,
            "local_id": r["id"],
            "invoice_id": r["invoice_id"],
            "cashier_local_id": r["cashier_id"],
            "customer_local_id": r.get("customer_id"),
            "subtotal": self.num(r["subtotal"]),
            "discount": self.num(r.get("discount")) or 0,
            "grand_total": self.num(r["grand_total"]),
            "amount_paid": self.num(r["amount_paid"]),
            "change_given": self.num(r.get("change_given")) or 0,
            "voided": bool(r.get("voided", 0)) if "voided" in sale_cols else False,
            "return_of": r.get("return_of") if "return_of" in sale_cols else None,
            "return_reason": r.get("return_reason") if "return_reason" in sale_cols else None,
            "sold_at": self.ts(r["sale_date"]),
        } for r in sale_rows]

        lines, counter = [], {}
        for r in rows(self.conn, f"SELECT * FROM sale_items WHERE sale_id IN ({marks}) ORDER BY sale_id, id", ids):
            n = counter.get(r["sale_id"], 0) + 1
            counter[r["sale_id"]] = n
            lines.append({
                "shop_id": self.shop,
                "sale_local_id": r["sale_id"],
                "line_no": n,
                "item_local_id": r["item_id"],
                "item_name": r["item_name"],
                "quantity": r["quantity"],
                "unit_price": self.num(r["unit_price"]),
                "total_price": self.num(r["total_price"]),
                "cost_price": self.num(r.get("cost_price")),
            })

        pays = []
        if table_columns(self.conn, "sale_payments"):
            totals = {}
            for r in rows(self.conn, f"SELECT * FROM sale_payments WHERE sale_id IN ({marks})", ids):
                key = (r["sale_id"], r["method"])
                totals[key] = totals.get(key, 0) + float(r["amount"])
            pays = [{"shop_id": self.shop, "sale_local_id": s, "method": m, "amount": a}
                    for (s, m), a in totals.items()]
        else:
            # This shop does not record how people paid yet.
            pays = [{"shop_id": self.shop, "sale_local_id": r["id"], "method": "unspecified",
                     "amount": self.num(r["grand_total"])} for r in sale_rows]

        # Parents first, so a failure halfway never leaves orphan rows.
        self.cloud.upsert("sales", sales_out, "shop_id,local_id")
        self.cloud.upsert("sale_items", lines, "shop_id,sale_local_id,line_no")
        self.cloud.upsert("payments", pays, "shop_id,sale_local_id,method")
        self.state["sales_id"] = ids[-1]
        save_state(self.state_path, self.state)
        if len(sale_rows) == 500:
            self.sales()

    def activity(self):
        after = self._after("activity_id")
        data = rows(self.conn, "SELECT * FROM activity_log WHERE id > %s ORDER BY id LIMIT 500", (after,))
        out = [{"shop_id": self.shop, "local_id": r["id"], "username": r["username"], "action": r["action"],
                "details": r.get("details"), "at": self.ts(r["timestamp"])} for r in data]
        self.cloud.upsert("activity", out, "shop_id,local_id")
        if data:
            self.state["activity_id"] = data[-1]["id"]

    def price_changes(self):
        after = self._after("price_id")
        cols = table_columns(self.conn, "price_change_history")
        data = rows(self.conn, "SELECT * FROM price_change_history WHERE id > %s ORDER BY id LIMIT 500", (after,))
        out = [{"shop_id": self.shop, "local_id": r["id"], "item_local_id": r["item_id"],
                "field_name": r["field_name"] if "field_name" in cols else "selling_price",
                "old_price": self.num(r["old_price"]), "new_price": self.num(r["new_price"]),
                "changed_at": self.ts(r["change_date"])} for r in data]
        self.cloud.upsert("price_changes", out, "shop_id,local_id")
        if data:
            self.state["price_id"] = data[-1]["id"]

    def cash_ups(self):
        if not table_columns(self.conn, "cash_ups"):
            return
        after = self._after("cashup_id")
        data = rows(self.conn, "SELECT * FROM cash_ups WHERE id > %s ORDER BY id LIMIT 500", (after,))
        out = [{"shop_id": self.shop, "local_id": r["id"], "cashier_local_id": r["cashier_id"],
                "expected": self.num(r["expected"]), "counted": self.num(r["counted"]),
                "difference": self.num(r["difference"]), "closed_at": self.ts(r["closed_at"])} for r in data]
        self.cloud.upsert("cash_ups", out, "shop_id,local_id")
        if data:
            self.state["cashup_id"] = data[-1]["id"]
