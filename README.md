# TillPoint Cloud

The online half of TillPoint. The shop keeps selling on its own computer, even with no internet. This project copies the shop's data to the cloud so the owner can watch the business from a phone.

```
Shop computer (MySQL)  ->  sync agent  ->  Supabase (Postgres)  <-  owner web app
```

- **supabase/**: database tables, security rules and report functions
- **agent/**: small Python program that runs on the shop server and syncs every 20 seconds
- **web/**: the owner dashboard (plain HTML, CSS and JavaScript, no build step)

## What the owner can do

- See sales, profit, payments, top items and cashiers for today, yesterday, 7 days, 30 days or any dates
- See low stock and expiring items, and voided sales
- Change an item's price and approve a suspended cashier from the phone
- Everything else is view only. Cashiers have no online access.

If the shop is offline, price changes and approvals wait in the cloud and apply when the shop reconnects.

## Setup

1. Create a Supabase project. Run the three files in `supabase/migrations`, in order, in the SQL editor.
2. Create two users in Supabase Authentication: the owner, and one for the shop computer.
3. Put your project URL and anon key in `web/config.js`, then deploy the `web` folder to Vercel or Netlify.
4. Sign in as the owner and create the shop. The Settings page shows the shop ID.
5. In the SQL editor, run:
   `insert into shop_members (shop_id, user_id, role) select '<shop id>', id, 'agent' from auth.users where email = '<shop computer email>';`
6. On the shop server, copy `agent_config.example.py` to `agent_config.py`, fill it in, then run `start_sync.bat`.

Full steps are in [docs/SETUP.md](docs/SETUP.md).

## Security

- Row level security is on for every table. A signed in owner only sees their own shop.
- The shop computer uses its own login that can write shop data but cannot read other shops.
- Password hashes never leave the shop.
- The anon key in `web/config.js` is public by design. Never put the service role key anywhere in this project.

## Tests

```
npm test
sh tests/run_schema_test.sh   # needs Postgres 14 or newer installed
```

## Desktop app

The shop till lives in `desktop/` (Python, Tkinter, MySQL). See `desktop/README.md`.
The sync agent reads its database and sends sales, payments, returns and cash ups to the cloud.
