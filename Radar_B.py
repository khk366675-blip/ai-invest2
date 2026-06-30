"""
╔══════════════════════════════════════════════════════════════════════════════╗
║          PROJECT ANTI-GRAVITY — Phase 1: 발굴 레이더 (Radar_B.py)           ║
║                     AI 가치투자 파이프라인 v3.6 (Final Speed)                  ║
║  "하락장이라는 시장의 중력을 거스르고 절대 수익을 창출하는 퀀트 스크리너"       ║
╚══════════════════════════════════════════════════════════════════════════════╝

[엔진 구성]
  1B. 소외된 고성장 중소형주 — 시총 1천~5천억, TTM OCF >= TTM OP, OPM 10%+, OPM 하락폭 2%p 이내
  [Optimization]: PyKRX 선행 필터링 + 고병렬(15 Workers) DART 로드

Author  : Anti-Gravity Quant Team
Version : 1.4.0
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
from concurrent.futures import ThreadPoolExecutor, as_completed

try:
    from dotenv import load_dotenv
    _env_path = Path(__file__).parent / ".env"
    load_dotenv(dotenv_path=_env_path, override=False)
except ImportError:
    pass

DART_API_KEY: str = os.environ.get("DART_API_KEY", "")
OUTPUT_DIR: str | None = os.environ.get("RADAR_PATH") or os.environ.get("OUTPUT_DIR") or None

# ── 엔진 1B 파라미터 (Z-Score 랭킹 시스템 적용) ───────────────────────────
ENGINE_1B_MKTCAP_MIN_억: float = 1_000
ENGINE_1B_MKTCAP_MAX_억: float = 5_000
ENGINE_1B_TOP_N: int = 2  # 최종 선별할 상위 종목 수

PRICE_CACHE_DB = Path("prices_cache.db")
FUNDAMENTAL_CACHE_DB = Path("fundamentals_cache.db")

warnings.filterwarnings("ignore")
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s", datefmt="%H:%M:%S")
logger = logging.getLogger("AntiGravity.Radar.B")

try:
    import FinanceDataReader as fdr
except Exception:
    fdr = None

try:
    import OpenDartReader as DartReader
except ImportError:
    logger.critical("OpenDartReader 미설치")
    sys.exit(1)

try:
    from pykrx import stock as pykrx_stock
except ImportError:
    logger.critical("pykrx 미설치")
    sys.exit(1)

class DataLoader:
    def __init__(self, dart_api_key: str, base_date: date):
        self.dart_api_key = dart_api_key
        self.base_date = base_date
        self.base_date_str = base_date.strftime("%Y%m%d")
        self.dart = DartReader(dart_api_key)
        self._market_df: Optional[pd.DataFrame] = None
        self._fundamental_cache: dict[str, dict] = {}
        self._ownership_cache: dict[str, dict] = {}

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
            raise RuntimeError("목록 로드 실패")
            
        self._market_df = pd.concat(frames, ignore_index=True)
        return self._market_df

    def get_market_fundamentals_fast(self) -> pd.DataFrame:
        """네이버 금융을 사용하여 PER, ROE 선행 필터링"""
        import requests, re
        from io import StringIO
        headers = {'User-Agent': 'Mozilla/5.0'}
        frames = []
        for sosok in ['0', '1']:
            for page in range(1, 40):
                url = f"https://finance.naver.com/sise/sise_market_sum.naver?sosok={sosok}&page={page}"
                try:
                    resp = requests.get(url, headers=headers, timeout=5)
                    df_list = pd.read_html(StringIO(resp.text))
                    df = next((d for d in df_list if '종목명' in d.columns), None)
                    if df is None: break
                    df = df[df['종목명'].notna()].copy()
                    if df.empty: break
                    codes = re.findall(r'main.naver\?code=(\d{6})', resp.text)
                    if len(codes) >= len(df):
                        df['code'] = codes[:len(df)]
                        frames.append(df[['code', 'PER', 'ROE']])
                except: break
        if frames:
            res = pd.concat(frames, ignore_index=True)
            res['PER'] = pd.to_numeric(res['PER'], errors='coerce')
            res['ROE'] = pd.to_numeric(res['ROE'], errors='coerce')
            res = res.set_index('code')
            logger.info("  네이버 금융 데이터 로드 성공 (PER, ROE 필터 적용)")
            return res
        return pd.DataFrame()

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
                    # 캐시 유효 기간: 3일 (재무 데이터는 자주 바뀌지 않음)
                    if "ttm_rev" in data and (datetime.now() - datetime.strptime(row[1], "%Y-%m-%d")).days < 3:
                        self._fundamental_cache[code] = data
                        return data
        except: pass

        result: dict = {
            "quarterly": [], "ttm_rev": 0, "ttm_op": 0, "ttm_ni": 0, "ttm_ocf": 0, "ttm_capex": 0, "ttm_fcf": 0,
            "ttm_opm": 0, "ttm_roe": 0, "debt_ratio": 0, "ttm_icr": 0, "error": False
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
                
                equity = _get_val(fs, ['자본총계'])
                debt = _get_val(fs, ['부채총계'])
                processed_quarters.append({"year": y, "quarter": q_label, "rev": rev, "op": op, "ni": ni, "ocf": ocf, "equity": equity, "debt": debt})

            if len(processed_quarters) >= 4:
                recent_4 = processed_quarters[:4]
                result.update({
                    "ttm_rev": sum(filter(None, [q["rev"] for q in recent_4])),
                    "ttm_op": sum(filter(None, [q["op"] for q in recent_4])),
                    "ttm_ni": sum(filter(None, [q["ni"] for q in recent_4])),
                    "ttm_ocf": sum(filter(None, [q["ocf"] for q in recent_4]))
                })
                if result["ttm_rev"] > 0: result["ttm_opm"] = result["ttm_op"] / result["ttm_rev"]
                latest = processed_quarters[0]
                if latest["equity"]:
                    result["debt_ratio"] = (latest["debt"] or 0) / latest["equity"]
                    result["ttm_roe"] = result["ttm_ni"] / latest["equity"]
            
            result["quarterly"] = processed_quarters
            with sqlite3.connect(FUNDAMENTAL_CACHE_DB) as conn:
                conn.execute("REPLACE INTO fundamentals (code, data, updated_at) VALUES (?, ?, ?)", (code, json.dumps(result), datetime.now().strftime("%Y-%m-%d")))
        except: result["error"] = True
        self._fundamental_cache[code] = result
        return result

    def get_ownership(self, code: str) -> dict:
        """RADAR-QUALITY-002: 외국인 지분율 조회.

        반환 형식 (dict):
          {
            "foreign_ratio": float | None,   # 0~1 비율, missing이면 None
            "status": "ok" | "empty" | "error" | "parse_error",
            "reason": str                    # missing 사유 (status != ok일 때만 의미 있음)
          }

        - "ok": pykrx에서 정상 응답을 받고 숫자 파싱 성공. ratio가 진짜 0이면 status='ok', foreign_ratio=0.0
        - "empty": pykrx가 빈 DataFrame을 반환 (휴장일·신규 상장·KRX 비공개 등)
        - "parse_error": 응답은 받았으나 숫자 변환 실패
        - "error": 네트워크/API 예외

        ⚠ missing(empty/parse_error/error)은 절대 0으로 압축하지 않는다.
           이 함수는 데이터 신뢰성 가드(RADAR-QUALITY-002)에 따라 missing과 실제 0을 구분한다.
        """
        if code in self._ownership_cache:
            return self._ownership_cache[code]

        try:
            df = pykrx_stock.get_exhaustion_rates_of_foreign_investment(
                self.base_date_str, self.base_date_str, code
            )
        except Exception as e:
            result = {
                "foreign_ratio": None,
                "status": "error",
                "reason": f"pykrx_exception: {type(e).__name__}",
            }
            self._ownership_cache[code] = result
            logger.debug(f"get_ownership({code}) pykrx exception: {e}")
            return result

        if df is None or df.empty:
            result = {
                "foreign_ratio": None,
                "status": "empty",
                "reason": "pykrx_empty_response",
            }
            self._ownership_cache[code] = result
            logger.debug(f"get_ownership({code}) empty response")
            return result

        try:
            raw = df["지분율"].iloc[-1]
            ratio = float(raw) / 100.0
        except (KeyError, ValueError, TypeError) as e:
            result = {
                "foreign_ratio": None,
                "status": "parse_error",
                "reason": f"parse_failure: {type(e).__name__}",
            }
            self._ownership_cache[code] = result
            logger.debug(f"get_ownership({code}) parse error: {e}")
            return result

        result = {"foreign_ratio": ratio, "status": "ok", "reason": ""}
        self._ownership_cache[code] = result
        return result

class Engine1B:
    def __init__(self, loader: DataLoader): self.loader = loader
    def scan(self) -> set[str]:
        logger.info("━━━ [엔진 1B] 초고속 필터링 스캔 시작 ━━━")
        passed: set[str] = set()
        mdf = self.loader.get_market_df()
        step1 = mdf[(mdf["mktcap_억"] >= ENGINE_1B_MKTCAP_MIN_억) & (mdf["mktcap_억"] <= ENGINE_1B_MKTCAP_MAX_억)].copy()
        codes_s1 = step1["code"].tolist()
        mktcap_map = dict(zip(step1["code"], step1["mktcap_억"]))
        
        # [Optimization 1] 네이버 선행 필터 (Z-Score 평가를 위해 조건 완화)
        logger.info(f"  [STEP1] 시총 통과: {len(codes_s1)}개. 선행 필터 적용 중...")
        naver_df = self.loader.get_market_fundamentals_fast()
        if not naver_df.empty:
            # 평가 대상 풀(Pool) 선행 필터 (PER 20 이하, ROE 8% 이상)
            survivors = naver_df[(naver_df.index.isin(codes_s1)) &
                                 (naver_df["PER"] <= 20) &
                                 (naver_df["PER"] > 0) &
                                 (naver_df["ROE"] >= 8.0)]
            codes_s2 = survivors.index.tolist()
            logger.info(f"  [STEP2] 선행 필터 통과: {len(codes_s2)}개 (PER <= 20, ROE >= 8%)")
        else:
            logger.warning("  선행 필터 실패. 전체 스캔을 수행합니다.")
            codes_s2 = codes_s1

        # [Optimization 2] DART 정밀 데이터 추출 및 Z-Score 랭킹 산출
        def _extract(code: str) -> Optional[dict]:
            try:
                fin = self.loader.get_dart_financials(code)
                if fin.get("error"): return None
                mktcap = mktcap_map.get(code, 0)
                qs = fin.get("quarterly", [])
                equity = qs[0].get("equity", 0) if qs else 0
                
                ttm_ni = fin.get("ttm_ni", 0)
                ttm_op = fin.get("ttm_op", 0)
                ttm_ocf = fin.get("ttm_ocf", 0)
                
                if equity is None or equity <= 0 or ttm_ni is None or ttm_ni <= 0 or mktcap <= 0: return None
                
                pbr = mktcap / (equity / 1e8)
                per = mktcap / (ttm_ni / 1e8)
                roe = fin.get("ttm_roe", 0)
                debt_ratio = fin.get("debt_ratio", 999)
                
                # 피크아웃 하드 필터: 최근 분기 영업이익 YoY 성장 (Acceleration)
                if len(qs) >= 5:
                    q0_op = qs[0].get("op", 0) or 0
                    q4_op = qs[4].get("op", 0) or 0
                    # 전년 동기 대비 실적이 꺾였거나 적자면 가치함정으로 간주하고 즉시 탈락
                    if q0_op <= 0 or q0_op <= q4_op:
                        return None
                
                # OPM (최근 분기 기준)
                opm = 0
                qs = fin.get("quarterly", [])
                if qs and qs[0].get("rev", 0):
                    opm = qs[0].get("op", 0) / qs[0].get("rev", 1)
                    
                # RADAR-QUALITY-002: 외국인 지분율 missing과 실제 0 구분
                own = self.loader.get_ownership(code)
                foreign_ratio = own.get("foreign_ratio")  # None if missing
                foreign_status = own.get("status", "ok")
                foreign_reason = own.get("reason", "")

                return {
                    "code": code,
                    "per": per,
                    "pbr": pbr,
                    "roe": roe,
                    "opm": opm,
                    "debt": debt_ratio,
                    "foreign": foreign_ratio,            # float | None — Z-score에서 fillna(0) neutral 처리
                    "foreign_status": foreign_status,
                    "foreign_reason": foreign_reason,
                    "ocf_margin": ttm_ocf / ttm_op if ttm_op > 0 else 0
                }
            except: return None

        valid_data = []
        with ThreadPoolExecutor(max_workers=15) as executor:
            futures = {executor.submit(_extract, c): c for c in codes_s2}
            for future in tqdm(as_completed(futures), total=len(codes_s2), desc="1B 데이터 추출"):
                res = future.result()
                if res: valid_data.append(res)
                
        if not valid_data:
            logger.warning("  추출된 데이터가 없어 1B 엔진을 종료합니다.")
            self.last_scoreboard = pd.DataFrame()
            return passed

        # 데이터프레임 변환
        df = pd.DataFrame(valid_data).set_index("code")

        # RADAR-QUALITY-002: foreign missing(=None) 종목 수 집계 + 로깅
        missing_foreign_codes = df.index[df["foreign"].isna()].tolist()
        if missing_foreign_codes:
            logger.info(
                f"  [STEP3] foreign_ownership_missing: {len(missing_foreign_codes)} / {len(df)} 종목 "
                f"(Z-score는 neutral 처리; 후보 유지)"
            )

        # 숫자 컬럼만 Z-score 정규화 대상으로 분리 (foreign_status/foreign_reason 같은 문자열 제외)
        _Z_COLUMNS = ["per", "pbr", "debt", "foreign", "roe", "opm", "ocf_margin"]
        numeric_df = df[_Z_COLUMNS].astype(float)

        # 극단치(Outlier) 클리핑 (5% ~ 95% 백분위수로 캡 씌우기)
        clipped_df = numeric_df.clip(lower=numeric_df.quantile(0.05), upper=numeric_df.quantile(0.95), axis=1)

        # Z-Score 정규화 (표준화). NaN은 skipna로 mean/std에서 제외됨.
        z_df = (clipped_df - clipped_df.mean()) / clipped_df.std()

        # RADAR-QUALITY-002: foreign이 missing(NaN)인 종목은 z=0(neutral)로 처리.
        # 이렇게 하면 (1) total_score가 NaN으로 전파되어 nlargest에서 silent 탈락하지 않고,
        # (2) foreign 부재가 점수 우대/감점으로 작용하지 않는다.
        z_df["foreign"] = z_df["foreign"].fillna(0.0)

        # Z-Score 종합 점수 산출 (가중치 적용 없이 합산)
        # 낮을수록 좋은 지표: PER, PBR, Debt, Foreign => 마이너스(-)
        # 높을수록 좋은 지표: ROE, OPM, OCF_Margin => 플러스(+)
        df["total_score"] = (-z_df["per"] - z_df["pbr"] - z_df["debt"] - z_df["foreign"]
                             + z_df["roe"] + z_df["opm"] + z_df["ocf_margin"])

        # 안전 검증: 다른 컬럼 NaN로 인한 total_score NaN 잔존 여부 로깅
        nan_score_codes = df.index[df["total_score"].isna()].tolist()
        if nan_score_codes:
            logger.warning(
                f"  [STEP3] total_score NaN 종목 {len(nan_score_codes)}개 — nlargest에서 자동 제외됨: "
                f"{nan_score_codes[:5]}"
            )

        # 상위 N개 추출
        top_codes = df.nlargest(ENGINE_1B_TOP_N, "total_score").index.tolist()
        passed.update(top_codes)

        # RADAR-QUALITY-002: scoreboard를 AntiGravityRadar.run()에서 사용할 수 있도록 보존
        self.last_scoreboard = df

        logger.info(f"  [STEP3] Z-Score 랭킹 계산 완료. 상위 {ENGINE_1B_TOP_N}개 종목 선별됨.")

        logger.info(f"━━━ [엔진 1B] 통과: {len(passed)}개 ━━━\n")
        return passed

class AntiGravityRadar:
    # RADAR-QUALITY-002: 데이터 가드용 확장 컬럼. 기존 5개 컬럼은 그대로 유지.
    _OUTPUT_COLUMNS = [
        "종목코드", "종목명", "통과엔진_목록", "현재가", "발견일자",
        "score", "foreign_ownership", "foreign_ownership_status",
        "foreign_ownership_missing", "warnings", "source_status",
    ]

    def __init__(self, dart_api_key: str, output_dir: str | None = None):
        self.loader = DataLoader(dart_api_key, date.today())
        self.output_dir = Path(output_dir) if output_dir else Path.cwd()

    def run(self):
        engine = Engine1B(self.loader)
        passed = engine.scan()
        # scoreboard에서 per-code score/foreign 정보 회수
        scoreboard = getattr(engine, "last_scoreboard", pd.DataFrame())
        # 결과가 없더라도 오늘 날짜 파일을 생성하여 사용자 확인 유도
        market_df = self.loader.get_market_df()
        results = market_df[market_df["code"].isin(passed)].copy()
        date_str = datetime.now().strftime('%Y-%m-%d')
        path = self.output_dir / "오늘의후보_B.csv"

        if not results.empty:
            new_rows = []
            for _, row in results.iterrows():
                code = row["code"]
                # scoreboard에서 해당 종목의 score / foreign 정보 회수 (없으면 안전한 default)
                if not scoreboard.empty and code in scoreboard.index:
                    sb = scoreboard.loc[code]
                    score_val = sb.get("total_score")
                    foreign_val = sb.get("foreign")  # float or NaN
                    foreign_status = sb.get("foreign_status") or "unknown"
                    foreign_reason = sb.get("foreign_reason") or ""
                else:
                    score_val = None
                    foreign_val = None
                    foreign_status = "unknown"
                    foreign_reason = "not_in_scoreboard"

                is_missing = (foreign_status != "ok") or (foreign_val is None) or pd.isna(foreign_val)

                warnings_list: list[str] = []
                if is_missing:
                    warnings_list.append(
                        f"foreign_ownership_missing:{foreign_status}"
                        + (f"({foreign_reason})" if foreign_reason else "")
                    )

                new_rows.append({
                    "종목코드": code,
                    "종목명": row["name"],
                    "통과엔진_목록": "1B",
                    "현재가": 0,
                    "발견일자": date_str,
                    "score": f"{float(score_val):.4f}" if score_val is not None and not pd.isna(score_val) else "",
                    "foreign_ownership": (
                        f"{float(foreign_val):.4f}"
                        if foreign_val is not None and not pd.isna(foreign_val)
                        else ""
                    ),
                    "foreign_ownership_status": foreign_status,
                    "foreign_ownership_missing": "true" if is_missing else "false",
                    "warnings": ";".join(warnings_list),
                    "source_status": (
                        "ok" if not is_missing else f"foreign_ownership:{foreign_status}"
                    ),
                })
            new_df = pd.DataFrame(new_rows, columns=self._OUTPUT_COLUMNS)
        else:
            new_df = pd.DataFrame(columns=self._OUTPUT_COLUMNS)

        new_df.to_csv(path, index=False, encoding="utf-8-sig")

        logger.info(f"✅ 결과 저장 완료 (현재 통과 {len(new_df)}개): {path}")
        if not new_df.empty:
            n_missing = sum(1 for v in new_df["foreign_ownership_missing"] if v == "true")
            if n_missing:
                logger.warning(
                    f"  [output] 통과 후보 {len(new_df)}개 중 {n_missing}개에 foreign_ownership_missing warning 포함"
                )

if __name__ == "__main__":
    if DART_API_KEY: AntiGravityRadar(DART_API_KEY, OUTPUT_DIR).run()
