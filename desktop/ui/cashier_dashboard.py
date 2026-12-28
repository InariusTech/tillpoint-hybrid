"""
Cashier Dashboard for TillPoint
"""

import tkinter as tk
from tkinter import ttk, messagebox, simpledialog
from datetime import datetime, timedelta
import os
import uuid
from config import COLORS, CURRENCY_SYMBOL, LOW_STOCK_THRESHOLD
from utils.receipt_printer import ReceiptPrinter
from utils.code_generator import generate_customer_code, get_all_customer_codes
from utils.item_search import ItemSearchBox, resolve_item, search_items
from utils.sales import save_sale, SaleError
from utils.item_fields import is_low
from utils import held as held_sales
from utils.payments import describe as describe_payments
from ui.payment_dialog import PaymentDialog
from ui.held_dialog import HeldDialog
from ui.cash_up_dialog import CashUpDialog
from ui.return_dialog import ReturnDialog
from utils.table_prefs import remember_columns

class CashierDashboard:
    def __init__(self, root, db_manager, current_user, login_root):
        self.root = root
        self.db_manager = db_manager
        self.current_user = current_user
        self.login_root = login_root
        self.receipt_printer = ReceiptPrinter()
        
        # Current invoice items and customer
        self.current_invoice_items = []
        self.current_customer = None
        
        # UI state
        self.current_view = None
        self.last_receipt_path = None
        
        # Configure root window
        self.root.title(f"TillPoint - Cashier - {current_user['username']}")
        self.root.geometry("1400x800")
        self.root.configure(bg=COLORS['background'])
        
        # Handle window close
        self.root.protocol("WM_DELETE_WINDOW", self.on_closing)
        
        # Create UI
        self.create_cashier_ui()

        # Shortcuts: F2 pay without printing, F3 reprint, F4 hold, F5 pay and print
        for key, action in (('<F2>', lambda: self.checkout(print_receipt=False)), ('<F3>', self.reprint_last_receipt),
                            ('<F4>', self.hold_current_sale), ('<F5>', self.checkout)):
            self.root.bind(key, lambda e, a=action: self._shortcut(a))
    
    def create_cashier_ui(self):
        """Create the cashier dashboard UI"""
        # Create menu column (left sidebar)
        self.create_menu_column()
        
        # Create main content area (will be empty initially, populated by menu buttons)
        self.main_content_frame = tk.Frame(self.root, bg=COLORS['background'])
        self.main_content_frame.pack(side='left', fill='both', expand=True)
    
    def create_menu_column(self):
        """Create the cashier menu column"""
        menu_frame = tk.Frame(self.root, bg=COLORS['sidebar'], width=250)
        menu_frame.pack(side='left', fill='y')
        menu_frame.pack_propagate(False)
        
        # Header
        header = tk.Label(
            menu_frame,
            text="CASHIER MENU",
            font=("Arial", 16, "bold"),
            bg=COLORS['sidebar'],
            fg=COLORS['white'],
            pady=20
        )
        header.pack(fill='x')
        
        # Sale button
        sale_btn = tk.Button(
            menu_frame,
            text="Sale",
            font=("Arial", 12),
            bg=COLORS['secondary'],
            fg=COLORS['white'],
            relief='flat',
            cursor='hand2',
            command=self.show_sale_view,
            anchor='w',
            padx=20,
            pady=12
        )
        sale_btn.pack(fill='x', padx=10, pady=5)
        
        # Inventory button
        inventory_btn = tk.Button(
            menu_frame,
            text="Inventory",
            font=("Arial", 12),
            bg=COLORS['secondary'],
            fg=COLORS['white'],
            relief='flat',
            cursor='hand2',
            command=self.show_inventory_view,
            anchor='w',
            padx=20,
            pady=12
        )
        inventory_btn.pack(fill='x', padx=10, pady=5)
        
        # Sales Report button (daily only)
        report_btn = tk.Button(
            menu_frame,
            text="Daily Report",
            font=("Arial", 12),
            bg=COLORS['secondary'],
            fg=COLORS['white'],
            relief='flat',
            cursor='hand2',
            command=self.show_daily_report,
            anchor='w',
            padx=20,
            pady=12
        )
        report_btn.pack(fill='x', padx=10, pady=5)
        
        # Cash Up button
        cash_up_btn = tk.Button(
            menu_frame,
            text="Cash Up",
            font=("Arial", 12),
            bg=COLORS['secondary'],
            fg=COLORS['white'],
            relief='flat',
            cursor='hand2',
            command=self.open_cash_up,
            anchor='w',
            padx=20,
            pady=12
        )
        cash_up_btn.pack(fill='x', padx=10, pady=5)

        # Returns button
        returns_btn = tk.Button(
            menu_frame,
            text="Returns / Refund",
            font=("Arial", 12),
            bg=COLORS['secondary'],
            fg=COLORS['white'],
            relief='flat',
            cursor='hand2',
            command=self.open_returns,
            anchor='w',
            padx=20,
            pady=12
        )
        returns_btn.pack(fill='x', padx=10, pady=5)

        # Reprint button
        reprint_btn = tk.Button(
            menu_frame,
            text="Reprint Last Receipt (F3)",
            font=("Arial", 12),
            bg=COLORS['secondary'],
            fg=COLORS['white'],
            relief='flat',
            cursor='hand2',
            command=self.reprint_last_receipt,
            anchor='w',
            padx=20,
            pady=12
        )
        reprint_btn.pack(fill='x', padx=10, pady=5)

        # Change Password button
        change_pw_btn = tk.Button(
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
        change_pw_btn.pack(fill='x', padx=10, pady=5)
        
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
    
    def clear_main_content(self):
        """Clear main content area"""
        for widget in self.main_content_frame.winfo_children():
            widget.destroy()
    
    def show_sale_view(self):
        """Show the sale interface with inventory search, customer database, and invoice"""
        self.current_view = 'sale'
        self.clear_main_content()
        
        # Create four-column layout
        # Column 1: Inventory search (narrow)
        inventory_col = tk.Frame(self.main_content_frame, bg=COLORS['white'], width=250)
        inventory_col.pack(side='left', fill='both', padx=5, pady=10)
        inventory_col.pack_propagate(False)
        
        self.create_inventory_search_column(inventory_col)
        
        # Column 2: Customer database registration
        customer_col = tk.Frame(self.main_content_frame, bg=COLORS['white'], width=300)
        customer_col.pack(side='left', fill='both', padx=5, pady=10)
        customer_col.pack_propagate(False)
        
        self.create_customer_column(customer_col)
        
        # Column 3: Sale/Invoice column
        invoice_col = tk.Frame(self.main_content_frame, bg=COLORS['white'])
        invoice_col.pack(side='left', fill='both', expand=True, padx=5, pady=10)
        
        self.create_sale_invoice_column(invoice_col)
    
    def create_inventory_search_column(self, parent):
        """Create low stock items column (removed inventory search)"""
        # Title header
        tk.Label(
            parent,
            text="LOW STOCK ITEMS",
            font=("Arial", 14, "bold"),
            bg='#ffcccc',
            fg=COLORS['danger'],
            pady=15
        ).pack(fill='x')
        
        # Low stock table, fills the full width of the column (no border, no padding)
        low_stock_frame = tk.Frame(parent, bg='#ffcccc', bd=0, highlightthickness=0)
        low_stock_frame.pack(fill='both', expand=True)

        style = ttk.Style()
        style.configure('LowStock.Treeview', background='#ffcccc', fieldbackground='#ffcccc',
                        foreground=COLORS['danger'], font=("Arial", 11, "bold"), borderwidth=0, rowheight=26)
        style.configure('LowStock.Treeview.Heading', font=("Arial", 10, "bold"))
        style.layout('LowStock.Treeview', [('Treeview.treearea', {'sticky': 'nswe'})])

        scrollbar = ttk.Scrollbar(low_stock_frame)
        scrollbar.pack(side='right', fill='y')

        self.low_stock_tree = ttk.Treeview(
            low_stock_frame,
            columns=('Item', 'Left'),
            show='headings',
            style='LowStock.Treeview',
            yscrollcommand=scrollbar.set,
            selectmode='none'
        )
        self.low_stock_tree.heading('Item', text='Item')
        self.low_stock_tree.heading('Left', text='Left')
        self.low_stock_tree.column('Item', width=180, minwidth=80, stretch=True)
        self.low_stock_tree.column('Left', width=60, minwidth=40, anchor='center', stretch=False)
        self.low_stock_tree.pack(side='left', fill='both', expand=True)
        scrollbar.config(command=self.low_stock_tree.yview)
        remember_columns(self.low_stock_tree, 'cashier_low_stock', min_width=40)

        # Load low stock items
        self.load_low_stock_items()
    
    def create_customer_column(self, parent):
        """Create customer registration/search column"""
        tk.Label(
            parent,
            text="CUSTOMER DATABASE",
            font=("Arial", 12, "bold"),
            bg=COLORS['white'],
            fg=COLORS['primary']
        ).pack(pady=(10, 20))
        
        # Customer search
        search_frame = tk.Frame(parent, bg=COLORS['white'])
        search_frame.pack(fill='x', padx=15, pady=(0, 20))
        
        tk.Label(search_frame, text="Search Customer:", bg=COLORS['white'], font=("Arial", 10)).pack(anchor='w', pady=(0, 5))
        
        self.customer_search_var = tk.StringVar()
        
        customer_search_entry = tk.Entry(
            search_frame,
            textvariable=self.customer_search_var,
            font=("Arial", 10),
            relief='solid',
            borderwidth=1
        )
        customer_search_entry.pack(fill='x', ipady=4)
        customer_search_entry.insert(0, "code or name or phone")
        customer_search_entry.config(fg='gray')
        
        def on_focus_in(event):
            if customer_search_entry.get() == "code or name or phone":
                customer_search_entry.delete(0, 'end')
                customer_search_entry.config(fg='black')
        
        def on_focus_out(event):
            if customer_search_entry.get() == "":
                customer_search_entry.insert(0, "code or name or phone")
                customer_search_entry.config(fg='gray')
        
        customer_search_entry.bind('<FocusIn>', on_focus_in)
        customer_search_entry.bind('<FocusOut>', on_focus_out)
        
        search_btn = tk.Button(
            search_frame,
            text="Search",
            font=("Arial", 9),
            bg=COLORS['accent'],
            fg=COLORS['white'],
            relief='flat',
            cursor='hand2',
            command=self.search_customer
        )
        search_btn.pack(fill='x', pady=(5, 0))
        
        # Registration form
        tk.Label(parent, text="Register New Customer:", bg=COLORS['white'], font=("Arial", 10, "bold")).pack(anchor='w', padx=15, pady=(10, 10))
        
        form_frame = tk.Frame(parent, bg=COLORS['white'])
        form_frame.pack(fill='x', padx=15)
        
        # Name
        tk.Label(form_frame, text="Name*:", bg=COLORS['white'], font=("Arial", 9)).pack(anchor='w')
        self.customer_name_entry = tk.Entry(form_frame, font=("Arial", 9), relief='solid', borderwidth=1)
        self.customer_name_entry.pack(fill='x', ipady=3, pady=(0, 8))
        
        # Address
        tk.Label(form_frame, text="Address:", bg=COLORS['white'], font=("Arial", 9)).pack(anchor='w')
        self.customer_address_entry = tk.Entry(form_frame, font=("Arial", 9), relief='solid', borderwidth=1)
        self.customer_address_entry.pack(fill='x', ipady=3, pady=(0, 8))
        
        # Phone
        tk.Label(form_frame, text="Phone*:", bg=COLORS['white'], font=("Arial", 9)).pack(anchor='w')
        self.customer_phone_entry = tk.Entry(form_frame, font=("Arial", 9), relief='solid', borderwidth=1)
        self.customer_phone_entry.pack(fill='x', ipady=3, pady=(0, 8))
        
        # Sex
        tk.Label(form_frame, text="Sex:", bg=COLORS['white'], font=("Arial", 9)).pack(anchor='w')
        self.customer_sex_var = tk.StringVar(value="Male")
        sex_frame = tk.Frame(form_frame, bg=COLORS['white'])
        sex_frame.pack(fill='x', pady=(0, 8))
        tk.Radiobutton(sex_frame, text="Male", variable=self.customer_sex_var, value="Male", bg=COLORS['white'], font=("Arial", 8)).pack(side='left', padx=5)
        tk.Radiobutton(sex_frame, text="Female", variable=self.customer_sex_var, value="Female", bg=COLORS['white'], font=("Arial", 8)).pack(side='left')
        
        # Auto-generated code display
        tk.Label(form_frame, text="Code (auto-generated):", bg=COLORS['white'], font=("Arial", 9)).pack(anchor='w')
        self.customer_code_label = tk.Label(form_frame, text="---", bg='#f0f0f0', font=("Arial", 10, "bold"), relief='solid', borderwidth=1)
        self.customer_code_label.pack(fill='x', ipady=4, pady=(0, 8))
        
        # Register button
        register_btn = tk.Button(
            form_frame,
            text="Register Customer",
            font=("Arial", 10, "bold"),
            bg=COLORS['success'],
            fg=COLORS['white'],
            relief='flat',
            cursor='hand2',
            command=self.register_customer,
            pady=8
        )
        register_btn.pack(fill='x', pady=(10, 0))
    
    def create_sale_invoice_column(self, parent):
        """Create the sale/invoice column"""
        # Header
        header_frame = tk.Frame(parent, bg=COLORS['white'])
        header_frame.pack(fill='x', pady=(10, 10))
        
        tk.Label(
            header_frame,
            text="INVOICE",
            font=("Arial", 14, "bold"),
            bg=COLORS['white'],
            fg=COLORS['primary']
        ).pack(side='left')
        
        # Current customer display
        self.current_customer_label = tk.Label(
            header_frame,
            text="Customer: None",
            font=("Arial", 10),
            bg=COLORS['white'],
            fg=COLORS['text_dark']
        )
        self.current_customer_label.pack(side='right')
        
        # Scan/Type item section
        scan_frame = tk.Frame(parent, bg=COLORS['white'])
        scan_frame.pack(fill='x', padx=10, pady=10)
        
        tk.Label(scan_frame, text="Scan/Type Item Name:", bg=COLORS['white'], font=("Arial", 10)).pack(side='left', padx=(0, 10))
        
        self.scan_item_var = tk.StringVar()
        
        self.scan_item_entry = tk.Entry(
            scan_frame,
            textvariable=self.scan_item_var,
            font=("Arial", 11),
            relief='solid',
            borderwidth=1
        )
        self.scan_item_entry.pack(side='left', fill='x', expand=True, ipady=6)
        
        # Item suggestion dropdown - create frame for it right after scan_frame
        suggestions_container = tk.Frame(parent, bg=COLORS['white'])
        suggestions_container.pack(fill='x', padx=10, pady=(0, 5))
        
        self.cashier_suggestions_listbox = tk.Listbox(
            suggestions_container,
            height=4,
            font=("Arial", 9),
            relief='solid',
            borderwidth=1
        )
        # Live search, arrow keys, Enter, mouse and barcode scanning (see utils/item_search.py)
        self.item_search = ItemSearchBox(
            self.db_manager, self.scan_item_entry, self.cashier_suggestions_listbox,
            show=lambda: self.cashier_suggestions_listbox.pack(fill='both', expand=True),
            hide=self.cashier_suggestions_listbox.pack_forget,
            on_select=self.select_cashier_suggestion,
            on_submit=self.add_scanned_item,
            currency=CURRENCY_SYMBOL
        )
        
        # Quantity input
        qty_frame = tk.Frame(parent, bg=COLORS['white'])
        qty_frame.pack(fill='x', padx=10, pady=10)
        
        tk.Label(qty_frame, text="Quantity:", bg=COLORS['white'], font=("Arial", 10)).pack(side='left', padx=(0, 10))
        
        self.quantity_var = tk.StringVar(value="0")
        self.quantity_entry = tk.Entry(
            qty_frame,
            textvariable=self.quantity_var,
            font=("Arial", 11),
            relief='solid',
            borderwidth=1,
            width=10,
            fg='gray'  # Start with gray color
        )
        self.quantity_entry.pack(side='left', ipady=6)
        self.quantity_entry.bind('<Return>', self.add_scanned_item)
        
        def on_qty_focus_in(event):
            if self.quantity_var.get() == "0":
                self.quantity_var.set("")
                self.quantity_entry.config(fg='black')
        
        def on_qty_focus_out(event):
            if self.quantity_var.get() == "":
                self.quantity_var.set("0")
                self.quantity_entry.config(fg='gray')
        
        self.quantity_entry.bind('<FocusIn>', on_qty_focus_in)
        self.quantity_entry.bind('<FocusOut>', on_qty_focus_out)
        
        # Add Item button
        add_item_btn = tk.Button(
            qty_frame,
            text="Add Item",
            font=("Arial", 10, "bold"),
            bg=COLORS['success'],
            fg=COLORS['white'],
            relief='flat',
            cursor='hand2',
            command=self.add_scanned_item,
            padx=20,
            pady=4
        )
        add_item_btn.pack(side='left', padx=10)
        
        # Invoice items table
        items_frame = tk.Frame(parent, bg=COLORS['white'])
        items_frame.pack(fill='both', expand=True, padx=10, pady=10)
        
        tk.Label(items_frame, text="Items:", bg=COLORS['white'], font=("Arial", 10, "bold")).pack(anchor='w', pady=(0, 5))
        
        table_container = tk.Frame(items_frame, bg=COLORS['white'])
        table_container.pack(fill='both', expand=True)
        
        y_scroll = ttk.Scrollbar(table_container, orient='vertical')
        
        self.invoice_tree = ttk.Treeview(
            table_container,
            columns=('Item', 'Qty', 'Price', 'Total'),
            show='headings',
            yscrollcommand=y_scroll.set
        )
        
        y_scroll.config(command=self.invoice_tree.yview)
        
        self.invoice_tree.heading('Item', text='Item')
        self.invoice_tree.heading('Qty', text='Qty')
        self.invoice_tree.heading('Price', text=f'Price ({CURRENCY_SYMBOL})')
        self.invoice_tree.heading('Total', text=f'Total ({CURRENCY_SYMBOL})')
        
        self.invoice_tree.column('Item', width=250)
        self.invoice_tree.column('Qty', width=70)
        self.invoice_tree.column('Price', width=100)
        self.invoice_tree.column('Total', width=100)
        
        self.invoice_tree.pack(side='left', fill='both', expand=True)
        y_scroll.pack(side='right', fill='y')
        remember_columns(self.invoice_tree, 'cashier_invoice')
        
        # Modify buttons
        modify_frame = tk.Frame(parent, bg=COLORS['white'])
        modify_frame.pack(fill='x', padx=10, pady=10)
        
        add_btn = tk.Button(
            modify_frame,
            text="Add Qty",
            font=("Arial", 9),
            bg=COLORS['success'],
            fg=COLORS['white'],
            relief='flat',
            cursor='hand2',
            command=lambda: self.modify_invoice_item('add')
        )
        add_btn.pack(side='left', padx=2, expand=True, fill='x')
        
        reduce_btn = tk.Button(
            modify_frame,
            text="Reduce To",
            font=("Arial", 9),
            bg=COLORS['warning'],
            fg=COLORS['white'],
            relief='flat',
            cursor='hand2',
            command=lambda: self.modify_invoice_item('reduce')
        )
        reduce_btn.pack(side='left', padx=2, expand=True, fill='x')
        
        remove_btn = tk.Button(
            modify_frame,
            text="Remove",
            font=("Arial", 9),
            bg=COLORS['danger'],
            fg=COLORS['white'],
            relief='flat',
            cursor='hand2',
            command=lambda: self.modify_invoice_item('remove')
        )
        remove_btn.pack(side='left', padx=2, expand=True, fill='x')
        
        # Totals
        totals_frame = tk.Frame(parent, bg=COLORS['white'])
        totals_frame.pack(fill='x', padx=10, pady=10)
        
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
            text=f"TOTAL: {CURRENCY_SYMBOL}0.00",
            font=("Arial", 14, "bold"),
            bg=COLORS['white'],
            fg=COLORS['primary'],
            anchor='e'
        )
        self.total_label.pack(fill='x')
        
        # Hold and recall
        hold_frame = tk.Frame(parent, bg=COLORS['white'])
        hold_frame.pack(fill='x', padx=10, pady=(0, 6))
        tk.Button(hold_frame, text="Hold sale (F4)", font=("Arial", 10), bg=COLORS['warning'], fg=COLORS['white'],
                  relief='flat', cursor='hand2', command=self.hold_current_sale, pady=6
                  ).pack(side='left', expand=True, fill='x', padx=(0, 3))
        self.recall_btn = tk.Button(hold_frame, text="Held sales (0)", font=("Arial", 10), bg=COLORS['secondary'],
                                    fg=COLORS['white'], relief='flat', cursor='hand2',
                                    command=self.open_held_sales, pady=6)
        self.recall_btn.pack(side='left', expand=True, fill='x', padx=(3, 0))
        self.refresh_held_count()

        # Checkout button
        checkout_btn = tk.Button(
            parent,
            text="PAY / PRINT RECEIPT (F5)",
            font=("Arial", 13, "bold"),
            bg=COLORS['accent'],
            fg=COLORS['white'],
            relief='flat',
            cursor='hand2',
            command=self.checkout,
            pady=15
        )
        checkout_btn.pack(fill='x', padx=10, pady=(0, 10))
    
    def load_low_stock_items(self):
        """Load and display low stock items"""
        self.low_stock_tree.delete(*self.low_stock_tree.get_children())

        self.db_manager.connect()
        self.db_manager.cursor.execute(
            "SELECT item_name, quantity FROM items WHERE quantity < COALESCE(reorder_level + 1, %s) ORDER BY quantity",
            (LOW_STOCK_THRESHOLD,)
        )
        items = self.db_manager.cursor.fetchall()
        self.db_manager.close()

        for item in items:
            self.low_stock_tree.insert('', 'end', values=(item['item_name'], item['quantity']))

    def select_cashier_suggestion(self, item):
        """An item was chosen from the suggestions: fill its name and move to Quantity"""
        self.scan_item_var.set(item['item_name'])
        self.quantity_entry.focus()
        self.quantity_entry.select_range(0, 'end')

    def add_scanned_item(self, event=None):
        """Add the item from the scan/type box. Works for barcodes and names."""
        text = self.scan_item_var.get().strip()
        if not text:
            return 'break'

        item = resolve_item(self.db_manager, text)
        if not item:
            messagebox.showerror("Error", "Item not found")
            self.scan_item_entry.focus()
            return 'break'

        # Get quantity - handle "0" or empty as 1
        try:
            qty_str = self.quantity_var.get().strip()
            qty = 1 if qty_str in ("", "0") else int(qty_str)
            if qty <= 0:
                qty = 1
        except ValueError:
            qty = 1

        self.add_item_to_invoice(item, qty)

        # Hide dropdown and get ready for the next item
        self.item_search.hide()
        self.scan_item_var.set("")
        self.quantity_var.set("0")
        self.quantity_entry.config(fg='gray')
        self.scan_item_entry.focus()
        return 'break'

    def add_item_to_invoice(self, item, quantity):
        """Add item to current invoice"""
        if quantity > item['quantity']:
            messagebox.showerror("Error", f"Only {item['quantity']} units available")
            return
        
        # Check if item already in invoice
        for invoice_item in self.current_invoice_items:
            if invoice_item['item_id'] == item['id']:
                if invoice_item['quantity'] + quantity > item['quantity']:
                    messagebox.showerror("Error", f"Only {item['quantity']} units available")
                    return
                invoice_item['quantity'] += quantity
                invoice_item['total_price'] = invoice_item['quantity'] * invoice_item['unit_price']
                self.update_invoice_display()
                return
        
        # Add new item to invoice
        self.current_invoice_items.append({
            'item_id': item['id'],
            'item_name': item['item_name'],
            'quantity': quantity,
            'unit_price': item['selling_price'],
            'total_price': quantity * item['selling_price']
        })
        
        self.update_invoice_display()
    
    def update_invoice_display(self):
        """Update invoice display"""
        self.invoice_tree.delete(*self.invoice_tree.get_children())
        
        subtotal = 0
        for item in self.current_invoice_items:
            self.invoice_tree.insert('', 'end', values=(
                item['item_name'],
                item['quantity'],
                f"{item['unit_price']:,.2f}",
                f"{item['total_price']:,.2f}"
            ))
            subtotal += item['total_price']
        
        self.subtotal_label.config(text=f"Subtotal: {CURRENCY_SYMBOL}{subtotal:,.2f}")
        self.total_label.config(text=f"TOTAL: {CURRENCY_SYMBOL}{subtotal:,.2f}")
    
    def modify_invoice_item(self, action):
        """Modify item in invoice"""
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
                    messagebox.showerror("Error", f"Only {available} units available")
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
    
    def search_customer(self):
        """Search for customer"""
        search_term = self.customer_search_var.get().strip()
        
        if not search_term or search_term == "code or name or phone":
            messagebox.showerror("Error", "Please enter search term")
            return
        
        self.db_manager.connect()
        self.db_manager.cursor.execute("""
            SELECT * FROM customers 
            WHERE customer_code = %s OR LOWER(name) LIKE %s OR phone_number LIKE %s
            LIMIT 1
        """, (search_term, f"%{search_term.lower()}%", f"%{search_term}%"))
        
        customer = self.db_manager.cursor.fetchone()
        self.db_manager.close()
        
        if customer:
            self.current_customer = dict(customer)
            self.current_customer_label.config(text=f"Customer: {customer['name']} ({customer['customer_code']})")
            messagebox.showinfo("Customer Found", f"Customer: {customer['name']}\nCode: {customer['customer_code']}\nPhone: {customer['phone_number']}")
        else:
            messagebox.showerror("Not Found", "Customer not found")
    
    def register_customer(self):
        """Register a new customer"""
        name = self.customer_name_entry.get().strip()
        address = self.customer_address_entry.get().strip()
        phone = self.customer_phone_entry.get().strip()
        sex = self.customer_sex_var.get()
        
        if not name or not phone:
            messagebox.showerror("Error", "Name and phone are required")
            return
        
        # Generate unique code
        existing_codes = get_all_customer_codes(self.db_manager)
        customer_code = generate_customer_code(existing_codes)
        
        try:
            self.db_manager.connect()
            self.db_manager.cursor.execute("""
                INSERT INTO customers (customer_code, name, address, phone_number, sex)
                VALUES (%s, %s, %s, %s, %s)
            """, (customer_code, name, address, phone, sex))
            
            customer_id = self.db_manager.cursor.lastrowid
            self.db_manager.conn.commit()
            self.db_manager.close()
            
            # Set as current customer
            self.current_customer = {
                'id': customer_id,
                'customer_code': customer_code,
                'name': name,
                'phone_number': phone
            }
            
            # Update display
            self.customer_code_label.config(text=customer_code)
            self.current_customer_label.config(text=f"Customer: {name} ({customer_code})")
            
            # Log activity
            self.log_activity("Customer Registration", f"{name} - {customer_code}")
            
            messagebox.showinfo("Success", f"Customer registered!\nCode: {customer_code}")
            
            # Clear form
            self.customer_name_entry.delete(0, 'end')
            self.customer_address_entry.delete(0, 'end')
            self.customer_phone_entry.delete(0, 'end')
            self.customer_code_label.config(text="---")
            
        except Exception as e:
            self.db_manager.close()
            messagebox.showerror("Error", f"Registration failed: {str(e)}")
    
    def _shortcut(self, action):
        """Run a function key action, but only while the sale screen is on."""
        tree = getattr(self, 'invoice_tree', None)
        try:
            on_sale_screen = tree is not None and tree.winfo_exists() and tree.winfo_ismapped()
        except tk.TclError:
            on_sale_screen = False
        if on_sale_screen and not self._dialog_open():
            action()

    def _dialog_open(self):
        return any(isinstance(w, tk.Toplevel) for w in self.root.winfo_children())

    def checkout(self, print_receipt=True):
        """Take payment (cash, POS, transfer), save the sale and print the receipt"""
        if not self.current_invoice_items:
            messagebox.showerror("Error", "No items in invoice")
            return

        subtotal = sum(item['total_price'] for item in self.current_invoice_items)
        grand_total = subtotal

        dialog = PaymentDialog(self.root, grand_total, print_receipt)
        if dialog.result is None:
            return
        plan = dialog.result
        payment, change = plan['tendered'], plan['change']

        # Generate invoice ID
        invoice_id = f"INV{datetime.now().strftime('%Y%m%d%H%M%S')}{uuid.uuid4().hex[:4].upper()}"

        try:
            sale_id, cashier_name = save_sale(
                self.db_manager, invoice_id,
                self.current_customer['id'] if self.current_customer else None,
                self.current_user['id'], self.current_invoice_items,
                subtotal, grand_total, payment, change, plan['payments'])

            # Log activity
            self.log_activity("Sale", f"Invoice: {invoice_id}, Total: {CURRENCY_SYMBOL}{grand_total:,.2f}, "
                                      f"Paid: {describe_payments(plan['payments'])}")

            # Prepare receipt data
            sale_data = {
                'invoice_id': invoice_id,
                'sale_date': datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                'cashier_name': cashier_name,
                'subtotal': subtotal,
                'discount': 0,
                'grand_total': grand_total,
                'amount_paid': payment,
                'change_given': change,
                'payments': plan['payments'],
            }

            # The sale is saved. A printer problem must never lose it.
            receipt_note = ""
            try:
                self.last_receipt_path = self.receipt_printer.generate_receipt(
                    sale_data, self.current_invoice_items, self.current_customer)
                if print_receipt:
                    self.receipt_printer.print_receipt(self.last_receipt_path)
            except Exception as e:
                receipt_note = f"\n\nThe receipt could not be printed: {e}\nUse Reprint Last Receipt (F3)."

            summary = f"Sale completed!\nInvoice: {invoice_id}\nTotal: {CURRENCY_SYMBOL}{grand_total:,.2f}"
            if change:
                summary += f"\nChange: {CURRENCY_SYMBOL}{change:,.2f}"
            messagebox.showinfo("Success", summary + receipt_note)

            # Clear invoice - automatically start next transaction
            self.current_invoice_items = []
            self.current_customer = None
            self.current_customer_label.config(text="Customer: None")
            self.update_invoice_display()

            # Reload low stock items (with fresh connection)
            self.load_low_stock_items()

        except SaleError as e:
            messagebox.showerror("Sale not saved", str(e))
            self.load_low_stock_items()
        except Exception as e:
            try:
                self.db_manager.close()
            except Exception:
                pass
            messagebox.showerror("Error", f"Checkout failed: {str(e)}")

    def reprint_last_receipt(self):
        if self.last_receipt_path and os.path.exists(self.last_receipt_path):
            try:
                self.receipt_printer.print_receipt(self.last_receipt_path)
            except Exception as e:
                messagebox.showerror("Print", f"Could not print: {e}")
        else:
            messagebox.showinfo("Reprint", "There is no receipt to reprint yet.")

    # ----- hold and recall -----
    def refresh_held_count(self):
        try:
            n = held_sales.count_held(self.db_manager, self.current_user['id'])
            self.recall_btn.config(text=f"Held sales ({n})")
        except Exception:
            pass

    def hold_current_sale(self):
        if not self.current_invoice_items:
            messagebox.showinfo("Hold sale", "There is nothing to hold.")
            return
        label = simpledialog.askstring("Hold sale", "Name for this sale (optional):", parent=self.root)
        if label is None:
            return
        try:
            held_sales.hold_sale(self.db_manager, self.current_user['id'], self.current_customer,
                                 self.current_invoice_items, label)
        except Exception as e:
            messagebox.showerror("Hold sale", f"Could not hold the sale: {e}")
            return
        self.log_activity("Sale held", f"{len(self.current_invoice_items)} lines")
        self.current_invoice_items = []
        self.current_customer = None
        self.current_customer_label.config(text="Customer: None")
        self.update_invoice_display()
        self.refresh_held_count()

    def open_held_sales(self):
        rows = held_sales.list_held(self.db_manager, self.current_user['id'])
        if not rows:
            messagebox.showinfo("Held sales", "No sales are on hold.")
            return
        dialog = HeldDialog(self.root, rows)
        if not dialog.action:
            return
        what, held_id = dialog.action
        if what == 'discard':
            if messagebox.askyesno("Throw away", "Throw this held sale away?"):
                held_sales.discard_held(self.db_manager, held_id, self.current_user['id'])
                self.log_activity("Held sale discarded")
            self.refresh_held_count()
            return
        if self.current_invoice_items and not messagebox.askyesno(
                "Bring back", "The current sale will be replaced. Continue?"):
            return
        try:
            customer, items, notes = held_sales.recall_held(self.db_manager, held_id, self.current_user['id'])
        except ValueError as e:
            messagebox.showerror("Held sales", str(e))
            self.refresh_held_count()
            return
        self.current_invoice_items = items
        self.current_customer = customer
        self.current_customer_label.config(
            text=f"Customer: {customer['name']}" if customer else "Customer: None")
        self.update_invoice_display()
        self.refresh_held_count()
        if notes:
            messagebox.showwarning("Check this sale", "\n".join(notes))

    # ----- returns -----
    def open_returns(self):
        def done(r):
            self.log_activity("Return", f"{r['invoice_id']} for {r['original']}: {CURRENCY_SYMBOL}{r['total']:,.2f} "
                                        f"back by {r['method']}, approved by {r['approver']}. Reason: {r['reason']}")
            messagebox.showinfo("Refund saved", f"Give the customer {CURRENCY_SYMBOL}{r['total']:,.2f} by {r['method']}.")
            self.load_low_stock_items()
        ReturnDialog(self.root, self.db_manager, self.current_user, done)

    # ----- cash up -----
    def open_cash_up(self):
        def done(result):
            self.log_activity("Cash up", f"Expected {result['expected']:,.2f}, counted {result['counted']:,.2f}, "
                                         f"difference {result['difference']:,.2f}")
            d = result['difference']
            text = "The till is correct." if abs(d) < 0.005 else (
                f"Short by {CURRENCY_SYMBOL}{-d:,.2f}." if d < 0 else f"Over by {CURRENCY_SYMBOL}{d:,.2f}.")
            messagebox.showinfo("Cash up saved", text)
        CashUpDialog(self.root, self.db_manager, self.current_user, done)

    def show_inventory_view(self):
        """Show inventory view"""
        self.current_view = 'inventory'
        self.clear_main_content()
        
        # Create inventory view
        inventory_frame = tk.Frame(self.main_content_frame, bg=COLORS['white'])
        inventory_frame.pack(fill='both', expand=True, padx=20, pady=20)
        
        # Header
        tk.Label(
            inventory_frame,
            text="INVENTORY",
            font=("Arial", 16, "bold"),
            bg=COLORS['white'],
            fg=COLORS['primary']
        ).pack(pady=(0, 20))
        
        # Search
        search_frame = tk.Frame(inventory_frame, bg=COLORS['white'])
        search_frame.pack(fill='x', pady=(0, 20))
        
        tk.Label(search_frame, text="Search:", bg=COLORS['white'], font=("Arial", 11)).pack(side='left', padx=(0, 10))
        
        inventory_search_var = tk.StringVar()
        inventory_search_var.trace_add('write', lambda *args: self.filter_inventory_view(inventory_tree, inventory_search_var.get()))
        
        tk.Entry(
            search_frame,
            textvariable=inventory_search_var,
            font=("Arial", 11),
            relief='solid',
            borderwidth=1
        ).pack(side='left', fill='x', expand=True, ipady=6)
        
        # Inventory table
        table_frame = tk.Frame(inventory_frame, bg=COLORS['white'])
        table_frame.pack(fill='both', expand=True)
        
        scrollbar = ttk.Scrollbar(table_frame)
        scrollbar.pack(side='right', fill='y')
        
        inventory_tree = ttk.Treeview(
            table_frame,
            columns=('Item Name', 'Price', 'Quantity'),
            show='headings',
            yscrollcommand=scrollbar.set
        )
        scrollbar.config(command=inventory_tree.yview)
        
        inventory_tree.heading('Item Name', text='Item Name')
        inventory_tree.heading('Price', text=f'Price ({CURRENCY_SYMBOL})')
        inventory_tree.heading('Quantity', text='Quantity')
        
        inventory_tree.column('Item Name', width=400)
        inventory_tree.column('Price', width=150)
        inventory_tree.column('Quantity', width=150)
        
        inventory_tree.pack(side='left', fill='both', expand=True)
        remember_columns(inventory_tree, 'cashier_inventory')
        
        # Tag for low stock
        inventory_tree.tag_configure('low_stock', background='#ffcccc')
        
        # Load inventory
        self.load_inventory_view(inventory_tree)
    
    def load_inventory_view(self, tree):
        """Load inventory into tree"""
        tree.delete(*tree.get_children())
        
        self.db_manager.connect()
        self.db_manager.cursor.execute("SELECT * FROM items ORDER BY item_name")
        items = self.db_manager.cursor.fetchall()
        self.db_manager.close()
        
        for item in items:
            values = (item['item_name'], f"{item['selling_price']:,.2f}", item['quantity'])
            if is_low(item, LOW_STOCK_THRESHOLD):
                tree.insert('', 'end', values=values, tags=('low_stock',))
            else:
                tree.insert('', 'end', values=values)
    
    def filter_inventory_view(self, tree, search_text):
        """Filter inventory view"""
        tree.delete(*tree.get_children())
        
        if not search_text:
            self.load_inventory_view(tree)
            return
        
        items = search_items(self.db_manager, search_text, limit=1000)
        
        for item in items:
            values = (item['item_name'], f"{item['selling_price']:,.2f}", item['quantity'])
            if is_low(item, LOW_STOCK_THRESHOLD):
                tree.insert('', 'end', values=values, tags=('low_stock',))
            else:
                tree.insert('', 'end', values=values)
    
    def change_password(self):
        """Allow cashier to change their password"""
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
    
    def show_daily_report(self):
        """Show daily sales report"""
        self.current_view = 'report'
        self.clear_main_content()
        
        report_frame = tk.Frame(self.main_content_frame, bg=COLORS['white'])
        report_frame.pack(fill='both', expand=True, padx=20, pady=20)
        
        # Header
        tk.Label(
            report_frame,
            text="DAILY SALES REPORT",
            font=("Arial", 16, "bold"),
            bg=COLORS['white'],
            fg=COLORS['primary']
        ).pack(pady=(0, 20))
        
        # View type selector
        view_frame = tk.Frame(report_frame, bg=COLORS['white'])
        view_frame.pack(fill='x', pady=(0, 20))
        
        tk.Label(view_frame, text="View:", bg=COLORS['white'], font=("Arial", 11)).pack(side='left', padx=(0, 10))
        
        view_var = tk.StringVar(value="all")
        tk.Radiobutton(view_frame, text="All Sales", variable=view_var, value="all", bg=COLORS['white'], command=lambda: self.generate_daily_report(report_tree, view_var.get(), summary_label)).pack(side='left', padx=5)
        tk.Radiobutton(view_frame, text="By Item", variable=view_var, value="by_item", bg=COLORS['white'], command=lambda: self.generate_daily_report(report_tree, view_var.get(), summary_label)).pack(side='left', padx=5)
        
        # Report table
        table_frame = tk.Frame(report_frame, bg=COLORS['white'])
        table_frame.pack(fill='both', expand=True)
        
        scrollbar = ttk.Scrollbar(table_frame)
        scrollbar.pack(side='right', fill='y')
        
        report_tree = ttk.Treeview(table_frame, yscrollcommand=scrollbar.set, show='headings')
        report_tree.pack(side='left', fill='both', expand=True)
        scrollbar.config(command=report_tree.yview)
        
        # Summary
        summary_label = tk.Label(report_frame, text="", font=("Arial", 12, "bold"), bg=COLORS['white'], fg=COLORS['primary'])
        summary_label.pack(pady=10)
        
        # Load initial report
        self.generate_daily_report(report_tree, "all", summary_label)
    
    def generate_daily_report(self, tree, view_type, summary_label):
        """Generate daily report"""
        tree.delete(*tree.get_children())
        
        # Today's date range
        today = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)
        tomorrow = today + timedelta(days=1)
        
        self.db_manager.connect()
        
        if view_type == "all":
            tree['columns'] = ('Invoice ID', 'Time', 'Customer', 'Total')
            tree.heading('Invoice ID', text='Invoice ID')
            tree.heading('Time', text='Time')
            tree.heading('Customer', text='Customer')
            tree.heading('Total', text=f'Total ({CURRENCY_SYMBOL})')
            
            tree.column('Invoice ID', width=150)
            tree.column('Time', width=120)
            tree.column('Customer', width=200)
            tree.column('Total', width=120)
            
            self.db_manager.cursor.execute("""
                SELECT s.invoice_id, s.sale_date, c.name as customer_name, s.grand_total
                FROM sales s
                LEFT JOIN customers c ON s.customer_id = c.id
                WHERE s.cashier_id = %s AND s.sale_date BETWEEN %s AND %s
                ORDER BY s.sale_date DESC
            """, (self.current_user['id'], today, tomorrow))
            
            sales = self.db_manager.cursor.fetchall()
            total_sales = 0
            
            for sale in sales:
                customer = sale['customer_name'] or 'Walk-in'
                # Handle datetime conversion safely
                if isinstance(sale['sale_date'], str):
                    sale_time = datetime.fromisoformat(sale['sale_date'].replace('Z', '+00:00')).strftime("%H:%M:%S")
                else:
                    sale_time = sale['sale_date'].strftime("%H:%M:%S")
                tree.insert('', 'end', values=(
                    sale['invoice_id'],
                    sale_time,
                    customer,
                    f"{sale['grand_total']:,.2f}"
                ))
                total_sales += sale['grand_total']
            
            summary_label.config(text=f"Today's Total: {CURRENCY_SYMBOL}{total_sales:,.2f} | Transactions: {len(sales)}")
        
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
                WHERE s.cashier_id = %s AND s.sale_date BETWEEN %s AND %s
                GROUP BY si.item_name
                ORDER BY total_sales DESC
            """, (self.current_user['id'], today, tomorrow))
            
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
            
            summary_label.config(text=f"Today's Total: {CURRENCY_SYMBOL}{total_sales:,.2f} | Items Sold: {total_qty}")
        
        self.db_manager.close()
    
    def log_activity(self, action, details=""):
        """Log cashier activity"""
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


