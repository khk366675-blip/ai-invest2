"""
FACTSHEET-FIX-1 Task 5: Regenerate 13 Basic Factsheets
-------------------------------------------------------
Regenerate all 13 affected stocks with new SQLite fallback logic.
"""

import sys
from pathlib import Path

# Add project root to path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

import config
from stock_db.main import build_one
from obsidian.writer_basic import save_basic_factsheet
from stock_db.source_hash import generate_source_hash
import logging

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# 13 affected stocks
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

def regenerate_all():
    """Regenerate all 13 factsheets with SQLite fallback."""
    logger.info("=" * 60)
    logger.info("FACTSHEET-FIX-1 Task 5: Regenerating 13 Basic Factsheets")
    logger.info("=" * 60)
    
    results = []
    
    for i, (name, code) in enumerate(STOCKS, 1):
        logger.info(f"\n[{i}/13] Processing {name} ({code})...")
        
        try:
            # Build data with basic_only=True
            data = build_one(name, basic_only=True)
            
            if not data:
                logger.warning(f"  ✗ No data returned for {name}")
                results.append({
                    "name": name,
                    "code": code,
                    "status": "failed",
                    "reason": "No data returned"
                })
                continue
            
            # Generate source hash
            source_hash = generate_source_hash(data)
            
            # Save Basic Factsheet
            factsheet_path = save_basic_factsheet(data, source_hash)
            
            logger.info(f"  ✓ Factsheet saved: {factsheet_path}")
            
            results.append({
                "name": name,
                "code": code,
                "status": "success",
                "path": str(factsheet_path)
            })
            
        except Exception as e:
            logger.error(f"  ✗ Error processing {name}: {e}", exc_info=True)
            results.append({
                "name": name,
                "code": code,
                "status": "error",
                "reason": str(e)
            })
    
    # Summary
    logger.info("\n" + "=" * 60)
    logger.info("REGENERATION SUMMARY")
    logger.info("=" * 60)
    
    success_count = sum(1 for r in results if r["status"] == "success")
    failed_count = len(results) - success_count
    
    logger.info(f"Success: {success_count}/13")
    logger.info(f"Failed: {failed_count}/13")
    
    if failed_count > 0:
        logger.info("\nFailed stocks:")
        for r in results:
            if r["status"] != "success":
                logger.info(f"  - {r['name']} ({r['code']}): {r.get('reason', 'Unknown error')}")
    
    return results

if __name__ == "__main__":
    regenerate_all()
