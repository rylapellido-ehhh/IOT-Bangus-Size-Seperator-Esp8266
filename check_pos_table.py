#!/usr/bin/env python3
"""Check and initialize POS sales table in SQLite database."""

import sqlite3
import sys
from pathlib import Path

DB_FILE = Path(__file__).parent / "fish_monitor.sqlite3"

def check_pos_table():
    try:
        with sqlite3.connect(DB_FILE) as conn:
            conn.row_factory = sqlite3.Row
            
            # Check if pos_sales table exists
            cursor = conn.execute(
                "SELECT name FROM sqlite_master WHERE type='table' AND name='pos_sales'"
            )
            table_exists = cursor.fetchone() is not None
            
            if not table_exists:
                print("❌ pos_sales table DOES NOT EXIST")
                print("\nCreating pos_sales table...")
                conn.executescript("""
                    CREATE TABLE IF NOT EXISTS pos_sales (
                        id INTEGER PRIMARY KEY AUTOINCREMENT,
                        created_at TEXT NOT NULL,
                        items_json TEXT NOT NULL,
                        unit_type TEXT NOT NULL,
                        size TEXT,
                        quantity REAL NOT NULL,
                        unit_price REAL NOT NULL,
                        total_amount REAL NOT NULL,
                        currency TEXT NOT NULL DEFAULT 'PHP',
                        payment_mode TEXT NOT NULL DEFAULT 'cash'
                    );
                    CREATE INDEX IF NOT EXISTS idx_pos_sales_created_at
                        ON pos_sales(created_at DESC);
                """)
                print("✅ pos_sales table created successfully!")
                return True
            
            # Table exists, check columns
            print("✅ pos_sales table EXISTS")
            cursor = conn.execute("PRAGMA table_info(pos_sales)")
            columns = {row["name"]: row["type"] for row in cursor.fetchall()}
            
            print("\nColumns in pos_sales table:")
            for col_name in ["id", "created_at", "items_json", "unit_type", "size", "quantity", "unit_price", "total_amount", "currency", "payment_mode"]:
                if col_name in columns:
                    print(f"  ✅ {col_name}: {columns[col_name]}")
                else:
                    print(f"  ❌ {col_name}: MISSING")
            
            # Check if payment_mode column exists, add it if missing
            if "payment_mode" not in columns:
                print("\n⚠️  Adding missing payment_mode column...")
                try:
                    conn.execute(
                        "ALTER TABLE pos_sales ADD COLUMN payment_mode TEXT NOT NULL DEFAULT 'cash'"
                    )
                    print("✅ payment_mode column added!")
                except sqlite3.OperationalError as e:
                    print(f"❌ Could not add column: {e}")
                    return False
            
            # Show record count
            cursor = conn.execute("SELECT COUNT(*) FROM pos_sales")
            count = cursor.fetchone()[0]
            print(f"\nTotal POS sales records: {count}")
            
            return True
            
    except Exception as e:
        print(f"❌ Error: {e}")
        return False

if __name__ == "__main__":
    success = check_pos_table()
    sys.exit(0 if success else 1)
