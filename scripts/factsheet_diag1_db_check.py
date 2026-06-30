"""
FACTSHEET-DIAG-1: SQLite DB Financial Data Check

Diagnostic script to check which of the 13 Basic Factsheet stocks have financial data in stock_database.db.
"""

import sqlite3
import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

import config

# 13 stocks from AQ-CLEANUP-5 verification
STOCKS = [
    ("나라스페이스테크놀로지", "478340"),
    ("씨케이솔루션", "480370"),
    ("엠엑스로보틱스", "007820"),
    ("오로스테크놀로지", "322310"),
    ("우원개발", "046940"),
    ("제룡산업", "147830"),
    ("진흥기업", "002780"),
    ("카카오페이", "377300"),
    ("포바이포", "389140"),
    ("동아엘텍", "088130"),
    ("파마리서치", "214450"),
    ("SK스퀘어", "402340"),
    ("SK하이닉스", "000660"),
]

def check_db_financials():
    """Check SQLite DB for financial data."""
    db_path = config.DB_PATH
    
    if not db_path.exists():
        print(f"❌ Database not found: {db_path}")
        return
    
    print(f"✅ Database found: {db_path}\n")
    
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    # Get table names
    cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
    tables = [row[0] for row in cursor.fetchall()]
    print(f"📊 Tables in database: {', '.join(tables)}\n")
    
    # Check if financials table exists
    if 'financials' not in tables:
        print("❌ 'financials' table not found in database")
        conn.close()
        return
    
    # Get schema
    cursor.execute("PRAGMA table_info(financials)")
    columns = [row[1] for row in cursor.fetchall()]
    print(f"📋 Columns in 'financials' table: {', '.join(columns)}\n")
    
    # Check each stock
    print("=" * 100)
    print(f"{'종목명':<20} {'종목코드':<10} {'DB Records':<12} {'Latest Year':<12} {'Latest Report':<15} {'Account Items':<15}")
    print("=" * 100)
    
    results = []
    
    for name, code in STOCKS:
        # Schema: code, year, report_code, account_nm, thstrm_amount, frmtrm_amount, bfefrmtrm_amount
        # Try to find by code
        cursor.execute("""
            SELECT code, year, report_code, account_nm, thstrm_amount
            FROM financials 
            WHERE code = ?
            ORDER BY year DESC, report_code DESC
        """, (code,))
        
        rows = cursor.fetchall()
        
        if rows:
            # Get latest year and report
            latest_year = rows[0][1]
            latest_report = rows[0][2]
            
            # Count unique account items
            cursor.execute("""
                SELECT COUNT(DISTINCT account_nm)
                FROM financials
                WHERE code = ?
            """, (code,))
            account_count = cursor.fetchone()[0]
            
            # Check for key accounts (매출액, 영업이익, 당기순이익)
            cursor.execute("""
                SELECT DISTINCT account_nm
                FROM financials
                WHERE code = ?
                AND (account_nm LIKE '%매출%' OR account_nm LIKE '%영업이익%' OR account_nm LIKE '%당기순이익%')
            """, (code,))
            key_accounts = [row[0] for row in cursor.fetchall()]
            
            has_revenue = any('매출' in acc for acc in key_accounts)
            has_op = any('영업이익' in acc for acc in key_accounts)
            has_ni = any('당기순이익' in acc for acc in key_accounts)
            
            if has_revenue and has_op and has_ni:
                status = "✅ Complete"
            elif has_revenue or has_op:
                status = "⚠️ Partial"
            else:
                status = "❌ No Key Data"
            
            results.append({
                "name": name,
                "code": code,
                "db_records": len(rows),
                "latest_year": latest_year,
                "latest_report": latest_report,
                "account_count": account_count,
                "has_revenue": has_revenue,
                "has_op": has_op,
                "has_ni": has_ni,
                "status": status
            })
            
            report_label = {'11013': '1Q', '11012': '2Q', '11014': '3Q', '11011': '4Q'}.get(latest_report, latest_report)
            print(f"{name:<20} {code:<10} {len(rows):<12} {latest_year:<12} {report_label:<15} {account_count:<15}")
        else:
            results.append({
                "name": name,
                "code": code,
                "db_records": 0,
                "latest_year": "N/A",
                "latest_report": "N/A",
                "account_count": 0,
                "has_revenue": False,
                "has_op": False,
                "has_ni": False,
                "status": "❌ Missing"
            })
            print(f"{name:<20} {code:<10} {0:<12} {'N/A':<12} {'N/A':<15} {0:<15}")
    
    print("=" * 100)
    
    # Summary
    complete = sum(1 for r in results if r['status'] == "✅ Complete")
    partial = sum(1 for r in results if r['status'] == "⚠️ Partial")
    no_key = sum(1 for r in results if r['status'] == "❌ No Key Data")
    missing = sum(1 for r in results if r['status'] == "❌ Missing")
    
    print(f"\n📊 Summary:")
    print(f"  ✅ Complete data (매출+영업이익+당기순이익): {complete}/13")
    print(f"  ⚠️ Partial data (일부 항목만): {partial}/13")
    print(f"  ❌ No key data (핵심 항목 없음): {no_key}/13")
    print(f"  ❌ Missing from DB: {missing}/13")
    
    # Detailed breakdown
    print(f"\n📋 Detailed Status:")
    for r in results:
        rev_mark = "✓" if r['has_revenue'] else "✗"
        op_mark = "✓" if r['has_op'] else "✗"
        ni_mark = "✓" if r['has_ni'] else "✗"
        print(f"  {r['name']:<20} {r['code']:<10} | 매출:{rev_mark} 영업이익:{op_mark} 당기순이익:{ni_mark} | {r['status']}")
    
    conn.close()
    
    return results


if __name__ == "__main__":
    print("FACTSHEET-DIAG-1: SQLite DB Financial Data Check\n")
    check_db_financials()
