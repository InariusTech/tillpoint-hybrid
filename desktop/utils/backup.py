"""
Backup utility for TillPoint (MySQL Multi-User Version)
Handles both manual and automated backups using mysqldump
"""

import os
import subprocess
import shutil
import zipfile
from datetime import datetime
import schedule
import time
from threading import Thread
from config import DB_CONFIG

class BackupManager:
    def __init__(self, backup_dir="backups"):
        self.backup_dir = backup_dir
        os.makedirs(backup_dir, exist_ok=True)
    
    @staticmethod
    def _mysql_env():
        env = os.environ.copy()
        env['MYSQL_PWD'] = DB_CONFIG['password']
        return env

    def create_backup(self):
        """Create a complete backup of database, reports, and receipts using mysqldump"""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        backup_name = f"pos_backup_{timestamp}.zip"
        backup_path = os.path.join(self.backup_dir, backup_name)
        sql_dump = f"pos_backup_{timestamp}.sql"
        sql_path = os.path.join(self.backup_dir, sql_dump)
        
        try:
            # Create MySQL dump
            dump_cmd = [
                'mysqldump',
                '-h', DB_CONFIG['host'],
                '-P', str(DB_CONFIG['port']),
                '-u', DB_CONFIG['user'],
                DB_CONFIG['database']
            ]
            
            # The password goes in an environment variable, not on the command line
            # (the command line can be seen by other programs on the computer)
            with open(sql_path, 'w') as f:
                subprocess.run(dump_cmd, stdout=f, check=True, stderr=subprocess.PIPE, env=self._mysql_env())
            
            # Create ZIP with SQL dump and other files
            with zipfile.ZipFile(backup_path, 'w', zipfile.ZIP_DEFLATED) as zipf:
                # Add SQL dump
                zipf.write(sql_path, sql_dump)
                
                # Backup reports
                if os.path.exists("reports"):
                    for root, dirs, files in os.walk("reports"):
                        for file in files:
                            file_path = os.path.join(root, file)
                            arcname = os.path.join("reports", os.path.relpath(file_path, "reports"))
                            zipf.write(file_path, arcname)
                
                # Backup receipts
                if os.path.exists("receipts"):
                    for root, dirs, files in os.walk("receipts"):
                        for file in files:
                            file_path = os.path.join(root, file)
                            arcname = os.path.join("receipts", os.path.relpath(file_path, "receipts"))
                            zipf.write(file_path, arcname)
            
            # Clean up SQL dump file
            if os.path.exists(sql_path):
                os.remove(sql_path)
            
            print(f"Backup created successfully: {backup_name}")
            return True, backup_path
        
        except subprocess.CalledProcessError as e:
            error_msg = e.stderr.decode() if e.stderr else str(e)
            print(f"MySQL dump failed: {error_msg}")
            return False, f"MySQL dump failed: {error_msg}"
        except Exception as e:
            print(f"Backup failed: {e}")
            return False, str(e)
    
    def restore_backup(self, backup_path):
        """Restore from a backup file"""
        try:
            # Extract backup
            extract_dir = os.path.join(self.backup_dir, "temp_restore")
            os.makedirs(extract_dir, exist_ok=True)
            
            if os.path.exists(extract_dir):
                shutil.rmtree(extract_dir)
            os.makedirs(extract_dir, exist_ok=True)

            with zipfile.ZipFile(backup_path, 'r') as zipf:
                # Refuse files that try to write outside the restore folder
                base = os.path.realpath(extract_dir)
                for member in zipf.namelist():
                    target = os.path.realpath(os.path.join(extract_dir, member))
                    if target != base and not target.startswith(base + os.sep):
                        return False, "This backup file is not safe to restore."
                zipf.extractall(extract_dir)
            
            # Find SQL file
            sql_files = [f for f in os.listdir(extract_dir) if f.endswith('.sql')]
            if not sql_files:
                return False, "No SQL dump found in backup"
            
            sql_file = os.path.join(extract_dir, sql_files[0])
            
            # Restore database
            restore_cmd = [
                'mysql',
                '-h', DB_CONFIG['host'],
                '-P', str(DB_CONFIG['port']),
                '-u', DB_CONFIG['user'],
                DB_CONFIG['database']
            ]
            
            with open(sql_file, 'r') as f:
                subprocess.run(restore_cmd, stdin=f, check=True, stderr=subprocess.PIPE, env=self._mysql_env())

            # An older backup does not have the newest columns: bring the database up to date
            from database.db_manager import DatabaseManager
            from database.migrations import run_migrations
            run_migrations(DatabaseManager(DB_CONFIG))
            
            # Restore reports and receipts
            if os.path.exists(os.path.join(extract_dir, "reports")):
                if os.path.exists("reports"):
                    shutil.rmtree("reports")
                shutil.copytree(os.path.join(extract_dir, "reports"), "reports")
            
            if os.path.exists(os.path.join(extract_dir, "receipts")):
                if os.path.exists("receipts"):
                    shutil.rmtree("receipts")
                shutil.copytree(os.path.join(extract_dir, "receipts"), "receipts")
            
            # Clean up
            shutil.rmtree(extract_dir)
            
            print(f"Backup restored successfully from: {backup_path}")
            return True, "Backup restored successfully"
        
        except subprocess.CalledProcessError as e:
            error_msg = e.stderr.decode() if e.stderr else str(e)
            return False, f"MySQL restore failed: {error_msg}"
        except Exception as e:
            print(f"Restore failed: {e}")
            return False, str(e)
    
    def list_backups(self):
        """List all available backups"""
        backups = []
        for file in os.listdir(self.backup_dir):
            if file.startswith("pos_backup_") and file.endswith(".zip"):
                file_path = os.path.join(self.backup_dir, file)
                timestamp = os.path.getmtime(file_path)
                backups.append({
                    'filename': file,
                    'path': file_path,
                    'date': datetime.fromtimestamp(timestamp).strftime("%Y-%m-%d %H:%M:%S"),
                    'size': os.path.getsize(file_path)
                })
        return sorted(backups, key=lambda x: x['date'], reverse=True)
    
    def auto_backup(self):
        """Perform automatic backup at scheduled time"""
        self.create_backup()
    
    def schedule_auto_backup(self, hour=0):
        """Schedule automatic daily backup"""
        schedule.every().day.at(f"{hour:02d}:00").do(self.auto_backup)
        
        def run_scheduler():
            while True:
                schedule.run_pending()
                time.sleep(60)
        
        # Run scheduler in background thread
        scheduler_thread = Thread(target=run_scheduler, daemon=True)
        scheduler_thread.start()
        print(f"Automatic backup scheduled for {hour:02d}:00 daily")
