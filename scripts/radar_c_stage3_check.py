"""
Radar C Stage 3 Diagnostic - DART Verification
Check which stocks pass the DART financial filters
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

import os
from dotenv import load_dotenv
load_dotenv()

DART_API_KEY = os.environ.get("DART_API_KEY", "")

# Stage 2 passed stocks (from previous diagnostic)
STAGE2_PASSED = [
    ("005930", "삼성전자"),
    ("000660", "SK하이닉스"),
    ("005935", "삼성전자우"),
    ("402340", "SK스퀘어"),
    ("005380", "현대차"),
    ("373220", "LG에너지솔루션"),
    ("034020", "두산에너빌리티"),
    ("028260", "삼성물산"),
    ("329180", "HD현대중공업"),
    ("009150", "삼성전기"),
    ("032830", "삼성생명"),
    ("105560", "KB금융"),
    ("006400", "삼성SDI"),
    ("012330", "현대모비스"),
    ("267260", "HD현대일렉트릭"),
    ("055550", "신한지주"),
    ("006800", "미래에셋증권"),
    ("010120", "LS ELECTRIC"),
    ("034730", "SK"),
    ("005490", "POSCO홀딩스"),
    ("298040", "효성중공업"),
    ("042700", "한미반도체"),
    ("086790", "하나금융지주"),
    ("009540", "HD한국조선해양"),
]

# Import the DataLoader from Radar_C
from datetime import date
import OpenDartReader as DartReader
import sqlite3
import json
from datetime import datetime

class SimpleDartLoader:
    def __init__(self, dart_api_key: str):
        self.dart_api_key = dart_api_key
        self.dart = DartReader(dart_api_key)
        self._fundamental_cache = {}
        
    def get_dart_financials(self, code: str) -> dict:
        """Simplified version of DataLoader.get_dart_financials"""
        if code in self._fundamental_cache:
            return self._fundamental_cache[code]
            
        # Try cache first
        try:
            with sqlite3.connect("fundamentals_cache.db") as conn:
                cur = conn.cursor()
                cur.execute("SELECT data, updated_at FROM fundamentals WHERE code = ?", (code,))
                row = cur.fetchone()
                if row:
                    data = json.loads(row[0])
                    if "ttm_fcf" in data and (datetime.now() - datetime.strptime(row[1], "%Y-%m-%d")).days < 7:
                        self._fundamental_cache[code] = data
                        return data
        except:
            pass
            
        # If not in cache, return error (we don't want to hit DART API repeatedly)
        result = {
            "quarterly": [],
            "ttm_fcf": None,
            "ttm_icr": None,
            "ttm_opm": None,
            "error": True,
            "cache_miss": True
        }
        self._fundamental_cache[code] = result
        return result

def main():
    print("=" * 80)
    print("Radar C Stage 3 Diagnostic - DART Verification")
    print("=" * 80)
    
    if not DART_API_KEY:
        print("\n⚠️  DART_API_KEY not found in .env")
        print("Cannot perform DART verification without API key")
        return
    
    loader = SimpleDartLoader(DART_API_KEY)
    
    print(f"\n[Stage 3] Checking DART financials for {len(STAGE2_PASSED)} stocks...")
    print("\nFilter conditions:")
    print("  1. 2분기 연속 QoQ 영업이익 증가")
    print("  2. TTM FCF > 0")
    print("  3. 이자보상배율 (ICR) >= 3.0")
    print("  4. TTM 영업이익률 (OPM) >= 30%")
    
    results = []
    for code, name in STAGE2_PASSED:
        fin = loader.get_dart_financials(code)
        
        if fin.get("cache_miss"):
            results.append({
                "code": code,
                "name": name,
                "pass": False,
                "reason": "Not in cache (would require DART API call)"
            })
            continue
            
        if fin.get("error"):
            results.append({
                "code": code,
                "name": name,
                "pass": False,
                "reason": "DART error"
            })
            continue
        
        # Check conditions
        reasons = []
        
        # Condition 1: 2분기 연속 QoQ OP 증가
        qs = fin.get("quarterly", [])
        qoq_pass = False
        if len(qs) >= 3:
            q0_op = qs[0].get("op")
            q1_op = qs[1].get("op")
            q2_op = qs[2].get("op")
            if q0_op and q1_op and q2_op:
                qoq_pass = q0_op > q1_op and q1_op > q2_op
                if not qoq_pass:
                    reasons.append(f"QoQ OP not increasing (Q0={q0_op:.0f}, Q1={q1_op:.0f}, Q2={q2_op:.0f})")
            else:
                reasons.append("Missing quarterly OP data")
        else:
            reasons.append(f"Insufficient quarters ({len(qs)} < 3)")
        
        # Condition 2: TTM FCF > 0
        ttm_fcf = fin.get("ttm_fcf", 0)
        fcf_pass = ttm_fcf > 0
        if not fcf_pass:
            reasons.append(f"TTM FCF <= 0 ({ttm_fcf:.0f})")
        
        # Condition 3: ICR >= 3.0
        ttm_icr = fin.get("ttm_icr", 0)
        icr_pass = ttm_icr >= 3.0
        if not icr_pass:
            reasons.append(f"ICR < 3.0 ({ttm_icr:.2f})")
        
        # Condition 4: OPM >= 30%
        ttm_opm = fin.get("ttm_opm", 0)
        opm_pass = ttm_opm >= 0.30
        if not opm_pass:
            reasons.append(f"OPM < 30% ({ttm_opm*100:.1f}%)")
        
        passed = qoq_pass and fcf_pass and icr_pass and opm_pass
        
        results.append({
            "code": code,
            "name": name,
            "pass": passed,
            "ttm_fcf": ttm_fcf,
            "ttm_icr": ttm_icr,
            "ttm_opm": ttm_opm * 100 if ttm_opm else 0,
            "reason": "; ".join(reasons) if reasons else "PASS"
        })
    
    # Print results
    print("\n" + "=" * 80)
    print("Stage 3 Results")
    print("=" * 80)
    
    passed_stocks = [r for r in results if r["pass"]]
    failed_stocks = [r for r in results if not r["pass"]]
    
    print(f"\n✅ PASSED ({len(passed_stocks)} stocks):")
    if passed_stocks:
        for r in passed_stocks:
            print(f"  {r['code']} {r['name']:20s} | FCF={r['ttm_fcf']:>12.0f} | ICR={r['ttm_icr']:>6.2f} | OPM={r['ttm_opm']:>6.1f}%")
    else:
        print("  None")
    
    print(f"\n❌ FAILED ({len(failed_stocks)} stocks):")
    for r in failed_stocks:
        print(f"  {r['code']} {r['name']:20s} | {r['reason']}")
    
    print("\n" + "=" * 80)
    print("SUMMARY")
    print("=" * 80)
    print(f"Stage 2 passed:  {len(STAGE2_PASSED):>3} stocks")
    print(f"Stage 3 passed:  {len(passed_stocks):>3} stocks")
    print(f"Stage 3 failed:  {len(failed_stocks):>3} stocks")

if __name__ == "__main__":
    main()
