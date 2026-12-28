"""Returns and refunds window for the cashier. An admin must approve with their password."""
import tkinter as tk
from tkinter import messagebox, ttk

from config import COLORS, CURRENCY_SYMBOL
from utils import refunds
from utils.payments import METHOD_LABELS, METHODS


class ReturnDialog:
    def __init__(self, parent, db, user, on_done=None):
        self.db, self.user, self.on_done = db, user, on_done
        self.sale = None
        self.lines = {}
        self.qty = {}
        self.win = tk.Toplevel(parent)
        self.win.title("Returns and refunds")
        self.win.geometry("760x720")
        self.win.configure(bg=COLORS['white'])
        self.win.transient(parent)
        body = tk.Frame(self.win, bg=COLORS['white'], padx=20, pady=14)
        body.pack(fill='both', expand=True)

        tk.Label(body, text="1. Find the sale", font=("Arial", 12, "bold"), bg=COLORS['white']).pack(anchor='w')
        row = tk.Frame(body, bg=COLORS['white'])
        row.pack(fill='x', pady=4)
        self.invoice_var = tk.StringVar()
        entry = tk.Entry(row, textvariable=self.invoice_var, font=("Arial", 11), relief='solid', borderwidth=1)
        entry.pack(side='left', fill='x', expand=True, ipady=5)
        entry.bind('<Return>', lambda e: self.find())
        tk.Button(row, text="Find invoice", relief='flat', bg=COLORS['accent'], fg=COLORS['white'], padx=12, pady=4,
                  command=self.find).pack(side='left', padx=6)
        cols = ('Invoice', 'Date', 'Cashier', 'Total')
        self.recent = ttk.Treeview(body, columns=cols, show='headings', height=4)
        for c, w in zip(cols, (260, 150, 110, 110)):
            self.recent.heading(c, text=c)
            self.recent.column(c, width=w)
        self.recent.pack(fill='x', pady=4)
        for s in refunds.recent_sales(db):
            self.recent.insert('', 'end', iid=str(s['id']), values=(
                s['invoice_id'], s['sale_date'].strftime('%d %b %H:%M') if hasattr(s['sale_date'], 'strftime') else s['sale_date'],
                s['cashier'], f"{CURRENCY_SYMBOL}{float(s['grand_total']):,.2f}"))
        self.recent.bind('<Double-1>', lambda e: self.pick_recent())

        tk.Label(body, text="2. Choose what comes back", font=("Arial", 12, "bold"), bg=COLORS['white']).pack(anchor='w', pady=(10, 0))
        lcols = ('Item', 'Bought', 'Returned before', 'Return now', 'Price')
        self.tree = ttk.Treeview(body, columns=lcols, show='headings', height=5)
        for c, w in zip(lcols, (260, 70, 110, 90, 100)):
            self.tree.heading(c, text=c)
            self.tree.column(c, width=w)
        self.tree.pack(fill='x', pady=4)
        qrow = tk.Frame(body, bg=COLORS['white'])
        qrow.pack(fill='x')
        tk.Label(qrow, text="Quantity to return:", bg=COLORS['white']).pack(side='left')
        self.qty_var = tk.StringVar(value="1")
        tk.Entry(qrow, textvariable=self.qty_var, width=6, justify='right', relief='solid', borderwidth=1).pack(side='left', padx=6, ipady=3)
        self.restock = tk.BooleanVar(value=True)
        tk.Checkbutton(qrow, text="Put back in stock", variable=self.restock, bg=COLORS['white']).pack(side='left', padx=10)
        tk.Button(qrow, text="Set for selected item", relief='flat', bg=COLORS['secondary'], fg=COLORS['white'], padx=10,
                  command=self.set_selected).pack(side='left')
        self.total_label = tk.Label(body, text="", font=("Arial", 13, "bold"), bg=COLORS['white'], fg=COLORS['primary'])
        self.total_label.pack(anchor='e', pady=6)

        tk.Label(body, text="3. Refund and approval", font=("Arial", 12, "bold"), bg=COLORS['white']).pack(anchor='w')
        mrow = tk.Frame(body, bg=COLORS['white'])
        mrow.pack(fill='x', pady=3)
        self.method = tk.StringVar(value='cash')
        tk.Label(mrow, text="Give money back by:", bg=COLORS['white']).pack(side='left')
        for m in METHODS:
            tk.Radiobutton(mrow, text=METHOD_LABELS[m], variable=self.method, value=m, bg=COLORS['white']).pack(side='left', padx=6)
        self.reason = self.field(body, "Reason:", 44)
        self.admin_user = self.field(body, "Admin username:", 20)
        self.admin_pass = self.field(body, "Admin password:", 20, show='*')
        tk.Button(body, text="Refund now", font=("Arial", 12, "bold"), bg=COLORS['success'], fg=COLORS['white'], relief='flat',
                  padx=16, pady=8, cursor='hand2', command=self.submit).pack(anchor='w', pady=10)
        self.win.bind('<Escape>', lambda e: self.win.destroy())
        self.win.grab_set()

    def field(self, parent, label, width, show=None):
        row = tk.Frame(parent, bg=COLORS['white'])
        row.pack(fill='x', pady=2)
        tk.Label(row, text=label, width=16, anchor='w', bg=COLORS['white']).pack(side='left')
        e = tk.Entry(row, width=width, relief='solid', borderwidth=1, show=show or '')
        e.pack(side='left', ipady=3)
        return e

    def pick_recent(self):
        sel = self.recent.selection()
        if sel:
            self.invoice_var.set(self.recent.item(sel[0])['values'][0])
            self.find()

    def find(self):
        sale = refunds.find_sale(self.db, self.invoice_var.get())
        if not sale:
            messagebox.showerror("Returns", "No sale found with that invoice number.", parent=self.win)
            return
        self.load_sale(sale)

    def load_sale(self, sale):
        self.sale = sale
        self.qty = {}
        self.tree.delete(*self.tree.get_children())
        self.lines = {r['id']: r for r in refunds.returnable_lines(self.db, sale['id'])}
        for r in self.lines.values():
            self.tree.insert('', 'end', iid=str(r['id']), values=(
                r['item_name'], r['sold'], r['returned'], 0, f"{CURRENCY_SYMBOL}{float(r['unit_price']):,.2f}"))
        self.invoice_var.set(sale['invoice_id'])
        self.update_total()

    def set_selected(self):
        sel = self.tree.selection()
        if not sel:
            messagebox.showinfo("Returns", "Click an item in the list first.", parent=self.win)
            return
        try:
            self.set_return_qty(int(sel[0]), int(self.qty_var.get()), self.restock.get())
        except ValueError as e:
            messagebox.showerror("Returns", str(e) or "Enter the quantity as a whole number.", parent=self.win)

    def set_return_qty(self, line_id, qty, restock=True):
        line = self.lines[line_id]
        if qty < 0 or qty > line['left']:
            raise ValueError(f"You can return 0 to {line['left']} of '{line['item_name']}'.")
        self.qty[line_id] = (qty, restock)
        vals = list(self.tree.item(str(line_id))['values'])
        vals[3] = qty
        self.tree.item(str(line_id), values=vals)
        self.update_total()

    def total(self):
        return round(sum(self.lines[i]['unit_price'] * q for i, (q, _) in self.qty.items()), 2)

    def update_total(self):
        self.total_label.config(text=f"Refund total: {CURRENCY_SYMBOL}{self.total():,.2f}")

    def submit(self):
        if not self.sale:
            messagebox.showerror("Returns", "Find the sale first.", parent=self.win)
            return
        approver = refunds.approve_admin(self.db, self.admin_user.get(), self.admin_pass.get())
        if not approver:
            messagebox.showerror("Returns", "The admin username or password is wrong.", parent=self.win)
            return
        picks = [{'sale_item_id': i, 'quantity': q, 'restock': r} for i, (q, r) in self.qty.items()]
        try:
            result = refunds.process_return(self.db, self.sale['id'], self.user['id'], approver['id'], picks,
                                            self.method.get(), self.reason.get())
        except refunds.ReturnError as e:
            messagebox.showerror("Returns", str(e), parent=self.win)
            return
        result.update(method=self.method.get(), approver=approver['username'], reason=self.reason.get().strip())
        if self.on_done:
            self.on_done(result)
        self.win.destroy()
