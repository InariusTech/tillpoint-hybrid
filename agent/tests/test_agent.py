import sqlite3
import sys
import os

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))

from tillpoint_sync.sync import Syncer
from tillpoint_sync import commands

SCHEMA = """
create table users (id integer primary key autoincrement, username text, password_hash text, role text,
  is_active integer default 1, is_archived integer default 0, must_set_password integer default 0);
create table items (id integer primary key autoincrement, barcode text, item_name text, cost_price real,
  selling_price real, quantity integer, updated_at text);
create table customers (id integer primary key autoincrement, name text, phone_number text, total_purchases real);
create table sales (id integer primary key autoincrement, invoice_id text, customer_id integer, cashier_id integer,
  subtotal real, discount real, grand_total real, amount_paid real, change_given real, sale_date text);
create table sale_items (id integer primary key autoincrement, sale_id integer, item_id integer, item_name text,
  quantity integer, unit_price real, total_price real, cost_price real);
create table activity_log (id integer primary key autoincrement, user_id integer, username text, action text,
  details text, timestamp text default current_timestamp);
create table price_change_history (id integer primary key autoincrement, item_id integer, old_price real,
  new_price real, change_type text, change_value real, changed_by integer, change_date text default current_timestamp,
  field_name text default 'selling_price');
"""


class Conn:
    """SQLite that accepts MySQL style %s placeholders."""
    def __init__(self):
        self.db = sqlite3.connect(":memory:")
        self.db.executescript(SCHEMA)

    def cursor(self):
        outer = self.db.cursor()

        class Cur:
            description = None
            lastrowid = None

            def execute(s, sql, params=()):
                outer.execute(sql.replace("%s", "?"), tuple(params))
                s.description = outer.description
                s.lastrowid = outer.lastrowid

            def fetchall(s):
                return outer.fetchall()

            def close(s):
                outer.close()
        return Cur()

    def commit(self):
        self.db.commit()

    def rollback(self):
        self.db.rollback()


class FakeCloud:
    def __init__(self):
        self.up = {}
        self.pending = []
        self.updates = []

    def upsert(self, table, rows, on_conflict):
        self.up.setdefault(table, []).extend(rows)

    def select(self, table, query):
        return list(self.pending)

    def update(self, table, query, values):
        self.updates.append((query, values))
        self.pending = [c for c in self.pending if f"id=eq.{c['id']}" != query]


def seeded():
    c = Conn()
    d = c.db
    d.execute("insert into users (username, role) values ('admin','admin'), ('tola','cashier'), ('bisi','cashier')")
    d.execute("update users set is_active = 0 where username = 'bisi'")
    d.execute("insert into items (barcode,item_name,cost_price,selling_price,quantity,updated_at) values "
              "('615','Peak Milk',1180,1400,64,'2026-12-27 08:00:00'), ('616','Spaghetti',780,900,8,'2026-12-27 09:00:00')")
    d.execute("insert into sales (invoice_id,cashier_id,subtotal,discount,grand_total,amount_paid,change_given,sale_date) "
              "values ('INV1',2,2800,0,2800,3000,200,'2026-12-27 10:15:00')")
    d.execute("insert into sale_items (sale_id,item_id,item_name,quantity,unit_price,total_price,cost_price) "
              "values (1,1,'Peak Milk',2,1400,2800,1180)")
    d.execute("insert into activity_log (user_id,username,action,details,timestamp) values (1,'admin','Login','ok','2026-12-27 07:00:00')")
    d.commit()
    return c


def syncer(c, cloud, tmp_path):
    return Syncer(c, cloud, "shop-1", state_path=str(tmp_path / "state.json"))


def test_first_sync_sends_everything_with_shop_time(tmp_path):
    c, cloud = seeded(), FakeCloud()
    syncer(c, cloud, tmp_path).run_once()
    assert len(cloud.up["items"]) == 2
    assert cloud.up["sales"][0]["sold_at"] == "2026-12-27T10:15:00+01:00"
    assert cloud.up["sale_items"][0]["line_no"] == 1 and cloud.up["sale_items"][0]["cost_price"] == 1180
    assert cloud.up["payments"][0]["method"] == "unspecified"
    assert {r["username"]: r["is_active"] for r in cloud.up["cashiers"]} == {"tola": True, "bisi": False}
    assert all("password" not in str(r).lower() for r in cloud.up["cashiers"])
    assert cloud.up["sync_state"][0]["shop_id"] == "shop-1"
    assert cloud.up["items"][0]["reorder_level"] == 9


def test_second_sync_sends_only_new_sales(tmp_path):
    c, cloud = seeded(), FakeCloud()
    s = syncer(c, cloud, tmp_path)
    s.run_once()
    cloud.up.clear()
    s.run_once()
    assert not cloud.up.get("sales") and not cloud.up.get("activity")
    c.db.execute("insert into sales (invoice_id,cashier_id,subtotal,discount,grand_total,amount_paid,change_given,sale_date) "
                 "values ('INV2',2,900,0,900,900,0,'2026-12-27 11:00:00')")
    c.db.execute("insert into sale_items (sale_id,item_id,item_name,quantity,unit_price,total_price,cost_price) "
                 "values (2,2,'Spaghetti',1,900,900,780)")
    s.run_once()
    assert [r["invoice_id"] for r in cloud.up["sales"]] == ["INV2"]
    assert cloud.up["sale_items"][0]["sale_local_id"] == 2


def test_changed_item_is_resent(tmp_path):
    c, cloud = seeded(), FakeCloud()
    s = syncer(c, cloud, tmp_path)
    s.run_once()
    cloud.up.clear()
    c.db.execute("update items set quantity = 5, updated_at = '2026-12-27 12:00:00' where id = 2")
    s.run_once()
    assert [r["local_id"] for r in cloud.up["items"]][-1] == 2
    assert cloud.up["items"][-1]["quantity"] == 5


def test_split_payments_when_shop_records_them(tmp_path):
    c, cloud = seeded(), FakeCloud()
    c.db.execute("create table sale_payments (id integer primary key, sale_id integer, method text, amount real)")
    c.db.execute("insert into sale_payments (sale_id, method, amount) values (1,'cash',2000),(1,'pos',800)")
    syncer(c, cloud, tmp_path).run_once()
    assert {(p["method"], p["amount"]) for p in cloud.up["payments"]} == {("cash", 2000.0), ("pos", 800.0)}


def test_price_command_changes_price_and_logs(tmp_path):
    c, cloud = seeded(), FakeCloud()
    cloud.pending = [{"id": "c1", "kind": "set_price", "payload": {"item_local_id": 1, "new_price": 1450}}]
    assert commands.process(c, cloud, "shop-1") == 1
    assert c.db.execute("select selling_price from items where id = 1").fetchone()[0] == 1450
    assert c.db.execute("select count(*) from price_change_history").fetchone()[0] == 1
    assert "set from owner phone" in c.db.execute("select details from activity_log order by id desc").fetchone()[0]
    assert cloud.updates[0][1]["status"] == "done"


def test_bad_commands_fail_cleanly(tmp_path):
    c, cloud = seeded(), FakeCloud()
    cloud.pending = [
        {"id": "a", "kind": "set_price", "payload": {"item_local_id": 1, "new_price": -5}},
        {"id": "b", "kind": "set_price", "payload": {"item_local_id": 99, "new_price": 10}},
        {"id": "c", "kind": "approve_cashier", "payload": {"cashier_local_id": 1}},  # admin, not a cashier
        {"id": "d", "kind": "set_price", "payload": {"item_local_id": "x"}},
    ]
    commands.process(c, cloud, "shop-1")
    assert [u[1]["status"] for u in cloud.updates] == ["failed"] * 4
    assert c.db.execute("select selling_price from items where id = 1").fetchone()[0] == 1400


def test_approve_cashier(tmp_path):
    c, cloud = seeded(), FakeCloud()
    cloud.pending = [{"id": "x", "kind": "approve_cashier", "payload": {"cashier_local_id": 3}}]
    commands.process(c, cloud, "shop-1")
    assert c.db.execute("select is_active from users where id = 3").fetchone()[0] == 1
    assert cloud.updates[0][1]["status"] == "done"


def test_archived_cashier_cannot_be_approved(tmp_path):
    c, cloud = seeded(), FakeCloud()
    c.db.execute("update users set is_archived = 1 where id = 3")
    cloud.pending = [{"id": "x", "kind": "approve_cashier", "payload": {"cashier_local_id": 3}}]
    commands.process(c, cloud, "shop-1")
    assert cloud.updates[0][1]["status"] == "failed"
    assert c.db.execute("select is_active from users where id = 3").fetchone()[0] == 0


def test_create_cashier_has_no_usable_password(tmp_path):
    c, cloud = seeded(), FakeCloud()
    cloud.pending = [{"id": "x", "kind": "create_cashier", "payload": {"username": "Kemi_2"}}]
    commands.process(c, cloud, "shop-1")
    row = c.db.execute("select password_hash, role, is_active, must_set_password from users where username = 'Kemi_2'").fetchone()
    assert row == ("!", "cashier", 1, 1)
    assert cloud.updates[0][1]["status"] == "done"


def test_create_cashier_rejects_duplicates_and_bad_names(tmp_path):
    c, cloud = seeded(), FakeCloud()
    cloud.pending = [{"id": "a", "kind": "create_cashier", "payload": {"username": "TOLA"}},
                     {"id": "b", "kind": "create_cashier", "payload": {"username": "x; drop"}}]
    commands.process(c, cloud, "shop-1")
    assert [u[1]["status"] for u in cloud.updates] == ["failed", "failed"]


def test_suspend_cashier(tmp_path):
    c, cloud = seeded(), FakeCloud()
    cloud.pending = [{"id": "x", "kind": "suspend_cashier", "payload": {"cashier_local_id": 2}}]
    commands.process(c, cloud, "shop-1")
    assert c.db.execute("select is_active from users where id = 2").fetchone()[0] == 0
