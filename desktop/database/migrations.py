"""
Database upgrade (migration) for the TillPoint.

Safe to run many times. It only ADDS what is missing and never deletes data.
It runs every time the program starts, and again after a backup is restored,
so an old backup always works with the upgraded program.
"""

from mysql.connector import Error


def _column_exists(cursor, table, column):
    cursor.execute(
        "SELECT COUNT(*) AS n FROM information_schema.COLUMNS "
        "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = %s AND COLUMN_NAME = %s",
        (table, column),
    )
    return cursor.fetchone()['n'] > 0


def _column_length(cursor, table, column):
    cursor.execute(
        "SELECT CHARACTER_MAXIMUM_LENGTH AS n FROM information_schema.COLUMNS "
        "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = %s AND COLUMN_NAME = %s",
        (table, column),
    )
    row = cursor.fetchone()
    return row['n'] if row else None


def _table_exists(cursor, table):
    cursor.execute(
        "SELECT COUNT(*) AS n FROM information_schema.TABLES "
        "WHERE TABLE_SCHEMA = DATABASE() AND TABLE_NAME = %s",
        (table,),
    )
    return cursor.fetchone()['n'] > 0


def run_migrations(db_manager):
    """Bring the database up to date. Returns a list of the steps that were applied."""
    applied = []
    db_manager.connect()
    cur = db_manager.cursor
    try:
        # 1. Longer password column (new salted hashes are longer than the old 64 characters)
        if _table_exists(cur, 'users'):
            length = _column_length(cur, 'users', 'password_hash')
            if length is not None and length < 255:
                cur.execute("ALTER TABLE users MODIFY password_hash VARCHAR(255) NOT NULL")
                applied.append("users.password_hash widened")

            # 2. Archive support for cashiers (soft delete)
            if not _column_exists(cur, 'users', 'is_archived'):
                cur.execute("ALTER TABLE users ADD COLUMN is_archived TINYINT(1) NOT NULL DEFAULT 0")
                applied.append("users.is_archived added")
            if not _column_exists(cur, 'users', 'must_set_password'):
                cur.execute("ALTER TABLE users ADD COLUMN must_set_password TINYINT(1) NOT NULL DEFAULT 0")
                applied.append("users.must_set_password added")
            if not _column_exists(cur, 'users', 'archived_at'):
                cur.execute("ALTER TABLE users ADD COLUMN archived_at DATETIME NULL")
                applied.append("users.archived_at added")
            if not _column_exists(cur, 'users', 'archived_by'):
                cur.execute("ALTER TABLE users ADD COLUMN archived_by INT NULL")
                applied.append("users.archived_by added")

        # 3. Historical cost price saved with every sale line
        if _table_exists(cur, 'sale_items'):
            if not _column_exists(cur, 'sale_items', 'cost_price'):
                cur.execute("ALTER TABLE sale_items ADD COLUMN cost_price DECIMAL(15, 2) NULL")
                applied.append("sale_items.cost_price added")
            if not _column_exists(cur, 'sale_items', 'cost_is_estimate'):
                cur.execute("ALTER TABLE sale_items ADD COLUMN cost_is_estimate TINYINT(1) NOT NULL DEFAULT 0")
                applied.append("sale_items.cost_is_estimate added")

            # Old sales never saved their cost. Fill them in ONCE with the item's cost
            # at the time of the upgrade, and mark them as estimates.
            cur.execute(
                "UPDATE sale_items si JOIN items i ON si.item_id = i.id "
                "SET si.cost_price = i.cost_price, si.cost_is_estimate = 1 "
                "WHERE si.cost_price IS NULL"
            )
            if cur.rowcount:
                applied.append(f"{cur.rowcount} old sale lines given an estimated cost")

        # 4. Price change history records which price changed
        if _table_exists(cur, 'price_change_history'):
            if not _column_exists(cur, 'price_change_history', 'field_name'):
                cur.execute(
                    "ALTER TABLE price_change_history "
                    "ADD COLUMN field_name VARCHAR(20) NOT NULL DEFAULT 'selling_price'"
                )
                applied.append("price_change_history.field_name added")

        # 5. Hybrid features: split payments, cash up, held sales, expiry and reorder levels
        if _table_exists(cur, 'sales'):
            if not _column_exists(cur, 'sales', 'voided'):
                cur.execute("ALTER TABLE sales ADD COLUMN voided TINYINT(1) NOT NULL DEFAULT 0")
                applied.append("sales.voided added")
            cur.execute(
                """CREATE TABLE IF NOT EXISTS sale_payments (
                       id INT AUTO_INCREMENT PRIMARY KEY,
                       sale_id INT NOT NULL,
                       method ENUM('cash', 'pos', 'transfer') NOT NULL,
                       amount DECIMAL(15, 2) NOT NULL,
                       FOREIGN KEY (sale_id) REFERENCES sales(id) ON DELETE CASCADE,
                       INDEX idx_sale_payments_sale (sale_id)
                   ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""")
            cur.execute(
                """CREATE TABLE IF NOT EXISTS cash_ups (
                       id INT AUTO_INCREMENT PRIMARY KEY,
                       cashier_id INT NOT NULL,
                       opening DECIMAL(15, 2) NOT NULL DEFAULT 0,
                       expected DECIMAL(15, 2) NOT NULL,
                       counted DECIMAL(15, 2) NOT NULL,
                       difference DECIMAL(15, 2) NOT NULL,
                       leftover DECIMAL(15, 2) NOT NULL DEFAULT 0,
                       note VARCHAR(255) NULL,
                       closed_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                       FOREIGN KEY (cashier_id) REFERENCES users(id),
                       INDEX idx_cash_ups_cashier (cashier_id, closed_at)
                   ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""")
            cur.execute(
                """CREATE TABLE IF NOT EXISTS held_sales (
                       id INT AUTO_INCREMENT PRIMARY KEY,
                       cashier_id INT NOT NULL,
                       customer_id INT NULL,
                       label VARCHAR(100) NOT NULL,
                       items_json TEXT NOT NULL,
                       created_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP,
                       FOREIGN KEY (cashier_id) REFERENCES users(id),
                       INDEX idx_held_cashier (cashier_id)
                   ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""")
            # Returns are saved as negative sales (see utils/refunds.py)
            for col, ddl in (('return_of', 'INT NULL'), ('return_reason', 'VARCHAR(255) NULL'),
                             ('approved_by', 'INT NULL')):
                if not _column_exists(cur, 'sales', col):
                    cur.execute(f"ALTER TABLE sales ADD COLUMN {col} {ddl}")
                    applied.append(f"sales.{col} added")
            if _table_exists(cur, 'sale_items') and not _column_exists(cur, 'sale_items', 'return_of_item'):
                cur.execute("ALTER TABLE sale_items ADD COLUMN return_of_item INT NULL")
                applied.append("sale_items.return_of_item added")
        if _table_exists(cur, 'items'):
            for col, ddl in (('reorder_level', 'INT NULL'), ('expiry_date', 'DATE NULL'),
                             ('category', 'VARCHAR(60) NULL')):
                if not _column_exists(cur, 'items', col):
                    cur.execute(f"ALTER TABLE items ADD COLUMN {col} {ddl}")
                    applied.append(f"items.{col} added")

        db_manager.conn.commit()
    except Error:
        db_manager.conn.rollback()
        raise
    finally:
        db_manager.close()
    return applied
