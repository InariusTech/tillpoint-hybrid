"""
Custom Report for TillPoint (Admin)

A self-contained report window. It only READS from the database
(sales, sale_items, items, users, customers). It does not change any data.

Features:
  - Any date range (From / To) with a click calendar, or type DD/MM/YYYY
  - Quick ranges: Today, Yesterday, This Week, This Month, This Year, All Time
  - Filter by day of the week (e.g. only Saturdays)
  - Filter by cashier
  - Views: All Transactions, By Date, By Day of Week, By Item, By Cashier
  - Double click a transaction to see the items bought
  - Totals: transactions, items sold, sales, cost, profit
  - Export to Excel (CSV) and PDF

Usage (from the admin dashboard):
    from ui.custom_report import CustomReportWindow
    CustomReportWindow(self.root, self.db_manager)
"""

import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from datetime import datetime, date, timedelta
import calendar
import csv

from config import COLORS, CURRENCY_SYMBOL, STORE_NAME
from utils.table_prefs import remember_columns

DATE_FORMAT = "%d/%m/%Y"
DAY_NAMES = ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"]
# MySQL DAYOFWEEK(): 1 = Sunday, 2 = Monday ... 7 = Saturday
MYSQL_DAY_NUMBER = {"Monday": 2, "Tuesday": 3, "Wednesday": 4, "Thursday": 5,
                    "Friday": 6, "Saturday": 7, "Sunday": 1}


def money(value):
    """Format a number as money with the currency symbol."""
    return f"{CURRENCY_SYMBOL}{float(value or 0):,.2f}"


def to_datetime(value):
    """MySQL normally returns datetime objects, but handle strings too."""
    if isinstance(value, datetime):
        return value
    if isinstance(value, date):
        return datetime(value.year, value.month, value.day)
    try:
        return datetime.fromisoformat(str(value))
    except ValueError:
        return datetime.strptime(str(value)[:19], "%Y-%m-%d %H:%M:%S")


# =====
# Date picker (built with Python's own calendar module, no extra install)
# =====
class DatePicker(tk.Frame):
    """An entry box with a calendar button. Holds a date as DD/MM/YYYY."""

    def __init__(self, parent, initial=None, **kwargs):
        super().__init__(parent, bg=COLORS['white'], **kwargs)
        self.var = tk.StringVar(value=(initial or date.today()).strftime(DATE_FORMAT))

        self.entry = tk.Entry(self, textvariable=self.var, width=12, font=("Arial", 11),
                              relief='solid', borderwidth=1, justify='center')
        self.entry.pack(side='left', ipady=3)

        tk.Button(self, text="Pick date", font=("Arial", 10), relief='flat', cursor='hand2',
                  bg=COLORS['background'], command=self.open_calendar).pack(side='left', padx=(3, 0))

        self.popup = None

    def get_date(self):
        """Return the date, or None if the text is not a valid DD/MM/YYYY date."""
        try:
            return datetime.strptime(self.var.get().strip(), DATE_FORMAT).date()
        except ValueError:
            return None

    def set_date(self, d):
        self.var.set(d.strftime(DATE_FORMAT))

    def open_calendar(self):
        if self.popup and self.popup.winfo_exists():
            self.popup.lift()
            return

        current = self.get_date() or date.today()
        self.view_year, self.view_month = current.year, current.month

        self.popup = tk.Toplevel(self)
        self.popup.title("Pick a date")
        self.popup.configure(bg=COLORS['white'])
        self.popup.resizable(False, False)
        self.popup.transient(self.winfo_toplevel())

        # Place the popup just under the entry box
        x = self.entry.winfo_rootx()
        y = self.entry.winfo_rooty() + self.entry.winfo_height() + 2
        self.popup.geometry(f"+{x}+{y}")

        nav = tk.Frame(self.popup, bg=COLORS['primary'])
        nav.pack(fill='x')

        btn_style = dict(bg=COLORS['primary'], fg=COLORS['white'], relief='flat',
                         cursor='hand2', font=("Arial", 10, "bold"), width=3)
        tk.Button(nav, text="«", command=lambda: self._move(years=-1), **btn_style).pack(side='left')
        tk.Button(nav, text="‹", command=lambda: self._move(months=-1), **btn_style).pack(side='left')
        tk.Button(nav, text="»", command=lambda: self._move(years=1), **btn_style).pack(side='right')
        tk.Button(nav, text="›", command=lambda: self._move(months=1), **btn_style).pack(side='right')

        self.title_label = tk.Label(nav, bg=COLORS['primary'], fg=COLORS['white'],
                                    font=("Arial", 11, "bold"))
        self.title_label.pack(side='left', expand=True, fill='x')

        self.days_frame = tk.Frame(self.popup, bg=COLORS['white'], padx=6, pady=6)
        self.days_frame.pack()

        tk.Button(self.popup, text="Today", relief='flat', cursor='hand2',
                  bg=COLORS['accent'], fg=COLORS['white'],
                  command=lambda: self._choose(date.today())).pack(fill='x', padx=6, pady=(0, 6))

        self._draw_month()

    def _move(self, months=0, years=0):
        month = self.view_month + months
        year = self.view_year + years
        while month < 1:
            month += 12
            year -= 1
        while month > 12:
            month -= 12
            year += 1
        self.view_year, self.view_month = year, month
        self._draw_month()

    def _draw_month(self):
        for w in self.days_frame.winfo_children():
            w.destroy()

        self.title_label.config(text=f"{calendar.month_name[self.view_month]} {self.view_year}")

        for col, name in enumerate(["Mo", "Tu", "We", "Th", "Fr", "Sa", "Su"]):
            tk.Label(self.days_frame, text=name, width=4, bg=COLORS['white'],
                     fg=COLORS['text_light'], font=("Arial", 9, "bold")).grid(row=0, column=col)

        selected = self.get_date()
        today = date.today()
        weeks = calendar.Calendar(firstweekday=0).monthdayscalendar(self.view_year, self.view_month)

        for row, week in enumerate(weeks, start=1):
            for col, day in enumerate(week):
                if day == 0:
                    tk.Label(self.days_frame, text="", width=4, bg=COLORS['white']).grid(row=row, column=col)
                    continue
                d = date(self.view_year, self.view_month, day)
                bg, fg = COLORS['white'], COLORS['text_dark']
                if d == today:
                    bg = COLORS['background']
                if d == selected:
                    bg, fg = COLORS['accent'], COLORS['white']
                tk.Button(self.days_frame, text=str(day), width=3, relief='flat', cursor='hand2',
                          bg=bg, fg=fg, font=("Arial", 9),
                          command=lambda d=d: self._choose(d)).grid(row=row, column=col, padx=1, pady=1)

    def _choose(self, d):
        self.set_date(d)
        if self.popup:
            self.popup.destroy()
            self.popup = None


# =====
# Custom report window
# =====
class CustomReportWindow:
    VIEWS = [
        ("All Transactions", "transactions"),
        ("By Date", "by_date"),
        ("By Day of Week", "by_day"),
        ("By Item", "by_item"),
        ("By Cashier", "by_cashier"),
    ]

    def __init__(self, parent, db_manager, title="Custom Report", default_view=None, default_range="this_month"):
        self.title = title
        self.parent = parent
        self.db_manager = db_manager

        # Remembers what is on screen, for exporting
        self.current_columns = []
        self.current_rows = []
        self.current_summary = ""
        self.current_title = ""

        self.window = tk.Toplevel(parent)
        self.window.title(self.title)
        self.window.geometry("1250x760")
        self.window.minsize(1000, 600)
        self.window.configure(bg=COLORS['white'])
        self.window.transient(parent)

        self.cashiers = self._load_cashiers()
        self._build_ui()
        if default_view:
            self.view_var.set(default_view)
        self.set_quick_range(default_range)
        self.generate()

    # ===== data
    def _query(self, sql, params=()):
        """Run a read-only query and always close the connection."""
        try:
            self.db_manager.connect()
            self.db_manager.cursor.execute(sql, params)
            return self.db_manager.cursor.fetchall()
        finally:
            try:
                self.db_manager.close()
            except Exception:
                pass

    def _load_cashiers(self):
        try:
            rows = self._query("SELECT id, username FROM users ORDER BY username")
            return {row['username']: row['id'] for row in rows}
        except Exception:
            return {}

    # ===== UI
    def _build_ui(self):
        main = tk.Frame(self.window, bg=COLORS['white'], padx=20, pady=15)
        main.pack(fill='both', expand=True)

        tk.Label(main, text=self.title.upper(), font=("Arial", 16, "bold"),
                 bg=COLORS['white'], fg=COLORS['primary']).pack(anchor='w')
        tk.Label(main, text="Trace transactions for any date range, day or cashier.",
                 font=("Arial", 10), bg=COLORS['white'], fg=COLORS['text_light']).pack(anchor='w', pady=(0, 10))

        # Row 1: dates and quick ranges
        row1 = tk.Frame(main, bg=COLORS['white'])
        row1.pack(fill='x', pady=4)

        tk.Label(row1, text="Custom Range   From:", font=("Arial", 11, "bold"), bg=COLORS['white']).pack(side='left')
        self.from_picker = DatePicker(row1)
        self.from_picker.pack(side='left', padx=(5, 15))

        tk.Label(row1, text="To:", font=("Arial", 11, "bold"), bg=COLORS['white']).pack(side='left')
        self.to_picker = DatePicker(row1)
        self.to_picker.pack(side='left', padx=(5, 20))

        quick = [("Today", "today"), ("Yesterday", "yesterday"), ("This Week", "this_week"),
                 ("Last Week", "last_week"), ("This Month", "this_month"), ("Last Month", "last_month"),
                 ("This Year", "this_year"), ("All Time", "all_time")]
        for label, key in quick:
            tk.Button(row1, text=label, font=("Arial", 9), relief='flat', cursor='hand2',
                      bg=COLORS['background'], fg=COLORS['text_dark'], padx=8, pady=3,
                      command=lambda k=key: self.set_quick_range(k, generate=True)).pack(side='left', padx=2)

        # Row 2: days of the week
        row2 = tk.Frame(main, bg=COLORS['white'])
        row2.pack(fill='x', pady=4)

        tk.Label(row2, text="Days:", font=("Arial", 11, "bold"), bg=COLORS['white']).pack(side='left')
        self.day_vars = {}
        for name in DAY_NAMES:
            var = tk.BooleanVar(value=True)
            self.day_vars[name] = var
            tk.Checkbutton(row2, text=name[:3], variable=var, bg=COLORS['white'],
                           font=("Arial", 10)).pack(side='left', padx=2)
        tk.Button(row2, text="All", font=("Arial", 9), relief='flat', cursor='hand2',
                  bg=COLORS['background'], command=lambda: self._set_all_days(True)).pack(side='left', padx=(8, 2))
        tk.Button(row2, text="None", font=("Arial", 9), relief='flat', cursor='hand2',
                  bg=COLORS['background'], command=lambda: self._set_all_days(False)).pack(side='left', padx=2)

        # Row 3: cashier, view, buttons
        row3 = tk.Frame(main, bg=COLORS['white'])
        row3.pack(fill='x', pady=(4, 10))

        tk.Label(row3, text="Cashier:", font=("Arial", 11, "bold"), bg=COLORS['white']).pack(side='left')
        self.cashier_var = tk.StringVar(value="All Cashiers")
        ttk.Combobox(row3, textvariable=self.cashier_var, state='readonly', width=18,
                     values=["All Cashiers"] + list(self.cashiers.keys())).pack(side='left', padx=(5, 20))

        tk.Label(row3, text="View:", font=("Arial", 11, "bold"), bg=COLORS['white']).pack(side='left')
        self.view_var = tk.StringVar(value=self.VIEWS[0][0])
        view_box = ttk.Combobox(row3, textvariable=self.view_var, state='readonly', width=18,
                                values=[v[0] for v in self.VIEWS])
        view_box.pack(side='left', padx=(5, 20))
        view_box.bind("<<ComboboxSelected>>", lambda e: self.generate())

        tk.Button(row3, text="Generate Report", font=("Arial", 11, "bold"), relief='flat',
                  cursor='hand2', bg=COLORS['accent'], fg=COLORS['white'], padx=15, pady=4,
                  command=self.generate).pack(side='left')

        tk.Button(row3, text="Export PDF", font=("Arial", 10), relief='flat', cursor='hand2',
                  bg=COLORS['danger'], fg=COLORS['white'], padx=12, pady=4,
                  command=self.export_pdf).pack(side='right', padx=(5, 0))
        tk.Button(row3, text="Export Excel (CSV)", font=("Arial", 10), relief='flat', cursor='hand2',
                  bg=COLORS['success'], fg=COLORS['white'], padx=12, pady=4,
                  command=self.export_csv).pack(side='right')

        # Table
        table_frame = tk.Frame(main, bg=COLORS['white'])
        table_frame.pack(fill='both', expand=True)

        y_scroll = ttk.Scrollbar(table_frame, orient='vertical')
        x_scroll = ttk.Scrollbar(table_frame, orient='horizontal')
        self.tree = ttk.Treeview(table_frame, show='headings',
                                 yscrollcommand=y_scroll.set, xscrollcommand=x_scroll.set)
        y_scroll.config(command=self.tree.yview)
        x_scroll.config(command=self.tree.xview)
        y_scroll.pack(side='right', fill='y')
        x_scroll.pack(side='bottom', fill='x')
        self.tree.pack(side='left', fill='both', expand=True)
        self.tree.bind("<Double-1>", self.show_transaction_details)

        # Hint and summary
        self.hint_label = tk.Label(main, text="", font=("Arial", 9, "italic"),
                                   bg=COLORS['white'], fg=COLORS['text_light'])
        self.hint_label.pack(anchor='w', pady=(5, 0))

        self.summary_label = tk.Label(main, text="", font=("Arial", 12, "bold"), justify='left',
                                      bg=COLORS['white'], fg=COLORS['primary'])
        self.summary_label.pack(anchor='w', pady=(5, 0))

    def _set_all_days(self, value):
        for var in self.day_vars.values():
            var.set(value)

    def set_quick_range(self, key, generate=False):
        today = date.today()
        if key == "today":
            start, end = today, today
        elif key == "yesterday":
            start = end = today - timedelta(days=1)
        elif key == "this_week":
            start, end = today - timedelta(days=today.weekday()), today
        elif key == "last_week":
            start = today - timedelta(days=today.weekday() + 7)
            end = start + timedelta(days=6)
        elif key == "this_month":
            start, end = today.replace(day=1), today
        elif key == "last_month":
            end = today.replace(day=1) - timedelta(days=1)
            start = end.replace(day=1)
        elif key == "this_year":
            start, end = today.replace(month=1, day=1), today
        else:  # all_time: from the very first sale
            start, end = today, today
            try:
                rows = self._query("SELECT MIN(sale_date) AS first_sale FROM sales")
                if rows and rows[0]['first_sale']:
                    start = to_datetime(rows[0]['first_sale']).date()
            except Exception:
                pass

        self.from_picker.set_date(start)
        self.to_picker.set_date(end)
        if generate:
            self.generate()

    # ===== filters
    def _build_filters(self):
        """Return (where_sql, params, description) or None if the input is invalid."""
        start = self.from_picker.get_date()
        end = self.to_picker.get_date()

        if not start or not end:
            messagebox.showerror("Invalid Date", "Please enter dates as DD/MM/YYYY, or use the calendar.",
                                 parent=self.window)
            return None
        if start > end:
            messagebox.showerror("Invalid Range", "The 'From' date cannot be after the 'To' date.",
                                 parent=self.window)
            return None

        chosen_days = [name for name, var in self.day_vars.items() if var.get()]
        if not chosen_days:
            messagebox.showerror("No Days Selected", "Please tick at least one day of the week.",
                                 parent=self.window)
            return None

        # Whole days: from 00:00 on the start date up to (not including) 00:00 the day after the end date
        start_dt = datetime(start.year, start.month, start.day)
        end_dt = datetime(end.year, end.month, end.day) + timedelta(days=1)

        where = ["s.sale_date >= %s", "s.sale_date < %s"]
        params = [start_dt, end_dt]

        if len(chosen_days) < 7:
            numbers = [MYSQL_DAY_NUMBER[d] for d in chosen_days]
            where.append("DAYOFWEEK(s.sale_date) IN (" + ", ".join(["%s"] * len(numbers)) + ")")
            params.extend(numbers)

        cashier_name = self.cashier_var.get()
        if cashier_name != "All Cashiers" and cashier_name in self.cashiers:
            where.append("s.cashier_id = %s")
            params.append(self.cashiers[cashier_name])

        description = f"{start.strftime('%d %b %Y')} to {end.strftime('%d %b %Y')}"
        if len(chosen_days) < 7:
            description += "  |  Days: " + ", ".join(d[:3] for d in chosen_days)
        if cashier_name != "All Cashiers":
            description += f"  |  Cashier: {cashier_name}"

        return " AND ".join(where), params, description

    # ===== report
    def _set_columns(self, columns):
        """columns: list of (heading, width, anchor)"""
        self.tree.delete(*self.tree.get_children())
        names = [c[0] for c in columns]
        self.tree['columns'] = names
        for heading, width, anchor in columns:
            self.tree.heading(heading, text=heading)
            self.tree.column(heading, width=width, minwidth=60, anchor=anchor)
        remember_columns(self.tree, f"report_{self.title}_{'_'.join(names)}")
        self.current_columns = names
        self.current_rows = []

    def _add_row(self, values, iid=None):
        values = [str(v) for v in values]
        if iid is not None:
            self.tree.insert('', 'end', iid=str(iid), values=values)
        else:
            self.tree.insert('', 'end', values=values)
        self.current_rows.append(values)

    def generate(self):
        filters = self._build_filters()
        if not filters:
            return
        where, params, description = filters

        view_label = self.view_var.get()
        view = dict(self.VIEWS).get(view_label, "transactions")

        try:
            if view == "transactions":
                self._report_transactions(where, params)
            elif view == "by_date":
                self._report_by_date(where, params)
            elif view == "by_day":
                self._report_by_day(where, params)
            elif view == "by_item":
                self._report_by_item(where, params)
            else:
                self._report_by_cashier(where, params)
        except Exception as e:
            messagebox.showerror("Report Error", f"Could not generate the report:\n{e}", parent=self.window)
            return

        self.current_title = f"{self.title}: {view_label}  ({description})"
        self.window.title(f"{self.title}  |  {description}")
        self._update_summary(where, params)
        self._note_estimated_costs(where, params)

    def _report_transactions(self, where, params):
        self._set_columns([
            ("Date", 100, 'w'), ("Day", 90, 'w'), ("Time", 80, 'w'), ("Invoice ID", 190, 'w'),
            ("Customer", 170, 'w'), ("Cashier", 120, 'w'), ("Items", 70, 'center'),
            ("Total", 130, 'e'),
        ])
        rows = self._query(f"""
            SELECT s.id, s.invoice_id, s.sale_date, s.grand_total,
                   c.name AS customer_name, u.username AS cashier_name,
                   (SELECT COALESCE(SUM(si.quantity), 0) FROM sale_items si WHERE si.sale_id = s.id) AS item_count
            FROM sales s
            LEFT JOIN customers c ON s.customer_id = c.id
            LEFT JOIN users u ON s.cashier_id = u.id
            WHERE {where}
            ORDER BY s.sale_date DESC
        """, params)

        for r in rows:
            dt = to_datetime(r['sale_date'])
            self._add_row([
                dt.strftime("%d/%m/%Y"), dt.strftime("%A"), dt.strftime("%I:%M %p"),
                r['invoice_id'], r['customer_name'] or "Walk-in", r['cashier_name'] or "Unknown",
                int(r['item_count'] or 0), money(r['grand_total']),
            ], iid=r['id'])

        self.hint_label.config(text="Tip: double click a transaction to see the items bought.")

    def _report_by_date(self, where, params):
        self._set_columns([
            ("Date", 120, 'w'), ("Day", 110, 'w'), ("Transactions", 110, 'center'),
            ("Items Sold", 100, 'center'), ("Revenue", 150, 'e'), ("Gross Profit", 150, 'e'),
        ])
        rows = self._query(f"""
            SELECT DATE(s.sale_date) AS sale_day,
                   COUNT(DISTINCT s.id) AS transactions,
                   COALESCE(SUM(si.quantity), 0) AS items_sold,
                   COALESCE(SUM(si.total_price), 0) AS sales,
                   COALESCE(SUM(si.quantity * COALESCE(si.cost_price, i.cost_price, 0)), 0) AS cost
            FROM sales s
            LEFT JOIN sale_items si ON si.sale_id = s.id
            LEFT JOIN items i ON si.item_id = i.id
            WHERE {where}
            GROUP BY DATE(s.sale_date)
            ORDER BY sale_day DESC
        """, params)

        for r in rows:
            d = to_datetime(r['sale_day'])
            self._add_row([
                d.strftime("%d/%m/%Y"), d.strftime("%A"), r['transactions'], int(r['items_sold']),
                money(r['sales']), money(float(r['sales']) - float(r['cost'])),
            ])
        self.hint_label.config(text="One row per day that had sales.")

    def _report_by_day(self, where, params):
        self._set_columns([
            ("Day of Week", 150, 'w'), ("Transactions", 120, 'center'), ("Items Sold", 110, 'center'),
            ("Revenue", 160, 'e'), ("Average per Sale", 160, 'e'), ("Gross Profit", 160, 'e'),
        ])
        rows = self._query(f"""
            SELECT DAYOFWEEK(s.sale_date) AS day_number,
                   COUNT(DISTINCT s.id) AS transactions,
                   COALESCE(SUM(si.quantity), 0) AS items_sold,
                   COALESCE(SUM(si.total_price), 0) AS sales,
                   COALESCE(SUM(si.quantity * COALESCE(si.cost_price, i.cost_price, 0)), 0) AS cost
            FROM sales s
            LEFT JOIN sale_items si ON si.sale_id = s.id
            LEFT JOIN items i ON si.item_id = i.id
            WHERE {where}
            GROUP BY DAYOFWEEK(s.sale_date)
            ORDER BY sales DESC
        """, params)

        number_to_name = {v: k for k, v in MYSQL_DAY_NUMBER.items()}
        for r in rows:
            sales = float(r['sales'])
            count = int(r['transactions'])
            self._add_row([
                number_to_name.get(r['day_number'], "?"), count, int(r['items_sold']),
                money(sales), money(sales / count if count else 0), money(sales - float(r['cost'])),
            ])
        self.hint_label.config(text="Sorted from the busiest day to the quietest.")

    def _report_by_item(self, where, params):
        self._set_columns([
            ("Item", 300, 'w'), ("Quantity Sold", 120, 'center'), ("Revenue", 150, 'e'),
            ("Cost of Goods", 150, 'e'), ("Gross Profit", 150, 'e'),
        ])
        rows = self._query(f"""
            SELECT si.item_name,
                   SUM(si.quantity) AS qty,
                   SUM(si.total_price) AS sales,
                   SUM(si.quantity * COALESCE(si.cost_price, i.cost_price, 0)) AS cost
            FROM sale_items si
            JOIN sales s ON si.sale_id = s.id
            LEFT JOIN items i ON si.item_id = i.id
            WHERE {where}
            GROUP BY si.item_name
            ORDER BY qty DESC
        """, params)

        for r in rows:
            sales, cost = float(r['sales'] or 0), float(r['cost'] or 0)
            self._add_row([r['item_name'], int(r['qty'] or 0), money(sales), money(cost), money(sales - cost)])
        self.hint_label.config(text="Sorted from the best selling item.")

    def _report_by_cashier(self, where, params):
        self._set_columns([
            ("Cashier", 200, 'w'), ("Transactions", 120, 'center'), ("Items Sold", 110, 'center'),
            ("Revenue", 160, 'e'), ("Gross Profit", 160, 'e'),
        ])
        rows = self._query(f"""
            SELECT COALESCE(u.username, 'Unknown') AS cashier_name,
                   COUNT(DISTINCT s.id) AS transactions,
                   COALESCE(SUM(si.quantity), 0) AS items_sold,
                   COALESCE(SUM(si.total_price), 0) AS sales,
                   COALESCE(SUM(si.quantity * COALESCE(si.cost_price, i.cost_price, 0)), 0) AS cost
            FROM sales s
            LEFT JOIN users u ON s.cashier_id = u.id
            LEFT JOIN sale_items si ON si.sale_id = s.id
            LEFT JOIN items i ON si.item_id = i.id
            WHERE {where}
            GROUP BY COALESCE(u.username, 'Unknown')
            ORDER BY sales DESC
        """, params)

        for r in rows:
            sales = float(r['sales'])
            self._add_row([r['cashier_name'], r['transactions'], int(r['items_sold']),
                           money(sales), money(sales - float(r['cost']))])
        self.hint_label.config(text="Sorted from the highest selling cashier.")

    def _update_summary(self, where, params):
        """Overall totals for the whole range, whatever the view."""
        try:
            totals = self._query(f"""
                SELECT COUNT(*) AS transactions, COALESCE(SUM(s.grand_total), 0) AS sales
                FROM sales s WHERE {where}
            """, params)[0]
            items = self._query(f"""
                SELECT COALESCE(SUM(si.quantity), 0) AS items_sold,
                       COALESCE(SUM(si.quantity * COALESCE(si.cost_price, i.cost_price, 0)), 0) AS cost
                FROM sale_items si
                JOIN sales s ON si.sale_id = s.id
                LEFT JOIN items i ON si.item_id = i.id
                WHERE {where}
            """, params)[0]
        except Exception as e:
            self.summary_label.config(text=f"Could not calculate totals: {e}")
            return

        count = int(totals['transactions'] or 0)
        sales = float(totals['sales'] or 0)
        cost = float(items['cost'] or 0)
        profit = sales - cost

        if count == 0:
            self.current_summary = "No transactions found for this selection."
        else:
            self.current_summary = (
                f"Transactions: {count:,}   |   Items Sold: {int(items['items_sold'] or 0):,}   |   "
                f"Revenue: {money(sales)}   |   Cost of Goods: {money(cost)}   |   Gross Profit: {money(profit)}"
            )
        self.summary_label.config(text=self.current_summary)

    def _note_estimated_costs(self, where, params):
        """Sales made before the upgrade did not save their cost price. Tell the user honestly."""
        try:
            row = self._query(f"""
                SELECT COUNT(*) AS n FROM sale_items si JOIN sales s ON si.sale_id = s.id
                WHERE {where} AND si.cost_is_estimate = 1
            """, params)[0]
        except Exception:
            return
        if int(row['n'] or 0) > 0:
            self.hint_label.config(
                text=self.hint_label.cget("text") + f"   Note: {row['n']:,} sale line(s) made before the "
                     f"upgrade use an estimated cost (the item's cost on upgrade day).")

    # ===== details
    def show_transaction_details(self, event=None):
        if dict(self.VIEWS).get(self.view_var.get()) != "transactions":
            return
        selected = self.tree.focus()
        if not selected:
            return

        try:
            sale_id = int(selected)
            sale = self._query("""
                SELECT s.*, c.name AS customer_name, c.customer_code, c.phone_number,
                       u.username AS cashier_name
                FROM sales s
                LEFT JOIN customers c ON s.customer_id = c.id
                LEFT JOIN users u ON s.cashier_id = u.id
                WHERE s.id = %s
            """, (sale_id,))
            items = self._query("""
                SELECT item_name, quantity, unit_price, total_price
                FROM sale_items WHERE sale_id = %s ORDER BY id
            """, (sale_id,))
        except Exception as e:
            messagebox.showerror("Error", f"Could not load this transaction:\n{e}", parent=self.window)
            return

        if not sale:
            return
        sale = sale[0]
        dt = to_datetime(sale['sale_date'])

        win = tk.Toplevel(self.window)
        win.title(f"Transaction {sale['invoice_id']}")
        win.geometry("620x520")
        win.configure(bg=COLORS['white'])
        win.transient(self.window)

        frame = tk.Frame(win, bg=COLORS['white'], padx=20, pady=15)
        frame.pack(fill='both', expand=True)

        tk.Label(frame, text="TRANSACTION DETAILS", font=("Arial", 14, "bold"),
                 bg=COLORS['white'], fg=COLORS['primary']).pack(anchor='w', pady=(0, 10))

        customer = sale['customer_name'] or "Walk-in"
        if sale.get('customer_code'):
            customer += f" ({sale['customer_code']})"
        info = [
            ("Invoice ID:", sale['invoice_id']),
            ("Date:", dt.strftime("%A, %d %B %Y  %I:%M %p")),
            ("Cashier:", sale['cashier_name'] or "Unknown"),
            ("Customer:", customer),
        ]
        info_frame = tk.Frame(frame, bg=COLORS['white'])
        info_frame.pack(fill='x')
        for i, (k, v) in enumerate(info):
            tk.Label(info_frame, text=k, font=("Arial", 10, "bold"), bg=COLORS['white']).grid(row=i, column=0, sticky='w')
            tk.Label(info_frame, text=v, font=("Arial", 10), bg=COLORS['white']).grid(row=i, column=1, sticky='w', padx=10)

        table = tk.Frame(frame, bg=COLORS['white'])
        table.pack(fill='both', expand=True, pady=10)
        tree = ttk.Treeview(table, columns=("Item", "Qty", "Unit Price", "Total"), show='headings', height=8)
        for col, w, a in [("Item", 260, 'w'), ("Qty", 60, 'center'), ("Unit Price", 120, 'e'), ("Total", 120, 'e')]:
            tree.heading(col, text=col)
            tree.column(col, width=w, anchor=a)
        scroll = ttk.Scrollbar(table, command=tree.yview)
        tree.configure(yscrollcommand=scroll.set)
        scroll.pack(side='right', fill='y')
        tree.pack(side='left', fill='both', expand=True)
        for it in items:
            tree.insert('', 'end', values=(it['item_name'], it['quantity'],
                                           money(it['unit_price']), money(it['total_price'])))

        totals = f"Subtotal: {money(sale['subtotal'])}"
        if float(sale.get('discount') or 0) > 0:
            totals += f"     Discount: {money(sale['discount'])}"
        totals += f"     Grand Total: {money(sale['grand_total'])}"
        tk.Label(frame, text=totals, font=("Arial", 11, "bold"), bg=COLORS['white'],
                 fg=COLORS['primary']).pack(anchor='e')

        tk.Button(frame, text="Close", relief='flat', cursor='hand2', bg=COLORS['secondary'],
                  fg=COLORS['white'], padx=20, pady=5, command=win.destroy).pack(anchor='e', pady=(10, 0))

    # ===== export
    def _default_filename(self, ext):
        view = dict(self.VIEWS).get(self.view_var.get(), "report")
        start = self.from_picker.get_date() or date.today()
        end = self.to_picker.get_date() or date.today()
        return f"custom_report_{view}_{start:%Y%m%d}_to_{end:%Y%m%d}.{ext}"

    def export_csv(self):
        if not self.current_rows:
            messagebox.showinfo("Nothing to Export", "Generate a report with results first.", parent=self.window)
            return
        path = filedialog.asksaveasfilename(parent=self.window, defaultextension=".csv",
                                            initialfile=self._default_filename("csv"),
                                            filetypes=[("CSV (Excel)", "*.csv")])
        if not path:
            return
        try:
            # utf-8-sig so Excel shows the Naira sign correctly
            with open(path, "w", newline="", encoding="utf-8-sig") as f:
                writer = csv.writer(f)
                writer.writerow([STORE_NAME])
                writer.writerow([self.current_title])
                writer.writerow([f"Generated: {datetime.now():%d/%m/%Y %I:%M %p}"])
                writer.writerow([])
                writer.writerow(self.current_columns)
                writer.writerows(self.current_rows)
                writer.writerow([])
                writer.writerow([self.current_summary])
            messagebox.showinfo("Exported", f"Report saved:\n{path}", parent=self.window)
        except Exception as e:
            messagebox.showerror("Export Failed", str(e), parent=self.window)

    def export_pdf(self):
        if not self.current_rows:
            messagebox.showinfo("Nothing to Export", "Generate a report with results first.", parent=self.window)
            return
        path = filedialog.asksaveasfilename(parent=self.window, defaultextension=".pdf",
                                            initialfile=self._default_filename("pdf"),
                                            filetypes=[("PDF", "*.pdf")])
        if not path:
            return
        try:
            from reportlab.lib.pagesizes import A4, landscape
            from reportlab.lib import colors
            from reportlab.lib.styles import getSampleStyleSheet
            from reportlab.lib.units import inch
            from reportlab.platypus import SimpleDocTemplate, Table, TableStyle, Paragraph, Spacer

            # The standard PDF fonts have no Naira sign, so use "N" in the PDF only
            def pdf_text(value):
                return str(value).replace(CURRENCY_SYMBOL, "N")

            doc = SimpleDocTemplate(path, pagesize=landscape(A4),
                                    leftMargin=0.5 * inch, rightMargin=0.5 * inch,
                                    topMargin=0.5 * inch, bottomMargin=0.5 * inch)
            styles = getSampleStyleSheet()
            story = [
                Paragraph(pdf_text(STORE_NAME), styles['Title']),
                Paragraph(pdf_text(self.current_title), styles['Heading3']),
                Paragraph(f"Generated: {datetime.now():%d/%m/%Y %I:%M %p}", styles['Normal']),
                Spacer(1, 0.15 * inch),
            ]

            data = [self.current_columns] + [[pdf_text(v) for v in row] for row in self.current_rows]
            table = Table(data, repeatRows=1)
            table.setStyle(TableStyle([
                ('BACKGROUND', (0, 0), (-1, 0), colors.HexColor(COLORS['primary'])),
                ('TEXTCOLOR', (0, 0), (-1, 0), colors.white),
                ('FONTNAME', (0, 0), (-1, 0), 'Helvetica-Bold'),
                ('FONTSIZE', (0, 0), (-1, -1), 8),
                ('ROWBACKGROUNDS', (0, 1), (-1, -1), [colors.white, colors.HexColor('#F4F6F7')]),
                ('GRID', (0, 0), (-1, -1), 0.4, colors.HexColor('#BFC9CA')),
                ('VALIGN', (0, 0), (-1, -1), 'MIDDLE'),
            ]))
            story.append(table)
            story.append(Spacer(1, 0.2 * inch))
            story.append(Paragraph(f"<b>{pdf_text(self.current_summary)}</b>", styles['Normal']))
            if "Note:" in self.hint_label.cget("text"):
                story.append(Paragraph(pdf_text(self.hint_label.cget("text").split("Note:", 1)[1].strip()),
                                       styles['Italic']))

            doc.build(story)
            messagebox.showinfo("Exported", f"Report saved:\n{path}", parent=self.window)
        except Exception as e:
            messagebox.showerror("Export Failed", str(e), parent=self.window)
