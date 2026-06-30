"""
Radar C Diagnostic Script
Radar-DIAG-1: 각 필터 단계별 통과 종목 추적
"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent.parent))

import FinanceDataReader as fdr
import pandas as pd
from datetime import date, timedelta
import json

def main():
    print("=" * 80)
    print("Radar C Diagnostic - Filter Stage Analysis")
    print("=" * 80)
    
    # Load market data
    frames = []
    for market in ["KOSPI", "KOSDAQ"]:
        raw = fdr.StockListing(market)
        if raw is not None and not raw.empty:
            raw = raw.rename(columns={"Code": "code", "Name": "name", "Marcap": "mktcap"})
            raw["market"] = market
            raw["code"] = raw["code"].astype(str).str.zfill(6)
            raw["mktcap_억"] = pd.to_numeric(raw["mktcap"], errors="coerce").fillna(0) / 1e8
            frames.append(raw[["code", "name", "mktcap_억", "market"]])
    
    df = pd.concat(frames, ignore_index=True)
    
    # Stage 0: Total universe
    print(f"\n[Stage 0] Total Universe: {len(df)} stocks")
    
    # Stage 1: Top 30 by market cap
    ENGINE_1C_TOP_N = 30
    step1_codes = df.nlargest(ENGINE_1C_TOP_N, "mktcap_억")
    print(f"\n[Stage 1] Top {ENGINE_1C_TOP_N} by Market Cap: {len(step1_codes)} stocks")
    print("\nTop 30 stocks:")
    print(step1_codes[["code", "name", "mktcap_억", "market"]].to_string(index=False))
    
    # Stage 2: MA60 and drawdown filter
    print(f"\n[Stage 2] Checking MA60 and Drawdown Filter...")
    base_date = date.today()
    start_date = base_date - timedelta(days=365 * 2)
    
    step2_results = []
    for _, row in step1_codes.iterrows():
        code = row["code"]
        name = row["name"]
        try:
            price_df = fdr.DataReader(code, start=start_date.strftime("%Y-%m-%d"), end=base_date.strftime("%Y-%m-%d"))
            if price_df.empty or len(price_df) < 60:
                step2_results.append({"code": code, "name": name, "pass": False, "reason": "Insufficient data"})
                continue
            
            close = price_df["Close"].iloc[-1]
            ma60 = price_df["Close"].rolling(60).mean().iloc[-1]
            above_ma60 = close > ma60
            
            h1y = price_df.iloc[-252:]["High"].max() if len(price_df) >= 252 else price_df["High"].max()
            drawdown = (close - h1y) / h1y if h1y > 0 else 0
            drawdown_ok = drawdown >= -0.15
            
            passed = above_ma60 and drawdown_ok
            reason = []
            if not above_ma60:
                reason.append(f"Below MA60 (close={close:.0f}, ma60={ma60:.0f})")
            if not drawdown_ok:
                reason.append(f"Drawdown too deep ({drawdown*100:.1f}%)")
            
            step2_results.append({
                "code": code,
                "name": name,
                "pass": passed,
                "close": close,
                "ma60": ma60,
                "drawdown_pct": drawdown * 100,
                "reason": "; ".join(reason) if reason else "PASS"
            })
        except Exception as e:
            step2_results.append({"code": code, "name": name, "pass": False, "reason": f"Error: {str(e)}"})
    
    step2_df = pd.DataFrame(step2_results)
    passed_step2 = step2_df[step2_df["pass"] == True]
    
    print(f"\n[Stage 2] Results: {len(passed_step2)} / {len(step2_df)} passed")
    print("\nAll Stage 2 results:")
    print(step2_df.to_string(index=False))
    
    print(f"\n[Stage 2] Stocks passing to Stage 3 (DART verification):")
    if len(passed_step2) > 0:
        print(passed_step2[["code", "name"]].to_string(index=False))
    else:
        print("None")
    
    # Summary
    print("\n" + "=" * 80)
    print("SUMMARY")
    print("=" * 80)
    print(f"Stage 0 (Universe):        {len(df):>6} stocks")
    print(f"Stage 1 (Top 30 mktcap):   {len(step1_codes):>6} stocks")
    print(f"Stage 2 (MA60 + Drawdown): {len(passed_step2):>6} stocks")
    print(f"Stage 3 (DART verify):     {'  TBD'} (requires DART API)")
    
    # Save results
    output_path = Path(__file__).parent / "radar_c_diagnostic_results.json"
    results = {
        "stage0_total": len(df),
        "stage1_top30": step1_codes[["code", "name", "mktcap_억"]].to_dict(orient="records"),
        "stage2_results": step2_results,
        "stage2_passed": len(passed_step2)
    }
    with open(output_path, "w", encoding="utf-8") as f:
        json.dump(results, f, ensure_ascii=False, indent=2)
    print(f"\nResults saved to: {output_path}")

if __name__ == "__main__":
    main()
