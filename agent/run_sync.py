"""TillPoint sync agent. Run this on the shop server computer.

    python run_sync.py          keep syncing every few seconds
    python run_sync.py --once   sync one time and exit
"""
import sys
import time

import mysql.connector

import agent_config as cfg
from tillpoint_sync.cloud import Cloud
from tillpoint_sync.commands import process
from tillpoint_sync.sync import Syncer


def connect():
    return mysql.connector.connect(**cfg.DB_CONFIG)


def cycle(cloud):
    conn = connect()
    try:
        process(conn, cloud, cfg.SHOP_ID)
        Syncer(conn, cloud, cfg.SHOP_ID, tz=cfg.SHOP_TIMEZONE, reorder_level=cfg.LOW_STOCK_THRESHOLD).run_once()
    finally:
        conn.close()


def main():
    cloud = Cloud(cfg.SUPABASE_URL, cfg.SUPABASE_ANON_KEY, cfg.AGENT_EMAIL, cfg.AGENT_PASSWORD)
    once = "--once" in sys.argv
    delay = 5
    while True:
        try:
            cycle(cloud)
            print(time.strftime("%H:%M:%S"), "synced")
            delay = cfg.SYNC_EVERY_SECONDS
        except Exception as exc:
            # No internet is normal. The shop keeps selling and we try again.
            print(time.strftime("%H:%M:%S"), "waiting:", exc)
            delay = min(delay * 2, 300)
        if once:
            return
        time.sleep(delay)


if __name__ == "__main__":
    main()
