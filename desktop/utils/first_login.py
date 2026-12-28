"""First login for a cashier the owner added from the phone. The cashier picks their own password."""
from utils.auth import hash_password, validate_password

PENDING_HASH = "!"


def is_pending(user):
    return bool(user.get('must_set_password')) and user.get('password_hash') == PENDING_HASH


def set_first_password(db, user_id, password, again):
    """Returns (ok, message). Only works while the account is waiting for its first password."""
    if password != again:
        return False, "The two passwords are not the same."
    ok, message = validate_password(password)
    if not ok:
        return False, message
    cur = db.cursor
    cur.execute("UPDATE users SET password_hash = %s, must_set_password = 0 "
                "WHERE id = %s AND must_set_password = 1 AND password_hash = %s",
                (hash_password(password), user_id, PENDING_HASH))
    db.conn.commit()
    if cur.rowcount != 1:
        return False, "This account already has a password."
    return True, ""
