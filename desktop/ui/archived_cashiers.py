"""Archived Cashiers: removed accounts, kept for auditing and reporting."""

import tkinter as tk
from tkinter import ttk, messagebox, simpledialog

from config import COLORS
from utils.table_prefs import remember_columns


class ArchivedCashiersWindow:
    def __init__(self, parent, db_manager, dashboard, on_change=None):
        self.db_manager = db_manager
        self.dashboard = dashboard      # the admin dashboard (for the password check and activity log)
        self.on_change = on_change

        self.window = tk.Toplevel(parent)
        self.window.title("Archived Cashiers")
        self.window.geometry("820x480")
        self.window.configure(bg=COLORS['white'])
        self.window.transient(parent)

        main = tk.Frame(self.window, bg=COLORS['white'], padx=20, pady=15)
        main.pack(fill='both', expand=True)
        tk.Label(main, text="ARCHIVED CASHIERS", font=("Arial", 16, "bold"),
                 bg=COLORS['white'], fg=COLORS['primary']).pack(anchor='w')
        tk.Label(main, text="These accounts cannot log in. Their sales, transactions and activity records "
                            "are kept and still appear in reports.",
                 font=("Arial", 10), bg=COLORS['white'], fg=COLORS['text_light'],
                 wraplength=760, justify='left').pack(anchor='w', pady=(0, 10))

        frame = tk.Frame(main, bg=COLORS['white'])
        frame.pack(fill='both', expand=True)
        cols = ('Username', 'Role', 'Archived On', 'Archived By', 'Sales Kept')
        self.tree = ttk.Treeview(frame, columns=cols, show='headings', selectmode='browse')
        for c, w in zip(cols, (170, 90, 170, 150, 90)):
            self.tree.heading(c, text=c)
            self.tree.column(c, width=w, anchor='center' if c == 'Sales Kept' else 'w')
        self.tree.pack(fill='both', expand=True)
        remember_columns(self.tree, 'archived_cashiers')

        tk.Button(main, text="↩ Restore Selected Cashier", font=("Arial", 11, "bold"), relief='flat',
                  cursor='hand2', bg=COLORS['accent'], fg=COLORS['white'], pady=8,
                  command=self.restore).pack(fill='x', pady=(10, 0))
        tk.Label(main, text="A restored cashier comes back as SUSPENDED. Press Reactivate to let them log in.",
                 font=("Arial", 9, "italic"), bg=COLORS['white'], fg=COLORS['text_light']).pack(anchor='w', pady=(4, 0))
        self.load()

    def load(self):
        self.tree.delete(*self.tree.get_children())
        try:
            self.db_manager.connect()
            self.db_manager.cursor.execute(
                "SELECT u.id, u.username, u.role, u.archived_at, a.username AS archived_by_name, "
                "(SELECT COUNT(*) FROM sales s WHERE s.cashier_id = u.id) AS sales_count "
                "FROM users u LEFT JOIN users a ON u.archived_by = a.id "
                "WHERE u.is_archived = 1 ORDER BY u.archived_at DESC")
            rows = self.db_manager.cursor.fetchall()
            self.db_manager.close()
        except Exception as e:
            messagebox.showerror("Error", f"Could not load archived cashiers:\n{e}", parent=self.window)
            return
        for r in rows:
            when = r['archived_at'].strftime("%d/%m/%Y %I:%M %p") if r['archived_at'] else "-"
            self.tree.insert('', 'end', iid=str(r['id']),
                             values=(r['username'], r['role'].upper(), when,
                                     r['archived_by_name'] or "-", r['sales_count']))
        if not rows:
            self.tree.insert('', 'end', values=("No archived cashiers", "", "", "", ""))

    def restore(self):
        selected = self.tree.focus()
        if not selected or not selected.isdigit():
            messagebox.showinfo("Restore", "Select a cashier first.", parent=self.window)
            return
        name = self.tree.item(selected, 'values')[0]
        password = simpledialog.askstring("Authorization Required",
                                          f"Enter your admin password to restore '{name}':",
                                          show='*', parent=self.window)
        if not password:
            return
        if not self.dashboard._verify_admin_password(password):
            messagebox.showerror("Access Denied", "Incorrect password!", parent=self.window)
            return
        try:
            self.db_manager.connect()
            self.db_manager.cursor.execute(
                "UPDATE users SET is_archived = 0, is_active = 0, archived_at = NULL, archived_by = NULL "
                "WHERE id = %s", (int(selected),))
            self.db_manager.conn.commit()
            self.db_manager.close()
        except Exception as e:
            messagebox.showerror("Error", f"Could not restore:\n{e}", parent=self.window)
            return
        self.dashboard.log_activity("Restore User", f"Restored archived user: {name}")
        messagebox.showinfo("Restored", f"'{name}' is back in the cashier list (suspended).", parent=self.window)
        self.load()
        if self.on_change:
            self.on_change()
