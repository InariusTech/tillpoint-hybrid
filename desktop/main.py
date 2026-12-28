#!/usr/bin/env python3
"""
TillPoint by InariusTech
Main entry point
"""

import tkinter as tk
from tkinter import messagebox
import sys
import os

# Handle frozen exe paths
if getattr(sys, 'frozen', False):
    # Running as compiled exe
    application_path = sys._MEIPASS
    base_path = os.path.dirname(sys.executable)
else:
    # Running as script
    application_path = os.path.dirname(os.path.abspath(__file__))
    base_path = application_path

# Add application path to sys.path
sys.path.insert(0, application_path)

from database.db_manager import DatabaseManager
from database.migrations import run_migrations
from ui.login import LoginWindow
from utils.backup import BackupManager
from config import DB_CONFIG, BACKUP_AUTO_HOUR

def show_error_dialog(title, message):
    """Show error dialog for GUI applications"""
    root = tk.Tk()
    root.withdraw()
    messagebox.showerror(title, message)
    root.destroy()

def main():
    """Main function to start the POS system"""
    
    print("="*50)
    print("TillPoint by InariusTech")
    print("="*50)
    
    # Initialize database manager
    try:
        db_manager = DatabaseManager(DB_CONFIG)
    except Exception as e:
        error_msg = f"Failed to create database manager:\n{str(e)}\n\nPlease check config.py"
        print(f"\nERROR: {error_msg}")
        if getattr(sys, 'frozen', False):
            show_error_dialog("Database Configuration Error", error_msg)
        input("\nPress Enter to exit...")
        return
    
    # Test connection
    print("\nTesting database connection...")
    if not db_manager.test_connection():
        error_msg = (
            "Cannot connect to MySQL database!\n\n"
            "Please make sure:\n"
            "1. MySQL server is running\n"
            "2. Database credentials in config.py are correct\n"
            "3. Database 'pos_system' exists\n\n"
            "Run 'python server_setup.py' on the server computer first!"
        )
        print(f"\nERROR: {error_msg}")
        if getattr(sys, 'frozen', False):
            show_error_dialog("Database Connection Error", error_msg)
        input("\nPress Enter to exit...")
        return
    
    print("Database connection successful!")
    
    # Initialize database tables
    print("\nInitializing database tables...")
    try:
        db_manager.initialize_database()
        run_migrations(db_manager)   # safe upgrade of older databases and restored backups
        db_manager.create_default_admin()
        print("Database initialized successfully!")
    except Exception as e:
        error_msg = f"Failed to initialize database:\n{str(e)}"
        print(f"\nERROR: {error_msg}")
        if getattr(sys, 'frozen', False):
            show_error_dialog("Database Initialization Error", error_msg)
        input("\nPress Enter to exit...")
        return
    
    # Setup automatic backup (only on server)
    if DB_CONFIG['host'] in ['localhost', '127.0.0.1']:
        print("\nSetting up automatic backup...")
        try:
            backup_manager = BackupManager()
            backup_manager.schedule_auto_backup(BACKUP_AUTO_HOUR)
            print(f"Automatic backup scheduled for {BACKUP_AUTO_HOUR:02d}:00 daily")
        except Exception as e:
            print(f"Warning: Could not setup automatic backup: {e}")
    
    # Create and run the application
    print("\nStarting TillPoint...")
    print("="*50)
    try:
        root = tk.Tk()
        app = LoginWindow(root, db_manager)
        root.mainloop()
    except Exception as e:
        error_msg = f"Application error:\n{str(e)}"
        print(f"\nERROR: {error_msg}")
        if getattr(sys, 'frozen', False):
            show_error_dialog("Application Error", error_msg)
        raise

if __name__ == "__main__":
    main()
