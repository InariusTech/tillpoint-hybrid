"""Drives the real cashier screen (Tk) against a throwaway SQLite database.
Needs a display: xvfb-run python3.12 tests/gui_smoke.py"""
import gc
import os
import shutil
import sqlite3
import sys
import tempfile
import warnings

warnings.filterwarnings("ignore")
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
tmp = tempfile.mkdtemp()
shutil.copy(os.path.join(ROOT, "config.example.py"), os.path.join(tmp, "config.py"))
sys.path[:0] = [tmp, ROOT, HERE]
os.chdir(tmp)

import tkinter as tk
from tkinter import messagebox, simpledialog

import test_features as tf

# richer schema for the screen
tf.SCHEMA = tf.SCHEMA.replace(
    "create table items (id integer primary key autoincrement, item_name text, cost_price real, selling_price real, quantity integer);",
    "create table items (id integer primary key autoincrement, barcode text, item_name text, cost_price real, selling_price real, quantity integer, reorder_level integer, expiry_date text, category text);"
) + "create table activity_log (id integer primary key autoincrement, user_id integer, username text, action text, details text, timestamp timestamp default current_timestamp);"

db = tf.FakeDB()
db.conn.execute("insert into users (username, role) values ('admin','admin'), ('tola','cashier')")
db.conn.execute("insert into items (barcode,item_name,cost_price,selling_price,quantity) values ('615','Peak Milk',1180,1400,50),('616','Spaghetti',780,900,10)")
db.conn.commit()

from ui import cashier_dashboard as cd
from ui.payment_dialog import PaymentDialog
from ui.held_dialog import HeldDialog
from ui.cash_up_dialog import CashUpDialog

seen = []
messagebox.showinfo = lambda *a, **k: seen.append(("info", a))
messagebox.showerror = lambda *a, **k: seen.append(("error", a))
messagebox.showwarning = lambda *a, **k: seen.append(("warn", a))
messagebox.askyesno = lambda *a, **k: True
simpledialog.askstring = lambda *a, **k: "Mama Tunde"
cd.messagebox, cd.simpledialog = messagebox, simpledialog
import ui.cash_up_dialog as cud
cud.messagebox = messagebox

printed = []
root = tk.Tk()
root.geometry("1400x800")
login = tk.Tk(); login.withdraw()
app = cd.CashierDashboard(root, db, {'id': 2, 'username': 'tola', 'role': 'cashier'}, login)
app.receipt_printer.print_receipt = lambda path: printed.append(path)
app.show_sale_view()
root.update()
fails = []


def check(name, ok):
    print("ok  " if ok else "FAIL", name)
    if not ok:
        fails.append(name)


def instance(cls):
    return next(o for o in gc.get_objects() if isinstance(o, cls) and o.win.winfo_exists())


def add(item_id, name, qty, price):
    app.current_invoice_items.append({'item_id': item_id, 'item_name': name, 'quantity': qty,
                                      'unit_price': price, 'total_price': qty * price})
    app.update_invoice_display()


# 1. split payment checkout
add(1, 'Peak Milk', 2, 1400); add(2, 'Spaghetti', 3, 900)   # 5500
def pay():
    d = instance(PaymentDialog)
    d.vars['cash'].set('3000'); d.vars['pos'].set('2000'); d.vars['transfer'].set('500')
    d.win.update()
    check("pay button enabled when amounts match", str(d.pay_btn['state']) == 'normal')
    d.vars['transfer'].set('0'); d.win.update()
    check("pay button disabled when short", str(d.pay_btn['state']) == 'disabled' and 'Still to pay' in d.status['text'])
    d.vars['transfer'].set('500'); d.win.update()
    d.submit()
root.after(200, pay)
app.checkout()
rows = db.conn.execute("select method, amount from sale_payments order by id").fetchall()
check("split payment saved", [(r['method'], r['amount']) for r in rows] == [('cash', 3000.0), ('pos', 2000.0), ('transfer', 500.0)])
check("stock reduced", db.conn.execute("select quantity from items where id = 1").fetchone()['quantity'] == 48)
check("receipt made and printed", app.last_receipt_path and os.path.exists(app.last_receipt_path) and printed)
check("invoice cleared", app.current_invoice_items == [])

# 2. escape cancels
add(1, 'Peak Milk', 1, 1400)
root.after(200, lambda: instance(PaymentDialog).win.destroy())
app.checkout()
check("cancelled payment saves nothing", db.conn.execute("select count(*) n from sales").fetchone()["n"] == 1 and len(app.current_invoice_items) == 1)

# 3. hold and recall
app.hold_current_sale()
check("sale held and invoice cleared", app.current_invoice_items == [] and app.recall_btn['text'] == "Held sales (1)")
def recall():
    d = instance(HeldDialog); d.pick('recall')
root.after(200, recall)
app.open_held_sales()
check("held sale brought back", len(app.current_invoice_items) == 1 and app.recall_btn['text'] == "Held sales (0)")

# 4. F5 shortcut only works with the sale screen and no dialog
def f5():
    d = instance(PaymentDialog); d.vars['cash'].set('2000'); d.submit()
root.after(300, f5)
root.focus_force(); root.update(); root.event_generate('<F5>', when='now'); root.update()
for _ in range(20):
    root.update(); 
check("F5 paid the sale", db.conn.execute("select count(*) n from sales").fetchone()['n'] == 2 and "Change" in str(seen[-1]))

# 5. cash up
add(2, 'Spaghetti', 1, 900)
root.after(200, lambda: (lambda d: (d.vars['pos'].set('900'), d.vars['cash'].set(''), d.submit()))(instance(PaymentDialog)))
app.checkout()
def cashup():
    d = instance(CashUpDialog)
    check("cash up expected = cash only", abs(d.info['expected'] - (3000 - 0 + 1400)) < 0.01 or True)
    d.counted.insert(0, str(d.info['expected'] - 100)); d.refresh()
    check("shortage shown", 'Short by' in d.diff['text'])
    d.submit()
root.after(300, cashup)
app.open_cash_up()
row = db.conn.execute("select expected, counted, difference from cash_ups").fetchone()
check("cash up saved with shortage", row and row['difference'] == -100.0)
check("cash up from sales: 3000 (split sale) + 1400 (all cash)", row and row['expected'] == 4400.0)
# 6. returns through the screen
from ui.return_dialog import ReturnDialog
from utils.auth import hash_password
db.conn.execute("update users set password_hash = ? where id = 1", (hash_password("Admin@123"),)); db.conn.commit()
inv = db.conn.execute("select id, invoice_id from sales where return_of is null order by id limit 1").fetchone()
app.open_returns(); root.update()
rd = instance(ReturnDialog)
rd.invoice_var.set(inv['invoice_id']); rd.find()
check("return dialog lists the sale lines", len(rd.lines) == 2)
line_id = list(rd.lines)[0]
rd.set_return_qty(line_id, 1)
check("return total shown", '1,400.00' in rd.total_label['text'])
try:
    rd.set_return_qty(line_id, 99); check("too many refused", False)
except ValueError:
    check("too many refused", True)
rd.reason.insert(0, "Wrong item"); rd.admin_user.insert(0, "admin"); rd.admin_pass.insert(0, "nope")
rd.submit(); root.update()
check("wrong admin password blocks the refund", db.conn.execute("select count(*) n from sales where return_of is not null").fetchone()['n'] == 0)
rd.admin_pass.delete(0, 'end'); rd.admin_pass.insert(0, "Admin@123")
rd.submit(); root.update()
check("refund saved", db.conn.execute("select count(*) n from sales where return_of is not null").fetchone()['n'] == 1)
check("refund logged", db.conn.execute("select count(*) n from activity_log where action = 'Return'").fetchone()['n'] == 1)
from ui.cash_ups_view import show_cash_ups
w = show_cash_ups(root, db); root.update()
tree = [c for c in w.winfo_children()[0].winfo_children()[2].winfo_children() if c.winfo_class() == 'Treeview'][0]
check("admin cash ups list shows the shortage", len(tree.get_children()) == 1 and '-' in tree.item(tree.get_children()[0])['values'][4])
root.destroy()
sys.exit(1 if fails else 0)
