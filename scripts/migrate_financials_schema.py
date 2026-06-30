"""
migrate_financials_schema.py
-----------------------------
Migrate old format financials to new pivot format.

Old format: account_nm contains Korean names like "매출액", "영업이익"
New format: account_nm contains field names like "rev", "op", "ni"

Usage:
    python scripts/migrate_financials_schema.py              # Dry run
    python scripts/migrate_financials_schema.py --apply      # Apply migration
"""

import sqlite3
import sys
import shutil
from pathlib import Path
from datetime import datetime

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

import config

# Account name mapping: Korean → English field name
ACCOUNT_MAPPING = {
    '매출액': 'rev',
    '수익(매출액)': 'rev',
    '영업수익': 'rev',
    '영업이익': 'op',
    '영업이익(손실)': 'op',
    '당기순이익': 'ni',
    '당기순이익(손실)': 'ni',
    '영업활동으로 인한 현금흐름': 'ocf',
    '영업활동현금흐름': 'ocf',
    '자본총계': 'equity',
    '부채총계': 'debt',
    '금융비용': 'interest_exp',
    '이자비용': 'interest_exp',
    '감가상각비': 'dep',
    '유형자산감가상각비': 'dep',
    '현금및현금성자산': 'cash',
    '단기차입금': 'short_debt',
    '유동성장기부채': 'current_lt_debt',
    '유동성장기차입금': 'current_lt_debt',
    '사채': 'bonds',
    '장기차입금': 'long_debt',
}


def identify_old_format_records(conn: sqlite3.Connection) -> list[tuple]:
    """
    Identify records in old format (Korean account names).
    
    Returns:
        List of (code, year, report_code, account_nm) tuples
    """
    cursor = conn.cursor()
    
    # Get all unique account names
    cursor.execute("""
        SELECT DISTINCT account_nm
        FROM financials
    """)
    
    all_accounts = [row[0] for row in cursor.fetchall()]
    
    # Check if any Korean account names exist
    korean_accounts = [acc for acc in all_accounts if acc in ACCOUNT_MAPPING]
    
    if not korean_accounts:
        print("✅ No old format records found (all records are in new format)")
        return []
    
    print(f"📊 Found {len(korean_accounts)} Korean account names:")
    for acc in korean_accounts[:10]:  # Show first 10
        print(f"  - {acc}")
    if len(korean_accounts) > 10:
        print(f"  ... and {len(korean_accounts) - 10} more")
    
    # Get all records with Korean account names
    placeholders = ','.join('?' * len(korean_accounts))
    cursor.execute(f"""
        SELECT code, year, report_code, account_nm, COUNT(*) as count
        FROM financials
        WHERE account_nm IN ({placeholders})
        GROUP BY code, year, report_code, account_nm
    """, korean_accounts)
    
    old_records = cursor.fetchall()
    
    print(f"\n📊 Total old format records: {len(old_records)}")
    
    # Group by stock
    stocks = {}
    for code, year, report_code, account_nm, count in old_records:
        if code not in stocks:
            stocks[code] = 0
        stocks[code] += count
    
    print(f"📊 Affected stocks: {len(stocks)}")
    for code, count in list(stocks.items())[:10]:
        print(f"  - {code}: {count} records")
    if len(stocks) > 10:
        print(f"  ... and {len(stocks) - 10} more stocks")
    
    return old_records


def migrate_records(conn: sqlite3.Connection, dry_run: bool = True) -> dict:
    """
    Migrate old format records to new format.
    
    Args:
        conn: Database connection
        dry_run: If True, don't actually modify the database
        
    Returns:
        Dict with migration statistics
    """
    cursor = conn.cursor()
    
    stats = {
        'total_old': 0,
        'migrated': 0,
        'skipped': 0,
        'failed': 0,
        'errors': []
    }
    
    # Get all old format records
    korean_accounts = list(ACCOUNT_MAPPING.keys())
    placeholders = ','.join('?' * len(korean_accounts))
    
    cursor.execute(f"""
        SELECT code, year, report_code, account_nm, thstrm_amount, frmtrm_amount, bfefrmtrm_amount
        FROM financials
        WHERE account_nm IN ({placeholders})
    """, korean_accounts)
    
    old_records = cursor.fetchall()
    stats['total_old'] = len(old_records)
    
    if not old_records:
        print("✅ No records to migrate")
        return stats
    
    print(f"\n{'🔄 DRY RUN:' if dry_run else '✅ MIGRATING:'} Processing {len(old_records)} records...")
    
    for record in old_records:
        code, year, report_code, old_account_nm, thstrm, frmtrm, bfefrmtrm = record
        
        # Map to new account name
        new_account_nm = ACCOUNT_MAPPING.get(old_account_nm)
        
        if not new_account_nm:
            stats['skipped'] += 1
            continue
        
        try:
            if not dry_run:
                # Update the record
                cursor.execute("""
                    UPDATE financials
                    SET account_nm = ?
                    WHERE code = ? AND year = ? AND report_code = ? AND account_nm = ?
                """, (new_account_nm, code, year, report_code, old_account_nm))
            
            stats['migrated'] += 1
            
        except Exception as e:
            stats['failed'] += 1
            error_msg = f"Failed to migrate {code} {year} {report_code} {old_account_nm}: {e}"
            stats['errors'].append(error_msg)
            print(f"  ❌ {error_msg}")
    
    if not dry_run:
        conn.commit()
        print(f"\n✅ Migration complete: {stats['migrated']} records updated")
    else:
        print(f"\n🔄 Dry run complete: {stats['migrated']} records would be updated")
    
    return stats


def verify_migration(conn: sqlite3.Connection) -> dict:
    """
    Verify migration results.
    
    Returns:
        Dict with verification statistics
    """
    cursor = conn.cursor()
    
    # Check for remaining old format records
    korean_accounts = list(ACCOUNT_MAPPING.keys())
    placeholders = ','.join('?' * len(korean_accounts))
    
    cursor.execute(f"""
        SELECT COUNT(*) as count
        FROM financials
        WHERE account_nm IN ({placeholders})
    """, korean_accounts)
    
    remaining_old = cursor.fetchone()[0]
    
    # Check new format records
    new_accounts = list(set(ACCOUNT_MAPPING.values()))
    placeholders = ','.join('?' * len(new_accounts))
    
    cursor.execute(f"""
        SELECT COUNT(*) as count
        FROM financials
        WHERE account_nm IN ({placeholders})
    """, new_accounts)
    
    new_format_count = cursor.fetchone()[0]
    
    # Get stock coverage
    cursor.execute("""
        SELECT COUNT(DISTINCT code) as count
        FROM financials
    """)
    
    total_stocks = cursor.fetchone()[0]
    
    return {
        'remaining_old': remaining_old,
        'new_format_count': new_format_count,
        'total_stocks': total_stocks
    }


def main():
    """Main migration script."""
    import argparse
    
    parser = argparse.ArgumentParser(description='Migrate financials schema from old to new format')
    parser.add_argument('--apply', action='store_true', help='Apply migration (default is dry run)')
    args = parser.parse_args()
    
    dry_run = not args.apply
    
    print("=" * 80)
    print("FINANCIALS SCHEMA MIGRATION")
    print("=" * 80)
    print(f"Mode: {'DRY RUN (use --apply to execute)' if dry_run else 'APPLY (will modify database)'}")
    print(f"Database: {config.DB_PATH}")
    print()
    
    # Check if database exists
    if not config.DB_PATH.exists():
        print(f"❌ Database not found: {config.DB_PATH}")
        return 1
    
    # Backup database if applying
    if not dry_run:
        backup_path = config.DB_PATH.with_suffix('.bak')
        print(f"📦 Creating backup: {backup_path}")
        shutil.copy2(config.DB_PATH, backup_path)
        print(f"✅ Backup created\n")
    
    # Connect to database
    conn = sqlite3.connect(config.DB_PATH)
    
    try:
        # Step 1: Identify old format records
        print("Step 1: Identifying old format records...")
        print("-" * 80)
        old_records = identify_old_format_records(conn)
        
        if not old_records:
            print("\n✅ No migration needed - all records are already in new format")
            return 0
        
        # Step 2: Migrate
        print("\nStep 2: Migrating records...")
        print("-" * 80)
        stats = migrate_records(conn, dry_run=dry_run)
        
        # Step 3: Verify
        if not dry_run:
            print("\nStep 3: Verifying migration...")
            print("-" * 80)
            verify_stats = verify_migration(conn)
            
            print(f"\n📊 Verification Results:")
            print(f"  Remaining old format records: {verify_stats['remaining_old']}")
            print(f"  New format records: {verify_stats['new_format_count']}")
            print(f"  Total stocks with data: {verify_stats['total_stocks']}")
            
            if verify_stats['remaining_old'] > 0:
                print(f"\n⚠️ Warning: {verify_stats['remaining_old']} old format records still remain")
            else:
                print(f"\n✅ Migration successful - all records converted to new format")
        
        # Print summary
        print("\n" + "=" * 80)
        print("MIGRATION SUMMARY")
        print("=" * 80)
        print(f"Total old format records: {stats['total_old']}")
        print(f"Migrated: {stats['migrated']}")
        print(f"Skipped: {stats['skipped']}")
        print(f"Failed: {stats['failed']}")
        
        if stats['errors']:
            print(f"\nErrors:")
            for error in stats['errors'][:10]:
                print(f"  - {error}")
            if len(stats['errors']) > 10:
                print(f"  ... and {len(stats['errors']) - 10} more errors")
        
        if dry_run:
            print(f"\n🔄 This was a dry run. Use --apply to execute the migration.")
        else:
            print(f"\n✅ Migration complete!")
            print(f"📦 Backup saved to: {backup_path}")
        
        return 0
        
    except Exception as e:
        print(f"\n❌ Migration failed: {e}")
        import traceback
        traceback.print_exc()
        return 1
    finally:
        conn.close()


if __name__ == "__main__":
    sys.exit(main())
