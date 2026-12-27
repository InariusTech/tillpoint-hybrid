# Copy this file to agent_config.py and fill it in. Never share agent_config.py.

SUPABASE_URL = "https://YOUR-PROJECT.supabase.co"
SUPABASE_ANON_KEY = "YOUR_PUBLIC_ANON_KEY"

# The shop's own sync login (created in Supabase, then added with add_agent).
AGENT_EMAIL = "shop-sync@example.com"
AGENT_PASSWORD = "CHANGE_ME"
SHOP_ID = "00000000-0000-0000-0000-000000000000"

SHOP_TIMEZONE = "Africa/Lagos"
SYNC_EVERY_SECONDS = 20
LOW_STOCK_THRESHOLD = 10

# Same MySQL settings the POS uses (read from the POS config.py).
DB_CONFIG = {
    "host": "localhost",
    "port": 3306,
    "user": "pos_admin",
    "password": "CHANGE_ME",
    "database": "pos_system",
}
