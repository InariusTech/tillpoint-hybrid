#!/usr/bin/env python3
"""
TillPoint - Server Setup Script
Run this ONCE on the main server computer to set up MySQL database
"""

import subprocess
import sys
import getpass
from config import DB_CONFIG

def check_mysql_installed():
    """Check if MySQL is installed"""
    try:
        subprocess.run(['mysql', '--version'], capture_output=True, check=True)
        return True
    except (subprocess.CalledProcessError, FileNotFoundError):
        return False

def install_mysql():
    """Provide installation instructions"""
    print("\n" + "="*60)
    print("MySQL is not installed on this computer")
    print("="*60)
    print("\nPlease install MySQL Server:")
    print("\nWindows:")
    print("  1. Download from: https://dev.mysql.com/downloads/installer/")
    print("  2. Run the installer")
    print("  3. Choose 'Server only' or 'Developer Default'")
    print("  4. Set a root password when prompted")
    print("  5. Complete the installation")
    print("\nLinux (Ubuntu/Debian):")
    print("  sudo apt update")
    print("  sudo apt install mysql-server")
    print("  sudo mysql_secure_installation")
    print("\nMac:")
    print("  brew install mysql")
    print("  brew services start mysql")
    print("\nAfter installation, run this script again!")
    print("="*60)

def setup_database():
    """Set up the POS database and user"""
    print("\n" + "="*60)
    print("TillPoint - Database Setup")
    print("="*60)
    
    # Get MySQL root password
    print("\nEnter your MySQL root password:")
    root_password = getpass.getpass("Root Password: ")
    
    # Create SQL commands
    sql_commands = f"""
    -- Create database
    CREATE DATABASE IF NOT EXISTS {DB_CONFIG['database']} 
    CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;
    
    -- Create user
    CREATE USER IF NOT EXISTS '{DB_CONFIG['user']}'@'localhost' 
    IDENTIFIED BY '{DB_CONFIG['password']}';
    
    CREATE USER IF NOT EXISTS '{DB_CONFIG['user']}'@'%' 
    IDENTIFIED BY '{DB_CONFIG['password']}';
    
    -- Grant privileges
    GRANT ALL PRIVILEGES ON {DB_CONFIG['database']}.* 
    TO '{DB_CONFIG['user']}'@'localhost';
    
    GRANT ALL PRIVILEGES ON {DB_CONFIG['database']}.* 
    TO '{DB_CONFIG['user']}'@'%';
    
    FLUSH PRIVILEGES;
    
    -- Show success message
    SELECT 'Database and user created successfully!' AS Status;
    """
    
    try:
        # Execute SQL commands
        process = subprocess.Popen(
            ['mysql', '-u', 'root', f'-p{root_password}'],
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True
        )
        
        stdout, stderr = process.communicate(input=sql_commands)
        
        if process.returncode == 0:
            print("\nDatabase setup completed successfully!")
            print(f"\nDatabase Name: {DB_CONFIG['database']}")
            print(f"Database User: {DB_CONFIG['user']}")
            print(f"Database Password: {DB_CONFIG['password']}")
            print("\nIMPORTANT: Change the password in config.py for security!")
            return True
        else:
            print(f"\nError setting up database:")
            print(stderr)
            return False
            
    except Exception as e:
        print(f"\nError: {e}")
        return False

def configure_mysql_remote_access():
    """Configure MySQL to accept remote connections"""
    print("\n" + "="*60)
    print("Configuring MySQL for Remote Access")
    print("="*60)
    
    print("\nTo allow client computers to connect, you need to:")
    print("\n1. Edit MySQL configuration file:")
    print("   Windows: C:\\ProgramData\\MySQL\\MySQL Server 8.0\\my.ini")
    print("   Linux: /etc/mysql/mysql.conf.d/mysqld.cnf")
    print("   Mac: /usr/local/etc/my.cnf")
    print("\n2. Find the line: bind-address = 127.0.0.1")
    print("   Change it to: bind-address = 0.0.0.0")
    print("\n3. Restart MySQL service:")
    print("   Windows: services.msc → MySQL → Restart")
    print("   Linux: sudo systemctl restart mysql")
    print("   Mac: brew services restart mysql")
    print("\n4. Configure firewall to allow port 3306:")
    print("   Windows: Allow MySQL port in Windows Firewall")
    print("   Linux: sudo ufw allow 3306/tcp")
    print("="*60)

def get_server_ip():
    """Get server IP address"""
    try:
        import socket
        hostname = socket.gethostname()
        ip_address = socket.gethostbyname(hostname)
        
        print("\n" + "="*60)
        print("Server Network Information")
        print("="*60)
        print(f"\nServer Hostname: {hostname}")
        print(f"Server IP Address: {ip_address}")
        print("\nOn CLIENT computers:")
        print(f"   Edit config.py and change:")
        print(f"   'host': 'localhost'  →  'host': '{ip_address}'")
        print("="*60)
        
    except Exception as e:
        print(f"\nCouldn't determine IP automatically: {e}")
        print("\nTo find your server IP:")
        print("  Windows: ipconfig")
        print("  Linux/Mac: ifconfig or ip addr")

def main():
    """Main setup function"""
    print("\n" + "="*60)
    print("TILLPOINT - SERVER SETUP")
    print("="*60)
    print("\nThis script will set up the MySQL database for multi-user POS")
    print("Run this ONLY on the main server computer!")
    
    # Check if MySQL is installed
    if not check_mysql_installed():
        install_mysql()
        return
    
    print("\nMySQL is installed")
    
    # Set up database
    if setup_database():
        # Show remote access configuration
        configure_mysql_remote_access()
        
        # Show server IP
        get_server_ip()
        
        print("\n" + "="*60)
        print("NEXT STEPS")
        print("="*60)
        print("\n1. Complete the remote access configuration above")
        print("2. Note the server IP address")
        print("3. On CLIENT computers:")
        print("   - Copy the pos_system folder")
        print("   - Edit config.py")
        print("   - Change 'host' to the server IP address")
        print("4. Run 'python main.py' to start the POS system")
        print("\nServer setup complete!")
        print("="*60)
    else:
        print("\nSetup failed. Please fix the errors and try again.")

if __name__ == "__main__":
    main()
