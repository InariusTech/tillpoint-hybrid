"""Payment window: cash, POS and transfer in one place."""
import tkinter as tk
from tkinter import ttk

from config import COLORS, CURRENCY_SYMBOL
from utils.payments import PaymentError, plan_payment


class PaymentDialog:
    """Shows the total and lets the cashier split it. `result` is None if cancelled,
    otherwise the dict from utils.payments.plan_payment."""

    def __init__(self, parent, total, print_receipt=True):
        self.total = total
        self.result = None
        self.win = tk.Toplevel(parent)
        self.win.title("Take payment")
        self.win.configure(bg=COLORS['white'])
        self.win.resizable(False, False)
        self.win.transient(parent)

        body = tk.Frame(self.win, bg=COLORS['white'], padx=24, pady=20)
        body.pack()
        tk.Label(body, text="Total to pay", font=("Arial", 11), bg=COLORS['white'],
                 fg=COLORS['text_light']).pack(anchor='w')
        tk.Label(body, text=f"{CURRENCY_SYMBOL}{total:,.2f}", font=("Arial", 26, "bold"),
                 bg=COLORS['white'], fg=COLORS['primary']).pack(anchor='w', pady=(0, 12))

        self.vars = {}
        self.entries = {}
        for key, label in (('cash', 'Cash given'), ('pos', 'POS'), ('transfer', 'Transfer')):
            row = tk.Frame(body, bg=COLORS['white'])
            row.pack(fill='x', pady=4)
            tk.Label(row, text=label, width=12, anchor='w', font=("Arial", 12),
                     bg=COLORS['white']).pack(side='left')
            var = tk.StringVar()
            var.trace_add('write', lambda *_: self.refresh())
            entry = tk.Entry(row, textvariable=var, font=("Arial", 14), width=14, justify='right',
                             relief='solid', borderwidth=1)
            entry.pack(side='left', ipady=5)
            self.vars[key], self.entries[key] = var, entry

        quick = tk.Frame(body, bg=COLORS['white'])
        quick.pack(fill='x', pady=(8, 0))
        for label, key in (("All cash", 'cash'), ("All POS", 'pos'), ("All transfer", 'transfer')):
            tk.Button(quick, text=label, relief='flat', bg=COLORS['background'], cursor='hand2',
                      command=lambda k=key: self.fill_all(k)).pack(side='left', padx=(0, 6), ipadx=6, ipady=3)

        self.status = tk.Label(body, text="", font=("Arial", 13, "bold"), bg=COLORS['white'], anchor='w')
        self.status.pack(fill='x', pady=(14, 8))

        buttons = tk.Frame(body, bg=COLORS['white'])
        buttons.pack(fill='x')
        self.pay_btn = tk.Button(
            buttons, text="Pay and print receipt (F5)" if print_receipt else "Pay and save (F2)",
            font=("Arial", 12, "bold"), bg=COLORS['success'], fg=COLORS['white'], relief='flat',
            cursor='hand2', command=self.submit, padx=14, pady=8)
        self.pay_btn.pack(side='left')
        tk.Button(buttons, text="Cancel (Esc)", font=("Arial", 11), relief='flat', cursor='hand2',
                  bg=COLORS['background'], command=self.win.destroy, padx=14, pady=8).pack(side='left', padx=10)

        self.win.bind('<Return>', lambda e: self.submit())
        self.win.bind('<F5>', lambda e: self.submit())
        self.win.bind('<F2>', lambda e: self.submit())
        self.win.bind('<Escape>', lambda e: self.win.destroy())
        self.fill_all('cash')
        self.entries['cash'].focus_set()
        self.entries['cash'].select_range(0, 'end')
        self.win.grab_set()
        parent.wait_window(self.win)

    def fill_all(self, key):
        for k, v in self.vars.items():
            v.set(f"{self.total:.2f}" if k == key else "")
        self.entries[key].focus_set()

    def _plan(self):
        return plan_payment(self.total, self.vars['cash'].get(), self.vars['pos'].get(),
                            self.vars['transfer'].get())

    def refresh(self):
        try:
            plan = self._plan()
        except PaymentError as e:
            self.status.config(text=str(e), fg=COLORS['danger'])
            self.pay_btn.config(state='disabled')
            return
        text = f"Change to give: {CURRENCY_SYMBOL}{plan['change']:,.2f}" if plan['change'] else "Exact amount"
        self.status.config(text=text, fg=COLORS['success'])
        self.pay_btn.config(state='normal')

    def submit(self):
        try:
            self.result = self._plan()
        except PaymentError:
            return
        self.win.destroy()
