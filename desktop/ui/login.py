"""
Login interface for TillPoint
"""

from utils.first_login import is_pending, set_first_password
import tkinter as tk
from tkinter import ttk, messagebox
from PIL import Image, ImageTk
import os
from config import STORE_NAME, STORE_ADDRESS, STORE_PHONE, STORE_LOGO_PATH, COMPANY_WATERMARK, COLORS
from utils.auth import verify_password, hash_password, needs_rehash
from database.db_manager import DatabaseManager

class LoginWindow:
    def __init__(self, root, db_manager):
        self.root = root
        self.db_manager = db_manager
        self.current_user = None
        
        # Configure root window
        self.root.title("TillPoint - Login")
        self.root.geometry("500x600")
        self.root.configure(bg=COLORS['background'])
        
        # Center window on screen
        self.center_window()
        
        # Create UI
        self.create_login_ui()
    
    def center_window(self):
        """Center window on screen"""
        self.root.update_idletasks()
        width = self.root.winfo_width()
        height = self.root.winfo_height()
        x = (self.root.winfo_screenwidth() // 2) - (width // 2)
        y = (self.root.winfo_screenheight() // 2) - (height // 2)
        self.root.geometry(f'{width}x{height}+{x}+{y}')
    
    def create_login_ui(self):
        """Create the login interface"""
        # Main container
        main_frame = tk.Frame(self.root, bg=COLORS['white'])
        main_frame.place(relx=0.5, rely=0.5, anchor='center', width=400, height=500)
        
        # Logo section
        logo_frame = tk.Frame(main_frame, bg=COLORS['white'])
        logo_frame.pack(pady=30)
        
        # Try to load logo, use placeholder if not available
        try:
            if os.path.exists(STORE_LOGO_PATH):
                logo_img = Image.open(STORE_LOGO_PATH)
                logo_img = logo_img.resize((100, 100), Image.Resampling.LANCZOS)
                self.logo_photo = ImageTk.PhotoImage(logo_img)
                logo_label = tk.Label(logo_frame, image=self.logo_photo, bg=COLORS['white'])
                logo_label.pack()
            else:
                # Placeholder logo
                logo_placeholder = tk.Label(
                    logo_frame, 
                    text="POS", 
                    font=("Arial", 48),
                    bg=COLORS['white']
                )
                logo_placeholder.pack()
        except:
            # Fallback placeholder
            logo_placeholder = tk.Label(
                logo_frame, 
                text="POS", 
                font=("Arial", 48),
                bg=COLORS['white']
            )
            logo_placeholder.pack()
        
        # Store name
        store_label = tk.Label(
            main_frame,
            text=STORE_NAME,
            font=("Arial", 20, "bold"),
            fg=COLORS['primary'],
            bg=COLORS['white']
        )
        store_label.pack(pady=10)
        
        # Store address and phone
        contact_label = tk.Label(
            main_frame,
            text=f"{STORE_ADDRESS}\nTel: {STORE_PHONE}",
            font=("Arial", 9),
            fg=COLORS['text_light'],
            bg=COLORS['white']
        )
        contact_label.pack(pady=(0, 20))
        
        # Login form
        form_frame = tk.Frame(main_frame, bg=COLORS['white'])
        form_frame.pack(pady=20, padx=40, fill='x')
        
        # Username
        username_label = tk.Label(
            form_frame,
            text="Username",
            font=("Arial", 12),
            fg=COLORS['text_dark'],
            bg=COLORS['white'],
            anchor='w'
        )
        username_label.pack(fill='x', pady=(10, 5))
        
        self.username_entry = tk.Entry(
            form_frame,
            font=("Arial", 12),
            relief='solid',
            borderwidth=1
        )
        self.username_entry.pack(fill='x', ipady=8)
        
        # Password
        password_label = tk.Label(
            form_frame,
            text="Password",
            font=("Arial", 12),
            fg=COLORS['text_dark'],
            bg=COLORS['white'],
            anchor='w'
        )
        password_label.pack(fill='x', pady=(20, 5))
        
        self.password_entry = tk.Entry(
            form_frame,
            font=("Arial", 12),
            show="●",
            relief='solid',
            borderwidth=1
        )
        self.password_entry.pack(fill='x', ipady=8)
        
        # Login button
        self.login_btn = tk.Button(
            form_frame,
            text="Login",
            font=("Arial", 14, "bold"),
            bg=COLORS['primary'],
            fg=COLORS['white'],
            relief='flat',
            cursor='hand2',
            command=self.handle_login
        )
        self.login_btn.pack(fill='x', pady=30, ipady=10)
        
        # Bind Enter key to login
        self.username_entry.bind('<Return>', lambda e: self.password_entry.focus())
        self.password_entry.bind('<Return>', lambda e: self.handle_login())
        
        # Company watermark
        watermark = tk.Label(
            self.root,
            text=COMPANY_WATERMARK,
            font=("Arial", 10, "italic"),
            fg=COLORS['text_light'],
            bg=COLORS['background']
        )
        watermark.pack(side='bottom', pady=20)
        
        # Focus on username
        self.username_entry.focus()
    
    def handle_login(self):
        """Handle login attempt"""
        username = self.username_entry.get().strip()
        password = self.password_entry.get()
        
        if not username or not password:
            messagebox.showerror("Error", "Please enter both username and password")
            # Clear fields
            self.username_entry.delete(0, 'end')
            self.password_entry.delete(0, 'end')
            self.username_entry.focus()
            return
        
        # Too many wrong passwords: wait before trying again
        wait = self._lockout_seconds(username)
        if wait > 0:
            messagebox.showerror("Too Many Attempts",
                                 f"Too many wrong passwords. Please wait {wait // 60 + 1} minute(s) and try again.")
            self.password_entry.delete(0, 'end')
            return

        # Verify credentials
        self.db_manager.connect()
        self.db_manager.cursor.execute(
            "SELECT * FROM users WHERE username = %s AND is_active = 1 AND is_archived = 0",
            (username,)
        )
        user = self.db_manager.cursor.fetchone()
        self.db_manager.close()
        
        if user and is_pending(user):
            if not self.claim_new_account(user):
                self.password_entry.delete(0, 'end')
                return
            password = self._new_password
            user = dict(user, password_hash=self._new_hash)

        if user and verify_password(password, user['password_hash']):
            self._failed_logins.pop(username.lower(), None)

            # Upgrade an old unsalted password hash the first time the user logs in
            if needs_rehash(user['password_hash']):
                try:
                    self.db_manager.connect()
                    self.db_manager.cursor.execute("UPDATE users SET password_hash = %s WHERE id = %s",
                                                   (hash_password(password), user['id']))
                    self.db_manager.conn.commit()
                    self.db_manager.close()
                except Exception:
                    pass

            self.current_user = {
                'id': user['id'],
                'username': user['username'],
                'role': user['role']
            }
            
            # Log activity
            self.log_activity(user['id'], username, "Login")
            
            # Clear fields before opening dashboard
            self.username_entry.delete(0, 'end')
            self.password_entry.delete(0, 'end')
            
            # Warn if the admin still uses the factory password
            if user['role'] == 'admin' and password == "Admin@123":
                messagebox.showwarning(
                    "Change Your Password",
                    "You are still using the default admin password (Admin@123).\n\n"
                    "Anyone who knows it can log in as admin. Please open 'Change Password' "
                    "in the menu and set a new one now.")

            # Close login window and open appropriate dashboard
            self.open_dashboard()
        else:
            self._record_failed_login(username)
            messagebox.showerror("Error", "Invalid username or password")
            # Clear both fields on wrong password
            self.username_entry.delete(0, 'end')
            self.password_entry.delete(0, 'end')
            self.username_entry.focus()
    
    def claim_new_account(self, user):
        """Ask a new cashier to choose a password. Returns True once it is saved."""
        from tkinter import simpledialog
        messagebox.showinfo("Welcome", f"Welcome {user['username']}. Choose your password to start.")
        for _ in range(3):
            first = simpledialog.askstring("New password", "Choose a password:", show='*', parent=self.root)
            if first is None:
                return False
            again = simpledialog.askstring("New password", "Type it again:", show='*', parent=self.root)
            if again is None:
                return False
            self.db_manager.connect()
            ok, message = set_first_password(self.db_manager, user['id'], first, again)
            if ok:
                self.db_manager.cursor.execute("SELECT password_hash FROM users WHERE id = %s", (user['id'],))
                self._new_hash = self.db_manager.cursor.fetchone()['password_hash']
            self.db_manager.close()
            if ok:
                self._new_password = first
                return True
            messagebox.showerror("Password", message)
        return False

    # --- protection against guessing passwords ---
    MAX_FAILED_LOGINS = 5
    LOCKOUT_SECONDS = 300
    _failed_logins = {}   # username -> [number of failures, time of last failure]

    def _lockout_seconds(self, username):
        import time
        info = self._failed_logins.get(username.lower())
        if not info or info[0] < self.MAX_FAILED_LOGINS:
            return 0
        remaining = int(self.LOCKOUT_SECONDS - (time.time() - info[1]))
        if remaining <= 0:
            self._failed_logins.pop(username.lower(), None)
            return 0
        return remaining

    def _record_failed_login(self, username):
        import time
        info = self._failed_logins.setdefault(username.lower(), [0, 0])
        info[0] += 1
        info[1] = time.time()
        if info[0] == self.MAX_FAILED_LOGINS:
            try:
                self.db_manager.connect()
                self.db_manager.cursor.execute("SELECT id FROM users WHERE username = %s", (username,))
                row = self.db_manager.cursor.fetchone()
                self.db_manager.close()
                if row:
                    self.log_activity(row['id'], username, "Login Locked",
                                      f"{self.MAX_FAILED_LOGINS} wrong passwords in a row")
            except Exception:
                pass

    def log_activity(self, user_id, username, action, details=""):
        """Log user activity"""
        self.db_manager.connect()
        self.db_manager.cursor.execute(
            "INSERT INTO activity_log (user_id, username, action, details) VALUES (%s, %s, %s, %s)",
            (user_id, username, action, details)
        )
        self.db_manager.conn.commit()
        self.db_manager.close()
    
    def open_dashboard(self):
        """Open appropriate dashboard based on user role"""
        self.root.withdraw()  # Hide login window
        
        if self.current_user['role'] == 'admin':
            from ui.admin_dashboard import AdminDashboard
            admin_window = tk.Toplevel(self.root)
            AdminDashboard(admin_window, self.db_manager, self.current_user, self.root)
        else:
            from ui.cashier_dashboard import CashierDashboard
            cashier_window = tk.Toplevel(self.root)
            CashierDashboard(cashier_window, self.db_manager, self.current_user, self.root)
