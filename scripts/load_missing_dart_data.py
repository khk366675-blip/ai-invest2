"""
load_missing_dart_data.py
--------------------------
Load DART financial data for stocks missing from database.

Target stocks:
- 나라스페이스테크놀로지 (478340)
- 우원개발 (046940)
- 제룡산업 (147830)
- 진흥기업 (002780)
"""

import sys
from pathlib import Path

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent.parent))

import config
from stock_db.collectors.financial import get_corp_code, get_dart_financials
from stock_db.db.storage import save_all
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

MISSING_STOCKS = [
    ("나라스페이스테크놀로지", "478340"),
    ("우원개발", "046940"),
    ("제룡산업", "147830"),
    ("진흥기업", "002780"),
]


def load_dart_data_for_stock(name: str, code: str) -> dict:
    """
    Load DART financial data for a single stock.
    
    Returns:
        Dict with keys: success, corp_code, data, error
    """
    result = {
        'name': name,
        'code': code,
        'success': False,
        'corp_code': None,
        'data': None,
        'error': None,
        'stage': None
    }
    
    try:
        # Stage 1: Get corp code
        logger.info(f"[{name}] Getting corp code...")
        corp_code = get_corp_code(name)
        
        if not corp_code:
            result['error'] = "Corp code not found (DART name mapping failed)"
            result['stage'] = "corp_code_lookup"
            return result
        
        result['corp_code'] = corp_code
        logger.info(f"[{name}] Corp code: {corp_code}")
        
        # Stage 2: Get DART financials
        logger.info(f"[{name}] Fetching DART financials...")
        financials = get_dart_financials(corp_code)
        
        if not financials or financials.get('error'):
            result['error'] = "DART API returned empty or error response"
            result['stage'] = "dart_api_call"
            result['data'] = financials
            return result
        
        # Check if we got meaningful data
        if not financials.get('quarterly') and not financials.get('ttm_rev'):
            result['error'] = "DART returned data but no quarterly or TTM values"
            result['stage'] = "data_validation"
            result['data'] = financials
            logger.warning(f"[{name}] DART response keys: {list(financials.keys())}")
            logger.warning(f"[{name}] Quarterly count: {len(financials.get('quarterly', []))}")
            logger.warning(f"[{name}] Error flag: {financials.get('error')}")
            return result
        
        result['data'] = financials
        result['success'] = True
        result['stage'] = "complete"
        
        logger.info(f"[{name}] ✅ Successfully loaded DART data")
        logger.info(f"  - Quarterly records: {len(financials.get('quarterly', []))}")
        logger.info(f"  - TTM Rev: {financials.get('ttm_rev')}")
        logger.info(f"  - TTM OP: {financials.get('ttm_op')}")
        logger.info(f"  - TTM ROE: {financials.get('ttm_roe')}")
        
        return result
        
    except Exception as e:
        result['error'] = str(e)
        result['stage'] = "exception"
        logger.error(f"[{name}] ❌ Exception: {e}", exc_info=True)
        return result


def save_to_database(name: str, code: str, financials: dict) -> bool:
    """
    Save financial data to SQLite database.
    
    Returns:
        True if successful, False otherwise
    """
    try:
        # Build minimal data dict for save_all
        data = {
            'info': {'name': name, 'code': code},
            'financials': financials,
            'price': None,
            'investor': None,
            'market_data': {},
            'pykrx_fund': {},
            'valuation': {},
            'disclosures': [],
            'news': [],
        }
        
        save_all(data)
        logger.info(f"[{name}] ✅ Saved to database")
        return True
        
    except Exception as e:
        logger.error(f"[{name}] ❌ Failed to save to database: {e}", exc_info=True)
        return False


def main():
    """Main script."""
    print("=" * 80)
    print("LOAD MISSING DART DATA")
    print("=" * 80)
    print(f"Target stocks: {len(MISSING_STOCKS)}\n")
    
    results = []
    
    for name, code in MISSING_STOCKS:
        print(f"\n{'='*80}")
        print(f"Processing: {name} ({code})")
        print(f"{'='*80}")
        
        # Load DART data
        result = load_dart_data_for_stock(name, code)
        results.append(result)
        
        # Save to database if successful
        if result['success']:
            saved = save_to_database(name, code, result['data'])
            result['saved'] = saved
        else:
            result['saved'] = False
            print(f"[FAIL] Failed at stage: {result['stage']}")
            print(f"       Error: {result['error']}")
    
    # Print summary
    print("\n" + "=" * 80)
    print("SUMMARY")
    print("=" * 80)
    
    print(f"\n{'종목명':<20} {'종목코드':<10} {'Corp Code':<10} {'Stage':<20} {'Saved':<10} {'Status'}")
    print("-" * 80)
    
    for r in results:
        corp_code_str = r['corp_code'] or "-"
        stage_str = r['stage'] or "-"
        saved_str = "[OK]" if r['saved'] else "[FAIL]"
        status_str = "[OK] Success" if r['success'] else f"[FAIL] {r['error'][:30]}"
        
        print(f"{r['name']:<20} {r['code']:<10} {corp_code_str:<10} {stage_str:<20} {saved_str:<10} {status_str}")
    
    # Statistics
    success_count = sum(1 for r in results if r['success'])
    saved_count = sum(1 for r in results if r.get('saved'))
    
    print(f"\n📊 Statistics:")
    print(f"  Total stocks: {len(results)}")
    print(f"  DART data loaded: {success_count}/{len(results)}")
    print(f"  Saved to database: {saved_count}/{len(results)}")
    
    if success_count < len(results):
        print(f"\n[WARNING] {len(results) - success_count} stocks failed to load")
        print(f"          Check logs above for details")
    
    return 0 if success_count == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
