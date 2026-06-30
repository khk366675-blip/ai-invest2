"""
FACTSHEET-DIAG-1: Check actual account names in DB for "No Key Data" stocks

This will help us understand why the account name matching is failing.
"""

import sqlite3
import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

import config

# Stocks with DB records but no key data match
NO_KEY_DATA_STOCKS = [
    ("씨케이솔루션", "480370"),
    ("엠엑스로보틱스", "007820"),
    ("오로스테크놀로지", "322310"),
    ("포바이포", "389140"),
    ("동아엘텍", "088130"),
]

def check_account_names():
    """Check actual account names in DB."""
    db_path = config.DB_PATH
    
    if not db_path.exists():
        print(f"❌ Database not found: {db_path}")
        return
    
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    for name, code in NO_KEY_DATA_STOCKS:
        print(f"\n{'='*80}")
        print(f"📊 {name} ({code})")
        print(f"{'='*80}")
        
        # Get all unique account names for this stock
        cursor.execute("""
            SELECT DISTINCT account_nm
            FROM financials
            WHERE code = ?
            ORDER BY account_nm
        """, (code,))
        
        accounts = [row[0] for row in cursor.fetchall()]
        
        if accounts:
            print(f"\n✅ Found {len(accounts)} unique account names:")
            for acc in accounts:
                print(f"  - {acc}")
        else:
            print(f"\n❌ No account names found")
        
        # Check for revenue-like accounts
        print(f"\n🔍 Revenue-like accounts:")
        revenue_keywords = ['매출', '수익', 'Revenue', 'Sales']
        for keyword in revenue_keywords:
            cursor.execute("""
                SELECT DISTINCT account_nm
                FROM financials
                WHERE code = ? AND account_nm LIKE ?
            """, (code, f'%{keyword}%'))
            matches = [row[0] for row in cursor.fetchall()]
            if matches:
                print(f"  '{keyword}': {', '.join(matches)}")
        
        # Check for operating income-like accounts
        print(f"\n🔍 Operating Income-like accounts:")
        op_keywords = ['영업이익', '영업손익', 'Operating', 'EBIT']
        for keyword in op_keywords:
            cursor.execute("""
                SELECT DISTINCT account_nm
                FROM financials
                WHERE code = ? AND account_nm LIKE ?
            """, (code, f'%{keyword}%'))
            matches = [row[0] for row in cursor.fetchall()]
            if matches:
                print(f"  '{keyword}': {', '.join(matches)}")
        
        # Check for net income-like accounts
        print(f"\n🔍 Net Income-like accounts:")
        ni_keywords = ['당기순이익', '당기순손익', '순이익', 'Net Income', 'Profit']
        for keyword in ni_keywords:
            cursor.execute("""
                SELECT DISTINCT account_nm
                FROM financials
                WHERE code = ? AND account_nm LIKE ?
            """, (code, f'%{keyword}%'))
            matches = [row[0] for row in cursor.fetchall()]
            if matches:
                print(f"  '{keyword}': {', '.join(matches)}")
    
    conn.close()


if __name__ == "__main__":
    print("FACTSHEET-DIAG-1: Account Names Check\n")
    check_account_names()
