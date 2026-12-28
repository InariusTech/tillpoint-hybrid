# TillPoint

By InariusTech.

A desktop point of sale system for supermarkets. Python, Tkinter and MySQL. Works offline on a local network, so several cashier computers can share one server.

## Features

- Barcode scanning and live partial name search at checkout
- Cost price saved on every sale, so old profit never changes when prices change
- Price change history with old price, new price, date and admin
- Reports by Today, Yesterday, This Week, Last Week, This Month, Last Month, This Year or a custom range, with CSV and PDF export
- Cashier management: rename, reset password, suspend, reactivate, archive
- Duplicate product warning when adding stock
- Resizable table columns that are remembered
- Low stock list, customers, thermal receipts, backup and restore

## Setup

1. Install Python 3.12 or newer and MySQL Server 8.
2. `pip install -r requirements.txt`
3. Copy `config.example.py` to `config.py` and fill in the store details and database password.
4. On the server computer run `python server_setup.py` once.
5. `python main.py`

On other computers, set `host` in `config.py` to the server's IP address.

The database upgrades itself on start, and older backups are migrated when restored.

## Notes

Receipt width is set by `PAPER_WIDTH_MM` in `utils/receipt_printer.py` (80 or 58).

## What is new in this version

- Split payments: cash, POS and transfer on one sale
- End of day cash up with shortage and overage
- Hold a sale and bring it back (F4)
- Returns and refunds with admin approval
- Expiry date, reorder level and category per item

## Tests

    pip install pytest
    python -m pytest tests/test_features.py

`tests/gui_smoke.py` drives the cashier screen and needs a display (use `xvfb-run` on Linux).
