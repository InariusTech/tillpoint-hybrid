import os
import re
import sqlite3
import sys
import warnings
from datetime import datetime, timedelta

import pytest

sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))
warnings.filterwarnings("ignore", category=DeprecationWarning)

from utils import cashup, held
from utils.payments import PaymentError, plan_payment, describe
from utils.sales import SaleError, save_sale

SCHEMA = """
create table users (id integer primary key autoincrement, username text, role text, is_active integer default 1, is_archived integer default 0, password_hash text, must_set_password integer default 0);
create table customers (id integer primary key autoincrement, name text, total_purchases real default 0);
create table items (id integer primary key autoincrement, item_name text, cost_price real, selling_price real, quantity integer);
create table sales (id integer primary key autoincrement, invoice_id text, customer_id integer, cashier_id integer, subtotal real,
  discount real, grand_total real, amount_paid real, change_given real, sale_date timestamp default current_timestamp, voided integer default 0,
  return_of integer, return_reason text, approved_by integer);
create table sale_items (id integer primary key autoincrement, sale_id integer, item_id integer, item_name text, quantity integer,
  unit_price real, total_price real, cost_price real, cost_is_estimate integer, return_of_item integer);
create table sale_payments (id integer primary key autoincrement, sale_id integer, method text, amount real);
create table cash_ups (id integer primary key autoincrement, cashier_id integer, opening real default 0, expected real, counted real,
  difference real, leftover real default 0, note text, closed_at timestamp default current_timestamp);
create table held_sales (id integer primary key autoincrement, cashier_id integer, customer_id integer, label text, items_json text,
  created_at timestamp default current_timestamp);
"""


class Cursor:
    def __init__(self, c):
        self.c = c

    def execute(self, sql, params=()):
        sql = re.sub(r"\s+FOR UPDATE", "", sql).replace("%s", "?")
        self.c.execute(sql, tuple(params))
        self.lastrowid = self.c.lastrowid
        self.rowcount = self.c.rowcount

    def fetchone(self):
        return self.c.fetchone()

    def fetchall(self):
        return self.c.fetchall()


class FakeDB:
    """Looks like database.db_manager.DatabaseManager, but runs on SQLite."""
    def __init__(self):
        self.conn = sqlite3.connect(":memory:", detect_types=sqlite3.PARSE_DECLTYPES)
        self.conn.row_factory = lambda cur, row: dict(zip([d[0] for d in cur.description], row))
        self.conn.executescript(SCHEMA)
        self.cursor = Cursor(self.conn.cursor())

    def connect(self): pass
    def close(self): pass


@pytest.fixture
def db():
    d = FakeDB()
    d.conn.execute("insert into users (username, role) values ('admin','admin'), ('tola','cashier'), ('bisi','cashier')")
    d.conn.execute("insert into items (item_name, cost_price, selling_price, quantity) values ('Peak Milk',1180,1400,50), ('Spaghetti',780,900,10)")
    d.conn.commit()
    return d


def line(item_id=1, name="Peak Milk", qty=2, price=1400):
    return {'item_id': item_id, 'item_name': name, 'quantity': qty, 'unit_price': price, 'total_price': qty * price}


def sell(db, cashier=2, items=None, payments=None, when=None):
    items = items or [line()]
    total = sum(i['total_price'] for i in items)
    sale_id, _ = save_sale(db, f"INV{datetime.now().timestamp()}{len(items)}{total}{when}", None, cashier, items, total, total, total, 0, payments)
    if when:
        db.conn.execute("update sales set sale_date = ? where id = ?", (when, sale_id))
        db.conn.commit()
    return sale_id


# ---- payments ----
def test_cash_only_with_change():
    p = plan_payment(2800, cash=3000)
    assert p['payments'] == [('cash', 2800.0)] and p['change'] == 200.0 and p['tendered'] == 3000.0


def test_split_cash_and_pos():
    p = plan_payment(14700, cash=10000, pos=4700)
    assert p['payments'] == [('cash', 10000.0), ('pos', 4700.0)] and p['change'] == 0
    assert describe(p['payments']) == "Cash 10,000.00, POS 4,700.00"


def test_all_pos_needs_no_cash():
    p = plan_payment(900, pos=900)
    assert p['payments'] == [('pos', 900.0)] and p['change'] == 0


def test_change_comes_from_cash_after_pos():
    p = plan_payment(1000, cash=1000, transfer=400)
    assert p['payments'] == [('cash', 600.0), ('transfer', 400.0)] and p['change'] == 400.0


@pytest.mark.parametrize("args", [dict(total=1000, cash=500), dict(total=1000, pos=1200), dict(total=0, cash=5),
                                  dict(total=100, cash=-1), dict(total=100, cash="abc")])
def test_bad_payments_are_refused(args):
    with pytest.raises(PaymentError):
        plan_payment(**args)


def test_commas_are_accepted():
    assert plan_payment("1,000", cash="1,000")['change'] == 0


# ---- sales ----
def test_sale_saves_payments_and_stock(db):
    sale_id = sell(db, payments=[('cash', 2000.0), ('pos', 800.0)])
    rows = db.conn.execute("select method, amount from sale_payments where sale_id = ? order by id", (sale_id,)).fetchall()
    assert [(r['method'], r['amount']) for r in rows] == [('cash', 2000.0), ('pos', 800.0)]
    assert db.conn.execute("select quantity from items where id = 1").fetchone()['quantity'] == 48


def test_payments_must_match_total(db):
    with pytest.raises(SaleError):
        sell(db, payments=[('cash', 100.0)])
    assert db.conn.execute("select count(*) n from sales").fetchone()['n'] == 0


def test_no_payment_list_means_cash(db):
    sale_id = sell(db)
    assert db.conn.execute("select method from sale_payments where sale_id = ?", (sale_id,)).fetchone()['method'] == 'cash'


def test_suspended_cashier_cannot_sell(db):
    db.conn.execute("update users set is_active = 0 where id = 3"); db.conn.commit()
    with pytest.raises(SaleError):
        sell(db, cashier=3)


# ---- cash up ----
def test_expected_cash_counts_only_cash(db):
    sell(db, payments=[('cash', 2800.0)])
    sell(db, items=[line(2, 'Spaghetti', 1, 900)], payments=[('pos', 900.0)])
    sell(db, items=[line(2, 'Spaghetti', 2, 900)], payments=[('cash', 1000.0), ('transfer', 800.0)])
    s = cashup.summary(db, 2)
    assert s['sales_count'] == 3 and s['cash_sales'] == 3800.0 and s['expected'] == 3800.0
    assert s['pos_total'] == 900.0 and s['transfer_total'] == 800.0


def test_old_sales_without_payment_rows_count_as_cash(db):
    sale_id = sell(db)
    db.conn.execute("delete from sale_payments where sale_id = ?", (sale_id,)); db.conn.commit()
    assert cashup.summary(db, 2)['cash_sales'] == 2800.0


def test_close_cash_up_records_shortage_and_carries_float(db):
    sell(db, payments=[('cash', 2800.0)])
    r = cashup.close_cash_up(db, 2, counted=2300, leftover=500)
    assert r['difference'] == -500.0 and r['expected'] == 2800.0
    later = datetime.now() + timedelta(seconds=2)
    sell(db, items=[line(2, 'Spaghetti', 1, 900)], payments=[('cash', 900.0)], when=later)
    s = cashup.summary(db, 2)
    assert s['opening'] == 500.0 and s['cash_sales'] == 900.0 and s['expected'] == 1400.0 and s['sales_count'] == 1


def test_cash_up_is_per_cashier(db):
    sell(db, cashier=2, payments=[('cash', 2800.0)])
    assert cashup.summary(db, 3)['expected'] == 0.0


def test_cash_up_input_checks(db):
    with pytest.raises(ValueError):
        cashup.close_cash_up(db, 2, counted=100, leftover=200)
    with pytest.raises(ValueError):
        cashup.close_cash_up(db, 2, counted=-1)


def test_voided_sales_are_not_counted(db):
    sale_id = sell(db, payments=[('cash', 2800.0)])
    db.conn.execute("update sales set voided = 1 where id = ?", (sale_id,)); db.conn.commit()
    assert cashup.summary(db, 2)['expected'] == 0.0


# ---- hold and recall ----
def test_hold_then_recall_restores_items_and_refreshes_prices(db):
    hid = held.hold_sale(db, 2, None, [line(), line(2, 'Spaghetti', 3, 900)], label="Mama Tunde")
    assert held.count_held(db, 2) == 1 and held.count_held(db, 3) == 0
    assert held.list_held(db, 2)[0]['total'] == 5500.0
    db.conn.execute("update items set selling_price = 1500 where id = 1"); db.conn.commit()
    customer, items, notes = held.recall_held(db, hid, 2)
    assert items[0]['unit_price'] == 1500.0 and items[0]['total_price'] == 3000.0
    assert any("price changed" in n for n in notes)
    assert held.count_held(db, 2) == 0


def test_recall_drops_deleted_items_and_warns_low_stock(db):
    hid = held.hold_sale(db, 2, None, [line(qty=60), line(2, 'Spaghetti', 1, 900)])
    db.conn.execute("delete from items where id = 2"); db.conn.commit()
    _, items, notes = held.recall_held(db, hid, 2)
    assert [i['item_id'] for i in items] == [1]
    assert any("no longer" in n for n in notes) and any("Only 50" in n for n in notes)


def test_cannot_recall_someone_elses_hold(db):
    hid = held.hold_sale(db, 2, None, [line()])
    with pytest.raises(ValueError):
        held.recall_held(db, hid, 3)
    held.discard_held(db, hid, 3)
    assert held.count_held(db, 2) == 1


def test_empty_hold_is_refused(db):
    with pytest.raises(ValueError):
        held.hold_sale(db, 2, None, [])


# ---- optional item details ----
from datetime import date
from utils.item_fields import parse_optional, expiry_status, is_low


def test_optional_fields_blank_means_unset():
    assert parse_optional("", "", "") == {'expiry_date': None, 'reorder_level': None, 'category': None}


def test_optional_fields_parse():
    r = parse_optional("2027-03-31", "8", " Dairy ")
    assert r == {'expiry_date': date(2027, 3, 31), 'reorder_level': 8, 'category': 'Dairy'}


@pytest.mark.parametrize("args", [("31/03/2027", "", ""), ("", "abc", ""), ("", "-2", "")])
def test_optional_fields_reject_bad_input(args):
    with pytest.raises(ValueError):
        parse_optional(*args)


def test_expiry_status():
    today = date(2026, 12, 28)
    assert expiry_status(date(2026, 12, 20), today) == "expired"
    assert expiry_status(date(2027, 1, 10), today) == "soon"
    assert expiry_status(date(2027, 6, 1), today) == ""
    assert expiry_status(None, today) == ""


def test_low_stock_uses_item_level_first():
    assert is_low({'quantity': 8, 'reorder_level': 8}, 10)
    assert not is_low({'quantity': 9, 'reorder_level': 8}, 10)
    assert is_low({'quantity': 9, 'reorder_level': None}, 10)
    assert not is_low({'quantity': 10}, 10)


# ---- refunds ----
from utils import refunds
from utils.auth import hash_password


def sale_with_two_lines(db, payments=None):
    items = [line(1, 'Peak Milk', 2, 1400), line(2, 'Spaghetti', 3, 900)]
    return sell(db, items=items, payments=payments or [('cash', 5500.0)])


def line_ids(db, sale_id):
    return {r['item_id']: r['id'] for r in db.conn.execute("select id, item_id from sale_items where sale_id = ?", (sale_id,)).fetchall()}


def test_return_restocks_and_goes_negative(db):
    sid = sale_with_two_lines(db)
    ids = line_ids(db, sid)
    r = refunds.process_return(db, sid, 2, 1, [{'sale_item_id': ids[1], 'quantity': 1, 'restock': True}], 'cash', 'Wrong brand')
    assert r['total'] == 1400.0
    assert db.conn.execute("select quantity from items where id = 1").fetchone()['quantity'] == 49   # 50 - 2 sold + 1 back
    row = db.conn.execute("select grand_total, return_of from sales where id = ?", (r['return_id'],)).fetchone()
    assert row['grand_total'] == -1400.0 and row['return_of'] == sid
    assert db.conn.execute("select sum(total_price) t from sale_items where sale_id in (?, ?)", (sid, r['return_id'])).fetchone()['t'] == 4100.0
    assert db.conn.execute("select sum(quantity * cost_price) c from sale_items where item_id = 1").fetchone()['c'] == 1180.0  # 2 sold, 1 back


def test_damaged_return_does_not_restock(db):
    sid = sale_with_two_lines(db)
    ids = line_ids(db, sid)
    refunds.process_return(db, sid, 2, 1, [{'sale_item_id': ids[2], 'quantity': 1, 'restock': False}], 'cash', 'Damaged')
    assert db.conn.execute("select quantity from items where id = 2").fetchone()['quantity'] == 7


def test_cannot_return_more_than_sold_across_returns(db):
    sid = sale_with_two_lines(db)
    ids = line_ids(db, sid)
    refunds.process_return(db, sid, 2, 1, [{'sale_item_id': ids[1], 'quantity': 2}], 'cash', 'x')
    with pytest.raises(refunds.ReturnError):
        refunds.process_return(db, sid, 2, 1, [{'sale_item_id': ids[1], 'quantity': 1}], 'cash', 'x')
    assert [r['left'] for r in refunds.returnable_lines(db, sid)] == [0, 3]


def test_return_needs_reason_method_and_items(db):
    sid = sale_with_two_lines(db)
    ids = line_ids(db, sid)
    pick = [{'sale_item_id': ids[1], 'quantity': 1}]
    for args in ((sid, 2, 1, pick, 'cash', ' '), (sid, 2, 1, pick, 'bitcoin', 'x'), (sid, 2, 1, [], 'cash', 'x')):
        with pytest.raises(refunds.ReturnError):
            refunds.process_return(db, *args)
    assert db.conn.execute("select count(*) n from sales").fetchone()['n'] == 1


def test_cannot_return_a_return(db):
    sid = sale_with_two_lines(db)
    ids = line_ids(db, sid)
    r = refunds.process_return(db, sid, 2, 1, [{'sale_item_id': ids[1], 'quantity': 1}], 'cash', 'x')
    with pytest.raises(refunds.ReturnError):
        refunds.process_return(db, r['return_id'], 2, 1, [{'sale_item_id': 1, 'quantity': 1}], 'cash', 'x')
    assert refunds.find_sale(db, r['invoice_id']) is None


def test_cash_refund_comes_out_of_cash_up(db):
    sid = sale_with_two_lines(db)
    ids = line_ids(db, sid)
    refunds.process_return(db, sid, 2, 1, [{'sale_item_id': ids[1], 'quantity': 1}], 'cash', 'x')
    assert cashup.summary(db, 2)['expected'] == 5500.0 - 1400.0


def test_pos_refund_leaves_cash_alone(db):
    sid = sale_with_two_lines(db, payments=[('pos', 5500.0)])
    ids = line_ids(db, sid)
    refunds.process_return(db, sid, 2, 1, [{'sale_item_id': ids[1], 'quantity': 1}], 'pos', 'x')
    s = cashup.summary(db, 2)
    assert s['expected'] == 0.0 and s['pos_total'] == 5500.0 - 1400.0


def test_customer_total_goes_down(db):
    db.conn.execute("insert into customers (name, total_purchases) values ('Ada', 2800)"); db.conn.commit()
    sale_id, _ = save_sale(db, "INVC", 1, 2, [line()], 2800, 2800, 2800, 0, [('cash', 2800.0)])
    ids = line_ids(db, sale_id)
    refunds.process_return(db, sale_id, 2, 1, [{'sale_item_id': ids[1], 'quantity': 1}], 'cash', 'x')
    assert db.conn.execute("select total_purchases t from customers").fetchone()['t'] == 2800 + 2800 - 1400


def test_find_sale_by_full_or_partial_invoice(db):
    sid = sale_with_two_lines(db)
    inv = db.conn.execute("select invoice_id from sales where id = ?", (sid,)).fetchone()['invoice_id']
    assert refunds.find_sale(db, inv)['id'] == sid
    assert refunds.find_sale(db, inv[-6:])['id'] == sid
    assert refunds.find_sale(db, "nothing") is None


def test_admin_approval(db):
    db.conn.execute("update users set password_hash = ? where id = 1", (hash_password("Admin@123"),)); db.conn.commit()
    assert refunds.approve_admin(db, "admin", "Admin@123")['id'] == 1
    assert refunds.approve_admin(db, "admin", "wrong") is None
    assert refunds.approve_admin(db, "tola", "Admin@123") is None


def test_first_login_sets_password_once(db):
    from utils.first_login import is_pending, set_first_password, PENDING_HASH
    from utils.auth import verify_password
    db.conn.execute("insert into users (username, password_hash, role, must_set_password) values ('kemi', ?, 'cashier', 1)", (PENDING_HASH,))
    db.conn.commit()
    user = db.conn.execute("select * from users where username = 'kemi'").fetchone()
    uid = user['id']
    assert is_pending(user)
    assert not set_first_password(db, uid, "Abc12345!", "different")[0]
    assert not set_first_password(db, uid, "short", "short")[0]
    assert set_first_password(db, uid, "Abc12345!", "Abc12345!")[0]
    h = db.conn.execute("select password_hash from users where id = ?", (uid,)).fetchone()['password_hash']
    assert verify_password("Abc12345!", h)
    assert not set_first_password(db, uid, "Zzz12345!", "Zzz12345!")[0]
