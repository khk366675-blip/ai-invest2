"""
╔══════════════════════════════════════════════════════════════════════════════╗
║          PROJECT ANTI-GRAVITY — Phase 1: 발굴 레이더 (Radar_D.py)           ║
║                     AI 가치투자 파이프라인 v3.2                               ║
║  "하락장이라는 시장의 중력을 거스르고 절대 수익을 창출하는 퀀트 스크리너"       ║
╚══════════════════════════════════════════════════════════════════════════════╝

[엔진 구성]
  1D. 이상 징후 포착 (Smart Money) — 내부자 매수, 거래대금 폭발, 외인/기관 순매수

Author  : Anti-Gravity Quant Team
Version : 1.1.0
"""

# ── 최상단 필수 임포트 ───────────────────────────────────────────────────────
from __future__ import annotations
import os
from pathlib import Path

# ═══════════════════════════════════════════════════════════════════════════════
# ▶ SECTION 0: 사용자 커스텀 영역
# ═══════════════════════════════════════════════════════════════════════════════

try:
    from dotenv import load_dotenv
    _env_path = Path(__file__).parent / ".env"
    load_dotenv(dotenv_path=_env_path, override=False)
except ImportError:
    pass

DART_API_KEY: str = os.environ.get("DART_API_KEY", "")
OUTPUT_DIR: str | None = os.environ.get("RADAR_PATH") or os.environ.get("OUTPUT_DIR") or None

# ── 엔진 1D 파라미터 ─────────────────────────────────────────────────────────
ENGINE_1D_INSIDER_MIN_억: float = 3.0
ENGINE_1D_INSIDER_DAYS: int = 90
ENGINE_1D_VOLUME_MULT: float = 2.5
ENGINE_1D_PRICE_CHG_MAX: float = 0.07
ENGINE_1D_SMART_DAYS: int = 10
ENGINE_1D_VOLUME_HARD_FLOOR_억: float = 100
ENGINE_1D_CB_BW_LOOKBACK_DAYS: int = 365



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
logger = logging.getLogger("RadarD")
# 외부 라이브러리(pykrx 등)의 간섭 로깅 억제
logging.getLogger("pykrx").setLevel(logging.CRITICAL)
logging.getLogger("requests").setLevel(logging.WARNING)
logging.getLogger("urllib3").setLevel(logging.WARNING)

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
# ▶ SECTION 3: 공통 데이터 로더 (DataLoader)
# ═══════════════════════════════════════════════════════════════════════════════

class DataLoader:
    def __init__(self, dart_api_key: str, base_date: date):
        self.dart_api_key = dart_api_key
        self.base_date = base_date
        self.base_date_str = base_date.strftime("%Y%m%d")
        self.dart = DartReader(dart_api_key)
        self._market_df: Optional[pd.DataFrame] = None
        self._price_cache: dict[str, pd.DataFrame] = {}
        self._ownership_cache: dict[str, dict] = {}
        self._init_sqlite()

    def _init_sqlite(self):
        try:
            with sqlite3.connect(PRICE_CACHE_DB) as conn:
                conn.execute("CREATE TABLE IF NOT EXISTS prices (code TEXT, date TEXT, open REAL, high REAL, low REAL, close REAL, volume REAL, PRIMARY KEY (code, date))")
                conn.execute("CREATE INDEX IF NOT EXISTS idx_code_date ON prices(code, date)")
        except Exception as e:
            logger.warning(f"SQLite 초기화 실패: {e}")

    def get_market_df(self) -> pd.DataFrame:
        if self._market_df is not None: return self._market_df
        cache_file = Path("market_listing_cache.csv")
        
        # 1. 시도: FDR (KRX)
        logger.info("전체 상장 종목 로드 중 (FDR)...")
        frames = []
        for market in ["KOSPI", "KOSDAQ"]:
            try:
                raw = fdr.StockListing(market)
                if raw is not None and not raw.empty:
                    raw = raw.rename(columns={"Code": "code", "Name": "name", "Marcap": "mktcap", "Amount": "amount"})
                    raw["market"] = market
                    raw["code"] = raw["code"].astype(str).str.zfill(6)
                    raw["mktcap_억"] = pd.to_numeric(raw["mktcap"], errors="coerce").fillna(0) / 1e8
                    raw["amt_억"] = pd.to_numeric(raw["amount"], errors="coerce").fillna(0) / 1e8
                    frames.append(raw[["code", "name", "mktcap_억", "market", "amt_억"]])
            except: pass
            
        if frames:
            self._market_df = pd.concat(frames, ignore_index=True)
            self._market_df.to_csv(cache_file, index=False, encoding="utf-8-sig")
            return self._market_df

        # 2. 시도: 네이버 금융 (우회)
        logger.info("FDR 차단됨. 네이버 금융으로 우회 시도 중...")
        try:
            naver_df = self._get_market_df_naver()
            if not naver_df.empty:
                self._market_df = naver_df
                self._market_df.to_csv(cache_file, index=False, encoding="utf-8-sig")
                return self._market_df
        except Exception as e:
            logger.warning(f"네이버 우회 실패: {e}")

        # 3. 시도: 로컬 캐시
        if cache_file.exists():
            logger.info("모든 온라인 로드 실패. 로컬 캐시 사용.")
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
                for col in ["Amount", "amount", "trading_value_today"]:
                    if col in cache_df.columns: rename_dict[col] = "amount"
                
                cache_df = cache_df.rename(columns=rename_dict)
                cache_df["code"] = cache_df["code"].astype(str).str.zfill(6)
                
                mktcap_val = cache_df.get("mktcap") if "mktcap" in cache_df.columns else cache_df.get("market_cap", 0)
                cache_df["mktcap_억"] = pd.to_numeric(mktcap_val, errors="coerce").fillna(0) / 1e8
                
                amt_val = cache_df.get("amount") if "amount" in cache_df.columns else cache_df.get("trading_value_today", 0)
                cache_df["amt_억"] = pd.to_numeric(amt_val, errors="coerce").fillna(0) / 1e8
                
                req_cols = ["code", "name", "mktcap_억", "market", "amt_억"]
                for col in req_cols:
                    if col not in cache_df.columns:
                        cache_df[col] = np.nan
                
                self._market_df = cache_df[req_cols]
                return self._market_df
            except Exception as cache_exc:
                logger.error(f"로컬 캐시 로드 에러: {cache_exc}")

        raise RuntimeError("종목 목록을 가져올 수 없습니다. 네트워크 환경을 확인하세요.")

    def _get_market_df_naver(self) -> pd.DataFrame:
        import requests, re
        from io import StringIO
        headers = {'User-Agent': 'Mozilla/5.0'}
        frames = []
        for sosok in ['0', '1']:
            for page in range(1, 10): # D는 거래대금이 중요하므로 좀 더 많이 가져옴
                url = f"https://finance.naver.com/sise/sise_market_sum.naver?sosok={sosok}&page={page}"
                resp = requests.get(url, headers=headers, timeout=10)
                df_list = pd.read_html(StringIO(resp.text))
                df = next((d for d in df_list if '종목명' in d.columns), None)
                if df is None: break
                df = df[df['종목명'].notna()].copy()
                codes = re.findall(r'main.naver\?code=(\d{6})', resp.text)
                if len(codes) >= len(df):
                    df['code'] = codes[:len(df)]
                    df['market'] = "KOSPI" if sosok == '0' else "KOSDAQ"
                    # 네이버는 '거래대금' 컬럼 제공
                    df = df.rename(columns={'종목명': 'name', '시가총액': 'mktcap_억', '거래대금': 'amt_억'})
                    df['mktcap_억'] = pd.to_numeric(df['mktcap_억'], errors='coerce')
                    df['amt_억'] = pd.to_numeric(df['amt_억'], errors='coerce')
                    frames.append(df[['code', 'name', 'mktcap_억', 'market', 'amt_억']])
        return pd.concat(frames, ignore_index=True) if frames else pd.DataFrame()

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
        if _FDR_AVAILABLE:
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

    def get_ownership(self, code: str) -> dict:
        if code in self._ownership_cache: return self._ownership_cache[code]
        result = {"foreign_ratio": np.nan, "institution_ratio": np.nan, "net_buy_df": pd.DataFrame()}
        try:
            # KRX 차단 대비 에러 핸들링 강화
            df_trade = pykrx_stock.get_market_trading_volume_by_date((self.base_date - timedelta(days=30)).strftime("%Y%m%d"), self.base_date_str, code, etf=False)
            if not df_trade.empty: result["net_buy_df"] = df_trade
        except Exception:
            pass # 차단 시 빈 데이터프레임 유지
        self._ownership_cache[code] = result
        return result

# ═══════════════════════════════════════════════════════════════════════════════
# ▶ SECTION 4: 개별 엔진 클래스 (Engine 1D)
# ═══════════════════════════════════════════════════════════════════════════════

class BaseEngine:
    ENGINE_ID: str = "BASE"
    def __init__(self, loader: DataLoader): self.loader = loader
    def scan(self) -> set[str]: raise NotImplementedError

class Engine1D(BaseEngine):
    ENGINE_ID = "1D"
    def scan(self) -> set[str]:
        logger.info("━━━ [엔진 1D] 이상 징후 포착 스캔 시작 ━━━")
        passed: set[str] = set()
        mdf = self.loader.get_market_df()
        # 1. 거래대금/등락률 필터
        # get_market_df에서 이미 amt_억을 가져옴 (FDR/네이버 공통)
        step1_codes = mdf[mdf["amt_억"] >= ENGINE_1D_VOLUME_HARD_FLOOR_억]["code"].tolist()
        logger.info(f"  [STEP1] 거래대금 필터(>= {ENGINE_1D_VOLUME_HARD_FLOOR_억}억) 통과: {len(step1_codes)}개")
        prices = self.loader.get_prices_batch(step1_codes, years=1)
        step2_codes = []
        for code in step1_codes:
            df = prices.get(code, pd.DataFrame())
            if df is None or df.empty or len(df) < 21: continue
            vol_amt = df["Close"] * df["Volume"]
            today_vol, avg_vol_20 = float(vol_amt.iloc[-1]), float(vol_amt.iloc[-21:-1].mean())
            if today_vol / 1e8 >= ENGINE_1D_VOLUME_HARD_FLOOR_억 and avg_vol_20 > 0 and today_vol / avg_vol_20 >= ENGINE_1D_VOLUME_MULT:
                prev_c, today_c = float(df["Close"].iloc[-2]), float(df["Close"].iloc[-1])
                today_o, today_h, today_l = float(df["Open"].iloc[-1]), float(df["High"].iloc[-1]), float(df["Low"].iloc[-1])
                
                if prev_c > 0 and (today_c - prev_c) / prev_c <= ENGINE_1D_PRICE_CHG_MAX:
                    # [Proxy 반영] 1. 양봉 확인(음봉 패닉셀 제외) 2. 블록딜 제외 3. 긴 윗꼬리 제외
                    is_yangbong = today_c > today_o
                    is_not_blockdeal = today_h > today_l
                    is_good_close = today_c >= today_l + (today_h - today_l) * 0.5 if is_not_blockdeal else False
                    
                    if is_yangbong and is_not_blockdeal and is_good_close:
                        step2_codes.append(code)
        logger.info(f"  [STEP2] 거래대금 폭발 필터 통과: {len(step2_codes)}개")
        step3_codes = []
        for code in step2_codes:
            try:
                own = self.loader.get_ownership(code)
                net_df = own.get("net_buy_df", pd.DataFrame())
                if not net_df.empty and len(net_df) >= ENGINE_1D_SMART_DAYS:
                    recent = net_df.iloc[-ENGINE_1D_SMART_DAYS:]
                    for col in ["외국인", "기관합계", "외국인합계"]:
                        if col in recent.columns and recent[col].sum() > 0:
                            step3_codes.append(code); break
                else: step3_codes.append(code)
            except: pass
        logger.info(f"  [STEP3] 수급 필터 통과: {len(step3_codes)}개")
        # corp_code 매핑 최적화 (속도 및 정확도 개선)
        if not hasattr(self.loader.dart, 'corp_codes'): self.loader.dart.get_corp_codes()
        self.corp_map = {row['stock_code']: row['corp_code'] for _, row in self.loader.dart.corp_codes.iterrows() if row['stock_code']}

        for code in tqdm(step3_codes, desc="1D DART검증"):
            try:
                insider_pass = self._check_insider_buying(code)
                dilution_pass = self._check_dilution_events(code)
                if insider_pass and not dilution_pass: 
                    passed.add(code)
                elif insider_pass:
                    logger.info(f"  [DART] {code} 내부자 매수는 있으나 희석 이벤트로 제외")
            except: pass
        logger.info(f"━━━ [엔진 1D] 통과: {len(passed)}개 ━━━\n")
        return passed

    def _check_insider_buying(self, code: str) -> bool:
        try:
            cc = self.corp_map.get(code)
            if not cc: return False
            # OpenDartReader 공식 함수인 major_shareholders_exec 사용
            df = self.loader.dart.major_shareholders_exec(cc)
            if df is None or df.empty: return False
            
            # 현재가 가져오기 (금액 산출용)
            price_df = self.loader.get_price(code, years=1)
            curr_price = float(price_df["Close"].iloc[-1]) if not price_df.empty else 0
            if curr_price == 0: return False

            # 최근 N일 이내의 매수건 합산 (DART 응답 날짜 형식에 맞춰 필터링)
            start = (self.loader.base_date - timedelta(days=ENGINE_1D_INSIDER_DAYS)).strftime("%Y-%m-%d")
            recent = df[df["rcept_dt"] >= start].copy()
            if recent.empty: return False

            total_buy_val = 0
            for _, r in recent.iterrows():
                try:
                    # sp_stock_lmp_irds_cnt: 특정증권등의 증감 수량
                    val_str = str(r["sp_stock_lmp_irds_cnt"]).replace(",", "")
                    if not val_str or val_str == "nan": continue
                    cnt = float(val_str)
                    if cnt > 0: # 증가(매수)인 경우만
                        total_buy_val += (cnt * curr_price)
                except: continue
            
            return total_buy_val >= (ENGINE_1D_INSIDER_MIN_억 * 100_000_000)
        except Exception:
            return False

    def _check_dilution_events(self, code: str) -> bool:
        try:
            cc = self.corp_map.get(code)
            if not cc: return False
            start = (self.loader.base_date - timedelta(days=ENGINE_1D_CB_BW_LOOKBACK_DAYS)).strftime("%Y%m%d")
            filings = self.loader.dart.list(cc, start=start, kind="")
            if filings is None or filings.empty: return False
            kws = ["전환사채", "신주인수권부사채", "유상증자", "제3자배정"]
            for _, f in filings.iterrows():
                if any(kw in str(f.get("report_nm", "")) for kw in kws): return True
            return False
        except: return False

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
        candidates.sort(key=lambda x: x.conviction_score, reverse=True)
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
        path = self.output_path / "오늘의후보_D.csv"
        date_str = base_date.strftime("%Y-%m-%d")
        
        new_rows = [{"종목코드": c.code, "종목명": c.name, "통과엔진_목록": " | ".join(c.engines_passed), "현재가": c.current_price, "발견일자": date_str} for c in candidates]
        new_df = pd.DataFrame(new_rows)
        
        if not new_df.empty:
            new_df.to_csv(path, index=False, encoding="utf-8-sig")
        else:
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
        self.engines = [Engine1D(self.loader)]

    def run(self) -> list[StockCandidate]:
        logger.info("=" * 70); logger.info("  🚀 PROJECT ANTI-GRAVITY — RADAR D 스캔 시작"); logger.info(f"  기준일: {self.base_date.strftime('%Y년 %m월 %d일')}"); logger.info("=" * 70)
        results = {}
        for engine in self.engines:
            try: results[engine.ENGINE_ID] = engine.scan()
            except Exception as e: logger.error(f"[엔진 {engine.ENGINE_ID}] 오류: {e}"); results[engine.ENGINE_ID] = set()
        all_codes = set().union(*results.values())
        mdf = self.loader.get_market_df()
        name_map = dict(zip(mdf["code"], mdf["name"]))
        candidates = []
        for code in all_codes:
            passed = [eid for eid, cset in results.items() if code in cset]
            df = self.loader.get_price(code, years=1)
            candidates.append(StockCandidate(code=code, name=name_map.get(code, ""), current_price=float(df["Close"].iloc[-1]) if not df.empty else 0.0, engines_passed=sorted(passed)))
        candidates.sort(key=lambda x: x.code)
        
        self.exporter.export(candidates, self.base_date)
        if not candidates: logger.warning("⚠️ 통과 종목 없음.")
        return candidates

def main():
    if not DART_API_KEY: logger.critical("DART API 키 미설정"); sys.exit(1)
    AntiGravityRadar().run()

if __name__ == "__main__":
    main()
