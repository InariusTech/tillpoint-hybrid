"""Admin window: every cashier's end of day cash ups, shortages in red."""
import tkinter as tk
from tkinter import ttk

from config import COLORS, CURRENCY_SYMBOL
from utils.table_prefs import remember_columns


def show_cash_ups(parent, db):
    win = tk.Toplevel(parent)
    win.title("Cash Ups")
    win.geometry("980x560")
    win.configure(bg=COLORS['white'])
    win.transient(parent)
    frame = tk.Frame(win, bg=COLORS['white'], padx=20, pady=20)
    frame.pack(fill='both', expand=True)
    tk.Label(frame, text="Cash Ups", font=("Arial", 16, "bold"), bg=COLORS['white']).pack(pady=(0, 6))
    summary = tk.Label(frame, text="", bg=COLORS['white'], fg=COLORS['text_light'])
    summary.pack(pady=(0, 12))

    cols = ('Closed', 'Cashier', 'Expected', 'Counted', 'Difference', 'Left in till', 'Note')
    box = tk.Frame(frame, bg=COLORS['white'])
    box.pack(fill='both', expand=True)
    bar = ttk.Scrollbar(box)
    bar.pack(side='right', fill='y')
    tree = ttk.Treeview(box, columns=cols, show='headings', yscrollcommand=bar.set)
    bar.config(command=tree.yview)
    for c, w in zip(cols, (150, 110, 110, 110, 110, 110, 250)):
        tree.heading(c, text=c)
        tree.column(c, width=w, anchor='w' if c in ('Closed', 'Cashier', 'Note') else 'e')
    tree.tag_configure('short', foreground=COLORS['danger'])
    tree.tag_configure('over', foreground=COLORS['warning'])
    tree.pack(side='left', fill='both', expand=True)
    remember_columns(tree, 'admin_cash_ups')

    db.connect()
    try:
        db.cursor.execute(
            """SELECT c.*, u.username FROM cash_ups c JOIN users u ON u.id = c.cashier_id
               ORDER BY c.closed_at DESC, c.id DESC LIMIT 500""")
        rows = db.cursor.fetchall()
    finally:
        db.close()

    short = 0.0
    for r in rows:
        diff = float(r['difference'])
        if diff < -0.005:
            short += -diff
        tag = 'short' if diff < -0.005 else 'over' if diff > 0.005 else ''
        money = lambda v: f"{CURRENCY_SYMBOL}{float(v):,.2f}"
        tree.insert('', 'end', tags=(tag,), values=(
            r['closed_at'].strftime("%Y-%m-%d %H:%M") if hasattr(r['closed_at'], 'strftime') else r['closed_at'],
            r['username'], money(r['expected']), money(r['counted']), money(diff),
            money(r['leftover']), r['note'] or ''))
    summary.config(text=f"{len(rows)} cash ups. Total shortage: {CURRENCY_SYMBOL}{short:,.2f}" if rows
                   else "No cash ups yet.")
    return win
