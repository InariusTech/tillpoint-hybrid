"""
Admin Dashboard for TillPoint
"""

import tkinter as tk
from tkinter import ttk, messagebox, filedialog, simpledialog
from datetime import datetime, timedelta
import os
import mysql.connector
from config import COLORS, CURRENCY_SYMBOL, LOW_STOCK_THRESHOLD
from utils.receipt_printer import ReceiptPrinter
from utils.backup import BackupManager
from ui.cash_ups_view import show_cash_ups
from utils.item_fields import parse_optional, is_low
from utils.auth import hash_password, validate_password, verify_password
import uuid
from utils.item_search import ItemSearchBox, resolve_item, search_items
from utils.sales import save_sale, SaleError
from utils.table_prefs import remember_columns
from utils.duplicates import find_similar, describe
from utils.price_history import record_price_changes
from ui.custom_report import CustomReportWindow
from ui.price_history_view import PriceHistoryWindow
from ui.archived_cashiers import ArchivedCashiersWindow


class AdminDashboard:
    def __init__(self, root, db_manager, current_user, login_root):
        self.root = root
        self.db_manager = db_manager
        self.current_user = current_user
        self.login_root = login_root
        self.receipt_printer = ReceiptPrinter()
        self.backup_manager = BackupManager()
        
        # Current invoice items
        self.current_invoice_items = []
        self.current_customer = None
        
        # Configure root window
        self.root.title(f"TillPoint - Admin Dashboard - {current_user['username']}")
        self.root.geometry("1400x800")
        self.root.configure(bg=COLORS['background'])
        
        # Handle window close
        self.root.protocol("WM_DELETE_WINDOW", self.on_closing)
        
        # Create UI
        self.create_admin_ui()
        
        # Load initial data
        self.load_inventory()
    
    def create_admin_ui(self):
        """Create the admin dashboard UI"""
        # Create three-column layout
        # Column 1: Menu (left sidebar)
        self.create_menu_column()
        
        # Column 2: Inventory (middle)
        self.create_inventory_column()
        
        # Column 3: Invoice (right)
        self.create_invoice_column()
    
    def _verify_admin_password(self, password):
        """Check the logged in admin's password against the database."""
        self.db_manager.connect()
        try:
            self.db_manager.cursor.execute("SELECT password_hash FROM users WHERE id = %s",
                                           (self.current_user['id'],))
            row = self.db_manager.cursor.fetchone()
        finally:
            self.db_manager.close()
        return bool(row) and verify_password(password, row['password_hash'])

    def create_menu_column(self):
        """Create the admin menu column"""
        menu_frame = tk.Frame(self.root, bg=COLORS['sidebar'], width=250)
        menu_frame.pack(side='left', fill='y')
        menu_frame.pack_propagate(False)
        
        # Header
        header = tk.Label(
            menu_frame,
            text="ADMIN MENU",
            font=("Arial", 16, "bold"),
            bg=COLORS['sidebar'],
            fg=COLORS['white'],
            pady=20
        )
        header.pack(fill='x')
        
        # Stock Up button with dropdown
        stockup_btn = tk.Button(
            menu_frame,
            text="Stock Up",
            font=("Arial", 12),
            bg=COLORS['secondary'],
            fg=COLORS['white'],
            relief='flat',
            cursor='hand2',
            command=self.show_stockup_panel,
            anchor='w',
            padx=20,
            pady=12
        )
        stockup_btn.pack(fill='x', padx=10, pady=5)
        
        # Edit Inventory button
        edit_inventory_btn = tk.Button(
            menu_frame,
            text="Edit Inventory",
            font=("Arial", 12),
            bg=COLORS['secondary'],
            fg=COLORS['white'],
            relief='flat',
            cursor='hand2',
            command=self.show_edit_inventory_panel,
            anchor='w',
            padx=20,
            pady=12
        )
        edit_inventory_btn.pack(fill='x', padx=10, pady=5)
        
        # Price History button
        price_history_btn = tk.Button(
            menu_frame,
            text="Price History",
            font=("Arial", 12),
            bg=COLORS['secondary'],
            fg=COLORS['white'],
            relief='flat',
            cursor='hand2',
            command=lambda: PriceHistoryWindow(self.root, self.db_manager),
            anchor='w',
            padx=20,
            pady=12
        )
        price_history_btn.pack(fill='x', padx=10, pady=5)
        
        # Sales Report button with dropdown
        self.sales_report_expanded = False
        sales_report_btn = tk.Button(
            menu_frame,
            text="Sales Report ▼",
            font=("Arial", 12),
            bg=COLORS['secondary'],
            fg=COLORS['white'],
            relief='flat',
            cursor='hand2',
            command=self.toggle_sales_report_menu,
            anchor='w',
            padx=20,
            pady=12
        )
        sales_report_btn.pack(fill='x', padx=10, pady=5)
        self.sales_report_btn = sales_report_btn
        
        # Submenu frame (hidden by default)
        self.sales_submenu = tk.Frame(menu_frame, bg=COLORS['sidebar'])
        
        general_report_btn = tk.Button(
            self.sales_submenu,
            text="  • General Report",
            font=("Arial", 11),
            bg=COLORS['sidebar'],
            fg=COLORS['white'],
            relief='flat',
            cursor='hand2',
            command=self.show_general_sales_report,
            anchor='w',
            padx=30,
            pady=8
        )
        general_report_btn.pack(fill='x')
        
        profit_loss_btn = tk.Button(
            self.sales_submenu,
            text="  • Profit/Loss",
            font=("Arial", 11),
            bg=COLORS['sidebar'],
            fg=COLORS['white'],
            relief='flat',
            cursor='hand2',
            command=self.show_profit_loss_report,
            anchor='w',
            padx=30,
            pady=8
        )
        profit_loss_btn.pack(fill='x')
        
        custom_report_btn = tk.Button(
            self.sales_submenu,
            text="  • Custom Report",
            font=("Arial", 11),
            bg=COLORS['sidebar'],
            fg=COLORS['white'],
            relief='flat',
            cursor='hand2',
            command=self.show_custom_report,
            anchor='w',
            padx=30,
            pady=8
        )
        custom_report_btn.pack(fill='x')
        
        # Edit Cashier button
        edit_cashier_btn = tk.Button(
            menu_frame,
            text="Edit Cashier",
            font=("Arial", 12),
            bg=COLORS['secondary'],
            fg=COLORS['white'],
            relief='flat',
            cursor='hand2',
            command=self.edit_cashier,
            anchor='w',
            padx=20,
            pady=12
        )
        edit_cashier_btn.pack(fill='x', padx=10, pady=5)
        
        # Cashier Activity Log button
        activity_log_btn = tk.Button(
            menu_frame,
            text="Activity Log",
            font=("Arial", 12),
            bg=COLORS['secondary'],
            fg=COLORS['white'],
            relief='flat',
            cursor='hand2',
            command=self.show_activity_log,
            anchor='w',
            padx=20,
            pady=12
        )
        activity_log_btn.pack(fill='x', padx=10, pady=5)

        # Cash ups (end of day, per cashier)
        cash_ups_btn = tk.Button(
            menu_frame,
            text="Cash Ups",
            font=("Arial", 12),
            bg=COLORS['secondary'],
            fg=COLORS['white'],
            relief='flat',
            cursor='hand2',
            command=lambda: show_cash_ups(self.root, self.db_manager),
            anchor='w',
            padx=20,
            pady=12
        )
        cash_ups_btn.pack(fill='x', padx=10, pady=5)
        
        # Change Password button
        change_password_btn = tk.Button(
            menu_frame,
            text="Change Password",
            font=("Arial", 12),
            bg=COLORS['secondary'],
            fg=COLORS['white'],
            relief='flat',
            cursor='hand2',
            command=self.change_password,
            anchor='w',
            padx=20,
            pady=12
        )
        change_password_btn.pack(fill='x', padx=10, pady=5)
        
        # Backup button
        backup_btn = tk.Button(
            menu_frame,
            text="Backup",
            font=("Arial", 12),
            bg=COLORS['secondary'],
            fg=COLORS['white'],
            relief='flat',
            cursor='hand2',
            command=self.show_backup_panel,
            anchor='w',
            padx=20,
            pady=12
        )
        backup_btn.pack(fill='x', padx=10, pady=5)
        
        # Spacer
        spacer = tk.Frame(menu_frame, bg=COLORS['sidebar'])
        spacer.pack(fill='both', expand=True)
        
        # Logout button (at bottom)
        logout_btn = tk.Button(
            menu_frame,
            text="Logout",
            font=("Arial", 12),
            bg=COLORS['danger'],
            fg=COLORS['white'],
            relief='flat',
            cursor='hand2',
            command=self.logout,
            anchor='w',
            padx=20,
            pady=12
        )
        logout_btn.pack(fill='x', padx=10, pady=10, side='bottom')
    
    def create_inventory_column(self):
        """Create the inventory column"""
        inventory_frame = tk.Frame(self.root, bg=COLORS['white'])
        inventory_frame.pack(side='left', fill='both', expand=True, padx=10, pady=10)
        
        # Header
        header_frame = tk.Frame(inventory_frame, bg=COLORS['white'])
        header_frame.pack(fill='x', pady=(0, 10))
        
        header_label = tk.Label(
            header_frame,
            text="INVENTORY",
            font=("Arial", 16, "bold"),
            bg=COLORS['white'],
            fg=COLORS['primary']
        )
        header_label.pack(side='left')
        
        # Search box
        search_frame = tk.Frame(inventory_frame, bg=COLORS['white'])
        search_frame.pack(fill='x', pady=10)
        
        search_label = tk.Label(
            search_frame,
            text="Search:",
            font=("Arial", 11),
            bg=COLORS['white']
        )
        search_label.pack(side='left', padx=(0, 10))
        
        self.inventory_search_var = tk.StringVar()
        self.inventory_search_var.trace_add('write', self.filter_inventory)
        
        self.inventory_search_entry = tk.Entry(
            search_frame,
            textvariable=self.inventory_search_var,
            font=("Arial", 11),
            relief='solid',
            borderwidth=1
        )
        self.inventory_search_entry.pack(side='left', fill='x', expand=True, ipady=5)
        
        # Inventory table
        table_frame = tk.Frame(inventory_frame, bg=COLORS['white'])
        table_frame.pack(fill='both', expand=True)
        
        # Scrollbars
        y_scroll = ttk.Scrollbar(table_frame, orient='vertical')
        x_scroll = ttk.Scrollbar(table_frame, orient='horizontal')
        
        # Treeview
        self.inventory_tree = ttk.Treeview(
            table_frame,
            columns=('Barcode', 'Item Name', 'Quantity', 'Cost Price', 'Selling Price'),
            show='headings',
            yscrollcommand=y_scroll.set,
            xscrollcommand=x_scroll.set
        )
        
        y_scroll.config(command=self.inventory_tree.yview)
        x_scroll.config(command=self.inventory_tree.xview)
        
        # Column headings
        self.inventory_tree.heading('Barcode', text='Barcode')
        self.inventory_tree.heading('Item Name', text='Item Name')
        self.inventory_tree.heading('Quantity', text='Quantity')
        self.inventory_tree.heading('Cost Price', text=f'Cost Price ({CURRENCY_SYMBOL})')
        self.inventory_tree.heading('Selling Price', text=f'Selling Price ({CURRENCY_SYMBOL})')
        
        # Column widths
        self.inventory_tree.column('Barcode', width=120)
        self.inventory_tree.column('Item Name', width=200)
        self.inventory_tree.column('Quantity', width=80)
        self.inventory_tree.column('Cost Price', width=120)
        self.inventory_tree.column('Selling Price', width=120)
        
        # Pack elements
        self.inventory_tree.pack(side='left', fill='both', expand=True)
        self.inventory_tree.after(1, lambda: remember_columns(self.inventory_tree, 'admin_inventory'))
        y_scroll.pack(side='right', fill='y')
        x_scroll.pack(side='bottom', fill='x')
        
        # Tag for low stock items
        self.inventory_tree.tag_configure('low_stock', background='#ffcccc')
    
    def select_admin_suggestion(self, item):
        """An item was chosen from the suggestions: fill its name and move to Qty"""
        self.admin_scan_var.set(item['item_name'])
        self.admin_quantity_entry.focus()
        self.admin_quantity_entry.select_range(0, 'end')

    def add_admin_scanned_item(self, event=None):
        """Add item from admin scan/type field (barcode or name)"""
        text = self.admin_scan_var.get().strip()
        if not text:
            return 'break'

        item = resolve_item(self.db_manager, text)
        if not item:
            messagebox.showerror("Error", "Item not found")
            self.admin_scan_entry.focus()
            return 'break'

        # Get quantity - handle "0" or empty as 1
        try:
            qty_str = self.admin_quantity_var.get().strip()
            qty = 1 if qty_str in ("", "0") else int(qty_str)
            if qty <= 0:
                qty = 1
        except ValueError:
            qty = 1

        if qty > item['quantity']:
            messagebox.showerror("Error", f"Only {item['quantity']} units available")
            return 'break'

        existing = next((i for i in self.current_invoice_items if i['item_id'] == item['id']), None)
        if existing:
            if existing['quantity'] + qty > item['quantity']:
                messagebox.showerror("Error", f"Only {item['quantity']} units available")
                return 'break'
            existing['quantity'] += qty
            existing['total_price'] = existing['quantity'] * existing['unit_price']
        else:
            self.current_invoice_items.append({
                'item_id': item['id'],
                'item_name': item['item_name'],
                'quantity': qty,
                'unit_price': item['selling_price'],
                'total_price': qty * item['selling_price']
            })

        self.update_invoice_display()
        self.admin_item_search.hide()
        self.admin_scan_var.set("")
        self.admin_quantity_var.set("0")
        self.admin_quantity_entry.config(fg='gray')
        self.admin_scan_entry.focus()
        return 'break'

    def show_admin_customer_suggestions(self, *args):
        """Show dropdown suggestions for admin customer search"""
        search_text = self.admin_customer_search_var.get().strip().lower()
        
        # Clear and hide listbox if empty
        self.admin_customer_listbox.delete(0, 'end')
        
        if not search_text:
            self.admin_customer_listbox.pack_forget()
            return
        
        # Search customers
        self.db_manager.connect()
        self.db_manager.cursor.execute(
            "SELECT customer_code, name, phone_number FROM customers WHERE LOWER(name) LIKE %s OR LOWER(customer_code) LIKE %s OR phone_number LIKE %s ORDER BY name LIMIT 10",
            (f"{search_text}%", f"{search_text}%", f"{search_text}%")
        )
        customers = self.db_manager.cursor.fetchall()
        self.db_manager.close()
        
        if customers:
            for customer in customers:
                self.admin_customer_listbox.insert('end', f"{customer['customer_code']} - {customer['name']} ({customer['phone_number'] or 'No phone'})")
            
            # Show listbox with suggestions
            self.admin_customer_listbox.pack(fill='x', padx=5, pady=(0, 5))
            
            # Bind click to select
            self.admin_customer_listbox.bind('<Double-Button-1>', self.select_admin_customer)
        else:
            self.admin_customer_listbox.pack_forget()
    
    def select_admin_customer(self, event=None):
        """Select customer from suggestion dropdown"""
        selection = self.admin_customer_listbox.curselection()
        if selection:
            customer_text = self.admin_customer_listbox.get(selection[0])
            customer_code = customer_text.split(' - ')[0]
            
            # Get full customer details
            self.db_manager.connect()
            self.db_manager.cursor.execute(
                "SELECT * FROM customers WHERE customer_code = %s",
                (customer_code,)
            )
            customer = self.db_manager.cursor.fetchone()
            self.db_manager.close()
            
            if customer:
                self.current_customer = customer
                self.invoice_customer_label.config(text=f"Customer: {customer['name']} ({customer['customer_code']})")
            
            self.admin_customer_listbox.pack_forget()
            self.admin_customer_search_var.set("")
    
    def create_invoice_column(self):
        """Create the invoice column"""
        invoice_frame = tk.Frame(self.root, bg=COLORS['white'], width=400)
        invoice_frame.pack(side='right', fill='both', padx=10, pady=10)
        invoice_frame.pack_propagate(False)
        
        # Header
        header_label = tk.Label(
            invoice_frame,
            text="INVOICE",
            font=("Arial", 16, "bold"),
            bg=COLORS['white'],
            fg=COLORS['primary']
        )
        header_label.pack(pady=(0, 10))
        
        # Customer section
        customer_frame = tk.Frame(invoice_frame, bg=COLORS['white'])
        customer_frame.pack(fill='x', pady=10)
        
        customer_label = tk.Label(
            customer_frame,
            text="Customer: None",
            font=("Arial", 10),
            bg=COLORS['white'],
            fg=COLORS['text_dark']
        )
        customer_label.pack(side='left')
        self.invoice_customer_label = customer_label
        
        # Customer search section
        customer_search_frame = tk.Frame(invoice_frame, bg=COLORS['white'])
        customer_search_frame.pack(fill='x', pady=5)
        
        tk.Label(customer_search_frame, text="Search Customer:", bg=COLORS['white'], font=("Arial", 9)).pack(anchor='w', padx=5)
        
        self.admin_customer_search_var = tk.StringVar()
        self.admin_customer_search_var.trace_add('write', self.show_admin_customer_suggestions)
        
        self.admin_customer_search_entry = tk.Entry(
            customer_search_frame,
            textvariable=self.admin_customer_search_var,
            font=("Arial", 9),
            relief='solid',
            borderwidth=1
        )
        self.admin_customer_search_entry.pack(fill='x', padx=5, ipady=3)
        
        # Customer dropdown
        self.admin_customer_listbox = tk.Listbox(
            customer_search_frame,
            height=3,
            font=("Arial", 9),
            relief='solid',
            borderwidth=1
        )
        # Pack only when there are suggestions
        
        # Scan/Type item section (like cashier)
        scan_frame = tk.Frame(invoice_frame, bg=COLORS['white'])
        scan_frame.pack(fill='x', pady=10)
        
        tk.Label(scan_frame, text="Scan/Type Item:", bg=COLORS['white'], font=("Arial", 9)).pack(anchor='w', padx=5)
        
        self.admin_scan_var = tk.StringVar()
        
        self.admin_scan_entry = tk.Entry(
            scan_frame,
            textvariable=self.admin_scan_var,
            font=("Arial", 10),
            relief='solid',
            borderwidth=1
        )
        self.admin_scan_entry.pack(fill='x', padx=5, ipady=4)
        
        # Dropdown for suggestions
        self.admin_suggestions_listbox = tk.Listbox(
            scan_frame,
            height=4,
            font=("Arial", 9),
            relief='solid',
            borderwidth=1
        )
        # Live search, arrow keys, Enter, mouse and barcode scanning (see utils/item_search.py)
        self.admin_item_search = ItemSearchBox(
            self.db_manager, self.admin_scan_entry, self.admin_suggestions_listbox,
            show=lambda: self.admin_suggestions_listbox.pack(fill='x', padx=5, pady=(0, 5)),
            hide=self.admin_suggestions_listbox.pack_forget,
            on_select=self.select_admin_suggestion,
            on_submit=self.add_admin_scanned_item,
            currency=CURRENCY_SYMBOL
        )
        
        # Quantity and Add button
        qty_frame = tk.Frame(invoice_frame, bg=COLORS['white'])
        qty_frame.pack(fill='x', pady=5)
        
        tk.Label(qty_frame, text="Qty:", bg=COLORS['white'], font=("Arial", 9)).pack(side='left', padx=(5, 5))
        
        self.admin_quantity_var = tk.StringVar(value="0")
        self.admin_quantity_entry = tk.Entry(
            qty_frame,
            textvariable=self.admin_quantity_var,
            font=("Arial", 10),
            relief='solid',
            borderwidth=1,
            width=8,
            fg='gray'  # Faded gray color for placeholder
        )
        self.admin_quantity_entry.pack(side='left', ipady=4)
        self.admin_quantity_entry.bind('<Return>', self.add_admin_scanned_item)
        
        # Placeholder behavior
        def on_admin_qty_focus_in(event):
            if self.admin_quantity_var.get() == "0":
                self.admin_quantity_var.set("")
                self.admin_quantity_entry.config(fg='black')
        
        def on_admin_qty_focus_out(event):
            if self.admin_quantity_var.get() == "":
                self.admin_quantity_var.set("0")
                self.admin_quantity_entry.config(fg='gray')
        
        self.admin_quantity_entry.bind('<FocusIn>', on_admin_qty_focus_in)
        self.admin_quantity_entry.bind('<FocusOut>', on_admin_qty_focus_out)
        
        add_item_btn = tk.Button(
            qty_frame,
            text="Add Item",
            font=("Arial", 9, "bold"),
            bg=COLORS['success'],
            fg=COLORS['white'],
            relief='flat',
            cursor='hand2',
            command=self.add_admin_scanned_item,
            padx=15,
            pady=3
        )
        add_item_btn.pack(side='left', padx=5)
        
        # Items list
        items_frame = tk.Frame(invoice_frame, bg=COLORS['white'])
        items_frame.pack(fill='both', expand=True, pady=10)
        
        y_scroll = ttk.Scrollbar(items_frame, orient='vertical')
        
        self.invoice_tree = ttk.Treeview(
            items_frame,
            columns=('Item', 'Qty', 'Price', 'Total'),
            show='headings',
            yscrollcommand=y_scroll.set,
            height=10
        )
        
        y_scroll.config(command=self.invoice_tree.yview)
        
        self.invoice_tree.heading('Item', text='Item')
        self.invoice_tree.heading('Qty', text='Qty')
        self.invoice_tree.heading('Price', text='Price')
        self.invoice_tree.heading('Total', text='Total')
        
        self.invoice_tree.column('Item', width=180)
        self.invoice_tree.column('Qty', width=50)
        self.invoice_tree.column('Price', width=70)
        self.invoice_tree.column('Total', width=70)
        
        self.invoice_tree.pack(side='left', fill='both', expand=True)
        self.invoice_tree.after(1, lambda: remember_columns(self.invoice_tree, 'admin_invoice'))
        y_scroll.pack(side='right', fill='y')
        
        # Invoice actions
        actions_frame = tk.Frame(invoice_frame, bg=COLORS['white'])
        actions_frame.pack(fill='x', pady=10)
        
        add_btn = tk.Button(
            actions_frame,
            text="Add Qty",
            font=("Arial", 10),
            bg=COLORS['success'],
            fg=COLORS['white'],
            relief='flat',
            cursor='hand2',
            command=lambda: self.modify_invoice_item('add')
        )
        add_btn.pack(side='left', padx=2, expand=True, fill='x')
        
        reduce_btn = tk.Button(
            actions_frame,
            text="Reduce To",
            font=("Arial", 10),
            bg=COLORS['warning'],
            fg=COLORS['white'],
            relief='flat',
            cursor='hand2',
            command=lambda: self.modify_invoice_item('reduce')
        )
        reduce_btn.pack(side='left', padx=2, expand=True, fill='x')
        
        remove_btn = tk.Button(
            actions_frame,
            text="Remove",
            font=("Arial", 10),
            bg=COLORS['danger'],
            fg=COLORS['white'],
            relief='flat',
            cursor='hand2',
            command=lambda: self.modify_invoice_item('remove')
        )
        remove_btn.pack(side='left', padx=2, expand=True, fill='x')
        
        # Totals
        totals_frame = tk.Frame(invoice_frame, bg=COLORS['white'])
        totals_frame.pack(fill='x', pady=10)
        
        self.subtotal_label = tk.Label(
            totals_frame,
            text=f"Subtotal: {CURRENCY_SYMBOL}0.00",
            font=("Arial", 11),
            bg=COLORS['white'],
            anchor='e'
        )
        self.subtotal_label.pack(fill='x')
        
        self.total_label = tk.Label(
            totals_frame,
            text=f"Total: {CURRENCY_SYMBOL}0.00",
            font=("Arial", 13, "bold"),
            bg=COLORS['white'],
            fg=COLORS['primary'],
            anchor='e'
        )
        self.total_label.pack(fill='x')
        
        # Checkout button
        checkout_btn = tk.Button(
            invoice_frame,
            text="Checkout",
            font=("Arial", 12, "bold"),
            bg=COLORS['accent'],
            fg=COLORS['white'],
            relief='flat',
            cursor='hand2',
            command=self.checkout,
            pady=12
        )
        checkout_btn.pack(fill='x')
    
    def load_inventory(self):
        """Load all inventory items"""
        # The inventory table only exists while the Inventory screen is showing.
        # If another screen is open there is nothing to refresh.
        try:
            if not self.inventory_tree.winfo_exists():
                return
        except (AttributeError, tk.TclError):
            return
        self.inventory_tree.delete(*self.inventory_tree.get_children())
        
        self.db_manager.connect()
        self.db_manager.cursor.execute("SELECT * FROM items ORDER BY item_name")
        items = self.db_manager.cursor.fetchall()
        self.db_manager.close()
        
        for item in items:
            barcode = item['barcode'] or 'N/A'
            values = (barcode, item['item_name'], item['quantity'], f"{item['cost_price']:,.2f}", f"{item['selling_price']:,.2f}")
            
            # Highlight low stock items
            if is_low(item, LOW_STOCK_THRESHOLD):
                self.inventory_tree.insert('', 'end', values=values, tags=('low_stock',))
            else:
                self.inventory_tree.insert('', 'end', values=values)
    
    def filter_inventory(self, *args):
        """Filter inventory based on search"""
        try:
            if not self.inventory_tree.winfo_exists():
                return
        except (AttributeError, tk.TclError):
            return
        search_text = self.inventory_search_var.get().lower()
        
        if not search_text:
            self.load_inventory()
            return
        
        self.inventory_tree.delete(*self.inventory_tree.get_children())
        
        items = search_items(self.db_manager, search_text, limit=1000)
        
        for item in items:
            barcode = item['barcode'] or 'N/A'
            values = (barcode, item['item_name'], item['quantity'], f"{item['cost_price']:,.2f}", f"{item['selling_price']:,.2f}")
            
            if is_low(item, LOW_STOCK_THRESHOLD):
                self.inventory_tree.insert('', 'end', values=values, tags=('low_stock',))
            else:
                self.inventory_tree.insert('', 'end', values=values)
    
    def show_stockup_panel(self):
        """Show stock up/add item panel"""
        stockup_window = tk.Toplevel(self.root)
        stockup_window.title("Stock Up / Add Item")
        stockup_window.geometry("500x780")
        stockup_window.configure(bg=COLORS['white'])
        
        # Center window
        stockup_window.transient(self.root)
        stockup_window.grab_set()
        
        # Main frame
        main_frame = tk.Frame(stockup_window, bg=COLORS['white'], padx=30, pady=20)
        main_frame.pack(fill='both', expand=True)
        
        # Barcode
        tk.Label(main_frame, text="Barcode (Optional):", bg=COLORS['white'], font=("Arial", 11)).pack(anchor='w', pady=(10, 5))
        barcode_entry = tk.Entry(main_frame, font=("Arial", 11), relief='solid', borderwidth=1)
        barcode_entry.pack(fill='x', ipady=6)
        
        # Item Name
        tk.Label(main_frame, text="Item Name*:", bg=COLORS['white'], font=("Arial", 11)).pack(anchor='w', pady=(10, 5))
        item_name_entry = tk.Entry(main_frame, font=("Arial", 11), relief='solid', borderwidth=1)
        item_name_entry.pack(fill='x', ipady=6)
        
        # Cost Price
        tk.Label(main_frame, text="Cost Price*:", bg=COLORS['white'], font=("Arial", 11)).pack(anchor='w', pady=(10, 5))
        cost_price_entry = tk.Entry(main_frame, font=("Arial", 11), relief='solid', borderwidth=1)
        cost_price_entry.pack(fill='x', ipady=6)
        
        # Margin type
        tk.Label(main_frame, text="Margin Type*:", bg=COLORS['white'], font=("Arial", 11)).pack(anchor='w', pady=(10, 5))
        margin_frame = tk.Frame(main_frame, bg=COLORS['white'])
        margin_frame.pack(fill='x')
        
        margin_type_var = tk.StringVar(value="percentage")
        tk.Radiobutton(margin_frame, text="Percentage (%)", variable=margin_type_var, value="percentage", bg=COLORS['white'], font=("Arial", 10)).pack(side='left', padx=10)
        tk.Radiobutton(margin_frame, text="Value (₦)", variable=margin_type_var, value="value", bg=COLORS['white'], font=("Arial", 10)).pack(side='left')
        
        # Margin value
        tk.Label(main_frame, text="Margin Value*:", bg=COLORS['white'], font=("Arial", 11)).pack(anchor='w', pady=(10, 5))
        margin_value_entry = tk.Entry(main_frame, font=("Arial", 11), relief='solid', borderwidth=1)
        margin_value_entry.pack(fill='x', ipady=6)
        
        # Quantity
        tk.Label(main_frame, text="Quantity*:", bg=COLORS['white'], font=("Arial", 11)).pack(anchor='w', pady=(10, 5))
        quantity_entry = tk.Entry(main_frame, font=("Arial", 11), relief='solid', borderwidth=1)
        quantity_entry.pack(fill='x', ipady=6)

        # Optional details
        tk.Label(main_frame, text="Expiry Date (Optional, YYYY-MM-DD):", bg=COLORS['white'], font=("Arial", 11)).pack(anchor='w', pady=(10, 5))
        expiry_entry = tk.Entry(main_frame, font=("Arial", 11), relief='solid', borderwidth=1)
        expiry_entry.pack(fill='x', ipady=6)
        tk.Label(main_frame, text="Reorder Level (Optional):", bg=COLORS['white'], font=("Arial", 11)).pack(anchor='w', pady=(10, 5))
        reorder_entry = tk.Entry(main_frame, font=("Arial", 11), relief='solid', borderwidth=1)
        reorder_entry.pack(fill='x', ipady=6)
        tk.Label(main_frame, text="Category (Optional):", bg=COLORS['white'], font=("Arial", 11)).pack(anchor='w', pady=(10, 5))
        category_entry = tk.Entry(main_frame, font=("Arial", 11), relief='solid', borderwidth=1)
        category_entry.pack(fill='x', ipady=6)
        
        # Buttons
        button_frame = tk.Frame(main_frame, bg=COLORS['white'])
        button_frame.pack(fill='x', pady=20)
        
        def add_or_update_item():
            try:
                barcode = barcode_entry.get().strip() or None
                item_name = item_name_entry.get().strip()
                cost_price = float(cost_price_entry.get().strip())
                margin_type = margin_type_var.get()
                margin_value = float(margin_value_entry.get().strip())
                quantity = int(quantity_entry.get().strip())
                try:
                    extra = parse_optional(expiry_entry.get(), reorder_entry.get(), category_entry.get())
                except ValueError as bad:
                    messagebox.showerror("Error", str(bad))
                    return
                
                if not item_name:
                    messagebox.showerror("Error", "Item name is required")
                    return
                
                # Calculate selling price
                if margin_type == "percentage":
                    selling_price = cost_price * (1 + margin_value/100)
                else:
                    selling_price = cost_price + margin_value
                
                # Check if item exists (by barcode or name)
                self.db_manager.connect()
                if barcode:
                    self.db_manager.cursor.execute("SELECT * FROM items WHERE barcode = %s", (barcode,))
                else:
                    self.db_manager.cursor.execute("SELECT * FROM items WHERE item_name = %s", (item_name,))
                
                existing_item = self.db_manager.cursor.fetchone()
                
                if existing_item:
                    # Update existing item (and record any price change)
                    record_price_changes(self.db_manager.cursor, existing_item['id'], self.current_user['id'],
                                         existing_item['cost_price'], cost_price,
                                         existing_item['selling_price'], selling_price)
                    new_quantity = existing_item['quantity'] + quantity
                    # Optional details are only changed when something was typed
                    set_extra = "".join(f", {col} = %s" for col, val in extra.items() if val is not None)
                    extra_vals = tuple(val for val in extra.values() if val is not None)
                    self.db_manager.cursor.execute("""
                        UPDATE items 
                        SET cost_price = %s, selling_price = %s, margin_type = %s, margin_value = %s, quantity = %s, updated_at = %s"""
                        + set_extra + " WHERE id = %s",
                        (cost_price, selling_price, margin_type, margin_value, new_quantity, datetime.now())
                        + extra_vals + (existing_item['id'],))
                    message = f"Item '{item_name}' updated successfully!"
                else:
                    # New item: check for a similar product first
                    self.db_manager.close()
                    similar = find_similar(self.db_manager, item_name, barcode)
                    if similar:
                        proceed = messagebox.askyesno(
                            "Possible Duplicate Product",
                            "This product looks similar to an item already in the inventory:\n\n"
                            + describe(similar, CURRENCY_SYMBOL) +
                            "\n\nDifferent sizes and variants are fine.\n"
                            "Do you still want to add it as a NEW product?",
                            icon='warning')
                        if not proceed:
                            return
                    self.db_manager.connect()
                    # Add new item
                    self.db_manager.cursor.execute("""
                        INSERT INTO items (barcode, item_name, cost_price, selling_price, margin_type, margin_value, quantity,
                                           expiry_date, reorder_level, category)
                        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    """, (barcode, item_name, cost_price, selling_price, margin_type, margin_value, quantity,
                          extra['expiry_date'], extra['reorder_level'], extra['category']))
                    message = f"Item '{item_name}' added successfully!"
                
                self.db_manager.conn.commit()
                self.db_manager.close()
                
                # Log activity
                self.log_activity("Stock Update", f"Added/Updated: {item_name}, Qty: {quantity}")
                
                # Reload inventory
                self.load_inventory()
                
                messagebox.showinfo("Success", message)
                stockup_window.destroy()
                
            except ValueError:
                messagebox.showerror("Error", "Please enter valid numbers for price, margin, and quantity")
            except Exception as e:
                messagebox.showerror("Error", f"An error occurred: {str(e)}")
        
        add_btn = tk.Button(
            button_frame,
            text="Add/Update Item",
            font=("Arial", 12, "bold"),
            bg=COLORS['success'],
            fg=COLORS['white'],
            relief='flat',
            cursor='hand2',
            command=add_or_update_item,
            pady=10
        )
        add_btn.pack(fill='x')
    
    def show_edit_inventory_panel(self):
        """Show Edit Inventory panel"""
        # Create Edit Inventory window
        edit_window = tk.Toplevel(self.root)
        edit_window.title("Edit Inventory")
        edit_window.geometry("900x600")
        edit_window.configure(bg=COLORS['white'])
        edit_window.transient(self.root)
        edit_window.grab_set()
        
        main_frame = tk.Frame(edit_window, bg=COLORS['white'], padx=30, pady=20)
        main_frame.pack(fill='both', expand=True)
        
        tk.Label(
            main_frame,
            text="EDIT INVENTORY",
            font=("Arial", 18, "bold"),
            bg=COLORS['white'],
            fg=COLORS['primary']
        ).pack(pady=(0, 20))
        
        # Search frame
        search_frame = tk.Frame(main_frame, bg=COLORS['white'])
        search_frame.pack(fill='x', pady=(0, 10))
        
        tk.Label(search_frame, text="Search:", bg=COLORS['white'], font=("Arial", 11, "bold")).pack(side='left', padx=(0, 10))
        search_var = tk.StringVar()
        search_entry = tk.Entry(search_frame, textvariable=search_var, font=("Arial", 11), width=40)
        search_entry.pack(side='left', ipady=5)
        
        # Items Treeview
        items_frame = tk.Frame(main_frame, bg=COLORS['white'])
        items_frame.pack(fill='both', expand=True, pady=10)
        
        # Scrollbars
        v_scroll = tk.Scrollbar(items_frame, orient='vertical')
        h_scroll = tk.Scrollbar(items_frame, orient='horizontal')
        
        columns = ('ID', 'Barcode', 'Item Name', 'Quantity', 'Cost Price', 'Selling Price')
        items_tree = ttk.Treeview(
            items_frame,
            columns=columns,
            show='headings',
            yscrollcommand=v_scroll.set,
            xscrollcommand=h_scroll.set,
            height=12
        )
        
        v_scroll.config(command=items_tree.yview)
        h_scroll.config(command=items_tree.xview)
        v_scroll.pack(side='right', fill='y')
        h_scroll.pack(side='bottom', fill='x')
        items_tree.pack(side='left', fill='both', expand=True)
        items_tree.after(1, lambda: remember_columns(items_tree, 'admin_edit_items'))
        
        # Configure columns
        items_tree.heading('ID', text='ID')
        items_tree.heading('Barcode', text='Barcode')
        items_tree.heading('Item Name', text='Item Name')
        items_tree.heading('Quantity', text='Quantity')
        items_tree.heading('Cost Price', text='Cost Price')
        items_tree.heading('Selling Price', text='Selling Price')
        
        items_tree.column('ID', width=50, anchor='center')
        items_tree.column('Barcode', width=120)
        items_tree.column('Item Name', width=250)
        items_tree.column('Quantity', width=100, anchor='center')
        items_tree.column('Cost Price', width=120, anchor='e')
        items_tree.column('Selling Price', width=120, anchor='e')
        
        # Alternate row colors
        items_tree.tag_configure('oddrow', background='#F8F9FA')
        items_tree.tag_configure('evenrow', background='#FFFFFF')
        items_tree.tag_configure('low_stock', background='#FFE5E5', foreground='#C62828')
        
        def load_items_data(search_term=""):
            """Load items into treeview"""
            items_tree.delete(*items_tree.get_children())
            
            try:
                self.db_manager.connect()
                
                if search_term:
                    query = """
                        SELECT id, barcode, item_name, quantity, cost_price, selling_price
                        FROM items
                        WHERE item_name LIKE %s OR barcode LIKE %s
                        ORDER BY item_name
                    """
                    self.db_manager.cursor.execute(query, (f'%{search_term}%', f'%{search_term}%'))
                else:
                    query = "SELECT id, barcode, item_name, quantity, cost_price, selling_price FROM items ORDER BY item_name"
                    self.db_manager.cursor.execute(query)
                
                items = self.db_manager.cursor.fetchall()
                self.db_manager.close()
                
                for idx, item in enumerate(items):
                    barcode = item['barcode'] or 'N/A'
                    cost_formatted = f"{CURRENCY_SYMBOL}{item['cost_price']:,.2f}"
                    selling_formatted = f"{CURRENCY_SYMBOL}{item['selling_price']:,.2f}"
                    
                    values = (item['id'], barcode, item['item_name'], item['quantity'], cost_formatted, selling_formatted)
                    
                    # Determine tag
                    if item['quantity'] <= 5:
                        tag = 'low_stock'
                    elif idx % 2 == 0:
                        tag = 'evenrow'
                    else:
                        tag = 'oddrow'
                    
                    items_tree.insert('', 'end', values=values, tags=(tag,))
                    
            except Exception as e:
                messagebox.showerror("Error", f"Failed to load items: {str(e)}")
        
        def on_search(*args):
            """Search items as user types"""
            load_items_data(search_var.get())
        
        search_var.trace_add('write', on_search)
        
        def edit_item():
            """Edit selected item"""
            selection = items_tree.selection()
            if not selection:
                messagebox.showwarning("Warning", "Please select an item to edit")
                return
            
            item_values = items_tree.item(selection[0])['values']
            item_id = item_values[0]
            
            # Create edit dialog
            edit_dialog = tk.Toplevel(edit_window)
            edit_dialog.title("Edit Item")
            edit_dialog.geometry("500x640")
            edit_dialog.configure(bg=COLORS['white'])
            edit_dialog.transient(edit_window)
            edit_dialog.grab_set()
            
            dialog_frame = tk.Frame(edit_dialog, bg=COLORS['white'], padx=30, pady=30)
            dialog_frame.pack(fill='both', expand=True)
            
            tk.Label(
                dialog_frame,
                text="EDIT ITEM",
                font=("Arial", 16, "bold"),
                bg=COLORS['white'],
                fg=COLORS['primary']
            ).pack(pady=(0, 20))
            
            # Form fields
            fields_frame = tk.Frame(dialog_frame, bg=COLORS['white'])
            fields_frame.pack(fill='both', expand=True)
            extra_vars = {}
            
            # Item Name
            tk.Label(fields_frame, text="Item Name:", bg=COLORS['white'], font=("Arial", 11, "bold")).grid(row=0, column=0, sticky='w', pady=10)
            name_var = tk.StringVar(value=item_values[2])
            tk.Entry(fields_frame, textvariable=name_var, font=("Arial", 11), width=35).grid(row=0, column=1, pady=10, ipady=5)
            
            # Barcode
            tk.Label(fields_frame, text="Barcode:", bg=COLORS['white'], font=("Arial", 11, "bold")).grid(row=1, column=0, sticky='w', pady=10)
            barcode_var = tk.StringVar(value=item_values[1] if item_values[1] != 'N/A' else '')
            tk.Entry(fields_frame, textvariable=barcode_var, font=("Arial", 11), width=35).grid(row=1, column=1, pady=10, ipady=5)
            
            # Quantity
            tk.Label(fields_frame, text="Quantity:", bg=COLORS['white'], font=("Arial", 11, "bold")).grid(row=2, column=0, sticky='w', pady=10)
            qty_var = tk.StringVar(value=str(item_values[3]))
            tk.Entry(fields_frame, textvariable=qty_var, font=("Arial", 11), width=35).grid(row=2, column=1, pady=10, ipady=5)
            
            # Cost Price
            tk.Label(fields_frame, text="Cost Price:", bg=COLORS['white'], font=("Arial", 11, "bold")).grid(row=3, column=0, sticky='w', pady=10)
            cost_value = item_values[4].replace(CURRENCY_SYMBOL, '').replace(',', '').strip()
            cost_var = tk.StringVar(value=cost_value)
            tk.Entry(fields_frame, textvariable=cost_var, font=("Arial", 11), width=35).grid(row=3, column=1, pady=10, ipady=5)
            
            # Selling Price
            tk.Label(fields_frame, text="Selling Price:", bg=COLORS['white'], font=("Arial", 11, "bold")).grid(row=4, column=0, sticky='w', pady=10)
            selling_value = item_values[5].replace(CURRENCY_SYMBOL, '').replace(',', '').strip()
            selling_var = tk.StringVar(value=selling_value)
            tk.Entry(fields_frame, textvariable=selling_var, font=("Arial", 11), width=35).grid(row=4, column=1, pady=10, ipady=5)
            
            # Optional details (read the current values from the database)
            self.db_manager.connect()
            self.db_manager.cursor.execute("SELECT expiry_date, reorder_level, category FROM items WHERE id = %s", (item_id,))
            current = self.db_manager.cursor.fetchone() or {}
            self.db_manager.close()
            for row, (label, key, text) in enumerate((("Expiry (YYYY-MM-DD):", 'expiry', current.get('expiry_date')),
                                                      ("Reorder Level:", 'reorder', current.get('reorder_level')),
                                                      ("Category:", 'category', current.get('category'))), start=5):
                tk.Label(fields_frame, text=label, bg=COLORS['white'], font=("Arial", 11, "bold")).grid(row=row, column=0, sticky='w', pady=10)
                var = tk.StringVar(value="" if text is None else str(text))
                tk.Entry(fields_frame, textvariable=var, font=("Arial", 11), width=35).grid(row=row, column=1, pady=10, ipady=5)
                extra_vars[key] = var

            def save_changes():
                """Save item changes"""
                try:
                    # Validate inputs
                    item_name = name_var.get().strip()
                    barcode = barcode_var.get().strip()
                    quantity = int(qty_var.get().strip())
                    cost_price = float(cost_var.get().strip())
                    selling_price = float(selling_var.get().strip())
                    
                    if not item_name:
                        messagebox.showerror("Error", "Item name is required!")
                        return
                    
                    if quantity < 0:
                        messagebox.showerror("Error", "Quantity cannot be negative!")
                        return
                    
                    if cost_price < 0 or selling_price < 0:
                        messagebox.showerror("Error", "Prices cannot be negative!")
                        return
                    try:
                        extra = parse_optional(extra_vars['expiry'].get(), extra_vars['reorder'].get(),
                                               extra_vars['category'].get())
                    except ValueError as bad:
                        messagebox.showerror("Error", str(bad))
                        return
                    
                    # Read the item as it is now
                    self.db_manager.connect()
                    self.db_manager.cursor.execute("SELECT * FROM items WHERE id = %s", (item_id,))
                    before = self.db_manager.cursor.fetchone()
                    self.db_manager.close()
                    if not before:
                        messagebox.showerror("Error", "This item no longer exists.")
                        return

                    # Duplicate check, only when the name or barcode was changed
                    if item_name != before['item_name'] or (barcode or None) != before['barcode']:
                        similar = find_similar(self.db_manager, item_name, barcode, exclude_id=item_id)
                        if similar:
                            if any(m['reason'] == "Same barcode" for m in similar):
                                messagebox.showerror("Duplicate Barcode",
                                                     "Another item already uses this barcode:\n\n"
                                                     + describe([m for m in similar if m['reason'] == "Same barcode"],
                                                                CURRENCY_SYMBOL))
                                return
                            if not messagebox.askyesno(
                                    "Possible Duplicate Product",
                                    "This name looks similar to an existing item:\n\n"
                                    + describe(similar, CURRENCY_SYMBOL) +
                                    "\n\nSave the change anyway?", icon='warning'):
                                return

                    # Update database (and record any price change)
                    self.db_manager.connect()
                    record_price_changes(self.db_manager.cursor, item_id, self.current_user['id'],
                                         before['cost_price'], cost_price,
                                         before['selling_price'], selling_price)
                    self.db_manager.cursor.execute("""
                        UPDATE items
                        SET item_name = %s, barcode = %s, quantity = %s, cost_price = %s, selling_price = %s,
                            expiry_date = %s, reorder_level = %s, category = %s
                        WHERE id = %s
                    """, (item_name, barcode if barcode else None, quantity, cost_price, selling_price,
                          extra['expiry_date'], extra['reorder_level'], extra['category'], item_id))
                    
                    self.db_manager.conn.commit()
                    self.db_manager.close()
                    
                    messagebox.showinfo("Success", f"'{item_name}' updated successfully!")
                    
                    # Reload items in Edit Inventory window
                    load_items_data(search_var.get())
                    
                    # Reload main inventory
                    self.load_inventory()
                    
                    edit_dialog.destroy()
                    
                except ValueError:
                    messagebox.showerror("Error", "Invalid number format!")
                except Exception as e:
                    messagebox.showerror("Error", f"Failed to update item: {str(e)}")
                    try:
                        self.db_manager.close()
                    except:
                        pass
            
            # Buttons
            btn_frame = tk.Frame(dialog_frame, bg=COLORS['white'])
            btn_frame.pack(fill='x', pady=(20, 0))
            
            tk.Button(
                btn_frame,
                text="Save Changes",
                font=("Arial", 12, "bold"),
                bg=COLORS['success'],
                fg=COLORS['white'],
                relief='flat',
                cursor='hand2',
                command=save_changes,
                pady=10
            ).pack(side='left', fill='x', expand=True, padx=(0, 5))
            
            tk.Button(
                btn_frame,
                text="Cancel",
                font=("Arial", 12, "bold"),
                bg=COLORS['secondary'],
                fg=COLORS['white'],
                relief='flat',
                cursor='hand2',
                command=edit_dialog.destroy,
                pady=10
            ).pack(side='right', fill='x', expand=True, padx=(5, 0))
        
        def delete_item():
            """Delete selected item - Admin can delete any item including sold ones"""
            selection = items_tree.selection()
            if not selection:
                messagebox.showwarning("Warning", "Please select an item to delete")
                return
            
            item_values = items_tree.item(selection[0])['values']
            item_id = item_values[0]
            item_name = item_values[2]
            
            # Check if item has been sold (exists in sale_items)
            try:
                self.db_manager.connect()
                self.db_manager.cursor.execute(
                    "SELECT COUNT(*) as count FROM sale_items WHERE item_id = %s", 
                    (item_id,)
                )
                result = self.db_manager.cursor.fetchone()
                sold_count = result['count']
                self.db_manager.close()
            except Exception as e:
                messagebox.showerror("Error", f"Failed to check item status: {str(e)}")
                try:
                    self.db_manager.close()
                except:
                    pass
                return
            
            # Show appropriate warning message
            if sold_count > 0:
                confirm_message = (
                    f"WARNING: This item has sales history!\n\n"
                    f"Item: '{item_name}'\n"
                    f"Sales History: {sold_count} transaction(s)\n\n"
                    f"Due to database constraints, items with sales history cannot be deleted.\n"
                    f"The foreign key relationship preserves data integrity.\n\n"
                    f"Instead, you can:\n"
                    f"• Set quantity to 0 to remove from active inventory\n"
                    f"• Edit the item details if needed"
                )
                messagebox.showwarning("Cannot Delete", confirm_message)
                return
            else:
                confirm_message = (
                    f"Are you sure you want to permanently delete:\n\n"
                    f"'{item_name}'?\n\n"
                    f"This action cannot be undone!"
                )
            
            confirm = messagebox.askyesno(
                "Confirm Delete",
                confirm_message,
                icon='warning'
            )
            
            if not confirm:
                return
            
            try:
                self.db_manager.connect()
                
                # Only delete items without sales history
                self.db_manager.cursor.execute("DELETE FROM items WHERE id = %s", (item_id,))
                self.db_manager.conn.commit()
                self.db_manager.close()
                
                self.log_activity("Delete Item", f"Deleted item: {item_name} (ID: {item_id})")
                messagebox.showinfo("Success", f"'{item_name}' deleted successfully!")
                
                # Reload items in Edit Inventory window
                load_items_data(search_var.get())
                
                # Reload main inventory
                self.load_inventory()
                
            except Exception as e:
                messagebox.showerror("Error", f"Failed to delete item: {str(e)}")
                try:
                    self.db_manager.close()
                except:
                    pass
        
        # Action buttons
        btn_frame = tk.Frame(main_frame, bg=COLORS['white'])
        btn_frame.pack(fill='x', pady=(15, 0))
        
        tk.Button(
            btn_frame,
            text="Edit Item",
            font=("Arial", 12, "bold"),
            bg=COLORS['primary'],
            fg=COLORS['white'],
            relief='flat',
            cursor='hand2',
            command=edit_item,
            pady=12
        ).pack(side='left', fill='x', expand=True, padx=(0, 5))
        
        tk.Button(
            btn_frame,
            text="Delete Item",
            font=("Arial", 12, "bold"),
            bg=COLORS['danger'],
            fg=COLORS['white'],
            relief='flat',
            cursor='hand2',
            command=delete_item,
            pady=12
        ).pack(side='left', fill='x', expand=True, padx=(5, 0))
        
        # Load initial data
        load_items_data()
    
    
    def toggle_sales_report_menu(self):
        """Toggle sales report submenu"""
        if self.sales_report_expanded:
            self.sales_submenu.pack_forget()
            self.sales_report_expanded = False
        else:
            self.sales_submenu.pack(fill='x', padx=10, after=self.sales_report_btn)
            self.sales_report_expanded = True
    
    def show_custom_report(self):
        CustomReportWindow(self.root, self.db_manager, title="Custom Report")

    def show_general_sales_report(self):
        CustomReportWindow(self.root, self.db_manager, title="General Report",
                           default_view="All Transactions", default_range="this_month")

    def show_profit_loss_report(self):
        CustomReportWindow(self.root, self.db_manager, title="Profit and Loss Report",
                           default_view="By Item", default_range="this_month")

    def _old_show_general_sales_report(self):
        """Show general sales report window"""
        report_window = tk.Toplevel(self.root)
        report_window.title("General Sales Report")
        report_window.geometry("900x700")
        report_window.configure(bg=COLORS['white'])
        report_window.transient(self.root)
        
        main_frame = tk.Frame(report_window, bg=COLORS['white'], padx=20, pady=20)
        main_frame.pack(fill='both', expand=True)
        
        # Controls
        controls_frame = tk.Frame(main_frame, bg=COLORS['white'])
        controls_frame.pack(fill='x', pady=(0, 20))
        
        # Period selector
        tk.Label(controls_frame, text="Period:", bg=COLORS['white'], font=("Arial", 11)).pack(side='left', padx=(0, 10))
        period_var = tk.StringVar(value="daily")
        tk.Radiobutton(controls_frame, text="Daily", variable=period_var, value="daily", bg=COLORS['white']).pack(side='left', padx=5)
        tk.Radiobutton(controls_frame, text="Weekly", variable=period_var, value="weekly", bg=COLORS['white']).pack(side='left', padx=5)
        tk.Radiobutton(controls_frame, text="Monthly", variable=period_var, value="monthly", bg=COLORS['white']).pack(side='left', padx=5)
        
        # View type
        tk.Label(controls_frame, text="View:", bg=COLORS['white'], font=("Arial", 11)).pack(side='left', padx=(20, 10))
        view_var = tk.StringVar(value="all")
        tk.Radiobutton(controls_frame, text="All Sales", variable=view_var, value="all", bg=COLORS['white']).pack(side='left', padx=5)
        tk.Radiobutton(controls_frame, text="By Item", variable=view_var, value="by_item", bg=COLORS['white']).pack(side='left', padx=5)
        
        # Date selector (for monthly)
        date_frame = tk.Frame(controls_frame, bg=COLORS['white'])
        date_frame.pack(side='left', padx=(20, 0))
        tk.Label(date_frame, text="Month:", bg=COLORS['white'], font=("Arial", 11)).pack(side='left', padx=(0, 5))
        
        month_var = tk.StringVar(value=datetime.now().strftime("%Y-%m"))
        month_entry = tk.Entry(date_frame, textvariable=month_var, width=10, font=("Arial", 10))
        month_entry.pack(side='left')
        
        # Generate button
        generate_btn = tk.Button(
            controls_frame,
            text="Generate Report",
            font=("Arial", 10),
            bg=COLORS['accent'],
            fg=COLORS['white'],
            relief='flat',
            cursor='hand2',
            command=lambda: self.generate_sales_report(report_tree, period_var.get(), view_var.get(), month_var.get()),
            padx=20
        )
        generate_btn.pack(side='right')
        
        # Report table
        table_frame = tk.Frame(main_frame, bg=COLORS['white'])
        table_frame.pack(fill='both', expand=True)
        
        scrollbar = ttk.Scrollbar(table_frame)
        scrollbar.pack(side='right', fill='y')
        
        report_tree = ttk.Treeview(table_frame, yscrollcommand=scrollbar.set, show='headings')
        report_tree.pack(side='left', fill='both', expand=True)
        scrollbar.config(command=report_tree.yview)
        
        # Summary label
        summary_label = tk.Label(main_frame, text="", font=("Arial", 12, "bold"), bg=COLORS['white'], fg=COLORS['primary'])
        summary_label.pack(pady=10)
        self.report_summary_label = summary_label
        
        # Initial load
        self.generate_sales_report(report_tree, "daily", "all", month_var.get())
    
    def generate_sales_report(self, tree, period, view_type, month):
        """Generate and display sales report"""
        tree.delete(*tree.get_children())
        
        # Calculate date range
        now = datetime.now()
        if period == "daily":
            start_date = now.replace(hour=0, minute=0, second=0, microsecond=0)
            end_date = now
        elif period == "weekly":
            start_date = now - timedelta(days=now.weekday())
            start_date = start_date.replace(hour=0, minute=0, second=0, microsecond=0)
            end_date = now
        else:  # monthly
            try:
                year, month_num = map(int, month.split('-'))
                start_date = datetime(year, month_num, 1)
                if month_num == 12:
                    end_date = datetime(year + 1, 1, 1) - timedelta(seconds=1)
                else:
                    end_date = datetime(year, month_num + 1, 1) - timedelta(seconds=1)
            except:
                messagebox.showerror("Error", "Invalid month format. Use YYYY-MM")
                return
        
        self.db_manager.connect()
        
        if view_type == "all":
            # All sales view
            tree['columns'] = ('Invoice ID', 'Date', 'Customer', 'Cashier', 'Total')
            tree.heading('Invoice ID', text='Invoice ID')
            tree.heading('Date', text='Date')
            tree.heading('Customer', text='Customer')
            tree.heading('Cashier', text='Cashier')
            tree.heading('Total', text=f'Total ({CURRENCY_SYMBOL})')
            
            tree.column('Invoice ID', width=120)
            tree.column('Date', width=150)
            tree.column('Customer', width=150)
            tree.column('Cashier', width=100)
            tree.column('Total', width=100)
            
            self.db_manager.cursor.execute("""
                SELECT s.invoice_id, s.sale_date, c.name as customer_name, u.username, s.grand_total
                FROM sales s
                LEFT JOIN customers c ON s.customer_id = c.id
                JOIN users u ON s.cashier_id = u.id
                WHERE s.sale_date BETWEEN %s AND %s
                ORDER BY s.sale_date DESC
            """, (start_date, end_date))
            
            sales = self.db_manager.cursor.fetchall()
            total_sales = 0
            
            for sale in sales:
                customer = sale['customer_name'] or 'Walk-in'
                # Handle datetime conversion safely
                if isinstance(sale['sale_date'], str):
                    sale_time = datetime.fromisoformat(sale['sale_date'].replace('Z', '+00:00')).strftime("%Y-%m-%d %H:%M")
                else:
                    sale_time = sale['sale_date'].strftime("%Y-%m-%d %H:%M")
                tree.insert('', 'end', values=(
                    sale['invoice_id'],
                    sale_time,
                    customer,
                    sale['username'],
                    f"{sale['grand_total']:,.2f}"
                ))
                total_sales += sale['grand_total']
            
            self.report_summary_label.config(text=f"Total Sales: {CURRENCY_SYMBOL}{total_sales:,.2f} | Transactions: {len(sales)}")
        
        else:  # by_item
            tree['columns'] = ('Item Name', 'Quantity Sold', 'Total Sales')
            tree.heading('Item Name', text='Item Name')
            tree.heading('Quantity Sold', text='Quantity Sold')
            tree.heading('Total Sales', text=f'Total Sales ({CURRENCY_SYMBOL})')
            
            tree.column('Item Name', width=300)
            tree.column('Quantity Sold', width=150)
            tree.column('Total Sales', width=150)
            
            self.db_manager.cursor.execute("""
                SELECT si.item_name, SUM(si.quantity) as total_qty, SUM(si.total_price) as total_sales
                FROM sale_items si
                JOIN sales s ON si.sale_id = s.id
                WHERE s.sale_date BETWEEN %s AND %s
                GROUP BY si.item_name
                ORDER BY total_sales DESC
            """, (start_date, end_date))
            
            items = self.db_manager.cursor.fetchall()
            total_sales = 0
            total_qty = 0
            
            for item in items:
                tree.insert('', 'end', values=(
                    item['item_name'],
                    item['total_qty'],
                    f"{item['total_sales']:,.2f}"
                ))
                total_sales += item['total_sales']
                total_qty += item['total_qty']
            
            self.report_summary_label.config(text=f"Total Sales: {CURRENCY_SYMBOL}{total_sales:,.2f} | Items Sold: {total_qty}")
        
        self.db_manager.close()
    
    def _old_show_profit_loss_report(self):
        """Show profit/loss report window"""
        report_window = tk.Toplevel(self.root)
        report_window.title("Profit/Loss Report")
        report_window.geometry("1000x700")
        report_window.configure(bg=COLORS['white'])
        report_window.transient(self.root)
        
        main_frame = tk.Frame(report_window, bg=COLORS['white'], padx=20, pady=20)
        main_frame.pack(fill='both', expand=True)
        
        tk.Label(
            main_frame,
            text="PROFIT/LOSS REPORT",
            font=("Arial", 16, "bold"),
            bg=COLORS['white'],
            fg=COLORS['primary']
        ).pack(pady=(0, 20))
        
        # Controls
        controls_frame = tk.Frame(main_frame, bg=COLORS['white'])
        controls_frame.pack(fill='x', pady=(0, 20))
        
        # Period selector
        tk.Label(controls_frame, text="Period:", bg=COLORS['white'], font=("Arial", 11)).pack(side='left', padx=(0, 10))
        period_var = tk.StringVar(value="daily")
        tk.Radiobutton(controls_frame, text="Daily", variable=period_var, value="daily", bg=COLORS['white']).pack(side='left', padx=5)
        tk.Radiobutton(controls_frame, text="Weekly", variable=period_var, value="weekly", bg=COLORS['white']).pack(side='left', padx=5)
        tk.Radiobutton(controls_frame, text="Monthly", variable=period_var, value="monthly", bg=COLORS['white']).pack(side='left', padx=5)
        tk.Radiobutton(controls_frame, text="Yearly", variable=period_var, value="yearly", bg=COLORS['white']).pack(side='left', padx=5)
        
        # View type
        tk.Label(controls_frame, text="View By:", bg=COLORS['white'], font=("Arial", 11)).pack(side='left', padx=(20, 10))
        view_var = tk.StringVar(value="by_items")
        tk.Radiobutton(controls_frame, text="By Items", variable=view_var, value="by_items", bg=COLORS['white']).pack(side='left', padx=5)
        tk.Radiobutton(controls_frame, text="By User", variable=view_var, value="by_user", bg=COLORS['white']).pack(side='left', padx=5)
        
        # Generate button
        generate_btn = tk.Button(
            controls_frame,
            text="Generate Report",
            font=("Arial", 10),
            bg=COLORS['accent'],
            fg=COLORS['white'],
            relief='flat',
            cursor='hand2',
            command=lambda: self.generate_profit_loss_report(report_tree, period_var.get(), view_var.get(), summary_label),
            padx=20
        )
        generate_btn.pack(side='right')
        
        # Report table
        table_frame = tk.Frame(main_frame, bg=COLORS['white'])
        table_frame.pack(fill='both', expand=True)
        
        scrollbar = ttk.Scrollbar(table_frame)
        scrollbar.pack(side='right', fill='y')
        
        report_tree = ttk.Treeview(table_frame, yscrollcommand=scrollbar.set, show='headings')
        report_tree.pack(side='left', fill='both', expand=True)
        scrollbar.config(command=report_tree.yview)
        
        # Summary label
        summary_label = tk.Label(main_frame, text="", font=("Arial", 12, "bold"), bg=COLORS['white'], fg=COLORS['primary'])
        summary_label.pack(pady=10)
        
        # Initial load
        self.generate_profit_loss_report(report_tree, "daily", "by_items", summary_label)
    
    def generate_profit_loss_report(self, tree, period, view_type, summary_label):
        """Generate profit/loss report"""
        tree.delete(*tree.get_children())
        
        # Calculate date range
        from datetime import datetime, timedelta
        now = datetime.now()
        if period == "daily":
            start_date = now.replace(hour=0, minute=0, second=0, microsecond=0)
            end_date = now
        elif period == "weekly":
            start_date = now - timedelta(days=now.weekday())
            start_date = start_date.replace(hour=0, minute=0, second=0, microsecond=0)
            end_date = now
        elif period == "monthly":
            start_date = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
            end_date = now
        else:  # yearly
            start_date = now.replace(month=1, day=1, hour=0, minute=0, second=0, microsecond=0)
            end_date = now
        
        self.db_manager.connect()
        
        if view_type == "by_items":
            # By Items view
            tree['columns'] = ('Item', 'Cost Price', 'Selling Price', 'Profit')
            tree.heading('Item', text='Item')
            tree.heading('Cost Price', text=f'Cost Price ({CURRENCY_SYMBOL})')
            tree.heading('Selling Price', text=f'Selling Price ({CURRENCY_SYMBOL})')
            tree.heading('Profit', text=f'Profit ({CURRENCY_SYMBOL})')
            
            tree.column('Item', width=300)
            tree.column('Cost Price', width=150)
            tree.column('Selling Price', width=150)
            tree.column('Profit', width=150)
            
            self.db_manager.cursor.execute("""
                SELECT 
                    si.item_name,
                    i.cost_price,
                    i.selling_price,
                    SUM(si.quantity) as qty_sold,
                    SUM(si.quantity * i.cost_price) as total_cost,
                    SUM(si.total_price) as total_selling
                FROM sale_items si
                JOIN sales s ON si.sale_id = s.id
                JOIN items i ON si.item_id = i.id
                WHERE s.sale_date BETWEEN %s AND %s
                GROUP BY si.item_name, i.cost_price, i.selling_price
                ORDER BY (SUM(si.total_price) - SUM(si.quantity * i.cost_price)) DESC
            """, (start_date, end_date))
            
            items = self.db_manager.cursor.fetchall()
            total_cost = 0
            total_selling = 0
            total_profit = 0
            
            for item in items:
                profit = item['total_selling'] - item['total_cost']
                tree.insert('', 'end', values=(
                    item['item_name'],
                    f"{item['total_cost']:,.2f}",
                    f"{item['total_selling']:,.2f}",
                    f"{profit:,.2f}"
                ))
                total_cost += item['total_cost']
                total_selling += item['total_selling']
                total_profit += profit
            
            summary_label.config(text=f"Total Cost Price: {CURRENCY_SYMBOL}{total_cost:,.2f}  |  Total Selling Price: {CURRENCY_SYMBOL}{total_selling:,.2f}  |  Total Profit: {CURRENCY_SYMBOL}{total_profit:,.2f}")
        
        else:  # by_user
            tree['columns'] = ('User', 'Total Cost Price', 'Total Selling Price', 'Profit')
            tree.heading('User', text='User')
            tree.heading('Total Cost Price', text=f'Total Cost Price ({CURRENCY_SYMBOL})')
            tree.heading('Total Selling Price', text=f'Total Selling Price ({CURRENCY_SYMBOL})')
            tree.heading('Profit', text=f'Profit ({CURRENCY_SYMBOL})')
            
            tree.column('User', width=200)
            tree.column('Total Cost Price', width=200)
            tree.column('Total Selling Price', width=200)
            tree.column('Profit', width=200)
            
            self.db_manager.cursor.execute("""
                SELECT 
                    u.username,
                    SUM(si.quantity * i.cost_price) as total_cost,
                    SUM(si.total_price) as total_selling
                FROM sales s
                JOIN users u ON s.cashier_id = u.id
                JOIN sale_items si ON si.sale_id = s.id
                JOIN items i ON si.item_id = i.id
                WHERE s.sale_date BETWEEN %s AND %s
                GROUP BY u.username
                ORDER BY (SUM(si.total_price) - SUM(si.quantity * i.cost_price)) DESC
            """, (start_date, end_date))
            
            users = self.db_manager.cursor.fetchall()
            total_cost = 0
            total_selling = 0
            total_profit = 0
            
            for user in users:
                profit = user['total_selling'] - user['total_cost']
                tree.insert('', 'end', values=(
                    user['username'],
                    f"{user['total_cost']:,.2f}",
                    f"{user['total_selling']:,.2f}",
                    f"{profit:,.2f}"
                ))
                total_cost += user['total_cost']
                total_selling += user['total_selling']
                total_profit += profit
            
            summary_label.config(text=f"Total Cost Price: {CURRENCY_SYMBOL}{total_cost:,.2f}  |  Total Selling Price: {CURRENCY_SYMBOL}{total_selling:,.2f}  |  Total Profit: {CURRENCY_SYMBOL}{total_profit:,.2f}")
        
        self.db_manager.close()
    
    def change_password(self):
        """Allow admin to change their password"""
        change_pw_window = tk.Toplevel(self.root)
        change_pw_window.title("Change Password")
        change_pw_window.geometry("450x500")
        change_pw_window.configure(bg=COLORS['white'])
        change_pw_window.transient(self.root)
        change_pw_window.grab_set()
        
        main_frame = tk.Frame(change_pw_window, bg=COLORS['white'], padx=30, pady=20)
        main_frame.pack(fill='both', expand=True)
        
        tk.Label(
            main_frame,
            text="Change Password",
            font=("Arial", 16, "bold"),
            bg=COLORS['white'],
            fg=COLORS['primary']
        ).pack(pady=(0, 20))
        
        # Current password
        tk.Label(main_frame, text="Current Password*:", bg=COLORS['white'], font=("Arial", 11)).pack(anchor='w', pady=(10, 5))
        current_pw_entry = tk.Entry(main_frame, font=("Arial", 11), show='●', relief='solid', borderwidth=1)
        current_pw_entry.pack(fill='x', ipady=6)
        
        # New password
        tk.Label(main_frame, text="New Password*:", bg=COLORS['white'], font=("Arial", 11)).pack(anchor='w', pady=(10, 5))
        new_pw_entry = tk.Entry(main_frame, font=("Arial", 11), show='●', relief='solid', borderwidth=1)
        new_pw_entry.pack(fill='x', ipady=6)
        
        # Confirm new password
        tk.Label(main_frame, text="Confirm New Password*:", bg=COLORS['white'], font=("Arial", 11)).pack(anchor='w', pady=(10, 5))
        confirm_pw_entry = tk.Entry(main_frame, font=("Arial", 11), show='●', relief='solid', borderwidth=1)
        confirm_pw_entry.pack(fill='x', ipady=6)
        
        # Password requirements label
        requirements_label = tk.Label(
            main_frame,
            text="Password must be at least 8 characters with:\n• Uppercase letter\n• Lowercase letter\n• Number\n• Special character",
            font=("Arial", 9),
            bg=COLORS['white'],
            fg=COLORS['text_light'],
            justify='left'
        )
        requirements_label.pack(anchor='w', pady=(10, 0))
        
        def update_password():
            current_pw = current_pw_entry.get()
            new_pw = new_pw_entry.get()
            confirm_pw = confirm_pw_entry.get()
            
            if not current_pw or not new_pw or not confirm_pw:
                messagebox.showerror("Error", "All fields are required")
                return
            
            # Verify current password
            self.db_manager.connect()
            self.db_manager.cursor.execute("SELECT password_hash FROM users WHERE id = %s", (self.current_user['id'],))
            user = self.db_manager.cursor.fetchone()
            self.db_manager.close()
            
            from utils.auth import verify_password, validate_password, hash_password
            
            if not verify_password(current_pw, user['password_hash']):
                messagebox.showerror("Error", "Current password is incorrect")
                current_pw_entry.delete(0, 'end')
                current_pw_entry.focus()
                return
            
            # Check if new passwords match
            if new_pw != confirm_pw:
                messagebox.showerror("Error", "New passwords do not match")
                new_pw_entry.delete(0, 'end')
                confirm_pw_entry.delete(0, 'end')
                new_pw_entry.focus()
                return
            
            # Validate new password
            is_valid, error_msg = validate_password(new_pw)
            if not is_valid:
                messagebox.showerror("Error", error_msg)
                new_pw_entry.delete(0, 'end')
                confirm_pw_entry.delete(0, 'end')
                new_pw_entry.focus()
                return
            
            # Update password
            new_pw_hash = hash_password(new_pw)
            self.db_manager.connect()
            self.db_manager.cursor.execute(
                "UPDATE users SET password_hash = %s WHERE id = %s",
                (new_pw_hash, self.current_user['id'])
            )
            self.db_manager.conn.commit()
            self.db_manager.close()
            
            # Log activity
            self.log_activity("Password Change", "Changed own password")
            
            messagebox.showinfo("Success", "Password changed successfully!")
            change_pw_window.destroy()
        
        # Change password button
        change_btn = tk.Button(
            main_frame,
            text="Change Password",
            font=("Arial", 12, "bold"),
            bg=COLORS['success'],
            fg=COLORS['white'],
            relief='flat',
            cursor='hand2',
            command=update_password,
            pady=10
        )
        change_btn.pack(fill='x', pady=(20, 0))
        
        # Focus on current password
        current_pw_entry.focus()
    
    def edit_cashier(self):
        """Edit Cashier - Show existing users and allow add/delete"""
        cashier_window = tk.Toplevel(self.root)
        cashier_window.title("Edit Cashier")
        cashier_window.geometry("700x600")
        cashier_window.configure(bg=COLORS['white'])
        cashier_window.transient(self.root)
        cashier_window.grab_set()
        
        main_frame = tk.Frame(cashier_window, bg=COLORS['white'], padx=30, pady=20)
        main_frame.pack(fill='both', expand=True)
        
        tk.Label(
            main_frame, 
            text="EDIT CASHIER", 
            font=("Arial", 16, "bold"), 
            bg=COLORS['white'],
            fg=COLORS['primary']
        ).pack(pady=(0, 20))
        
        # Existing Users Section
        tk.Label(
            main_frame,
            text="Existing Users:",
            font=("Arial", 12, "bold"),
            bg=COLORS['white'],
            fg=COLORS['text_dark']
        ).pack(anchor='w', pady=(0, 10))
        
        # Users list frame with scrollbar
        users_container = tk.Frame(main_frame, bg=COLORS['white'])
        users_container.pack(fill='both', expand=True, pady=(0, 20))
        
        # Canvas and scrollbar for user list
        canvas = tk.Canvas(users_container, bg=COLORS['white'], highlightthickness=0)
        scrollbar = tk.Scrollbar(users_container, orient="vertical", command=canvas.yview)
        scrollable_frame = tk.Frame(canvas, bg=COLORS['white'])
        
        scrollable_frame.bind(
            "<Configure>",
            lambda e: canvas.configure(scrollregion=canvas.bbox("all"))
        )
        
        canvas.create_window((0, 0), window=scrollable_frame, anchor="nw")
        canvas.configure(yscrollcommand=scrollbar.set)
        
        canvas.pack(side="left", fill="both", expand=True)
        scrollbar.pack(side="right", fill="y")
        
        def load_users():
            """Load and display existing users"""
            # Clear existing widgets
            for widget in scrollable_frame.winfo_children():
                widget.destroy()
            
            try:
                self.db_manager.connect()
                self.db_manager.cursor.execute(
                    "SELECT id, username, role, is_active FROM users WHERE is_archived = 0 ORDER BY role DESC, username"
                )
                users = self.db_manager.cursor.fetchall()
                self.db_manager.close()
                
                if not users:
                    tk.Label(
                        scrollable_frame,
                        text="No users found",
                        font=("Arial", 11),
                        bg=COLORS['white'],
                        fg=COLORS['text_light']
                    ).pack(pady=20)
                    return
                
                for user in users:
                    # User card frame
                    card_bg = '#FFE5E5' if user['is_active'] == 0 else '#F8F9FA'
                    user_frame = tk.Frame(
                        scrollable_frame,
                        bg=card_bg,
                        relief='solid',
                        borderwidth=1
                    )
                    user_frame.pack(fill='x', pady=5, padx=5)
                    
                    # User info frame (left side)
                    info_frame = tk.Frame(user_frame, bg=card_bg)
                    info_frame.pack(side='left', fill='both', expand=True, padx=15, pady=10)
                    
                    # Username and role
                    role_icon = "Admin" if user['role'] == 'admin' else "Cashier"
                    role_text = "ADMIN" if user['role'] == 'admin' else "CASHIER"
                    role_color = COLORS['primary'] if user['role'] == 'admin' else COLORS['secondary']
                    
                    # Status indicator
                    status_text = " (SUSPENDED)" if user['is_active'] == 0 else " (ACTIVE)"
                    status_color = COLORS['danger'] if user['is_active'] == 0 else COLORS['success']
                    
                    tk.Label(
                        info_frame,
                        text=f"{role_icon} {user['username']}{status_text}",
                        font=("Arial", 12, "bold"),
                        bg=card_bg,
                        fg=status_color
                    ).pack(anchor='w')
                    
                    tk.Label(
                        info_frame,
                        text=role_text,
                        font=("Arial", 9),
                        bg=card_bg,
                        fg=role_color
                    ).pack(anchor='w')
                    
                    # Button frame (right side)
                    btn_frame = tk.Frame(user_frame, bg=card_bg)
                    btn_frame.pack(side='right', padx=10, pady=10)
                    
                    if user['id'] != self.current_user['id']:
                        # Edit button
                        edit_btn = tk.Button(
                            btn_frame,
                            text="Edit",
                            font=("Arial", 9, "bold"),
                            bg=COLORS['accent'],
                            fg=COLORS['white'],
                            relief='flat',
                            cursor='hand2',
                            command=lambda u=user: edit_user(u),
                            padx=10,
                            pady=5
                        )
                        edit_btn.pack(side='left', padx=2)
                        
                        # Deactivate/Activate button
                        if user['is_active'] == 1:
                            deactivate_btn = tk.Button(
                                btn_frame,
                                text="Suspend",
                                font=("Arial", 9, "bold"),
                                bg=COLORS['warning'],
                                fg=COLORS['white'],
                                relief='flat',
                                cursor='hand2',
                                command=lambda u=user: toggle_user_status(u, 0),
                                padx=10,
                                pady=5
                            )
                            deactivate_btn.pack(side='left', padx=2)
                        else:
                            activate_btn = tk.Button(
                                btn_frame,
                                text="Reactivate",
                                font=("Arial", 9, "bold"),
                                bg=COLORS['success'],
                                fg=COLORS['white'],
                                relief='flat',
                                cursor='hand2',
                                command=lambda u=user: toggle_user_status(u, 1),
                                padx=10,
                                pady=5
                            )
                            activate_btn.pack(side='left', padx=2)
                        
                        # Delete button (only for users without history)
                        delete_btn = tk.Button(
                            btn_frame,
                            text="Archive",
                            font=("Arial", 9, "bold"),
                            bg=COLORS['danger'],
                            fg=COLORS['white'],
                            relief='flat',
                            cursor='hand2',
                            command=lambda u=user: delete_specific_user(u),
                            padx=8,
                            pady=5
                        )
                        delete_btn.pack(side='left', padx=2)
                    else:
                        # Show "Current User" label instead of action buttons
                        tk.Label(
                            btn_frame,
                            text="(Current User)",
                            font=("Arial", 9, "italic"),
                            bg=card_bg,
                            fg=COLORS['text_light']
                        ).pack(padx=10)
                
            except Exception as e:
                messagebox.showerror("Error", f"Failed to load users: {str(e)}")
                try:
                    self.db_manager.close()
                except:
                    pass
        
        def toggle_user_status(user, new_status):
            """Activate or deactivate a user account"""
            action = "reactivate" if new_status == 1 else "suspend"
            
            # Authorization check
            password = simpledialog.askstring(
                "Authorization Required",
                f"Enter your admin password to {action} user '{user['username']}':",
                show='*'
            )
            
            if not password:
                return
            
            # Verify password
            if not self._verify_admin_password(password):
                messagebox.showerror("Access Denied", "Incorrect password!")
                return
            
            # Confirm action
            if new_status == 0:
                confirm_message = (
                    f"Are you sure you want to SUSPEND user:\n\n"
                    f"Username: {user['username']}\n"
                    f"Role: {user['role'].upper()}\n\n"
                    f"This user will NOT be able to login until reactivated."
                )
            else:
                confirm_message = (
                    f"Are you sure you want to REACTIVATE user:\n\n"
                    f"Username: {user['username']}\n"
                    f"Role: {user['role'].upper()}\n\n"
                    f"This user will be able to login again."
                )
            
            confirm = messagebox.askyesno(
                f"Confirm {action.title()}",
                confirm_message,
                icon='warning' if new_status == 0 else 'question'
            )
            
            if not confirm:
                return
            
            # Update user status
            try:
                self.db_manager.connect()
                self.db_manager.cursor.execute(
                    "UPDATE users SET is_active = %s WHERE id = %s",
                    (new_status, user['id'])
                )
                self.db_manager.conn.commit()
                self.db_manager.close()
                
                action_past = "suspended" if new_status == 0 else "reactivated"
                self.log_activity(f"{action_past.title()} User", f"{action_past.title()}: {user['username']}")
                messagebox.showinfo("Success", f"User '{user['username']}' {action_past} successfully!")
                
                # Reload users list
                load_users()
                
            except Exception as e:
                messagebox.showerror("Error", f"Failed to {action} user: {str(e)}")
                try:
                    self.db_manager.close()
                except:
                    pass
        
        def edit_user(user):
            """Edit user's username and password"""
            edit_window = tk.Toplevel(cashier_window)
            edit_window.title(f"Edit User: {user['username']}")
            edit_window.geometry("500x500")
            edit_window.configure(bg=COLORS['white'])
            edit_window.transient(cashier_window)
            edit_window.grab_set()
            
            edit_frame = tk.Frame(edit_window, bg=COLORS['white'], padx=30, pady=20)
            edit_frame.pack(fill='both', expand=True)
            
            tk.Label(
                edit_frame,
                text=f"EDIT USER",
                font=("Arial", 16, "bold"),
                bg=COLORS['white'],
                fg=COLORS['primary']
            ).pack(pady=(0, 10))
            
            tk.Label(
                edit_frame,
                text=f"Current: {user['username']} ({user['role'].upper()})",
                font=("Arial", 10),
                bg=COLORS['white'],
                fg=COLORS['text_light']
            ).pack(pady=(0, 20))
            
            # Username section
            tk.Label(
                edit_frame,
                text="New Username (leave blank to keep current):",
                bg=COLORS['white'],
                font=("Arial", 11, "bold")
            ).pack(anchor='w', pady=(10, 5))
            
            username_entry = tk.Entry(edit_frame, font=("Arial", 11), relief='solid', borderwidth=1)
            username_entry.pack(fill='x', ipady=6)
            username_entry.insert(0, user['username'])
            
            # Password section
            tk.Label(
                edit_frame,
                text="New Password (leave blank to keep current):",
                bg=COLORS['white'],
                font=("Arial", 11, "bold")
            ).pack(anchor='w', pady=(20, 5))
            
            password_entry = tk.Entry(edit_frame, font=("Arial", 11), show='●', relief='solid', borderwidth=1)
            password_entry.pack(fill='x', ipady=6)
            
            tk.Label(
                edit_frame,
                text="Confirm New Password:",
                bg=COLORS['white'],
                font=("Arial", 11, "bold")
            ).pack(anchor='w', pady=(10, 5))
            
            confirm_entry = tk.Entry(edit_frame, font=("Arial", 11), show='●', relief='solid', borderwidth=1)
            confirm_entry.pack(fill='x', ipady=6)
            
            # Password requirements
            requirements_label = tk.Label(
                edit_frame,
                text="Password requirements (if changing):\n• At least 8 characters\n• Uppercase letter\n• Lowercase letter\n• Number\n• Special character",
                font=("Arial", 9),
                bg=COLORS['white'],
                fg=COLORS['text_light'],
                justify='left'
            )
            requirements_label.pack(anchor='w', pady=(10, 0))
            
            def save_user_changes():
                """Save user edits"""
                new_username = username_entry.get().strip()
                new_password = password_entry.get()
                confirm_password = confirm_entry.get()
                
                # Validation
                if not new_username:
                    messagebox.showerror("Error", "Username cannot be empty!")
                    return
                
                # Check if password is being changed
                changing_password = bool(new_password)
                
                if changing_password:
                    if new_password != confirm_password:
                        messagebox.showerror("Error", "Passwords do not match!")
                        return
                    
                    # Validate password
                    from utils.auth import validate_password, hash_password
                    is_valid, error_msg = validate_password(new_password)
                    if not is_valid:
                        messagebox.showerror("Error", error_msg)
                        return
                
                # Authorization check
                admin_password = simpledialog.askstring(
                    "Authorization Required",
                    "Enter your admin password to confirm changes:",
                    show='*'
                )
                
                if not admin_password:
                    return
                
                # Verify admin password
                if not self._verify_admin_password(admin_password):
                    messagebox.showerror("Access Denied", "Incorrect password!")
                    return
                
                # Update database
                try:
                    self.db_manager.connect()
                    
                    if changing_password:
                        from utils.auth import hash_password
                        password_hash = hash_password(new_password)
                        self.db_manager.cursor.execute(
                            "UPDATE users SET username = %s, password_hash = %s WHERE id = %s",
                            (new_username, password_hash, user['id'])
                        )
                        change_details = f"Updated username and password for: {user['username']} → {new_username}"
                    else:
                        self.db_manager.cursor.execute(
                            "UPDATE users SET username = %s WHERE id = %s",
                            (new_username, user['id'])
                        )
                        change_details = f"Updated username: {user['username']} → {new_username}"
                    
                    self.db_manager.conn.commit()
                    self.db_manager.close()
                    
                    self.log_activity("Edit User", change_details)
                    messagebox.showinfo("Success", f"User updated successfully!")
                    
                    edit_window.destroy()
                    load_users()
                    
                except mysql.connector.IntegrityError:
                    messagebox.showerror("Error", f"Username '{new_username}' already exists!")
                    self.db_manager.close()
                except Exception as e:
                    messagebox.showerror("Error", f"Failed to update user: {str(e)}")
                    try:
                        self.db_manager.close()
                    except:
                        pass
            
            # Buttons
            btn_frame = tk.Frame(edit_frame, bg=COLORS['white'])
            btn_frame.pack(fill='x', pady=(20, 0))
            
            tk.Button(
                btn_frame,
                text="Save Changes",
                font=("Arial", 12, "bold"),
                bg=COLORS['success'],
                fg=COLORS['white'],
                relief='flat',
                cursor='hand2',
                command=save_user_changes,
                pady=10
            ).pack(side='left', fill='x', expand=True, padx=(0, 5))
            
            tk.Button(
                btn_frame,
                text="Cancel",
                font=("Arial", 12, "bold"),
                bg=COLORS['secondary'],
                fg=COLORS['white'],
                relief='flat',
                cursor='hand2',
                command=edit_window.destroy,
                pady=10
            ).pack(side='right', fill='x', expand=True, padx=(5, 0))
            
            username_entry.focus()
        
        def delete_specific_user(user):
            """Remove a user from the active list WITHOUT deleting any of their records."""
            password = simpledialog.askstring(
                "Authorization Required",
                f"Enter your admin password to remove user '{user['username']}':",
                show='*'
            )
            if not password:
                return
            if not self._verify_admin_password(password):
                messagebox.showerror("Access Denied", "Incorrect password!")
                return

            confirm = messagebox.askyesno(
                "Confirm Remove",
                f"Remove this user from the active list?\n\n"
                f"Username: {user['username']}\n"
                f"Role: {user['role'].upper()}\n\n"
                f"They will no longer be able to log in. All their sales, transactions and "
                f"activity records are kept for auditing. You can restore them later from "
                f"the Archived button.",
                icon='warning'
            )
            if not confirm:
                return

            try:
                self.db_manager.connect()
                self.db_manager.cursor.execute(
                    "UPDATE users SET is_archived = 1, is_active = 0, archived_at = %s, archived_by = %s "
                    "WHERE id = %s",
                    (datetime.now(), self.current_user['id'], user['id'])
                )
                self.db_manager.conn.commit()
                self.db_manager.close()

                self.log_activity("Archive User", f"Archived user: {user['username']}")
                messagebox.showinfo("Success", f"User '{user['username']}' was removed from the active list.\n"
                                               f"Their records are kept.")
                load_users()
            except Exception as e:
                messagebox.showerror("Error", f"Failed to remove user: {str(e)}")
                try:
                    self.db_manager.close()
                except Exception:
                    pass

        def show_add_cashier_dialog():
            """Show add cashier dialog"""
            add_window = tk.Toplevel(cashier_window)
            add_window.title("Add Cashier")
            add_window.geometry("450x450")
            add_window.configure(bg=COLORS['white'])
            add_window.transient(cashier_window)
            add_window.grab_set()
            
            add_frame = tk.Frame(add_window, bg=COLORS['white'], padx=30, pady=20)
            add_frame.pack(fill='both', expand=True)
            
            tk.Label(
                add_frame,
                text="ADD NEW CASHIER",
                font=("Arial", 14, "bold"),
                bg=COLORS['white'],
                fg=COLORS['primary']
            ).pack(pady=(0, 20))
            
            tk.Label(add_frame, text="Username:", bg=COLORS['white'], font=("Arial", 11)).pack(anchor='w', pady=(10, 5))
            username_entry = tk.Entry(add_frame, font=("Arial", 11), relief='solid', borderwidth=1)
            username_entry.pack(fill='x', ipady=6)
            
            tk.Label(add_frame, text="Password:", bg=COLORS['white'], font=("Arial", 11)).pack(anchor='w', pady=(10, 5))
            password_entry = tk.Entry(add_frame, font=("Arial", 11), show='●', relief='solid', borderwidth=1)
            password_entry.pack(fill='x', ipady=6)
            
            tk.Label(add_frame, text="Confirm Password:", bg=COLORS['white'], font=("Arial", 11)).pack(anchor='w', pady=(10, 5))
            confirm_entry = tk.Entry(add_frame, font=("Arial", 11), show='●', relief='solid', borderwidth=1)
            confirm_entry.pack(fill='x', ipady=6)
            
            # Password requirements label
            requirements_label = tk.Label(
                add_frame,
                text="Password must be at least 8 characters with:\n• Uppercase letter\n• Lowercase letter\n• Number\n• Special character",
                font=("Arial", 9),
                bg=COLORS['white'],
                fg=COLORS['text_light'],
                justify='left'
            )
            requirements_label.pack(anchor='w', pady=(10, 0))
            
            def create_cashier():
                username = username_entry.get().strip()
                password = password_entry.get()
                confirm = confirm_entry.get()
                
                if not username or not password:
                    messagebox.showerror("Error", "Please fill all fields")
                    return
                
                if password != confirm:
                    messagebox.showerror("Error", "Passwords do not match")
                    return
                
                # Validate password
                from utils.auth import validate_password, hash_password
                is_valid, error_msg = validate_password(password)
                if not is_valid:
                    messagebox.showerror("Error", error_msg)
                    return
                
                try:
                    self.db_manager.connect()
                    password_hash = hash_password(password)
                    self.db_manager.cursor.execute(
                        "INSERT INTO users (username, password_hash, role) VALUES (%s, %s, %s)",
                        (username, password_hash, "cashier")
                    )
                    self.db_manager.conn.commit()
                    self.db_manager.close()
                    
                    self.log_activity("Add Cashier", f"New cashier: {username}")
                    messagebox.showinfo("Success", f"Cashier '{username}' added successfully")
                    
                    add_window.destroy()
                    load_users()  # Reload the users list
                    
                except sqlite3.IntegrityError:
                    messagebox.showerror("Error", "Username already exists")
                    self.db_manager.close()
                except Exception as e:
                    messagebox.showerror("Error", f"Failed to add cashier: {str(e)}")
                    try:
                        self.db_manager.close()
                    except:
                        pass
            
            # Buttons
            btn_frame = tk.Frame(add_frame, bg=COLORS['white'])
            btn_frame.pack(fill='x', pady=(20, 0))
            
            tk.Button(
                btn_frame,
                text="Add Cashier",
                font=("Arial", 12, "bold"),
                bg=COLORS['success'],
                fg=COLORS['white'],
                relief='flat',
                cursor='hand2',
                command=create_cashier,
                pady=10
            ).pack(fill='x')
            
            username_entry.focus()
        
        # Add Cashier Button at bottom
        add_cashier_btn = tk.Button(
            main_frame,
            text="Add Cashier",
            font=("Arial", 12, "bold"),
            bg=COLORS['success'],
            fg=COLORS['white'],
            relief='flat',
            cursor='hand2',
            command=show_add_cashier_dialog,
            pady=12
        )
        add_cashier_btn.pack(fill='x', pady=(10, 0))
        
        tk.Button(
            main_frame,
            text="Archived Cashiers",
            font=("Arial", 11),
            bg=COLORS['secondary'],
            fg=COLORS['white'],
            relief='flat',
            cursor='hand2',
            command=lambda: ArchivedCashiersWindow(cashier_window, self.db_manager, self, load_users),
            pady=8
        ).pack(fill='x', pady=(8, 0))
        
        # Initial load
        load_users()
    
    
    def show_activity_log(self):
        """Show activity log"""
        log_window = tk.Toplevel(self.root)
        log_window.title("Activity Log")
        log_window.geometry("900x600")
        log_window.configure(bg=COLORS['white'])
        log_window.transient(self.root)
        
        main_frame = tk.Frame(log_window, bg=COLORS['white'], padx=20, pady=20)
        main_frame.pack(fill='both', expand=True)
        
        tk.Label(main_frame, text="Activity Log", font=("Arial", 16, "bold"), bg=COLORS['white']).pack(pady=(0, 20))
        
        table_frame = tk.Frame(main_frame, bg=COLORS['white'])
        table_frame.pack(fill='both', expand=True)
        
        scrollbar = ttk.Scrollbar(table_frame)
        scrollbar.pack(side='right', fill='y')
        
        log_tree = ttk.Treeview(
            table_frame,
            columns=('Timestamp', 'User', 'Action', 'Details'),
            show='headings',
            yscrollcommand=scrollbar.set
        )
        scrollbar.config(command=log_tree.yview)
        
        log_tree.heading('Timestamp', text='Timestamp')
        log_tree.heading('User', text='User')
        log_tree.heading('Action', text='Action')
        log_tree.heading('Details', text='Details')
        
        log_tree.column('Timestamp', width=180)
        log_tree.column('User', width=120)
        log_tree.column('Action', width=150)
        log_tree.column('Details', width=350)
        
        log_tree.pack(side='left', fill='both', expand=True)
        remember_columns(log_tree, 'admin_activity_log')
        
        # Load logs
        self.db_manager.connect()
        self.db_manager.cursor.execute("SELECT * FROM activity_log ORDER BY timestamp DESC LIMIT 500")
        logs = self.db_manager.cursor.fetchall()
        self.db_manager.close()
        
        for log in logs:
            # Handle datetime conversion safely
            if isinstance(log['timestamp'], str):
                timestamp_str = datetime.fromisoformat(log['timestamp'].replace('Z', '+00:00')).strftime("%Y-%m-%d %H:%M:%S")
            else:
                timestamp_str = log['timestamp'].strftime("%Y-%m-%d %H:%M:%S")
            log_tree.insert('', 'end', values=(
                timestamp_str,
                log['username'],
                log['action'],
                log['details'] or ''
            ))
    
    def show_backup_panel(self):
        """Show backup/restore panel"""
        backup_window = tk.Toplevel(self.root)
        backup_window.title("Backup & Restore")
        backup_window.geometry("600x500")
        backup_window.configure(bg=COLORS['white'])
        backup_window.transient(self.root)
        
        main_frame = tk.Frame(backup_window, bg=COLORS['white'], padx=20, pady=20)
        main_frame.pack(fill='both', expand=True)
        
        tk.Label(main_frame, text="Backup & Restore", font=("Arial", 16, "bold"), bg=COLORS['white']).pack(pady=(0, 20))
        
        # Manual backup button
        backup_btn = tk.Button(
            main_frame,
            text="Create Backup Now",
            font=("Arial", 12, "bold"),
            bg=COLORS['success'],
            fg=COLORS['white'],
            relief='flat',
            cursor='hand2',
            command=self.create_manual_backup,
            pady=10
        )
        backup_btn.pack(fill='x', pady=10)
        
        # Backups list
        tk.Label(main_frame, text="Available Backups:", font=("Arial", 12), bg=COLORS['white']).pack(anchor='w', pady=(20, 10))
        
        list_frame = tk.Frame(main_frame, bg=COLORS['white'])
        list_frame.pack(fill='both', expand=True)
        
        scrollbar = ttk.Scrollbar(list_frame)
        scrollbar.pack(side='right', fill='y')
        
        backup_tree = ttk.Treeview(
            list_frame,
            columns=('Filename', 'Date', 'Size'),
            show='headings',
            yscrollcommand=scrollbar.set
        )
        scrollbar.config(command=backup_tree.yview)
        
        backup_tree.heading('Filename', text='Filename')
        backup_tree.heading('Date', text='Date')
        backup_tree.heading('Size', text='Size (KB)')
        
        backup_tree.pack(side='left', fill='both', expand=True)
        remember_columns(backup_tree, 'admin_backups')
        
        # Load backups
        backups = self.backup_manager.list_backups()
        for backup in backups:
            backup_tree.insert('', 'end', values=(
                backup['filename'],
                backup['date'],
                f"{backup['size'] / 1024:.2f}"
            ))
        
        # Restore button
        def restore_backup():
            selected = backup_tree.selection()
            if not selected:
                messagebox.showerror("Error", "Please select a backup to restore")
                return
            
            confirm = messagebox.askyesno("Confirm Restore", "This will overwrite current data. Continue?")
            if confirm:
                idx = backup_tree.index(selected[0])
                backup_path = backups[idx]['path']
                success, message = self.backup_manager.restore_backup(backup_path)
                if success:
                    messagebox.showinfo("Success", "Backup restored successfully")
                    self.load_inventory()
                else:
                    messagebox.showerror("Error", f"Restore failed: {message}")
        
        restore_btn = tk.Button(
            main_frame,
            text="Restore Selected Backup",
            font=("Arial", 11),
            bg=COLORS['warning'],
            fg=COLORS['white'],
            relief='flat',
            cursor='hand2',
            command=restore_backup,
            pady=8
        )
        restore_btn.pack(fill='x', pady=10)
    
    def create_manual_backup(self):
        """Create manual backup"""
        success, result = self.backup_manager.create_backup()
        if success:
            messagebox.showinfo("Success", f"Backup created successfully:\n{os.path.basename(result)}")
            self.log_activity("Backup", "Manual backup created")
        else:
            messagebox.showerror("Error", f"Backup failed:\n{result}")
    
    def modify_invoice_item(self, action):
        """Modify item in invoice (add quantity, reduce, or remove)"""
        selected = self.invoice_tree.selection()
        if not selected:
            messagebox.showerror("Error", "Please select an item")
            return
        
        idx = self.invoice_tree.index(selected[0])
        item_data = self.current_invoice_items[idx]
        
        if action == 'remove':
            self.current_invoice_items.pop(idx)
            self.update_invoice_display()
        
        elif action == 'add':
            qty = simpledialog.askinteger("Add Quantity", f"Add how many units of '{item_data['item_name']}'?", minvalue=1)
            if qty:
                # Check inventory
                self.db_manager.connect()
                self.db_manager.cursor.execute("SELECT quantity FROM items WHERE id = %s", (item_data['item_id'],))
                available = self.db_manager.cursor.fetchone()['quantity']
                self.db_manager.close()
                
                if item_data['quantity'] + qty > available:
                    messagebox.showerror("Error", f"Only {available} units available in inventory")
                    return
                
                item_data['quantity'] += qty
                item_data['total_price'] = item_data['quantity'] * item_data['unit_price']
                self.update_invoice_display()
        
        elif action == 'reduce':
            new_qty = simpledialog.askinteger("Reduce To", f"Reduce '{item_data['item_name']}' to how many units%s\nCurrent: {item_data['quantity']}", minvalue=0, maxvalue=item_data['quantity'])
            if new_qty is not None:
                if new_qty == 0:
                    self.current_invoice_items.pop(idx)
                else:
                    item_data['quantity'] = new_qty
                    item_data['total_price'] = item_data['quantity'] * item_data['unit_price']
                self.update_invoice_display()
    
    def update_invoice_display(self):
        """Update invoice display"""
        self.invoice_tree.delete(*self.invoice_tree.get_children())
        
        subtotal = 0
        for item in self.current_invoice_items:
            self.invoice_tree.insert('', 'end', values=(
                item['item_name'][:20],
                item['quantity'],
                f"{CURRENCY_SYMBOL}{item['unit_price']:,.2f}",
                f"{CURRENCY_SYMBOL}{item['total_price']:,.2f}"
            ))
            subtotal += item['total_price']
        
        self.subtotal_label.config(text=f"Subtotal: {CURRENCY_SYMBOL}{subtotal:,.2f}")
        self.total_label.config(text=f"Total: {CURRENCY_SYMBOL}{subtotal:,.2f}")
    
    def checkout(self):
        """Process checkout"""
        if not self.current_invoice_items:
            messagebox.showerror("Error", "No items in invoice")
            return
        
        # Calculate total - no payment dialog, assume exact amount paid
        subtotal = sum(item['total_price'] for item in self.current_invoice_items)
        grand_total = subtotal
        payment = grand_total  # Exact amount
        change = 0  # No change
        
        # Generate invoice ID
        invoice_id = f"INV{datetime.now().strftime('%Y%m%d%H%M%S')}{uuid.uuid4().hex[:4].upper()}"
        
        # Save to database (one safe transaction, see utils/sales.py)
        try:
            sale_id, cashier_name = save_sale(
                self.db_manager, invoice_id,
                self.current_customer['id'] if self.current_customer else None,
                self.current_user['id'], self.current_invoice_items,
                subtotal, grand_total, payment, change)
            
            # Log activity
            self.log_activity("Sale", f"Invoice: {invoice_id}, Total: {CURRENCY_SYMBOL}{grand_total:,.2f}")
            
            # Prepare receipt data
            sale_data = {
                'invoice_id': invoice_id,
                'sale_date': datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                'cashier_name': cashier_name,
                'subtotal': subtotal,
                'discount': 0,
                'grand_total': grand_total,
                'amount_paid': payment,
                'change_given': change
            }
            
            # Generate and print receipt
            receipt_path = self.receipt_printer.generate_receipt(sale_data, self.current_invoice_items, self.current_customer)
            self.receipt_printer.print_receipt(receipt_path)
            
            # Show success message
            messagebox.showinfo("Success", f"Sale completed!\nInvoice: {invoice_id}\nTotal: {CURRENCY_SYMBOL}{grand_total:,.2f}")
            
            # Clear invoice
            self.current_invoice_items = []
            self.current_customer = None
            self.invoice_customer_label.config(text="Customer: None")
            self.update_invoice_display()
            
            # Reload inventory (with fresh connection)
            self.load_inventory()
            
        except SaleError as e:
            messagebox.showerror("Sale not saved", str(e))
            self.load_inventory()
        except Exception as e:
            try:
                self.db_manager.close()
            except Exception:
                pass
            messagebox.showerror("Error", f"Checkout failed: {str(e)}")
    
    def log_activity(self, action, details=""):
        """Log admin activity"""
        self.db_manager.connect()
        self.db_manager.cursor.execute(
            "INSERT INTO activity_log (user_id, username, action, details) VALUES (%s, %s, %s, %s)",
            (self.current_user['id'], self.current_user['username'], action, details)
        )
        self.db_manager.conn.commit()
        self.db_manager.close()
    
    def logout(self):
        """Logout and return to login"""
        self.log_activity("Logout")
        self.root.destroy()
        self.login_root.deiconify()
    
    def on_closing(self):
        """Handle window close"""
        if messagebox.askokcancel("Quit", "Are you sure you want to logout?"):
            self.logout()

