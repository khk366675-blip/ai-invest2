import re
import FinanceDataReader as fdr
from datetime import datetime
import pandas as pd

def get_stock_code(name: str) -> dict:
    import config

    df = pd.DataFrame()
    cache_file = config._ROOT / "market_listing_cache.csv"

    try:
        df = fdr.StockListing("KRX")
        df.to_csv(cache_file, index=False, encoding='utf-8-sig')
    except Exception as e:
        if cache_file.exists():
            df = pd.read_csv(cache_file, dtype={'Code': str, 'code': str})
        else:
            raise ValueError(f"Failed to fetch KRX listing and no local cache found: {e}")

    name_col = 'Name' if 'Name' in df.columns else 'name'
    code_col = 'Code' if 'Code' in df.columns else 'code'

    # 정확 일치 우선 — "유비쿼스" 입력 시 "유비쿼스홀딩스"를 잡지 않도록
    exact = df[df[name_col] == name]
    if not exact.empty:
        match = exact
    else:
        match = df[df[name_col].str.contains(name, na=False)]
        if match.empty:
            raise ValueError(f"Stock '{name}' not found in KRX listing.")

    row = match.iloc[0]
    code = str(row.get(code_col, '')).zfill(6)
    exact_name = str(row.get(name_col, name))

    market_cap = 0
    shares = 0

    if 'Marcap' in row and pd.notna(row['Marcap']):
        market_cap = int(row['Marcap'])
    if 'Stocks' in row and pd.notna(row['Stocks']):
        shares = int(row['Stocks'])

    # 우선주(예: 삼성전자우, 현대차2우B) 주식수 합산 — 시가총액·PER·PBR 정확도 향상
    pref_pattern = re.compile(r'^' + re.escape(exact_name) + r'\d*우[B]*$')
    pref_rows = df[df[name_col].str.match(pref_pattern, na=False)]
    for _, pref_row in pref_rows.iterrows():
        if 'Stocks' in pref_row and pd.notna(pref_row['Stocks']):
            shares += int(pref_row['Stocks'])
        if 'Marcap' in pref_row and pd.notna(pref_row['Marcap']):
            market_cap += int(pref_row['Marcap'])
            
    # Handle NaNs from pandas
    def _clean(val):
        if pd.isna(val): return ""
        return val
    
    market_col = 'Market' if 'Market' in df.columns else ('market' if 'market' in df.columns else None)
    
    return {
        "name": _clean(row.get(name_col, name)),
        "code": code,
        "market": _clean(row.get(market_col, '')) if market_col else "",
        "sector": _clean(row.get('Sector', '')),
        "industry": _clean(row.get('Industry', '')),
        "listing_date": str(_clean(row.get('ListingDate', ''))).split(' ')[0],
        "market_cap": market_cap,
        "shares": shares
    }
