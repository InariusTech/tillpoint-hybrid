# Setup guide

## 1. Supabase

1. Make a project at supabase.com. Pick a region close to you.
2. Open the SQL editor. Paste and run `supabase/migrations/0001_init.sql`, then `0002_reports.sql`.
3. Go to Authentication, Users. Add two users with a password:
   - the owner (your own email)
   - the shop computer (any email you control, for example `shop-sync@yourdomain.com`)
4. Go to Project Settings, API. Copy the project URL and the `anon` public key.

## 2. Owner web app

1. Edit `web/config.js` with the URL and anon key.
2. Deploy the `web` folder. On Vercel or Netlify, choose the `web` folder as the root. There is no build command.
3. Open the site and sign in as the owner. Enter the shop name when asked.
4. Open Settings and copy the shop ID.

## 3. Connect the shop

1. In the SQL editor run this (change the shop ID and email):
   `insert into shop_members (shop_id, user_id, role) select 'SHOP-ID', id, 'agent' from auth.users where email = 'shop-sync@yourdomain.com';`
2. On the shop server, copy the `agent` folder next to the POS folder.
3. Install the packages: `pip install -r requirements.txt`
4. Copy `agent_config.example.py` to `agent_config.py`. Fill in the URL, anon key, shop computer login, shop ID and the same MySQL details the POS uses.
5. Run `python run_sync.py --once`. You should see `synced`.
6. Double click `start_sync.bat`. Leave the window open, or add it to Windows startup.

## Notes

- The agent only reads the shop database. The only changes it makes are the ones the owner sends (price changes and cashier approvals), and each one is written to the shop's activity log.
- If the internet drops, the shop keeps working. The agent catches up by itself.
- Sales made before split payments are added show as "Not recorded" in the payment chart.
