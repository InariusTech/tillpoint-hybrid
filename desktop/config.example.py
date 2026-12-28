"""
Configuration file for TillPoint (Multi-User Version)
Update store details here when client provides them
"""

# Store Information
STORE_NAME = "Store Name"
STORE_ADDRESS = "Store Address"  # Update with store address
STORE_PHONE = "Store Phone Number"  # Update with store phone
STORE_LOGO_PATH = "assets/logo.png"  # Place store logo here
COMPANY_WATERMARK = "InariusTech"

# Currency
CURRENCY_SYMBOL = "₦"

# System Settings
LOW_STOCK_THRESHOLD = 10
BACKUP_AUTO_HOUR = 0  # Midnight automatic backup

# Database Configuration (MySQL for Multi-User Support)
# SERVER SETUP: These settings are for the main server computer
DB_CONFIG = {
    'host': 'localhost',      # Server computer IP (use 'localhost' on server, actual IP on clients)
    'port': 3306,             # MySQL default port
    'user': 'pos_admin',      # MySQL username (will be created during setup)
    'password': 'CHANGE_ME',  # MySQL password (CHANGE THIS!)
    'database': 'pos_system'  # Database name
}

# For CLIENT computers, change 'host' to the server's IP address
# Example: 'host': '192.168.1.100'

# Password Requirements
PASSWORD_MIN_LENGTH = 8
PASSWORD_REQUIRE_UPPERCASE = True
PASSWORD_REQUIRE_LOWERCASE = True
PASSWORD_REQUIRE_DIGIT = True
PASSWORD_REQUIRE_SPECIAL = True

# UI Colors (Professional Theme)
COLORS = {
    'primary': '#2C3E50',      # Dark blue-gray
    'secondary': '#34495E',    # Lighter blue-gray
    'accent': '#3498DB',       # Bright blue
    'success': '#27AE60',      # Green
    'warning': '#F39C12',      # Orange
    'danger': '#E74C3C',       # Red
    'background': '#ECF0F1',   # Light gray
    'white': '#FFFFFF',
    'text_dark': '#2C3E50',
    'text_light': '#7F8C8D',
    'sidebar': '#2C3E50',
    'hover': '#3498DB'
}

# Receipt Settings
RECEIPT_FOOTER = "Thank you for your patronage!"
RECEIPT_WIDTH = 80  # Character width for thermal printer
