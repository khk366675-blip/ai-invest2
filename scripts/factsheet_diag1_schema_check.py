"""
FACTSHEET-DIAG-1: Check actual database schema and data format

The DB appears to have a different schema than expected.
"""

import sqlite3
import sys
from pathlib import Path
import json

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

import config

def check_schema():
    """Check actual database schema and sample data."""
    db_path = config.DB_PATH
    
    if not db_path.exists():
        print(f"❌ Database not found: {db_path}")
        return
    
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    # Get full schema
    print("="*80)
    print("📋 FINANCIALS TABLE SCHEMA")
    print("="*80)
    cursor.execute("PRAGMA table_info(financials)")
    schema = cursor.fetchall()
    for col in schema:
        print(f"  {col[1]:<20} {col[2]:<15} (nullable: {not col[3]})")
    
    # Get sample data from a stock with data
    print("\n"+"="*80)
    print("📊 SAMPLE DATA: 동아엘텍 (088130)")
    print("="*80)
    
    cursor.execute("""
        SELECT *
        FROM financials
        WHERE code = '088130'
        LIMIT 5
    """)
    
    rows = cursor.fetchall()
    col_names = [desc[0] for desc in cursor.description]
    
    print(f"\nColumns: {', '.join(col_names)}\n")
    
    for i, row in enumerate(rows, 1):
        print(f"Row {i}:")
        for col_name, value in zip(col_names, row):
            print(f"  {col_name:<20} = {value}")
        print()
    
    # Check if there's a different table structure
    print("="*80)
    print("📊 CHECKING OTHER TABLES")
    print("="*80)
    
    cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
    tables = [row[0] for row in cursor.fetchall()]
    
    for table in tables:
        cursor.execute(f"SELECT COUNT(*) FROM {table}")
        count = cursor.fetchone()[0]
        print(f"  {table:<30} {count:>10} rows")
    
    # Check stocks table
    print("\n"+"="*80)
    print("📋 STOCKS TABLE SCHEMA")
    print("="*80)
    cursor.execute("PRAGMA table_info(stocks)")
    schema = cursor.fetchall()
    for col in schema:
        print(f"  {col[1]:<20} {col[2]:<15}")
    
    # Sample from stocks table
    print("\n"+"="*80)
    print("📊 SAMPLE DATA: STOCKS TABLE (동아엘텍)")
    print("="*80)
    
    cursor.execute("""
        SELECT *
        FROM stocks
        WHERE code = '088130'
        LIMIT 1
    """)
    
    row = cursor.fetchone()
    if row:
        col_names = [desc[0] for desc in cursor.description]
        for col_name, value in zip(col_names, row):
            # If value looks like JSON, pretty print it
            if isinstance(value, str) and (value.startswith('{') or value.startswith('[')):
                try:
                    parsed = json.loads(value)
                    print(f"  {col_name}:")
                    print(f"    {json.dumps(parsed, indent=4, ensure_ascii=False)[:500]}")
                except:
                    print(f"  {col_name:<20} = {str(value)[:100]}")
            else:
                print(f"  {col_name:<20} = {value}")
    
    conn.close()


if __name__ == "__main__":
    print("FACTSHEET-DIAG-1: Schema Check\n")
    check_schema()
