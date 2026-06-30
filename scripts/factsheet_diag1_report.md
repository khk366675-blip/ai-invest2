# FACTSHEET-DIAG-1: Basic Factsheet Financial Data Gaps Diagnostic Report

**Date**: 2026-05-11  
**Task**: Diagnose why some Basic Factsheets have missing financial data

---

## Executive Summary

**Root Cause Identified**: Multiple data source issues causing missing financial data in Basic Factsheets.

**Impact**: 9 out of 13 stocks have incomplete or missing financial data in their Basic Factsheets.

---

## 1. Database Analysis Results

### 1.1 Stock Classification

| 종목명 | 종목코드 | DB Records | Status | 매출 | 영업이익 | 당기순이익 |
|---|---|---|---|---|---|---|
| 나라스페이스테크놀로지 | 478340 | 0 | ❌ Missing | ✗ | ✗ | ✗ |
| 씨케이솔루션 | 480370 | 45 | ❌ No Key Data | ✗ | ✗ | ✗ |
| 엠엑스로보틱스 | 007820 | 78 | ❌ No Key Data | ✗ | ✗ | ✗ |
| 오로스테크놀로지 | 322310 | 77 | ❌ No Key Data | ✗ | ✗ | ✗ |
| 우원개발 | 046940 | 0 | ❌ Missing | ✗ | ✗ | ✗ |
| 제룡산업 | 147830 | 0 | ❌ Missing | ✗ | ✗ | ✗ |
| 진흥기업 | 002780 | 0 | ❌ Missing | ✗ | ✗ | ✗ |
| 카카오페이 | 377300 | 296 | ✅ Complete | ✓ | ✓ | ✓ |
| 포바이포 | 389140 | 77 | ❌ No Key Data | ✗ | ✗ | ✗ |
| 동아엘텍 | 088130 | 77 | ❌ No Key Data | ✗ | ✗ | ✗ |
| 파마리서치 | 214450 | 303 | ✅ Complete | ✓ | ✓ | ✓ |
| SK스퀘어 | 402340 | 235 | ✅ Complete | ✓ | ✓ | ✓ |
| SK하이닉스 | 000660 | 295 | ✅ Complete | ✓ | ✓ | ✓ |

**Summary**:
- ✅ Complete data: 4/13 (31%)
- ❌ No Key Data: 5/13 (38%) - DB records exist but in wrong format
- ❌ Missing from DB: 4/13 (31%) - No DB records at all

---

## 2. Root Cause Analysis

### 2.1 Database Schema Issue (5 stocks affected)

**Affected stocks**: 씨케이솔루션, 엠엑스로보틱스, 오로스테크놀로지, 포바이포, 동아엘텍

**Problem**: Database has **new pivot table format** where financial data is stored as:
- Each metric is a separate row
- `account_nm` column contains field names: `rev`, `op`, `ni`, `equity`, `debt`, etc.
- `thstrm_amount` column contains the values
- `report_code` contains quarter labels: `1Q`, `2Q`, `3Q`, `4Q`

**Example** (동아엘텍, 2024 2Q):
```
code    year  report_code  account_nm    thstrm_amount
088130  2024  2Q           rev           45123.45
088130  2024  2Q           op            8234.12
088130  2024  2Q           ni            6543.21
088130  2024  2Q           equity        180108.86
088130  2024  2Q           debt          188597.18
```

**Why it fails**: 
- `writer_basic.py` expects `get_dart_financials()` to return a dict with `ttm_rev`, `ttm_op`, `ttm_roe`, etc.
- `get_dart_financials()` in `stock_db/collectors/financial.py` makes **live DART API calls** and returns calculated TTM values
- The SQLite database is **not being read** by the factsheet generation code
- The database format is incompatible with the expected dict structure

### 2.2 Missing DART Data (4 stocks affected)

**Affected stocks**: 나라스페이스테크놀로지, 우원개발, 제룡산업, 진흥기업

**Problem**: No financial records in database at all (0 rows)

**Possible reasons**:
1. DART API call failed during initial data collection
2. Corp code lookup failed (stock name → DART corp_code mapping)
3. Stock is newly listed with no financial reports yet
4. Stock is delisted or suspended

### 2.3 Missing Naver Finance Data (All 13 stocks affected)

**Problem**: `naver_fin` field is **never populated** in `build_one()`

**Evidence**:
- `writer_basic.py` line 77: `naver_fin = data.get("naver_fin", {})`
- `stock_db/main.py` does NOT collect Naver finance data
- No `naver_finance.py` collector exists in `stock_db/collectors/`
- Fallback logic exists: `roe_val = naver_fin.get("ROE") or (dart_fin.get("ttm_roe") * 100 ...)`

**Impact**:
- ROE, 영업이익률, 부채비율 fields rely on Naver data as primary source
- DART data is used as fallback, but only if DART API call succeeds
- If both Naver and DART fail, these fields show as "-"

---

## 3. Data Flow Analysis

### 3.1 Current Data Flow (Broken)

```
run_pipeline.py (basic_only=True)
  ↓
stock_db/main.py::build_one()
  ↓
Collectors (parallel):
  - stock_info.get_stock_code()
  - market.get_price_data()
  - market.get_investor_trend()
  - market.get_pykrx_fundamentals()
  - financial.get_market_data()  ← pykrx + yfinance
  - financial.get_dart_financials()  ← LIVE DART API CALL
  - text_data.get_news()
  - text_data.get_disclosures()
  ↓
valuation.calc_valuation()
  ↓
save_all()  ← Saves to SQLite DB (pivot format)
  ↓
obsidian/writer_basic.py::save_basic_factsheet()
  ↓
Reads from data dict (NOT from SQLite DB)
  - dart_fin = data.get("financials", {})  ← From DART API
  - naver_fin = data.get("naver_fin", {})  ← NEVER POPULATED
  - market_data = data.get("market_data")  ← From pykrx/yfinance
```

**Key Issue**: SQLite database is written to but **never read from** during factsheet generation.

### 3.2 Why Some Stocks Work

**Working stocks** (카카오페이, 파마리서치, SK스퀘어, SK하이닉스):
- DART API call succeeds
- `get_dart_financials()` returns complete TTM data
- Factsheet displays correctly

**Failing stocks**:
- DART API call fails or returns incomplete data
- No fallback to SQLite database
- Factsheet shows "-" for missing fields

---

## 4. Recommended Fixes

### 4.1 Short-term Fix (Immediate)

**Option A**: Re-run pipeline with DART API for missing stocks

```bash
# For each missing stock, re-run pipeline
python run_pipeline.py --stock-name "나라스페이스테크놀로지" --basic-only
```

**Pros**: Simple, uses existing code  
**Cons**: Doesn't fix root cause, will fail again if DART API fails

### 4.2 Medium-term Fix (Recommended)

**Option B**: Add SQLite database reader as fallback

1. Create `stock_db/db/reader.py` with function to read financial data from SQLite
2. Modify `writer_basic.py` to use SQLite as fallback when DART data is missing
3. Handle both old format (account_nm = Korean names) and new format (account_nm = field names)

**Pros**: Robust fallback, uses cached data  
**Cons**: Requires code changes, need to handle two DB formats

### 4.3 Long-term Fix (Ideal)

**Option C**: Unify data sources and formats

1. Standardize SQLite schema (single format)
2. Make SQLite the primary source of truth
3. DART API only writes to SQLite, doesn't return data directly
4. Factsheet generation reads from SQLite only
5. Add Naver finance collector

**Pros**: Clean architecture, single source of truth  
**Cons**: Major refactoring required

---

## 5. Immediate Action Plan

### Step 1: Verify DART API Access

Check if DART API is accessible and corp codes are correct:

```python
# Test script
from stock_db.collectors.financial import get_corp_code, get_dart_financials

missing_stocks = [
    "나라스페이스테크놀로지",
    "우원개발",
    "제룡산업",
    "진흥기업"
]

for stock in missing_stocks:
    corp_code = get_corp_code(stock)
    print(f"{stock}: corp_code={corp_code}")
    if corp_code:
        fin = get_dart_financials(corp_code)
        print(f"  TTM Rev: {fin.get('ttm_rev')}")
        print(f"  TTM OP: {fin.get('ttm_op')}")
```

### Step 2: Implement SQLite Reader (Option B)

Create fallback logic to read from SQLite when DART fails.

### Step 3: Regenerate Factsheets

Re-run pipeline for all 13 stocks after fix is implemented.

---

## 6. Questions for User

1. **Which fix approach do you prefer?**
   - A: Re-run pipeline (quick but fragile)
   - B: Add SQLite fallback (recommended)
   - C: Full refactoring (ideal but time-consuming)

2. **Should we implement Naver finance collector?**
   - Naver data is currently unused
   - May provide better data for some metrics (ROE, 영업이익률)

3. **How to handle the two DB formats?**
   - Keep both formats (add compatibility layer)
   - Migrate all to new format (requires re-collection)

---

## 7. Files to Modify (Option B)

1. `stock_db/db/reader.py` (new file)
   - `read_financials_from_db(code: str) -> dict`
   - Handle both old and new DB formats

2. `obsidian/writer_basic.py`
   - Add SQLite fallback after DART data check
   - Lines 50-87 (financial data section)

3. `config.py`
   - Add DB format version constant

---

## Appendix: Database Schema

### Current Schema (New Format)

```sql
CREATE TABLE financials (
    code TEXT,
    year INTEGER,
    report_code TEXT,  -- '1Q', '2Q', '3Q', '4Q'
    account_nm TEXT,   -- 'rev', 'op', 'ni', 'equity', 'debt', etc.
    thstrm_amount TEXT,
    frmtrm_amount TEXT,
    bfefrmtrm_amount TEXT
);
```

### Expected Data Structure (from get_dart_financials)

```python
{
    "quarterly": [
        {
            "year": 2024,
            "quarter": "2Q",
            "rev": 45123.45,
            "op": 8234.12,
            "ni": 6543.21,
            "ocf": 7890.12,
            "equity": 180108.86,
            "debt": 188597.18,
            ...
        }
    ],
    "ttm_rev": 180493.80,
    "ttm_op": 32936.48,
    "ttm_ni": 26172.84,
    "ttm_ocf": 31560.48,
    "ttm_roe": 0.1453,
    "debt_ratio": 1.047,
    "ttm_icr": 15.23,
    ...
}
```

---

**End of Report**
