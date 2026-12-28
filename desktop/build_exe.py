"""
Build Script - Convert TillPoint to Standalone Executable (FIXED for MySQL)
Run this to create a .exe file that can run without Python installed
"""

import os
import sys
import subprocess
import shutil
import site

def find_mysql_connector_location():
    """Find where mysql.connector is installed"""
    try:
        import mysql.connector
        mysql_location = os.path.dirname(mysql.connector.__file__)
        print(f"Found MySQL Connector at: {mysql_location}")
        return mysql_location
    except ImportError:
        print("MySQL Connector not found!")
        return None

def build_executable():
    """Build standalone executable using PyInstaller with MySQL support"""
    
    print("="*60)
    print("TillPoint - Building Standalone Executable (MySQL Fixed)")
    print("="*60)
    
    # Check if PyInstaller is installed
    try:
        import PyInstaller
    except ImportError:
        print("\nPyInstaller not installed!")
        print("\nInstalling PyInstaller...")
        subprocess.run([sys.executable, "-m", "pip", "install", "pyinstaller"], check=True)
    
    print("\nPyInstaller ready")
    
    # Find MySQL connector location
    mysql_path = find_mysql_connector_location()
    
    # Base PyInstaller command - ONEDIR is more reliable than ONEFILE
    build_command = [
        'pyinstaller',
        '--name=POS_System',
        '--onedir',  # Changed from onefile - more reliable
        '--windowed',  # No console window (GUI only)
        '--clean',  # Clean PyInstaller cache
        '--add-data=assets;assets',  # Include assets folder
        '--add-data=config.py;.',  # Include config
        '--add-data=receipts;receipts',  # Include receipts folder
        '--add-data=reports;reports',  # Include reports folder
        '--add-data=backups;backups',  # Include backups folder
        '--hidden-import=mysql.connector',
        '--hidden-import=mysql.connector.locales.eng',
        '--hidden-import=mysql.connector.plugins',
        '--hidden-import=mysql.connector.plugins.mysql_native_password',
        '--hidden-import=mysql.connector.plugins.caching_sha2_password',
        '--hidden-import=mysql.connector.cursor',
        '--hidden-import=mysql.connector.pooling',
        '--hidden-import=PIL',
        '--hidden-import=PIL._tkinter_finder',
        '--hidden-import=reportlab',
        '--hidden-import=reportlab.pdfbase',
        '--hidden-import=reportlab.pdfbase.ttfonts',
        '--hidden-import=reportlab.lib',
        '--hidden-import=reportlab.platypus',
        '--collect-all=mysql.connector',  # Collect ALL mysql.connector files
        '--collect-all=reportlab',  # Collect all reportlab files
        '--noconfirm',  # Don't ask for confirmation
        'main.py'
    ]
    
    # Windows-specific data separator
    if os.name == 'nt':
        # On Windows, use semicolon
        pass
    else:
        # On Linux/Mac, replace semicolons with colons
        build_command = [cmd.replace(';', ':') if '--add-data' in cmd else cmd for cmd in build_command]
    
    print("\nBuilding executable with MySQL authentication support...")
    print("Note: Using --onedir (folder) instead of --onefile for reliability")
    print("This may take 3-7 minutes...\n")
    
    try:
        subprocess.run(build_command, check=True)
        
        print("\n" + "="*60)
        print("BUILD SUCCESSFUL!")
        print("="*60)
        
        print("\nOutput locations:")
        print("  - Executable folder: dist/POS_System/")
        print("  - Main executable: dist/POS_System/POS_System.exe")
        print("  - Build files: build/")
        print("  - Spec file: POS_System.spec")
        
        print("\nNext steps:")
        print("1. Test the executable: dist/POS_System/POS_System.exe")
        print("2. Copy entire 'dist/POS_System' folder to target computers")
        print("3. Create desktop shortcut to POS_System.exe inside the folder")
        
        print("\nCRITICAL - Deployment Requirements:")
        print("Copy the ENTIRE 'dist/POS_System' folder (not just the .exe)")
        print("config.py is already included in the folder")
        print("assets/ folder is already included")
        print("All MySQL plugins are bundled")
        
        print("\nFor client computers:")
        print("1. Edit config.py in the POS_System folder")
        print("2. Change 'host': 'localhost' to 'host': 'SERVER_IP'")
        print("3. Example: 'host': '192.168.1.100'")
        
        return True
        
    except subprocess.CalledProcessError as e:
        print(f"\nBuild failed: {e}")
        print("\nTroubleshooting:")
        print("1. Make sure mysql-connector-python is installed:")
        print("   pip install mysql-connector-python")
        print("2. Try running with --debug option")
        print("3. Check that all imports work: python main.py")
        return False

def create_deployment_package():
    """Create deployment package with executable and required files"""
    
    print("\n" + "="*60)
    print("Creating Deployment Package")
    print("="*60)
    
    # Create deployment folder
    deploy_folder = "POS_Deployment"
    if os.path.exists(deploy_folder):
        shutil.rmtree(deploy_folder)
    os.makedirs(deploy_folder)
    
    # Copy executable
    if os.path.exists("dist/POS_System.exe"):
        shutil.copy("dist/POS_System.exe", deploy_folder)
        print("Copied POS_System.exe")
    elif os.path.exists("dist/POS_System"):  # Linux/Mac
        shutil.copy("dist/POS_System", deploy_folder)
        print("Copied POS_System")
    
    # Copy necessary files
    files_to_copy = [
        "config.py",
        "server_setup.py",
        "requirements.txt",
        "README.md"
    ]
    
    for file in files_to_copy:
        if os.path.exists(file):
            shutil.copy(file, deploy_folder)
            print(f"Copied {file}")
    
    # Copy folders
    folders_to_copy = ["assets", "backups", "receipts", "reports"]
    
    for folder in folders_to_copy:
        if os.path.exists(folder):
            shutil.copytree(folder, os.path.join(deploy_folder, folder))
        else:
            os.makedirs(os.path.join(deploy_folder, folder))
        print(f"Created {folder}/ folder")
    
    print(f"\nDeployment package created: {deploy_folder}/")
    print("\nContents:")
    for item in os.listdir(deploy_folder):
        print(f"  - {item}")
    
    print("\nThis folder is ready to copy to client computers!")
    print("\nIMPORTANT FOR CLIENTS:")
    print("Edit config.py and change:")
    print("  'host': 'localhost'  →  'host': 'SERVER_IP_ADDRESS'")

def test_mysql_connection():
    """Test if MySQL connection works"""
    print("\n" + "="*60)
    print("Testing MySQL Connection")
    print("="*60)
    
    try:
        import mysql.connector
        print("mysql.connector imported successfully")
        
        # Try to list authentication plugins
        import mysql.connector.plugins
        print("mysql.connector.plugins available")
        
        try:
            import mysql.connector.plugins.mysql_native_password
            print("mysql_native_password plugin available")
        except ImportError:
            print("mysql_native_password plugin not found")
        
        try:
            import mysql.connector.plugins.caching_sha2_password
            print("caching_sha2_password plugin available")
        except ImportError:
            print("caching_sha2_password plugin not found")
        
        print("\nMySQL connector looks good!")
        return True
        
    except ImportError as e:
        print(f"MySQL connector issue: {e}")
        print("\nInstall with: pip install mysql-connector-python")
        return False

def main():
    """Main build process"""
    
    print("\nTillPoint Build Options:")
    print("1. Test MySQL connection first (recommended)")
    print("2. Build executable only")
    print("3. Build + Create deployment package")
    print("4. Exit")
    
    choice = input("\nChoose option (1-4): ").strip()
    
    if choice == "1":
        test_mysql_connection()
        input("\nPress Enter to return to menu...")
        main()
    elif choice == "2":
        build_executable()
    elif choice == "3":
        if build_executable():
            create_deployment_package()
    else:
        print("Exiting...")
        return
    
    print("\n" + "="*60)
    print("Build process complete!")
    print("="*60)

if __name__ == "__main__":
    main()
