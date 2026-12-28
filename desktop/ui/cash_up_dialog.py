"""End of day cash up for the cashier."""
import tkinter as tk
from tkinter import messagebox

from config import COLORS, CURRENCY_SYMBOL
from utils import cashup


class CashUpDialog:
    def __init__(self, parent, db, user, on_done=None):
        self.db, self.user, self.on_done = db, user, on_done
        self.info = cashup.summary(db, user['id'])
        self.win = tk.Toplevel(parent)
        self.win.title("Cash up")
        self.win.configure(bg=COLORS['white'])
        self.win.transient(parent)
        self.win.resizable(False, False)
        body = tk.Frame(self.win, bg=COLORS['white'], padx=24, pady=18)
        body.pack()
        tk.Label(body, text="End of day cash up", font=("Arial", 15, "bold"), bg=COLORS['white']).pack(anchor='w')
        since = self.info['since']
        tk.Label(body, text=("Since " + since.strftime('%d %b %H:%M')) if since else "No sales yet",
                 bg=COLORS['white'], fg=COLORS['text_light']).pack(anchor='w', pady=(0, 10))
        i = self.info
        for label, value in (("Sales made", f"{i['sales_count']}"),
                             ("Cash left in till last time", self.money(i['opening'])),
                             ("Cash from sales", self.money(i['cash_sales'])),
                             ("Paid by POS", self.money(i['pos_total'])),
                             ("Paid by transfer", self.money(i['transfer_total']))):
            self.line(body, label, value)
        tk.Frame(body, height=1, bg=COLORS['background']).pack(fill='x', pady=8)
        self.line(body, "Cash that should be in the till", self.money(i['expected']), bold=True)

        self.counted = self.field(body, "Cash you counted")
        self.leftover = self.field(body, "Cash you leave in the till")
        self.leftover.insert(0, "0")
        self.note = self.field(body, "Note (optional)", width=28)
        self.diff = tk.Label(body, text="", font=("Arial", 13, "bold"), bg=COLORS['white'], anchor='w')
        self.diff.pack(fill='x', pady=(10, 6))
        self.counted.bind('<KeyRelease>', lambda e: self.refresh())
        row = tk.Frame(body, bg=COLORS['white'])
        row.pack(fill='x', pady=(4, 0))
        tk.Button(row, text="Close the till", bg=COLORS['success'], fg=COLORS['white'], relief='flat',
                  font=("Arial", 11, "bold"), padx=14, pady=7, cursor='hand2', command=self.submit).pack(side='left')
        tk.Button(row, text="Cancel", relief='flat', padx=14, pady=7, command=self.win.destroy).pack(side='left', padx=8)
        self.counted.focus_set()
        self.win.bind('<Escape>', lambda e: self.win.destroy())
        self.win.grab_set()
        parent.wait_window(self.win)

    @staticmethod
    def money(v):
        return f"{CURRENCY_SYMBOL}{v:,.2f}"

    def line(self, parent, label, value, bold=False):
        row = tk.Frame(parent, bg=COLORS['white'])
        row.pack(fill='x', pady=1)
        f = ("Arial", 11, "bold") if bold else ("Arial", 11)
        tk.Label(row, text=label, font=f, bg=COLORS['white']).pack(side='left')
        tk.Label(row, text=value, font=f, bg=COLORS['white']).pack(side='right', padx=(40, 0))

    def field(self, parent, label, width=16):
        row = tk.Frame(parent, bg=COLORS['white'])
        row.pack(fill='x', pady=3)
        tk.Label(row, text=label, width=24, anchor='w', bg=COLORS['white']).pack(side='left')
        e = tk.Entry(row, width=width, justify='right', relief='solid', borderwidth=1, font=("Arial", 12))
        e.pack(side='left', ipady=3)
        return e

    def _num(self, entry):
        text = entry.get().replace(',', '').strip()
        return float(text) if text else 0.0

    def refresh(self):
        try:
            d = round(self._num(self.counted) - self.info['expected'], 2)
        except ValueError:
            self.diff.config(text="Enter the amount as a number", fg=COLORS['danger'])
            return
        if abs(d) < 0.005:
            self.diff.config(text="The till is correct", fg=COLORS['success'])
        elif d < 0:
            self.diff.config(text=f"Short by {self.money(-d)}", fg=COLORS['danger'])
        else:
            self.diff.config(text=f"Over by {self.money(d)}", fg=COLORS['warning'])

    def submit(self):
        try:
            counted, leftover = self._num(self.counted), self._num(self.leftover)
        except ValueError:
            messagebox.showerror("Cash up", "Enter the amounts as numbers.", parent=self.win)
            return
        if not self.counted.get().strip():
            messagebox.showerror("Cash up", "Enter the cash you counted.", parent=self.win)
            return
        if not messagebox.askyesno("Close the till", "Save this cash up? You cannot change it afterwards.", parent=self.win):
            return
        try:
            result = cashup.close_cash_up(self.db, self.user['id'], counted, leftover, self.note.get())
        except ValueError as e:
            messagebox.showerror("Cash up", str(e), parent=self.win)
            return
        if self.on_done:
            self.on_done(result)
        self.win.destroy()
