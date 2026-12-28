"""
Customer code generation utility
Generates unique alphanumeric codes for customers
"""

import random
import string

def generate_customer_code(existing_codes=None):
    """
    Generate a unique customer code
    Format: 1 letter + 1-2 numbers (e.g., X7, P9M, K5, etc.)
    Not strictly alphabetical - randomized for uniqueness
    """
    if existing_codes is None:
        existing_codes = set()
    
    # Generate codes with varying formats for uniqueness
    formats = [
        lambda: random.choice(string.ascii_uppercase) + str(random.randint(1, 99)),
        lambda: random.choice(string.ascii_uppercase) + str(random.randint(1, 9)) + random.choice(string.ascii_uppercase),
        lambda: random.choice(string.ascii_uppercase) + random.choice(string.digits) + random.choice(string.ascii_uppercase) + random.choice(string.digits)
    ]
    
    max_attempts = 100
    for _ in range(max_attempts):
        # Randomly choose a format
        code_generator = random.choice(formats)
        code = code_generator()
        
        if code not in existing_codes:
            return code
    
    # Fallback: use timestamp-based code if random generation fails
    import time
    return f"C{int(time.time()) % 10000}"

def get_all_customer_codes(db_manager):
    """Get all existing customer codes from database"""
    db_manager.connect()
    db_manager.cursor.execute("SELECT customer_code FROM customers")
    codes = {row['customer_code'] for row in db_manager.cursor.fetchall()}
    db_manager.close()
    return codes
