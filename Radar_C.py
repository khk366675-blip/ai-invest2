"""
╔══════════════════════════════════════════════════════════════════════════════╗
║          PROJECT ANTI-GRAVITY — Phase 1: 발굴 레이더 (Radar_C.py)           ║
║                     AI 가치투자 파이프라인 v3.3                               ║
║  "하락장이라는 시장의 중력을 거스르고 절대 수익을 창출하는 퀀트 스크리너"       ║
╚══════════════════════════════════════════════════════════════════════════════╝

[엔진 구성]
  1C. 구조적 성장 주도주 — 시총 상위 50, 60일선 상회, 2분기 연속 QoQ 성장, FCF > 0, ICR >= 3.0

Author  : Anti-Gravity Quant Team
Version : 1.1.0
"""

from __future__ import annotations
import os
from pathlib import Path
import logging
import sys
import warnings
import sqlite3
import json
import numpy as np
import pandas as pd
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from typing import Optional, Any
from tqdm import tqdm

try:
    from dotenv import load_dotenv
    _env_path = Path(__file__).parent / ".env"
    load_dotenv(dotenv_path=_env_path, override=False)
except ImportError:
    pass

DART_API_KEY: str = os.environ.get("DART_API_KEY", "")
OUTPUT_DIR: str | None = os.environ.get("RADAR_PATH") or os.environ.get("OUTPUT_DIR") or None

# ── 엔진 1C 파라미터 ─────────────────────────────────────────────────────────
ENGINE_1C_TOP_N: int = 30
ENGINE_1C_DRAWDOWN_MAX: float = -0.15
ENGINE_1C_OPM_MIN: float = 0.30
ENGINE_1C_MIN_TRADING_DAYS: int = 200

PRICE_CACHE_DB = Path("prices_cache.db")
FUNDAMENTAL_CACHE_DB = Path("fundamentals_cache.db")

warnings.filterwarnings("ignore")
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s", datefmt="%H:%M:%S")
logger = logging.getLogger("AntiGravity.Radar.C")

try:
    from pykrx import stock as pykrx_stock
except ImportError:
    logger.critical("pykrx 미설치: pip install pykrx")
    sys.exit(1)

try:
    import FinanceDataReader as fdr
    _FDR_AVAILABLE = True
except Exception:
    fdr = None  # type: ignore
    _FDR_AVAILABLE = False

try:
    import OpenDartReader as DartReader
except ImportError:
    logger.critical("OpenDartReader 미설치: pip install opendartreader")
    sys.exit(1)

@dataclass
class StockCandidate:
    code: str
    name: str
    current_price: float = 0.0
    market: str = ""
    engines_passed: list[str] = field(default_factory=list)

    @property
    def conviction_score(self) -> int:
        n = len(self.engines_passed)
        table = {1: 1, 2: 3, 3: 5, 4: 5}
        return table.get(min(n, 4), 0)

class DataLoader:
    def __init__(self, dart_api_key: str, base_date: date):
        self.dart_api_key = dart_api_key
        self.base_date = base_date
        self.base_date_str = base_date.strftime("%Y%m%d")
        self.dart = DartReader(dart_api_key)
        self._market_df: Optional[pd.DataFrame] = None
        self._price_cache: dict[str, pd.DataFrame] = {}
        self._fundamental_cache: dict[str, dict] = {}
        self._init_sqlite()

    def _init_sqlite(self):
        try:
            with sqlite3.connect(PRICE_CACHE_DB) as conn:
                conn.execute("CREATE TABLE IF NOT EXISTS prices (code TEXT, date TEXT, open REAL, high REAL, low REAL, close REAL, volume REAL, PRIMARY KEY (code, date))")
        except: pass

    def get_market_df(self) -> pd.DataFrame:
        if self._market_df is not None: return self._market_df
        frames = []
        for market in ["KOSPI", "KOSDAQ"]:
            try:
                raw = fdr.StockListing(market)
                if raw is not None and not raw.empty:
                    raw = raw.rename(columns={"Code": "code", "Name": "name", "Marcap": "mktcap"})
                    raw["market"] = market
                    raw["code"] = raw["code"].astype(str).str.zfill(6)
                    raw["mktcap_억"] = pd.to_numeric(raw["mktcap"], errors="coerce").fillna(0) / 1e8
                    frames.append(raw[["code", "name", "mktcap_억", "market"]])
            except Exception as e:
                logger.warning(f"{market} FDR 로드 실패: {e}")
        
        if not frames:
            cache_file = Path("market_listing_cache.csv")
            if cache_file.exists():
                logger.info(f"FDR 로드 실패. 로컬 캐시 사용: {cache_file}")
                try:
                    cache_df = pd.read_csv(cache_file, dtype={"Code": str, "code": str})
                    rename_dict = {}
                    for col in ["Code", "code"]:
                        if col in cache_df.columns: rename_dict[col] = "code"
                    for col in ["Name", "name"]:
                        if col in cache_df.columns: rename_dict[col] = "name"
                    for col in ["Market", "market"]:
                        if col in cache_df.columns: rename_dict[col] = "market"
                    for col in ["Marcap", "mktcap", "market_cap"]:
                        if col in cache_df.columns: rename_dict[col] = "mktcap"
                    
                    cache_df = cache_df.rename(columns=rename_dict)
                    cache_df["code"] = cache_df["code"].astype(str).str.zfill(6)
                    mktcap_val = cache_df.get("mktcap") if "mktcap" in cache_df.columns else cache_df.get("market_cap", 0)
                    cache_df["mktcap_억"] = pd.to_numeric(mktcap_val, errors="coerce").fillna(0) / 1e8
                    
                    req_cols = ["code", "name", "mktcap_억", "market"]
                    for col in req_cols:
                        if col not in cache_df.columns:
                            cache_df[col] = np.nan
                            
                    frames = [cache_df[req_cols]]
                except Exception as cache_exc:
                    logger.error(f"로컬 캐시 로드 에러: {cache_exc}")
                    
        if not frames:
            raise RuntimeError("상장 목록 로드 실패")
            
        self._market_df = pd.concat(frames, ignore_index=True)
        return self._market_df

    def get_price(self, code: str, years: int = 2) -> pd.DataFrame:
        if code in self._price_cache: return self._price_cache[code]
        start_date = self.base_date - timedelta(days=365 * years)
        df = fdr.DataReader(code, start=start_date.strftime("%Y-%m-%d"), end=self.base_date.strftime("%Y-%m-%d"))
        self._price_cache[code] = df
        return df

    def get_prices_batch(self, codes: list[str], years: int = 1) -> dict[str, pd.DataFrame]:
        from concurrent.futures import ThreadPoolExecutor
        def _fetch(c): return c, self.get_price(c, years)
        with ThreadPoolExecutor(max_workers=10) as ex:
            return dict(ex.map(_fetch, codes))

    def get_dart_financials(self, code: str) -> dict:
        if code in self._fundamental_cache: return self._fundamental_cache[code]
        try:
            with sqlite3.connect(FUNDAMENTAL_CACHE_DB) as conn:
                conn.execute("CREATE TABLE IF NOT EXISTS fundamentals (code TEXT PRIMARY KEY, data TEXT, updated_at TEXT)")
                cur = conn.cursor()
                cur.execute("SELECT data, updated_at FROM fundamentals WHERE code = ?", (code,))
                row = cur.fetchone()
                if row:
                    data = json.loads(row[0])
                    if "ttm_fcf" in data and (datetime.now() - datetime.strptime(row[1], "%Y-%m-%d")).days < 7:
                        self._fundamental_cache[code] = data
                        return data
        except: pass

        result: dict = {
            "quarterly": [], "ttm_rev": 0, "ttm_op": 0, "ttm_ni": 0, "ttm_ocf": 0, "ttm_capex": 0, "ttm_fcf": 0,
            "ttm_opm": 0, "ttm_roe": 0, "debt_ratio": 0, "ttm_icr": 0, "rcept_dt": None, "error": False
        }

        try:
            corp_code = self.dart.find_corp_code(code)
            if not corp_code: result["error"] = True; return result
            target_quarters = []
            curr_yr = self.base_date.year
            if self.base_date.month >= 11: q_start = (curr_yr, '11014')
            elif self.base_date.month >= 8: q_start = (curr_yr, '11012')
            elif self.base_date.month >= 5: q_start = (curr_yr, '11013')
            elif self.base_date.month >= 4: q_start = (curr_yr - 1, '11011')
            else: q_start = (curr_yr - 1, '11014')

            y, r = q_start
            codes = ['11011', '11014', '11012', '11013']
            idx = codes.index(r)
            for _ in range(6):
                target_quarters.append((y, codes[idx]))
                idx = (idx + 1) % 4
                if idx == 0: y -= 1

            raw_data = {}
            for y, rc in target_quarters:
                fs = None
                try:
                    fs = self.dart.finstate_all(corp_code, str(y), reprt_code=rc, fs_div='CFS')
                except Exception:
                    pass

                if fs is None or fs.empty:
                    try:
                        fs = self.dart.finstate_all(corp_code, str(y), reprt_code=rc, fs_div='OFS')
                    except Exception:
                        pass

                if fs is not None and not fs.empty and 'account_nm' in fs.columns:
                    raw_data[(y, rc)] = fs

            def _get_val(df, nms, col="thstrm_amount"):
                if df is None: return None
                if isinstance(nms, str): nms = [nms]
                for nm in nms:
                    mask = df['account_nm'].str.replace(' ', '', regex=False) == nm.replace(' ', '')
                    if not any(mask):
                        mask = df['account_nm'].str.replace(' ', '', regex=False).str.contains(nm.replace(' ', ''))
                    row = df[mask]
                    if not row.empty:
                        try:
                            val = str(row.iloc[0][col]).replace(",", "").strip()
                            if val.lower() == "nan" or val == "None" or val == "": continue
                            return float(val)
                        except: continue
                return None


            processed_quarters = []
            prev_rc_map = {'11011': '11014', '11014': '11012', '11012': '11013', '11013': None}
            for y, rc in target_quarters:
                fs = raw_data.get((y, rc))
                if fs is None: continue
                q_label = {'11013': '1Q', '11012': '2Q', '11014': '3Q', '11011': '4Q'}[rc]
                
                prev_rc = prev_rc_map.get(rc)
                prev_fs = raw_data.get((y, prev_rc)) if prev_rc else None

                def _get_3m(nms, is_cf=False):
                    total = _get_val(fs, nms, "thstrm_amount")
                    if rc == '11011' or is_cf:
                        if prev_fs is not None:
                            prev_acc = _get_val(prev_fs, nms, "thstrm_add_amount") or _get_val(prev_fs, nms, "thstrm_amount")
                            if total is not None and prev_acc is not None:
                                return total - prev_acc
                    return total

                rev = _get_3m(['매출액', '수익(매출액)', '영업수익'])
                op = _get_3m(['영업이익'])
                ni = _get_3m(['당기순이익'])
                ocf = _get_3m(['영업활동현금흐름', '영업활동으로인한현금흐름'], is_cf=True)
                capex = _get_3m(['유형자산의취득', '유형자산의 취득'], is_cf=True)
                
                equity = _get_val(fs, ['자본총계'])
                debt = _get_val(fs, ['부채총계'])
                interest_exp = _get_val(fs, ['이자비용'])
                processed_quarters.append({"year": y, "quarter": q_label, "rev": rev, "op": op, "ni": ni, "ocf": ocf, "capex": capex, "equity": equity, "debt": debt, "interest_exp": interest_exp})

            if len(processed_quarters) >= 4:
                recent_4 = processed_quarters[:4]
                result.update({
                    "ttm_rev": sum(filter(None, [q["rev"] for q in recent_4])),
                    "ttm_op": sum(filter(None, [q["op"] for q in recent_4])),
                    "ttm_ni": sum(filter(None, [q["ni"] for q in recent_4])),
                    "ttm_ocf": sum(filter(None, [q["ocf"] for q in recent_4])),
                    "ttm_capex": sum(filter(None, [q["capex"] for q in recent_4]))
                })
                result["ttm_fcf"] = result["ttm_ocf"] - result["ttm_capex"]
                if result["ttm_rev"] > 0: result["ttm_opm"] = result["ttm_op"] / result["ttm_rev"]
                latest = processed_quarters[0]
                if latest["equity"]:
                    result["debt_ratio"] = (latest["debt"] or 0) / latest["equity"]
                    result["ttm_roe"] = result["ttm_ni"] / latest["equity"]
                ttm_interest = sum(filter(None, [q["interest_exp"] for q in recent_4]))
                result["ttm_icr"] = result["ttm_op"] / ttm_interest if ttm_interest else 99.0

            result["quarterly"] = processed_quarters
            with sqlite3.connect(FUNDAMENTAL_CACHE_DB) as conn:
                conn.execute("REPLACE INTO fundamentals (code, data, updated_at) VALUES (?, ?, ?)", (code, json.dumps(result), datetime.now().strftime("%Y-%m-%d")))
        except: result["error"] = True
        self._fundamental_cache[code] = result
        return result

class BaseEngine:
    def __init__(self, loader: DataLoader): self.loader = loader
    def scan(self) -> set[str]: raise NotImplementedError

class Engine1C(BaseEngine):
    ENGINE_ID = "1C"
    def scan(self) -> set[str]:
        logger.info("━━━ [엔진 1C] 구조적 성장 주도주 스캔 시작 ━━━")
        passed: set[str] = set()
        mdf = self.loader.get_market_df()
        step1_codes = mdf.nlargest(ENGINE_1C_TOP_N, "mktcap_억")["code"].tolist()
        prices = self.loader.get_prices_batch(step1_codes)
        step2_codes = []
        for code in step1_codes:
            df = prices.get(code, pd.DataFrame())
            if df.empty or len(df) < 60: continue
            close, ma60 = df["Close"].iloc[-1], df["Close"].rolling(60).mean().iloc[-1]
            if close > ma60:
                h1y = df.iloc[-252:]["High"].max() if len(df) >= 252 else df["High"].max()
                if h1y > 0 and (close - h1y) / h1y >= ENGINE_1C_DRAWDOWN_MAX: step2_codes.append(code)
        
        from concurrent.futures import ThreadPoolExecutor, as_completed
        def _verify(code: str) -> Optional[str]:
            try:
                fin = self.loader.get_dart_financials(code)
                if fin.get("error"): return None
                
                # [Condition 1] 2분기 연속 QoQ OP 증가
                qs = fin.get("quarterly", [])
                if len(qs) >= 3:
                    if not (qs[0]["op"] > qs[1]["op"] and qs[1]["op"] > qs[2]["op"]): return None
                else: return None
                
                # [Condition 2] TTM FCF > 0
                if fin.get("ttm_fcf", 0) <= 0: return None
                
                # [Condition 3] 이자보상배율 >= 3.0
                if fin.get("ttm_icr", 0) < 3.0: return None
                
                if fin.get("ttm_opm", 0) < ENGINE_1C_OPM_MIN: return None
                return code
            except: return None

        with ThreadPoolExecutor(max_workers=5) as executor:
            futures = {executor.submit(_verify, c): c for c in step2_codes}
            for f in tqdm(as_completed(futures), total=len(step2_codes), desc="1C DART 검증"):
                res = f.result()
                if res: passed.add(res)
        return passed

class AntiGravityRadar:
    def __init__(self, dart_api_key: str, output_dir: str | None = None):
        self.loader = DataLoader(dart_api_key, date.today())
        self.output_dir = Path(output_dir) if output_dir else Path.cwd()
    def run(self):
        engine = Engine1C(self.loader)
        passed = engine.scan()
        # 결과가 없더라도 오늘 날짜 파일을 생성
        df = self.loader.get_market_df()
        results = df[df["code"].isin(passed)].copy()
        date_str = datetime.now().strftime('%Y-%m-%d')
        path = self.output_dir / "오늘의후보_C.csv"
        
        if not results.empty:
            new_rows = [{"종목코드": row["code"], "종목명": row["name"], "통과엔진_목록": "1C", "현재가": 0, "발견일자": date_str} for _, row in results.iterrows()]
            new_df = pd.DataFrame(new_rows)
        else:
            new_df = pd.DataFrame(columns=["종목코드", "종목명", "통과엔진_목록", "현재가", "발견일자"])
            
        if not new_df.empty:
            new_df.to_csv(path, index=False, encoding="utf-8-sig")
        else:
            pd.DataFrame(columns=["종목코드", "종목명", "통과엔진_목록", "현재가", "발견일자"]).to_csv(path, index=False, encoding="utf-8-sig")
            
        logger.info(f"✅ 결과 저장 완료 (현재 통과 {len(new_df)}개): {path}")

if __name__ == "__main__":
    if DART_API_KEY: AntiGravityRadar(DART_API_KEY, OUTPUT_DIR).run()
