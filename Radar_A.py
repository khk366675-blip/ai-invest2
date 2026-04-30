"""
╔══════════════════════════════════════════════════════════════════════════════╗
║          PROJECT ANTI-GRAVITY — Phase 1: 발굴 레이더 (Radar_A.py)           ║
║                     AI 가치투자 파이프라인 v3.2                               ║
║  "하락장이라는 시장의 중력을 거스르고 절대 수익을 창출하는 퀀트 스크리너"       ║
╚══════════════════════════════════════════════════════════════════════════════╝

[엔진 구성]
  1A. 낙폭과대 대형주     — 시총 1조↑, 고점 대비 -40% 이하, OCF 흑자, 이자보상배율

Author  : Anti-Gravity Quant Team
Version : 1.0.0
"""

from __future__ import annotations
import os
from pathlib import Path

try:
    from dotenv import load_dotenv
    _env_path = Path(__file__).parent / ".env"
    load_dotenv(dotenv_path=_env_path, override=False)
except ImportError:
    pass

DART_API_KEY: str = os.environ.get("DART_API_KEY", "")
OUTPUT_DIR: str | None = os.environ.get("RADAR_PATH") or os.environ.get("OUTPUT_DIR") or None

# ── 엔진 1A 파라미터 ─────────────────────────────────────────────────────────
ENGINE_1A_MIN_MKTCAP_억: float = 10_000
ENGINE_1A_DRAWDOWN_MAX: float = -0.40
ENGINE_1A_OCF_YEARS: int = 1
ENGINE_1A_ICR_MIN: float = 5.0  # 가치함정 회피를 위해 3.0 -> 5.0으로 상향
ENGINE_1A_DART_LAG_DAYS: int = 120



# ═══════════════════════════════════════════════════════════════════════════════
# ▶ SECTION 1: Import & 전역 설정
# ═══════════════════════════════════════════════════════════════════════════════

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

PRICE_CACHE_DB = Path("prices_cache.db")
FUNDAMENTAL_CACHE_DB = Path("fundamentals_cache.db")

warnings.filterwarnings("ignore")
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s", datefmt="%H:%M:%S")
logger = logging.getLogger("AntiGravity.Radar.A")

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

# ═══════════════════════════════════════════════════════════════════════════════
# ▶ SECTION 2: 데이터 클래스 정의
# ═══════════════════════════════════════════════════════════════════════════════

@dataclass
class StockCandidate:
    code: str
    name: str
    current_price: float = 0.0
    market: str = ""
    engines_passed: list[str] = field(default_factory=list)

    @property
    def num_engines(self) -> int:
        return len(self.engines_passed)



# ═══════════════════════════════════════════════════════════════════════════════
# ▶ SECTION 3: 공통 데이터 로더 (DataLoader) — Radar.py에서 그대로 복사
# ═══════════════════════════════════════════════════════════════════════════════

class DataLoader:
    def __init__(self, dart_api_key: str, base_date: date):
        self.dart_api_key = dart_api_key
        self.base_date = base_date
        self.base_date_str = base_date.strftime("%Y%m%d")
        self.dart = DartReader(dart_api_key)
        self._market_df: Optional[pd.DataFrame] = None
        self._price_cache: dict[str, pd.DataFrame] = {}
        self._fundamental_cache: dict[str, dict] = {}
        self._ownership_cache: dict[str, dict] = {}
        self._dart_corp_cache: Optional[pd.DataFrame] = None
        self._init_sqlite()

    def _init_sqlite(self):
        try:
            with sqlite3.connect(PRICE_CACHE_DB) as conn:
                conn.execute("""
                    CREATE TABLE IF NOT EXISTS prices (
                        code TEXT, date TEXT, open REAL, high REAL, low REAL, close REAL, volume REAL,
                        PRIMARY KEY (code, date)
                    )
                """)
                conn.execute("CREATE INDEX IF NOT EXISTS idx_code_date ON prices(code, date)")
        except Exception as e:
            logger.warning(f"SQLite 초기화 실패: {e}")

    def get_market_df(self) -> pd.DataFrame:
        if self._market_df is not None: return self._market_df
        logger.info("전체 상장 종목 로드 중 (KOSPI + KOSDAQ via FDR)...")
        frames = []
        for market in ["KOSPI", "KOSDAQ"]:
            try:
                raw = fdr.StockListing(market)
                if raw is None or raw.empty: continue
                raw = raw.rename(columns={"Code": "code", "Name": "name", "Marcap": "mktcap"})
                raw["market"] = market
                raw["code"] = raw["code"].astype(str).str.zfill(6)
                raw["mktcap_억"] = pd.to_numeric(raw["mktcap"], errors="coerce").fillna(0) / 1e8
                frames.append(raw[["code", "name", "mktcap_억", "market"]])
            except Exception as e:
                logger.warning(f"{market} FDR 로드 실패: {e}")
        if not frames: raise RuntimeError("종목 목록 로드 실패.")
        self._market_df = pd.concat(frames, ignore_index=True)
        self._market_df = self._market_df[self._market_df["name"].notna() & (self._market_df["name"] != "")].reset_index(drop=True)
        return self._market_df

    def get_price(self, code: str, years: int = 2) -> pd.DataFrame:
        if code in self._price_cache: return self._price_cache[code]
        start_date = self.base_date - timedelta(days=365 * years)
        start_str, end_str = start_date.strftime("%Y-%m-%d"), self.base_date.strftime("%Y-%m-%d")
        try:
            with sqlite3.connect(PRICE_CACHE_DB) as conn:
                query = f"SELECT * FROM prices WHERE code = '{code}' AND date >= '{start_str}' AND date <= '{end_str}' ORDER BY date"
                db_df = pd.read_sql(query, conn)
                if not db_df.empty:
                    # SQL 컬럼명 보정 (lowercase 대응)
                    db_df = db_df.rename(columns={"open":"Open","high":"High","low":"Low","close":"Close","volume":"Volume"})
                    db_df['date'] = pd.to_datetime(db_df['date'])
                    db_df = db_df.set_index('date')
                    last_date = db_df.index.max().date()
                    if (self.base_date - last_date).days <= 3:
                        self._price_cache[code] = db_df
                        return db_df
        except: pass
        df = pd.DataFrame()
        if _FDR_AVAILABLE and fdr is not None:
            try: df = fdr.DataReader(code, start=start_str, end=end_str)
            except: pass
        if df.empty:
            try:
                df = pykrx_stock.get_market_ohlcv_by_date(start_date.strftime("%Y%m%d"), self.base_date_str, code)
                df = df.rename(columns={"시가": "Open", "고가": "High", "저가": "Low", "종가": "Close", "거래량": "Volume"})
            except: pass
        if not df.empty:
            try:
                save_df = df.copy()
                save_df['code'], save_df['date'] = code, save_df.index.strftime('%Y-%m-%d')
                with sqlite3.connect(PRICE_CACHE_DB) as conn:
                    save_df[['code', 'date', 'Open', 'High', 'Low', 'Close', 'Volume']].to_sql('prices', conn, if_exists='append', index=False)
                    conn.execute("CREATE UNIQUE INDEX IF NOT EXISTS idx_code_date ON prices(code, date)")
            except: pass
        self._price_cache[code] = df
        return df

    def get_prices_batch(self, codes: list[str], years: int = 1, max_workers: int = 12) -> dict[str, pd.DataFrame]:
        from concurrent.futures import ThreadPoolExecutor, as_completed
        def _fetch(code: str): return code, self.get_price(code, years=years)
        result = {c: self._price_cache[c] for c in codes if c in self._price_cache}
        to_fetch = [c for c in codes if c not in self._price_cache]
        with ThreadPoolExecutor(max_workers=max_workers) as ex:
            futures = {ex.submit(_fetch, c): c for c in to_fetch}
            for f in tqdm(as_completed(futures), total=len(to_fetch), desc="주가 병렬로드"):
                try:
                    code, df = f.result(timeout=30)
                    result[code] = df
                except: pass
        return result

    def get_dart_financials(self, code: str) -> dict:
        """
        DART에서 최근 4~8개 분기 데이터를 가져와 TTM 및 분기별 추이를 계산합니다.
        누적 데이터를 분기별 순수치로 역산(De-accumulation)하는 로직을 포함합니다.
        """
        if code in self._fundamental_cache:
            return self._fundamental_cache[code]

        try:
            with sqlite3.connect(FUNDAMENTAL_CACHE_DB) as conn:
                conn.execute("CREATE TABLE IF NOT EXISTS fundamentals (code TEXT PRIMARY KEY, data TEXT, updated_at TEXT)")
                cur = conn.cursor()
                cur.execute("SELECT data, updated_at FROM fundamentals WHERE code = ?", (code,))
                row = cur.fetchone()
                if row:
                    data = json.loads(row[0])
                    if "ttm_rev" in data and (datetime.now() - datetime.strptime(row[1], "%Y-%m-%d")).days < 7:
                        self._fundamental_cache[code] = data
                        return data
        except: pass

        result: dict = {
            "quarterly": [], "ttm_rev": 0, "ttm_op": 0, "ttm_ni": 0, "ttm_ocf": 0,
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
                try:
                    fs = self.dart.finstate_all(corp_code, str(y), reprt_code=rc, fs_div='CFS')
                    if fs is None or fs.empty:
                        fs = self.dart.finstate_all(corp_code, str(y), reprt_code=rc, fs_div='OFS')
                    if fs is not None and not fs.empty and 'account_nm' in fs.columns:
                        raw_data[(y, rc)] = fs
                except: continue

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
                icf = _get_3m(['투자활동현금흐름', '투자활동으로인한현금흐름', '투자활동으로 인한 현금흐름'], is_cf=True)
                fcf_fin = _get_3m(['재무활동현금흐름', '재무활동으로인한현금흐름', '재무활동으로 인한 현금흐름'], is_cf=True)
                
                equity = _get_val(fs, ['자본총계'])
                debt = _get_val(fs, ['부채총계'])
                assets = _get_val(fs, ['자산총계'])
                cur_assets = _get_val(fs, ['유동자산'])
                cur_liabs = _get_val(fs, ['유동부채'])
                ppe = _get_val(fs, ['유형자산'])
                retained_earnings = _get_val(fs, ['이익잉여금', '미처분이익잉여금', '결손금'])
                interest_exp = _get_val(fs, ['이자비용'])
                processed_quarters.append({"year": y, "quarter": q_label, "rev": rev, "op": op, "ni": ni, "ocf": ocf, "icf": icf, "fcf_fin": fcf_fin, "equity": equity, "debt": debt, "assets": assets, "cur_assets": cur_assets, "cur_liabs": cur_liabs, "ppe": ppe, "retained_earnings": retained_earnings, "interest_exp": interest_exp})

            if len(processed_quarters) >= 4:
                recent_4 = processed_quarters[:4]
                result.update({"ttm_rev": sum(filter(None, [q["rev"] for q in recent_4])), "ttm_op": sum(filter(None, [q["op"] for q in recent_4])), "ttm_ni": sum(filter(None, [q["ni"] for q in recent_4])), "ttm_ocf": sum(filter(None, [q["ocf"] for q in recent_4]))})
                latest = processed_quarters[0]
                if latest["equity"]:
                    result["debt_ratio"] = (latest["debt"] or 0) / latest["equity"]
                    result["ttm_roe"] = result["ttm_ni"] / latest["equity"]
                ttm_interest = sum(filter(None, [q["interest_exp"] for q in recent_4]))
                result["ttm_icr"] = result["ttm_op"] / ttm_interest if ttm_interest else 99.0

            result["quarterly"] = processed_quarters
            filings = self.dart.list(corp_code, kind='A', end=self.base_date_str)
            if filings is not None and not filings.empty: result["rcept_dt"] = filings.iloc[0]["rcept_dt"]
            with sqlite3.connect(FUNDAMENTAL_CACHE_DB) as conn:
                conn.execute("REPLACE INTO fundamentals (code, data, updated_at) VALUES (?, ?, ?)", (code, json.dumps(result), datetime.now().strftime("%Y-%m-%d")))
        except: result["error"] = True
        self._fundamental_cache[code] = result
        return result

    def get_ownership(self, code: str) -> dict:
        if code in self._ownership_cache: return self._ownership_cache[code]
        result = {"foreign_ratio": np.nan, "institution_ratio": np.nan, "net_buy_df": pd.DataFrame()}
        try:
            df_own = pykrx_stock.get_exhaustion_rates_of_foreign_investment(self.base_date_str, self.base_date_str, code)
            if not df_own.empty and "지분율" in df_own.columns: result["foreign_ratio"] = df_own["지분율"].iloc[-1] / 100.0
            start_20 = (self.base_date - timedelta(days=30)).strftime("%Y%m%d")
            df_trade = pykrx_stock.get_market_trading_volume_by_date(start_20, self.base_date_str, code, etf=False)
            result["net_buy_df"] = df_trade
        except: pass
        self._ownership_cache[code] = result
        return result

# ═══════════════════════════════════════════════════════════════════════════════
# ▶ SECTION 4: 개별 엔진 클래스 (Engine 1A) — Radar.py에서 그대로 복사
# ═══════════════════════════════════════════════════════════════════════════════

class BaseEngine:
    ENGINE_ID: str = "BASE"
    def __init__(self, loader: DataLoader): self.loader = loader
    def scan(self) -> set[str]: raise NotImplementedError

class Engine1A(BaseEngine):
    ENGINE_ID = "1A"
    def scan(self) -> set[str]:
        logger.info("━━━ [엔진 1A] 낙폭과대 대형주 스캔 시작 ━━━")
        passed: set[str] = set()
        mdf = self.loader.get_market_df()
        name_map = dict(zip(mdf["code"], mdf["name"]))

        step1 = mdf[mdf["mktcap_억"] >= ENGINE_1A_MIN_MKTCAP_억]["code"].tolist()
        logger.info(f"  [STEP1] 시총 {ENGINE_1A_MIN_MKTCAP_억/10_000:.0f}조↑: {len(step1)}개")

        prices = self.loader.get_prices_batch(step1, years=1, max_workers=12)
        step2: list[str] = []
        count_price_fail = 0
        count_dd_fail = 0

        for code in step1:
            price_df = prices.get(code, pd.DataFrame())
            if price_df.empty or "Close" not in price_df.columns or len(price_df) < 20:
                count_price_fail += 1
                continue
            high = price_df["High"].max()
            close = price_df["Close"].iloc[-1]
            if high <= 0:
                count_price_fail += 1
                continue
            
            dd = (close - high) / high
            if dd <= ENGINE_1A_DRAWDOWN_MAX:
                step2.append(code)
            else:
                count_dd_fail += 1

        logger.info(f"  [STEP2 결과] 총 {len(step1)}개 중:")
        logger.info(f"    - 데이터 부족/오류 제외: {count_price_fail}개")
        logger.info(f"    - 낙폭 미달 ({ENGINE_1A_DRAWDOWN_MAX:.0%}): {count_dd_fail}개")
        logger.info(f"    - 낙폭 통과 (선별됨): {len(step2)}개")

        count_ocf_fail = 0
        count_icr_fail = 0
        count_peakout_fail = 0
        count_dart_fail = 0
        
        for code in tqdm(step2, desc="1A DART검증"):
            try:
                fin = self.loader.get_dart_financials(code)
                if fin.get("error"):
                    count_dart_fail += 1
                    continue
                rcept_dt = fin.get("rcept_dt")
                if rcept_dt is None or (datetime.now() - pd.Timestamp(rcept_dt)).days > ENGINE_1A_DART_LAG_DAYS:
                    count_dart_fail += 1
                    continue
                
                # 피크아웃(가치 함정) 검증: 최근 분기 실적 꺾임 확인
                qs = fin.get("quarterly", [])
                if len(qs) >= 2:
                    q0_op = qs[0].get("op", 0) or 0
                    q1_op = qs[1].get("op", 0) or 0
                    # 가장 최근 분기가 적자이거나, 직전 분기 대비 영업이익이 30% 이상 급감했다면 피크아웃(경기 고점 통과)으로 간주
                    if q0_op <= 0 or (q1_op > 0 and (q0_op - q1_op) / q1_op < -0.30):
                        count_peakout_fail += 1
                        continue

                # TTM FCF(잉여현금흐름) 흑자 검증 (OCF + ICF)
                qs = fin.get("quarterly", [])
                ttm_ocf = sum(filter(None, [q.get("ocf") for q in qs[:4]]))
                ttm_icf = sum(filter(None, [q.get("icf") for q in qs[:4]]))
                ttm_fcf = ttm_ocf + ttm_icf
                
                if ttm_fcf <= 0:
                    count_ocf_fail += 1
                    continue
                # TTM 이자보상배율 검증
                if fin.get("ttm_icr", 0) < ENGINE_1A_ICR_MIN:
                    count_icr_fail += 1
                    continue
                
                passed.add(code)
            except:
                count_dart_fail += 1

        if len(step2) > 0:
            logger.info(f"  [STEP3 결과] 최종 통과: {len(passed)}개")

        logger.info(f"━━━ [엔진 1A] 통과: {len(passed)}개 ━━━\n")
        return passed

# ═══════════════════════════════════════════════════════════════════════════════
# ▶ SECTION 5: Conviction Scoring 시스템
# ═══════════════════════════════════════════════════════════════════════════════

class ConvictionScorer:
    def __init__(self, loader: DataLoader): self.loader = loader
    def score(self, engine_results: dict[str, set[str]]) -> list[StockCandidate]:
        all_codes = set().union(*engine_results.values())
        mdf = self.loader.get_market_df()
        name_map = dict(zip(mdf["code"], mdf["name"]))
        candidates = []
        for code in all_codes:
            passed = [eid for eid, cset in engine_results.items() if code in cset]
            df = self.loader.get_price(code, years=1)
            candidates.append(StockCandidate(code=code, name=name_map.get(code, ""), current_price=float(df["Close"].iloc[-1]) if not df.empty else 0.0, engines_passed=sorted(passed)))
        candidates.sort(key=lambda x: x.code)
        return candidates

# ═══════════════════════════════════════════════════════════════════════════════
# ▶ SECTION 6: 출력 모듈
# ═══════════════════════════════════════════════════════════════════════════════

class ResultExporter:
    def __init__(self, output_dir: str | None = None):
        self.output_path = Path(output_dir) if output_dir else self._get_desktop_path()
        self.output_path.mkdir(parents=True, exist_ok=True)
    @staticmethod
    def _get_desktop_path() -> Path:
        d = Path.home() / "Desktop"
        return d if d.exists() else Path.cwd()
    def export(self, candidates: list[StockCandidate], base_date: date) -> Path:
        path = self.output_path / "오늘의후보_A.csv"
        date_str = base_date.strftime("%Y-%m-%d")
        
        new_rows = [{"종목코드": c.code, "종목명": c.name, "통과엔진_목록": " | ".join(c.engines_passed), "현재가": c.current_price, "발견일자": date_str} for c in candidates]
        new_df = pd.DataFrame(new_rows)
        
        if not new_df.empty:
            new_df.to_csv(path, index=False, encoding="utf-8-sig")
        else:
            # Create empty file with headers
            pd.DataFrame(columns=["종목코드", "종목명", "통과엔진_목록", "현재가", "발견일자"]).to_csv(path, index=False, encoding="utf-8-sig")
            
        logger.info(f"✅ 후보 종목 저장 완료 (현재 통과 {len(new_df)}개): {path.absolute()}")
        return path

# ═══════════════════════════════════════════════════════════════════════════════
# ▶ SECTION 7: AntiGravityRadar — 메인 오케스트레이터
# ═══════════════════════════════════════════════════════════════════════════════

class AntiGravityRadar:
    def __init__(self, dart_api_key: str = DART_API_KEY, output_dir: str | None = OUTPUT_DIR, base_date: date | None = None):
        if base_date:
            t = base_date
        else:
            now = datetime.now()
            t = now.date()
            # 장 중이거나 장 시작 전이면 전일 데이터 사용 (오후 4시 기준)
            if now.hour < 16:
                t -= timedelta(days=1)
            
            # 주말 처리
            if t.weekday() == 5: t -= timedelta(days=1)
            elif t.weekday() == 6: t -= timedelta(days=2)
            
        self.base_date = t
        self.loader = DataLoader(dart_api_key, self.base_date)
        self.exporter = ResultExporter(output_dir)
        self.engines = [Engine1A(self.loader)]
        self.scorer = ConvictionScorer(self.loader)

    def run(self) -> list[StockCandidate]:
        logger.info("=" * 70); logger.info("  🚀 PROJECT ANTI-GRAVITY — RADAR A 스캔 시작"); logger.info(f"  기준일: {self.base_date.strftime('%Y년 %m월 %d일')}"); logger.info("=" * 70)
        results = {}
        for engine in self.engines:
            try: results[engine.ENGINE_ID] = engine.scan()
            except Exception as e: logger.error(f"[엔진 {engine.ENGINE_ID}] 오류: {e}"); results[engine.ENGINE_ID] = set()
        candidates = self.scorer.score(results)
        if candidates: self.exporter.export(candidates, self.base_date)
        else: logger.warning("⚠️ 통과 종목 없음.")
        return candidates

def main():
    if not DART_API_KEY: logger.critical("DART API 키 미설정"); sys.exit(1)
    AntiGravityRadar().run()

if __name__ == "__main__":
    main()
