"""
Database manager for TillPoint (MySQL Multi-User Version)
"""

import mysql.connector
from mysql.connector import Error
from datetime import datetime
import os

class DatabaseManager:
    def __init__(self, db_config):
        self.db_config = db_config
        self.conn = None
        self.cursor = None
    
    def connect(self):
        """Connect to MySQL database"""
        try:
            self.conn = mysql.connector.connect(**self.db_config)
            self.cursor = self.conn.cursor(dictionary=True)
            return self.conn
        except Error as e:
            print(f"Error connecting to MySQL: {e}")
            raise
    
    def close(self):
        """Close database connection"""
        if self.cursor:
            self.cursor.close()
        if self.conn and self.conn.is_connected():
            self.conn.close()
    
    def initialize_database(self):
        """Create all necessary tables"""
        try:
            self.connect()
            
            # Users table (admin and cashiers)
            self.cursor.execute('''
                CREATE TABLE IF NOT EXISTS users (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    username VARCHAR(50) UNIQUE NOT NULL,
                    password_hash VARCHAR(255) NOT NULL,
                    role ENUM('admin', 'cashier') NOT NULL,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    is_active TINYINT(1) DEFAULT 1,
                    INDEX idx_username (username),
                    INDEX idx_role (role)
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
            ''')
            
            # Items/Inventory table
            self.cursor.execute('''
                CREATE TABLE IF NOT EXISTS items (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    barcode VARCHAR(50) UNIQUE,
                    item_name VARCHAR(255) NOT NULL,
                    cost_price DECIMAL(15, 2) NOT NULL,
                    selling_price DECIMAL(15, 2) NOT NULL,
                    margin_type ENUM('percentage', 'value'),
                    margin_value DECIMAL(10, 2),
                    quantity INT DEFAULT 0,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    updated_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP,
                    INDEX idx_item_name (item_name),
                    INDEX idx_barcode (barcode),
                    INDEX idx_quantity (quantity)
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
            ''')
            
            # Customers table
            self.cursor.execute('''
                CREATE TABLE IF NOT EXISTS customers (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    customer_code VARCHAR(20) UNIQUE NOT NULL,
                    name VARCHAR(255) NOT NULL,
                    address TEXT,
                    phone_number VARCHAR(20),
                    sex ENUM('Male', 'Female', 'Other'),
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    total_purchases DECIMAL(15, 2) DEFAULT 0,
                    INDEX idx_customer_code (customer_code),
                    INDEX idx_name (name),
                    INDEX idx_phone (phone_number)
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
            ''')
            
            # Sales/Invoices table
            self.cursor.execute('''
                CREATE TABLE IF NOT EXISTS sales (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    invoice_id VARCHAR(50) UNIQUE NOT NULL,
                    customer_id INT,
                    cashier_id INT NOT NULL,
                    subtotal DECIMAL(15, 2) NOT NULL,
                    discount DECIMAL(15, 2) DEFAULT 0,
                    grand_total DECIMAL(15, 2) NOT NULL,
                    amount_paid DECIMAL(15, 2) NOT NULL,
                    change_given DECIMAL(15, 2) NOT NULL,
                    sale_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (customer_id) REFERENCES customers(id) ON DELETE SET NULL,
                    FOREIGN KEY (cashier_id) REFERENCES users(id),
                    INDEX idx_invoice_id (invoice_id),
                    INDEX idx_sale_date (sale_date),
                    INDEX idx_cashier_id (cashier_id)
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
            ''')
            
            # Sale items table
            self.cursor.execute('''
                CREATE TABLE IF NOT EXISTS sale_items (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    sale_id INT NOT NULL,
                    item_id INT NOT NULL,
                    item_name VARCHAR(255) NOT NULL,
                    quantity INT NOT NULL,
                    unit_price DECIMAL(15, 2) NOT NULL,
                    total_price DECIMAL(15, 2) NOT NULL,
                    FOREIGN KEY (sale_id) REFERENCES sales(id) ON DELETE CASCADE,
                    FOREIGN KEY (item_id) REFERENCES items(id),
                    INDEX idx_sale_id (sale_id),
                    INDEX idx_item_id (item_id)
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
            ''')
            
            # Activity log table
            self.cursor.execute('''
                CREATE TABLE IF NOT EXISTS activity_log (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    user_id INT NOT NULL,
                    username VARCHAR(50) NOT NULL,
                    action VARCHAR(100) NOT NULL,
                    details TEXT,
                    timestamp TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (user_id) REFERENCES users(id),
                    INDEX idx_timestamp (timestamp),
                    INDEX idx_user_id (user_id)
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
            ''')
            
            # Price change history
            self.cursor.execute('''
                CREATE TABLE IF NOT EXISTS price_change_history (
                    id INT AUTO_INCREMENT PRIMARY KEY,
                    item_id INT,
                    old_price DECIMAL(15, 2) NOT NULL,
                    new_price DECIMAL(15, 2) NOT NULL,
                    change_type ENUM('percentage', 'value') NOT NULL,
                    change_value DECIMAL(10, 2) NOT NULL,
                    changed_by INT NOT NULL,
                    change_date TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                    FOREIGN KEY (item_id) REFERENCES items(id) ON DELETE SET NULL,
                    FOREIGN KEY (changed_by) REFERENCES users(id),
                    INDEX idx_change_date (change_date)
                ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COLLATE=utf8mb4_unicode_ci
            ''')
            
            self.conn.commit()
            print("Database tables created successfully!")
            
        except Error as e:
            print(f"Error creating tables: {e}")
            raise
        finally:
            self.close()
    
    def create_default_admin(self):
        """Create default admin account if none exists"""
        from utils.auth import hash_password
        
        try:
            self.connect()
            
            # Check if admin exists
            self.cursor.execute("SELECT * FROM users WHERE role = 'admin'")
            if not self.cursor.fetchone():
                # Create default admin: username=admin, password=Admin@123
                password_hash = hash_password("Admin@123")
                self.cursor.execute(
                    "INSERT INTO users (username, password_hash, role) VALUES (%s, %s, %s)",
                    ("admin", password_hash, "admin")
                )
                self.conn.commit()
                print("Default admin created - Username: admin, Password: Admin@123")
            
        except Error as e:
            print(f"Error creating default admin: {e}")
        finally:
            self.close()
    
    def test_connection(self):
        """Test database connection"""
        try:
            self.connect()
            self.cursor.execute("SELECT 1")
            result = self.cursor.fetchone()
            self.close()
            return True
        except Error as e:
            print(f"Connection test failed: {e}")
            return False
