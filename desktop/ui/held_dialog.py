"""Pick a held sale to bring back."""
import tkinter as tk
from tkinter import ttk

from config import COLORS, CURRENCY_SYMBOL


class HeldDialog:
    """`action` ends up as ('recall', id), ('discard', id) or None."""

    def __init__(self, parent, held_sales):
        self.action = None
        self.win = tk.Toplevel(parent)
        self.win.title("Held sales")
        self.win.configure(bg=COLORS['white'])
        self.win.transient(parent)
        self.win.geometry("520x360")
        tk.Label(self.win, text="Held sales", font=("Arial", 14, "bold"), bg=COLORS['white']).pack(pady=(14, 6))
        cols = ('Label', 'Items', 'Total', 'Held at')
        self.tree = ttk.Treeview(self.win, columns=cols, show='headings', height=8)
        for c, w in zip(cols, (200, 60, 110, 110)):
            self.tree.heading(c, text=c)
            self.tree.column(c, width=w)
        self.tree.pack(fill='both', expand=True, padx=14, pady=6)
        for h in held_sales:
            self.tree.insert('', 'end', iid=str(h['id']), values=(
                h['label'], h['lines'], f"{CURRENCY_SYMBOL}{h['total']:,.2f}", h['created_at'].strftime('%H:%M')))
        if held_sales:
            self.tree.selection_set(str(held_sales[0]['id']))
        row = tk.Frame(self.win, bg=COLORS['white'])
        row.pack(pady=10)
        tk.Button(row, text="Bring back", bg=COLORS['success'], fg=COLORS['white'], relief='flat', padx=14, pady=6,
                  command=lambda: self.pick('recall')).pack(side='left', padx=6)
        tk.Button(row, text="Throw away", bg=COLORS['danger'], fg=COLORS['white'], relief='flat', padx=14, pady=6,
                  command=lambda: self.pick('discard')).pack(side='left', padx=6)
        tk.Button(row, text="Close", relief='flat', padx=14, pady=6, command=self.win.destroy).pack(side='left', padx=6)
        self.tree.bind('<Double-1>', lambda e: self.pick('recall'))
        self.win.bind('<Escape>', lambda e: self.win.destroy())
        self.win.grab_set()
        parent.wait_window(self.win)

    def pick(self, what):
        sel = self.tree.selection()
        if not sel:
            return
        self.action = (what, int(sel[0]))
        self.win.destroy()
