"""
Authentication utilities for TillPoint
"""

import hashlib
import hmac
import os
import re
from config import (
    PASSWORD_MIN_LENGTH, 
    PASSWORD_REQUIRE_UPPERCASE,
    PASSWORD_REQUIRE_LOWERCASE,
    PASSWORD_REQUIRE_DIGIT,
    PASSWORD_REQUIRE_SPECIAL
)

PBKDF2_ITERATIONS = 200000


def hash_password(password):
    """Hash a password with a random salt (PBKDF2-SHA256)."""
    salt = os.urandom(16)
    digest = hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'), salt, PBKDF2_ITERATIONS)
    return f"pbkdf2${PBKDF2_ITERATIONS}${salt.hex()}${digest.hex()}"


def _legacy_hash(password):
    """Old unsalted SHA-256 hash. Only used to check passwords saved before the upgrade."""
    return hashlib.sha256(password.encode()).hexdigest()


def needs_rehash(stored_hash):
    """True if the stored hash is in the old format and should be upgraded."""
    return not str(stored_hash).startswith("pbkdf2$")


def validate_password(password):
    """
    Validate password against security requirements
    Returns: (is_valid, error_message)
    """
    if len(password) < PASSWORD_MIN_LENGTH:
        return False, f"Password must be at least {PASSWORD_MIN_LENGTH} characters long"
    
    if PASSWORD_REQUIRE_UPPERCASE and not re.search(r'[A-Z]', password):
        return False, "Password must contain at least one uppercase letter"
    
    if PASSWORD_REQUIRE_LOWERCASE and not re.search(r'[a-z]', password):
        return False, "Password must contain at least one lowercase letter"
    
    if PASSWORD_REQUIRE_DIGIT and not re.search(r'\d', password):
        return False, "Password must contain at least one digit"
    
    if PASSWORD_REQUIRE_SPECIAL and not re.search(r'[!@#$%^&*(),.?":{}|<>]', password):
        return False, "Password must contain at least one special character (!@#$%^&*(),.?\":{}|<>)"
    
    return True, ""

def verify_password(password, stored_hash):
    """Verify a password against a stored hash (new or old format)."""
    stored_hash = str(stored_hash or "")
    if stored_hash.startswith("pbkdf2$"):
        try:
            _, iterations, salt_hex, digest_hex = stored_hash.split("$")
            digest = hashlib.pbkdf2_hmac('sha256', password.encode('utf-8'),
                                         bytes.fromhex(salt_hex), int(iterations))
            return hmac.compare_digest(digest.hex(), digest_hex)
        except (ValueError, TypeError):
            return False
    return hmac.compare_digest(_legacy_hash(password), stored_hash)
