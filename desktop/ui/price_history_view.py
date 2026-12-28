"""Price History window: every change to an item's selling price or cost price."""

import tkinter as tk
from tkinter import ttk, messagebox

from config import COLORS, CURRENCY_SYMBOL
from utils.table_prefs import remember_columns

FIELD_NAMES = {'selling_price': 'Selling Price', 'cost_price': 'Cost Price'}


class PriceHistoryWindow:
    def __init__(self, parent, db_manager):
        self.db_manager = db_manager
        self.window = tk.Toplevel(parent)
        self.window.title("Price History")
        self.window.geometry("1050x600")
        self.window.minsize(800, 400)
        self.window.configure(bg=COLORS['white'])
        self.window.transient(parent)

        main = tk.Frame(self.window, bg=COLORS['white'], padx=20, pady=15)
        main.pack(fill='both', expand=True)

        tk.Label(main, text="PRICE HISTORY", font=("Arial", 16, "bold"),
                 bg=COLORS['white'], fg=COLORS['primary']).pack(anchor='w')
        tk.Label(main, text="Every change to a selling price or cost price, with the old price, "
                            "new price, date and who made the change. Old sales keep the prices they were sold at.",
                 font=("Arial", 10), bg=COLORS['white'], fg=COLORS['text_light'],
                 wraplength=950, justify='left').pack(anchor='w', pady=(0, 10))

        search = tk.Frame(main, bg=COLORS['white'])
        search.pack(fill='x', pady=(0, 10))
        tk.Label(search, text="Search item:", font=("Arial", 11, "bold"), bg=COLORS['white']).pack(side='left')
        self.search_var = tk.StringVar()
        entry = tk.Entry(search, textvariable=self.search_var, font=("Arial", 11), relief='solid', borderwidth=1)
        entry.pack(side='left', fill='x', expand=True, padx=10, ipady=4)
        entry.bind('<KeyRelease>', lambda e: self.load())

        frame = tk.Frame(main, bg=COLORS['white'])
        frame.pack(fill='both', expand=True)
        cols = ('Date', 'Item', 'Price Changed', 'Old Price', 'New Price', 'Change', 'Changed By')
        scroll = ttk.Scrollbar(frame, orient='vertical')
        self.tree = ttk.Treeview(frame, columns=cols, show='headings', yscrollcommand=scroll.set)
        scroll.config(command=self.tree.yview)
        widths = {'Date': 150, 'Item': 260, 'Price Changed': 110, 'Old Price': 110,
                  'New Price': 110, 'Change': 110, 'Changed By': 130}
        for c in cols:
            self.tree.heading(c, text=c)
            self.tree.column(c, width=widths[c], anchor='e' if c in ('Old Price', 'New Price', 'Change') else 'w')
        scroll.pack(side='right', fill='y')
        self.tree.pack(side='left', fill='both', expand=True)
        remember_columns(self.tree, 'price_history')

        self.count_label = tk.Label(main, text="", font=("Arial", 10), bg=COLORS['white'], fg=COLORS['text_light'])
        self.count_label.pack(anchor='w', pady=(6, 0))
        self.load()

    def load(self):
        term = self.search_var.get().strip()
        sql = ("SELECT h.change_date, i.item_name, h.field_name, h.old_price, h.new_price, "
               "h.change_value, u.username FROM price_change_history h "
               "LEFT JOIN items i ON h.item_id = i.id LEFT JOIN users u ON h.changed_by = u.id ")
        params = []
        if term:
            sql += "WHERE i.item_name LIKE %s "
            params.append(f"%{term}%")
        sql += "ORDER BY h.change_date DESC, h.id DESC LIMIT 1000"
        try:
            self.db_manager.connect()
            self.db_manager.cursor.execute(sql, params)
            rows = self.db_manager.cursor.fetchall()
            self.db_manager.close()
        except Exception as e:
            messagebox.showerror("Error", f"Could not load price history:\n{e}", parent=self.window)
            return

        self.tree.delete(*self.tree.get_children())
        for r in rows:
            change = float(r['change_value'])
            self.tree.insert('', 'end', values=(
                r['change_date'].strftime("%d/%m/%Y %I:%M %p"),
                r['item_name'] or "(item removed)",
                FIELD_NAMES.get(r['field_name'], r['field_name']),
                f"{CURRENCY_SYMBOL}{float(r['old_price']):,.2f}",
                f"{CURRENCY_SYMBOL}{float(r['new_price']):,.2f}",
                f"{'+' if change > 0 else ''}{CURRENCY_SYMBOL}{change:,.2f}",
                r['username'] or "Unknown"))
        self.count_label.config(text=f"{len(rows)} change(s) shown" + (" (latest 1,000)" if len(rows) == 1000 else ""))
