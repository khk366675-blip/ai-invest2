from __future__ import annotations
from __future__ import annotations
"""
FastAPI 백엔드 — ai-invest 파이프라인 API 서버

실행:
  pip install -r backend/requirements.txt
  uvicorn backend.main:app --reload --port 8000

환경변수 (.env 또는 시스템):
  RADAR_PATH    — 오늘의후보_*.csv 저장 폴더
  OBSIDIAN_PATH — Obsidian 종목 MD 파일 폴더
  DECISIONS_DIR — debate_agent decisions JSON 폴더
"""
import json
import os
import subprocess
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pandas as pd
import yaml
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel

load_dotenv(Path(__file__).parent.parent / ".env", encoding="utf-8")

BASE     = Path(__file__).parent.parent
RADAR    = Path(os.getenv("RADAR_PATH",    str(BASE)))
OBSIDIAN = Path(os.getenv("OBSIDIAN_PATH", str(BASE)))


def _resolve_decisions_dir() -> Path:
    """debate_agent/config.yaml의 output.decisions_dir를 우선 사용.
    없으면 환경변수 DECISIONS_DIR, 그것도 없으면 기본 경로."""
    cfg_path = BASE / "debate_agent" / "config.yaml"
    try:
        with open(cfg_path, encoding="utf-8") as f:
            cfg = yaml.safe_load(f)
        d = cfg.get("output", {}).get("decisions_dir", "")
        if d:
            return Path(d)
    except Exception:
        pass
    return Path(os.getenv("DECISIONS_DIR", str(BASE / "debate_agent/decisions")))


DECISIONS = _resolve_decisions_dir()

app = FastAPI(title="Anti-Gravity API", version="1.0.0")

_raw_origins = os.getenv(
    "BACKEND_ALLOWED_ORIGINS",
    "http://localhost:3000,http://127.0.0.1:3000",
)
_allowed_origins = [o.strip() for o in _raw_origins.split(",") if o.strip()]
app.add_middleware(
    CORSMiddleware,
    allow_origins=_allowed_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def _token_auth_middleware(request: Request, call_next):
    expected = os.getenv("BACKEND_API_TOKEN")
    if not expected:
        return await call_next(request)
    if request.method == "OPTIONS" or request.url.path == "/health":
        return await call_next(request)
    actual = request.headers.get("X-Backend-Token")
    if actual != expected:
        return JSONResponse({"detail": "Unauthorized"}, status_code=401)
    return await call_next(request)


# ─── 결정 내역 ─────────────────────────────────────────────

@app.get("/decisions")
def list_decisions():
    results = []
    paths = sorted(DECISIONS.glob("*.json"), key=lambda p: p.stat().st_mtime, reverse=True)
    for p in paths:
        try:
            results.append(json.loads(p.read_text(encoding="utf-8")))
        except Exception:
            pass
    return results


@app.get("/decisions/{ticker}")
def get_decision(ticker: str):
    files = sorted(DECISIONS.glob(f"{ticker}_*.json"), reverse=True)
    if not files:
        raise HTTPException(404, f"결정 없음: {ticker}")
    return json.loads(files[0].read_text(encoding="utf-8"))


# ─── 파이프라인 분석 완료 종목 (Factsheets) ────────────────────────────────

@app.get("/factsheets")
def list_factsheets():
    """OBSIDIAN_PATH 내 종목 MD 파일 목록 반환 (_인덱스 등 시스템 파일 제외)."""
    results = []
    try:
        mds = sorted(OBSIDIAN.glob("*.md"), key=lambda p: p.stat().st_mtime, reverse=True)
        for md in mds:
            if md.stem.startswith("_"):
                continue
            results.append({
                "name": md.stem,
                "updated_at": datetime.fromtimestamp(md.stat().st_mtime).strftime("%Y-%m-%d %H:%M"),
            })
    except Exception:
        pass
    return results


# ─── AI Enrichment (COST-2) ────────────────────────────────────────────────

@app.get("/factsheets/{code}/ai-enrichment/status")
def get_ai_enrichment_status(code: str):
    """
    AI 보강 가능 상태 조회 (무료, 유료 API 호출 없음).
    
    Args:
        code: 종목코드 (6자리)
        
    Returns:
        status dict
    """
    from stock_db.ai_enrichment import get_enrichment_status
    
    # 종목코드 normalize (6자리)
    code = code.zfill(6)
    
    # Factsheet 파일 찾기 (종목명으로 저장되어 있음)
    # 먼저 code로 metadata 검색
    factsheet_path = None
    for md in OBSIDIAN.glob("*.md"):
        if md.stem.startswith("_"):
            continue
        try:
            content = md.read_text(encoding="utf-8")
            if f'종목코드: "{code}"' in content or f"종목코드: {code}" in content:
                factsheet_path = md
                break
        except Exception:
            continue
    
    if not factsheet_path:
        return {
            "ok": False,
            "code": code,
            "factsheet_exists": False,
            "can_run": False,
            "cache_status": "factsheet_missing",
            "warnings": ["Factsheet 파일을 찾을 수 없습니다."],
        }
    
    return get_enrichment_status(code, factsheet_path)


class AIEnrichmentRequest(BaseModel):
    confirm: bool = False
    force: bool = False
    model: str = None


@app.post("/factsheets/{code}/ai-enrichment")
def run_ai_enrichment_endpoint(code: str, req: AIEnrichmentRequest):
    """
    AI 보강 실행 (유료 API 호출).
    
    Args:
        code: 종목코드 (6자리)
        req: 요청 body (confirm, force, model)
        
    Returns:
        result dict
    """
    from stock_db.ai_enrichment import run_ai_enrichment
    
    # 종목코드 normalize (6자리)
    code = code.zfill(6)
    
    # Factsheet 파일 찾기
    factsheet_path = None
    for md in OBSIDIAN.glob("*.md"):
        if md.stem.startswith("_"):
            continue
        try:
            content = md.read_text(encoding="utf-8")
            if f'종목코드: "{code}"' in content or f"종목코드: {code}" in content:
                factsheet_path = md
                break
        except Exception:
            continue
    
    if not factsheet_path:
        return {
            "ok": False,
            "code": code,
            "error": "Factsheet 파일을 찾을 수 없습니다.",
        }
    
    return run_ai_enrichment(
        code=code,
        factsheet_path=factsheet_path,
        confirm=req.confirm,
        force=req.force,
        model=req.model,
    )


# ─── 후보 종목 ─────────────────────────────────────────────

@app.get("/candidates")
def get_candidates():
    result: dict = {}
    try:
        csv_paths = list(RADAR.glob("오늘의후보_*.csv"))
    except Exception:
        return result
    for csv_path in csv_paths:
        key = csv_path.stem.split("_")[-1]   # A, B, C, D, E, F
        try:
            df = pd.read_csv(csv_path, dtype=str, encoding="utf-8-sig", keep_default_na=False)
            # E/F use 'name'/'code' columns — normalize to match A-D display
            if "name" in df.columns and "종목명" not in df.columns:
                df["종목명"] = df["name"]
            if "code" in df.columns and "종목코드" not in df.columns:
                df["종목코드"] = df["code"]
            df["source_file"] = csv_path.name
            result[key] = df.to_dict("records")
        except Exception:
            result[key] = []
    return result


def _radar_candidate_file(radar: str) -> tuple[str, Path]:
    key = str(radar or "").strip().upper()
    allowed = {"E": "오늘의후보_E.csv", "F": "오늘의후보_F.csv"}
    if key not in allowed:
        raise HTTPException(403, "현재 수동 후보 제외는 high-risk Radar E/F에서만 지원됩니다.")
    return key, RADAR / allowed[key]


def _append_radar_removed_log(entry: dict) -> None:
    log_path = BASE / "data" / "radar_removed_candidates.json"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    rows: list[dict] = []
    if log_path.exists():
        try:
            loaded = json.loads(log_path.read_text(encoding="utf-8"))
            if isinstance(loaded, list):
                rows = loaded
        except Exception:
            rows = []
    rows.append(entry)
    log_path.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")


def _find_column(df: pd.DataFrame, candidates: list[str]) -> str | None:
    for col in candidates:
        if col in df.columns:
            return col
    return None


def _normalize_code(value: str) -> str:
    text = str(value or "").strip()
    return text.zfill(6) if text.isdigit() else text


@app.delete("/radar/candidates")
def delete_radar_candidate(req: RadarCandidateDeleteReq):
    radar, csv_path = _radar_candidate_file(req.radar)
    if not csv_path.exists():
        raise HTTPException(404, f"Radar 결과 파일을 찾을 수 없습니다: {csv_path.name}")

    code = _normalize_code(req.code)
    name = str(req.name or "").strip()
    if not code and not name:
        raise HTTPException(400, "code 또는 name 중 하나는 필요합니다.")

    try:
        df = pd.read_csv(csv_path, dtype=str, encoding="utf-8-sig", keep_default_na=False)
    except Exception as exc:
        raise HTTPException(500, f"Radar CSV 읽기 실패: {exc}")

    before_count = len(df)
    code_col = _find_column(df, ["code", "종목코드", "ticker"])
    name_col = _find_column(df, ["name", "종목명", "corp_name"])

    if code and code_col:
        code_mask = df[code_col].map(_normalize_code) == code
    else:
        code_mask = pd.Series([False] * len(df), index=df.index)

    if name and name_col:
        name_mask = df[name_col].astype(str).str.strip() == name
    else:
        name_mask = pd.Series([False] * len(df), index=df.index)

    if code and name and code_col and name_col:
        remove_mask = code_mask & name_mask
    elif code and code_col:
        remove_mask = code_mask
    elif name and name_col:
        remove_mask = name_mask
    else:
        raise HTTPException(400, "요청 후보를 매칭할 code/name 컬럼이 CSV에 없습니다.")

    removed_rows = int(remove_mask.sum())
    if removed_rows == 0:
        raise HTTPException(404, "일치하는 Radar 후보가 없습니다.")

    next_df = df.loc[~remove_mask].copy()
    try:
        next_df.to_csv(csv_path, index=False, encoding="utf-8-sig")
    except Exception as exc:
        raise HTTPException(500, f"Radar CSV 저장 실패: {exc}")

    log_entry = {
        "removed_at": datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds"),
        "radar": radar,
        "code": code,
        "name": name,
        "source_file": csv_path.name,
        "removed_rows": removed_rows,
        "reason": "user_removed_from_radar_ui",
    }
    _append_radar_removed_log(log_entry)

    return {
        "radar": radar,
        "code": code,
        "name": name,
        "source_file": csv_path.name,
        "removed_rows": removed_rows,
        "remaining_rows": len(next_df),
        "before_rows": before_count,
        "log_path": str(BASE / "data" / "radar_removed_candidates.json"),
    }


# ─── 실행 엔드포인트 ────────────────────────────────────────

class RunReq(BaseModel):
    stock: str = ""


class RadarCandidateDeleteReq(BaseModel):
    radar: str = ""
    code: str = ""
    name: str = ""
    source_file: str = ""


def _run(cmd: list[str], cwd: Path = BASE) -> dict:
    env = {**os.environ, "PYTHONIOENCODING": "utf-8", "PYTHONUTF8": "1"}
    proc = subprocess.run(
        cmd, capture_output=True, text=True, encoding="utf-8",
        cwd=str(cwd), timeout=600, env=env,
    )
    output = (proc.stdout + proc.stderr).strip()[-1000:]
    if proc.returncode != 0:
        raise HTTPException(500, f"실행 실패 (exit {proc.returncode})\n{output}")
    return {"message": output or "완료"}


def _run_summary_only():
    try:
        subprocess.run(
            [sys.executable, str(BASE / "run_radar.py"), "--summary-only"],
            cwd=str(BASE),
            check=True,
            capture_output=True
        )
    except Exception as e:
        print(f"[backend] WARNING: Failed to rebuild radar summary: {e}")


@app.post("/run/radar_a")
def run_radar_a():
    res = _run([sys.executable, str(BASE / "Radar_A.py")])
    _run_summary_only()
    return res

@app.post("/run/radar_b")
def run_radar_b():
    res = _run([sys.executable, str(BASE / "Radar_B.py")])
    _run_summary_only()
    return res

@app.post("/run/radar_c")
def run_radar_c():
    res = _run([sys.executable, str(BASE / "Radar_C.py")])
    _run_summary_only()
    return res

@app.post("/run/radar_d")
def run_radar_d():
    res = _run([sys.executable, str(BASE / "Radar_D.py")])
    _run_summary_only()
    return res

@app.post("/run/radar_all")
def run_radar_all():
    msgs = []
    for script in ["Radar_A.py", "Radar_B.py", "Radar_C.py", "Radar_D.py"]:
        path = BASE / script
        if not path.exists():
            continue
        try:
            r = _run([sys.executable, str(path)])
            msgs.append(f"[{script}] {r['message'][:120]}")
        except HTTPException as e:
            msgs.append(f"[{script}] 오류: {e.detail[:80]}")
    _run_summary_only()
    return {"message": "\n".join(msgs)}


@app.post("/run/radar_e")
def run_radar_e():
    res = _run([sys.executable, str(BASE / "Radar_E.py")])
    _run_summary_only()
    return res

@app.post("/run/radar_f")
def run_radar_f():
    res = _run([sys.executable, str(BASE / "Radar_F.py")])
    _run_summary_only()
    return res

@app.post("/run/radar_ef")
def run_radar_ef():
    msgs = []
    for script in ["Radar_E.py", "Radar_F.py"]:
        path = BASE / script
        if not path.exists():
            continue
        try:
            r = _run([sys.executable, str(path)])
            msgs.append(f"[{script}] {r['message'][:120]}")
        except HTTPException as e:
            msgs.append(f"[{script}] 오류: {e.detail[:80]}")
    _run_summary_only()
    return {"message": "\n".join(msgs)}


@app.post("/run/pipeline")
def run_pipeline():
    return _run([sys.executable, str(BASE / "run_pipeline.py")])


@app.post("/run/pipeline_single")
def run_pipeline_single(req: RunReq):
    if not req.stock:
        raise HTTPException(400, "stock 필드가 없습니다.")
    return _run([sys.executable, str(BASE / "run_pipeline.py"), "--stocks", req.stock])


@app.post("/run/debate")
def run_debate(req: RunReq):
    if not req.stock:
        raise HTTPException(400, "stock 필드가 없습니다.")

    # Obsidian 폴더에서 종목명.md 탐색
    md = OBSIDIAN / f"{req.stock}.md"
    if not md.exists():
        # stockdb 하위 폴더도 탐색
        candidates = list(OBSIDIAN.rglob(f"{req.stock}.md"))
        if not candidates:
            raise HTTPException(404, f"보고서 파일 없음: {req.stock}.md\n(탐색 경로: {OBSIDIAN})")
        md = candidates[0]

    return _run([
        sys.executable, "-m", "debate_agent.src.main",
        str(md), "--save-transcript"
    ])


def _fetch_ticker_price(
    ticker: str,
    fdr_start: str,
    fdr_end: str,
    krx_start: str,
    krx_end: str,
) -> tuple[int | None, str | None, str | None]:
    """FDR(primary) → pykrx(fallback) 순서로 최근 종가 조회.

    Returns:
        (price, source, warning)
        price가 None이면 양쪽 모두 실패. warning에 실패 이유 포함.
    """
    fdr_warn: str | None = None

    try:
        import FinanceDataReader as fdr  # type: ignore
        df = fdr.DataReader(ticker, start=fdr_start, end=fdr_end)
        if not df.empty and "Close" in df.columns:
            price = int(df["Close"].iloc[-1])
            if price > 0:
                return price, "fdr", None
        fdr_warn = f"FDR returned empty data for {ticker}"
    except Exception as exc:
        fdr_warn = f"FDR fetch failed for {ticker}: {type(exc).__name__}"

    try:
        from pykrx import stock as krx_stock  # type: ignore
        df = krx_stock.get_market_ohlcv_by_date(krx_start, krx_end, ticker)
        if not df.empty and "종가" in df.columns:
            price = int(df["종가"].iloc[-1])
            if price > 0:
                return price, "pykrx_fallback", fdr_warn
        return None, None, f"{fdr_warn}; pykrx returned empty data for {ticker}"
    except Exception as exc:
        return None, None, f"{fdr_warn}; pykrx fetch failed for {ticker}: {type(exc).__name__}"


@app.get("/prices")
def get_prices(tickers: str = ""):
    """최신 종가 조회 (FDR primary, pykrx fallback). tickers: 콤마 구분 종목코드

    응답 구조:
      {
        "prices":        {"005930": 75000, ...},
        "source_status": {"005930": "ok:fdr", "000660": "error", ...},
        "warnings":      ["FDR fetch failed for 000660: ...", ...]
      }
    """
    from datetime import date, timedelta

    if not tickers.strip():
        return {"prices": {}, "source_status": {}, "warnings": []}

    ticker_list = [t.strip() for t in tickers.split(",") if t.strip()]
    today = date.today()
    fdr_end   = today.strftime("%Y-%m-%d")
    fdr_start = (today - timedelta(days=14)).strftime("%Y-%m-%d")
    krx_end   = today.strftime("%Y%m%d")
    krx_start = (today - timedelta(days=14)).strftime("%Y%m%d")

    prices: dict[str, int] = {}
    source_status: dict[str, str] = {}
    warnings: list[str] = []

    for ticker in ticker_list:
        price, source, warning = _fetch_ticker_price(
            ticker, fdr_start, fdr_end, krx_start, krx_end
        )
        if price is not None:
            prices[ticker] = price
            source_status[ticker] = f"ok:{source}"
            if warning:
                # FDR 실패 + pykrx fallback 성공 시: 가격은 반환하되 FDR 실패 사유 노출
                warnings.append(warning)
        else:
            source_status[ticker] = "error"
            if warning:
                warnings.append(warning)

    return {"prices": prices, "source_status": source_status, "warnings": warnings}


def _normalize_code(code: str) -> str:
    """Normalize stock code to 6 digits with leading zeros."""
    return code.strip().zfill(6)


def _calculate_period_dates(period: str) -> tuple[str, str]:
    """Calculate start and end dates for the given period.
    
    Returns:
        (start_date, end_date) in YYYY-MM-DD format
    """
    from datetime import date, timedelta
    
    end = date.today()
    if period == "3m":
        start = end - timedelta(days=90)
    elif period == "6m":
        start = end - timedelta(days=180)
    elif period == "1y":
        start = end - timedelta(days=365)
    elif period == "3y":
        start = end - timedelta(days=1095)
    else:
        # Default to 1y for invalid periods
        start = end - timedelta(days=365)
    
    return start.strftime("%Y-%m-%d"), end.strftime("%Y-%m-%d")


def _calculate_moving_averages(df: pd.DataFrame) -> pd.DataFrame:
    """Calculate MA20, MA60, MA120 from close prices.
    
    Returns null for MA values when insufficient data points.
    """
    if df.empty or "Close" not in df.columns:
        return df
    
    df = df.copy()
    df["ma20"] = df["Close"].rolling(window=20, min_periods=20).mean()
    df["ma60"] = df["Close"].rolling(window=60, min_periods=60).mean()
    df["ma120"] = df["Close"].rolling(window=120, min_periods=120).mean()
    
    return df


@app.get("/prices/history")
def get_price_history(code: str = "", period: str = "1y"):
    """가격 히스토리 조회 (FDR primary). period: 3m/6m/1y/3y
    
    응답 구조:
      {
        "code": "003030",
        "period": "1y",
        "source": "fdr",
        "as_of": "2026-05-09",
        "prices": [{"date": "2025-05-09", "open": 120000, "high": 123000, "low": 118000, "close": 121000, "volume": 123456}],
        "indicators": {"ma20": 128000, "ma60": 122000, "ma120": 118000},
        "series": [{"date": "2025-05-09", "close": 121000, "volume": 123456, "ma20": null, "ma60": null, "ma120": null}],
        "source_status": {"price_history": "ok:fdr"},
        "warnings": []
      }
    """
    from datetime import date
    
    if not code.strip():
        raise HTTPException(400, "code parameter is required")
    
    code = _normalize_code(code)
    period = period.strip() or "1y"
    
    # Validate and calculate dates
    start_date, end_date = _calculate_period_dates(period)
    as_of = date.today().strftime("%Y-%m-%d")
    
    warnings: list[str] = []
    source_status: dict[str, str] = {}
    
    # Fetch price data from FDR
    try:
        import FinanceDataReader as fdr  # type: ignore
        df = fdr.DataReader(code, start=start_date, end=end_date)
        
        if df.empty:
            source_status["price_history"] = "missing"
            warnings.append(f"No price data available for {code}")
            return {
                "code": code,
                "period": period,
                "source": "fdr",
                "as_of": as_of,
                "prices": [],
                "indicators": {"ma20": None, "ma60": None, "ma120": None},
                "series": [],
                "source_status": source_status,
                "warnings": warnings,
            }
        
        # Calculate moving averages
        df = _calculate_moving_averages(df)
        
        # Build prices array (OHLCV)
        prices = []
        for idx, row in df.iterrows():
            prices.append({
                "date": idx.strftime("%Y-%m-%d") if hasattr(idx, "strftime") else str(idx),
                "open": int(row.get("Open", 0)) if pd.notna(row.get("Open")) else None,
                "high": int(row.get("High", 0)) if pd.notna(row.get("High")) else None,
                "low": int(row.get("Low", 0)) if pd.notna(row.get("Low")) else None,
                "close": int(row.get("Close", 0)) if pd.notna(row.get("Close")) else None,
                "volume": int(row.get("Volume", 0)) if pd.notna(row.get("Volume")) else None,
            })
        
        # Build series array (close, volume, MAs)
        series = []
        for idx, row in df.iterrows():
            series.append({
                "date": idx.strftime("%Y-%m-%d") if hasattr(idx, "strftime") else str(idx),
                "close": int(row.get("Close", 0)) if pd.notna(row.get("Close")) else None,
                "volume": int(row.get("Volume", 0)) if pd.notna(row.get("Volume")) else None,
                "ma20": int(row.get("ma20", 0)) if pd.notna(row.get("ma20")) else None,
                "ma60": int(row.get("ma60", 0)) if pd.notna(row.get("ma60")) else None,
                "ma120": int(row.get("ma120", 0)) if pd.notna(row.get("ma120")) else None,
            })
        
        # Extract latest indicators
        latest_ma20 = int(df["ma20"].iloc[-1]) if pd.notna(df["ma20"].iloc[-1]) else None
        latest_ma60 = int(df["ma60"].iloc[-1]) if pd.notna(df["ma60"].iloc[-1]) else None
        latest_ma120 = int(df["ma120"].iloc[-1]) if pd.notna(df["ma120"].iloc[-1]) else None
        
        indicators = {
            "ma20": latest_ma20,
            "ma60": latest_ma60,
            "ma120": latest_ma120,
        }
        
        source_status["price_history"] = "ok:fdr"
        
        return {
            "code": code,
            "period": period,
            "source": "fdr",
            "as_of": as_of,
            "prices": prices,
            "indicators": indicators,
            "series": series,
            "source_status": source_status,
            "warnings": warnings,
        }
        
    except ImportError:
        source_status["price_history"] = "error"
        warnings.append("FinanceDataReader not available")
        return {
            "code": code,
            "period": period,
            "source": "fdr",
            "as_of": as_of,
            "prices": [],
            "indicators": {"ma20": None, "ma60": None, "ma120": None},
            "series": [],
            "source_status": source_status,
            "warnings": warnings,
        }
    except Exception as exc:
        source_status["price_history"] = "error"
        warnings.append(f"Price history fetch failed for {code}: {type(exc).__name__} - {str(exc)}")
        return {
            "code": code,
            "period": period,
            "source": "fdr",
            "as_of": as_of,
            "prices": [],
            "indicators": {"ma20": None, "ma60": None, "ma120": None},
            "series": [],
            "source_status": source_status,
            "warnings": warnings,
        }


class PortfolioUpdateReq(BaseModel):
    market_regime: str = "neutral"


class ActionQueueStateUpdateReq(BaseModel):
    status: str | None = None
    user_note: str | None = None
    snoozed_until: str | None = None


@app.post("/run/portfolio_update")
def run_portfolio_update(req: PortfolioUpdateReq):
    """candidate_registry 재생성 + portfolio_manager_report.md 생성."""
    from portfolio.update import update_portfolio
    regime = req.market_regime.strip() or "neutral"
    if regime not in {"neutral", "risk_on", "risk_off"}:
        raise HTTPException(400, f"market_regime은 neutral/risk_on/risk_off 중 하나여야 합니다: {regime}")
    result = update_portfolio(market_regime=regime)
    if not result.get("ok"):
        raise HTTPException(500, result.get("error", "포트폴리오 업데이트 실패"))
    report_content = ""
    try:
        report_path = result.get("portfolio_report_path", "")
        if report_path:
            report_content = Path(report_path).read_text(encoding="utf-8")
    except Exception:
        pass
    return {
        "message": (
            f"완료 ({result['candidate_count']}개: "
            f"편입 {result['include_count']} / "
            f"관찰 {result['watchlist_count']} / "
            f"데이터보강 {result['data_required_count']} / "
            f"제외 {result['exclude_count']})"
        ),
        "candidate_count": result["candidate_count"],
        "include_count": result["include_count"],
        "watchlist_count": result["watchlist_count"],
        "data_required_count": result["data_required_count"],
        "exclude_count": result["exclude_count"],
        "report": report_content,
    }


@app.get("/health")
def health():
    return {"status": "ok", "base": str(BASE)}


# ─── Portfolio API ──────────────────────────────────────────────────────────

_DEFAULT_PORTFOLIO_JSON = {
    "generated_at": None,
    "market_regime": "neutral",
    "summary": {
        "total_weight_pct": 0.0,
        "cash_weight_pct": 0.0,
        "position_count": 0,
        "candidate_count": 0,
        "risk_level": "unknown",
        "new_buy_allowed": False,
    },
    "warnings": [],
    "recommended_actions": [],
    "risk_clusters": [],
    "candidates": [],
    "scenarios": [],
}


# ─── artifact freshness 검증 ──────────────────────────────

# Dashboard artifact별 freshness 최대 허용 시간(h)
_FRESHNESS_MAX_HOURS: dict[str, int] = {
    "market_snapshot": 24,
    "news_impacts":    24,
    "action_queue":    24,
    "upcoming_events": 48,
    "portfolio":       48,
    "refresh_board":   24,
}


def _artifact_age_hours(data: dict, file_path: Path | None = None) -> float | None:
    """generated_at(데이터) 또는 파일 mtime 기준 경과 시간(h). 둘 다 없으면 None."""
    gen_at = data.get("generated_at") if isinstance(data, dict) else None
    if gen_at:
        try:
            ts = datetime.fromisoformat(str(gen_at))
            if ts.tzinfo is None:
                ts = ts.replace(tzinfo=timezone.utc)
            return (datetime.now(tz=timezone.utc) - ts).total_seconds() / 3600
        except Exception:
            pass
    if file_path is not None:
        try:
            if file_path.exists():
                age_s = datetime.now(tz=timezone.utc).timestamp() - file_path.stat().st_mtime
                return age_s / 3600
        except Exception:
            pass
    return None


def _check_artifact_freshness(
    artifact_name: str,
    data: dict,
    file_path: Path | None,
    warnings: list[str],
) -> tuple[str, float | None]:
    """freshness 상태와 경과 시간을 반환. stale/unknown이면 warnings에 경고 추가."""
    max_hours = _FRESHNESS_MAX_HOURS.get(artifact_name, 24)
    age = _artifact_age_hours(data if isinstance(data, dict) else {}, file_path)
    if age is None:
        warnings.append(
            f"{artifact_name} artifact freshness unknown: "
            "missing generated_at and mtime fallback failed"
        )
        return "unknown", None
    if age > max_hours:
        gen_at = (data.get("generated_at") or "") if isinstance(data, dict) else ""
        msg = f"{artifact_name} artifact is stale: age {age:.1f}h"
        if gen_at:
            msg += f" (generated_at: {gen_at})"
        warnings.append(msg)
        return "stale", age
    return "fresh", age


def _default_market_snapshot(reason: str = "") -> dict:
    now = datetime.now()
    warnings = []
    if reason:
        warnings.append(f"Fallback market snapshot: {reason}")
    return {
        "generated_at": now.isoformat(timespec="seconds"),
        "date": now.strftime("%Y-%m-%d"),
        "title": "Market regime unavailable",
        "market_regime": "neutral",
        "risk_meter": 50,
        "risk_label": "Unknown",
        "summary_bullets": ["Market Snapshot is unavailable; neutral fallback is being used."],
        "key_takeaways": [
            "Use neutral assumptions until a fresh Market Snapshot is available.",
        ],
        "components": {},
        "warnings": warnings,
        "source_status": {
            "candidate_registry": "unknown",
            "portfolio_positions": "unknown",
            "radar_outputs": "unknown",
            "market_data": "missing",
        },
        "inputs": {},
        "coverage": {
            "candidate_count": 0,
            "portfolio_position_count": 0,
            "radar_candidate_count": 0,
            "db_required": False,
            "note": "Market Snapshot fallback does not use stock_database.db.",
        },
    }


def _default_portfolio_report() -> dict:
    return json.loads(json.dumps(_DEFAULT_PORTFOLIO_JSON))


def _safe_load_refresh_board_status() -> tuple[dict, list[str]]:
    """refresh_board_status.json 로드. 파일 없으면 빈 dict 반환."""
    warnings: list[str] = []
    try:
        from config import REFRESH_BOARD_STATUS_JSON_PATH
        if REFRESH_BOARD_STATUS_JSON_PATH.exists():
            data = json.loads(REFRESH_BOARD_STATUS_JSON_PATH.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data, warnings
        return {}, warnings
    except Exception as exc:
        warnings.append(f"refresh_board_status load failed: {exc}")
        return {}, warnings


def _safe_load_market_snapshot() -> tuple[dict, list[str]]:
    warnings = []
    try:
        from market.snapshot import load_market_snapshot
        snapshot = load_market_snapshot()
        if isinstance(snapshot, dict):
            return snapshot, warnings
        warnings.append("Market Snapshot loader returned a non-dict value.")
    except Exception as exc:
        warnings.append(f"Market Snapshot load failed: {exc}")
    return _default_market_snapshot("; ".join(warnings)), warnings


def _safe_update_market_snapshot() -> tuple[dict, list[str]]:
    warnings = []
    try:
        from market.snapshot import write_market_snapshot
        snapshot = write_market_snapshot()
        if isinstance(snapshot, dict):
            return snapshot, warnings
        warnings.append("Market Snapshot writer returned a non-dict value.")
    except Exception as exc:
        warnings.append(f"Market Snapshot update failed: {exc}")
    return _default_market_snapshot("; ".join(warnings)), warnings


def _default_upcoming_events(reason: str = "") -> dict:
    now = datetime.now()
    start = now.date()
    end = start + timedelta(days=30)
    warnings = ["Upcoming events unavailable; returning empty fallback."]
    if reason:
        warnings.append(reason)
    return {
        "generated_at": now.isoformat(timespec="seconds"),
        "window": {
            "start": start.isoformat(),
            "end": end.isoformat(),
            "days_ahead": 30,
        },
        "events": [],
        "summary": {
            "total_events": 0,
            "high_importance_count": 0,
            "candidate_event_count": 0,
            "portfolio_event_count": 0,
            "macro_event_count": 0,
        },
        "warnings": warnings,
        "source_status": {
            "macro_events": "error",
            "candidate_registry": "error",
            "portfolio_positions": "error",
        },
    }


def _safe_load_upcoming_events() -> tuple[dict, list[str]]:
    warnings = []
    try:
        from events.calendar import load_upcoming_events
        events_data = load_upcoming_events()
        if isinstance(events_data, dict):
            return events_data, warnings
        warnings.append("Upcoming Events loader returned a non-dict value.")
    except Exception as exc:
        warnings.append(f"Upcoming Events load failed: {exc}")
    return _default_upcoming_events("; ".join(warnings)), warnings


def _safe_update_upcoming_events() -> tuple[dict, list[str]]:
    warnings = []
    try:
        from events.calendar import write_upcoming_events
        events_data = write_upcoming_events()
        if isinstance(events_data, dict):
            return events_data, warnings
        warnings.append("Upcoming Events writer returned a non-dict value.")
    except Exception as exc:
        warnings.append(f"Upcoming Events update failed: {exc}")
    return _default_upcoming_events("; ".join(warnings)), warnings


def _default_action_queue(reason: str = "") -> dict:
    warnings = ["Action Queue unavailable; returning empty fallback."]
    if reason:
        warnings.append(reason)
    return {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "items": [],
        "summary": {
            "total_items": 0,
            "high_priority_count": 0,
            "pipeline_required_count": 0,
            "debate_rerun_count": 0,
            "risk_check_count": 0,
            "data_required_count": 0,
            "review_count": 0,
            "open_count": 0,
            "done_count": 0,
            "snoozed_count": 0,
        },
        "health": {
            "open_count": 0,
            "high_priority_open_count": 0,
            "overdue_count": 0,
            "stale_open_count": 0,
            "grouped_stock_count": 0,
            "expired_snooze_count": 0,
        },
        "groups": {
            "stocks": [],
            "ungrouped": {
                "open_count": 0,
                "high_priority_count": 0,
                "pipeline_required_count": 0,
                "risk_check_count": 0,
                "review_count": 0,
                "data_required_count": 0,
                "overdue_count": 0,
                "stale_open_count": 0,
                "types": [],
                "item_ids": [],
            },
        },
        "warnings": warnings,
        "source_status": {
            "candidate_registry": "error",
            "portfolio_positions": "error",
            "upcoming_events": "error",
            "market_snapshot": "error",
        },
    }


def _safe_load_action_queue() -> tuple[dict, list[str]]:
    warnings = []
    try:
        from insights.action_queue import load_action_queue
        queue_data = load_action_queue()
        if isinstance(queue_data, dict):
            return queue_data, warnings
        warnings.append("Action Queue loader returned a non-dict value.")
    except Exception as exc:
        warnings.append(f"Action Queue load failed: {exc}")
    return _default_action_queue("; ".join(warnings)), warnings


def _safe_update_action_queue() -> tuple[dict, list[str]]:
    warnings = []
    try:
        from insights.action_queue import write_action_queue
        queue_data = write_action_queue()
        if isinstance(queue_data, dict):
            return queue_data, warnings
        warnings.append("Action Queue writer returned a non-dict value.")
    except Exception as exc:
        warnings.append(f"Action Queue update failed: {exc}")
    return _default_action_queue("; ".join(warnings)), warnings


def _default_news_impacts(reason: str = "") -> dict:
    warnings = ["News Impact unavailable; returning empty fallback."]
    if reason:
        warnings.append(reason)
    return {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "version": "0.1",
        "mode": "fallback",
        "summary": {
            "impact_count": 0,
            "what_to_watch_count": 0,
            "portfolio_match_count": 0,
            "candidate_match_count": 0,
            "pipeline_required_count": 0,
            "data_required_count": 0,
            "filing_impact_count": 0,
            "dart_filing_count": 0,
            "high_impact_filing_count": 0,
            "risk_filing_count": 0,
            "risk_impact_count": 0,
            "review_impact_count": 0,
            "recent_impact_count": 0,
            "actionable_impact_count": 0,
        },
        "impacts": [],
        "what_to_watch": [],
        "warnings": warnings,
        "source_status": {
            "candidate_registry": "error",
            "portfolio_positions": "error",
            "upcoming_events": "error",
            "radar_outputs": "error",
            "news_source_items": "error",
        },
        "coverage": {
            "db_required": False,
            "note": "News Impact fallback does not filter by stock_database.db.",
        },
    }


def _safe_load_news_impacts() -> tuple[dict, list[str]]:
    warnings = []
    try:
        from insights.news_impact import load_news_impacts
        impact_data = load_news_impacts()
        if isinstance(impact_data, dict):
            return impact_data, warnings
        warnings.append("News Impact loader returned a non-dict value.")
    except Exception as exc:
        warnings.append(f"News Impact load failed: {exc}")
    return _default_news_impacts("; ".join(warnings)), warnings


def _safe_update_news_impacts() -> tuple[dict, list[str]]:
    warnings = []
    try:
        from insights.news_sources.collector import write_news_source_items
        source_result = write_news_source_items()
        if isinstance(source_result, dict):
            source_warnings = source_result.get("warnings") if isinstance(source_result.get("warnings"), list) else []
            warnings.extend(f"News source update warning: {warning}" for warning in source_warnings if warning)
        else:
            warnings.append("News source writer returned a non-dict value.")
    except Exception as exc:
        warnings.append(f"News source update failed: {exc}")

    try:
        from insights.news_impact import write_news_impacts
        impact_data = write_news_impacts()
        if isinstance(impact_data, dict):
            return impact_data, warnings
        warnings.append("News Impact writer returned a non-dict value.")
    except Exception as exc:
        warnings.append(f"News Impact update failed: {exc}")
    return _default_news_impacts("; ".join(warnings)), warnings


def _compact_news_impacts(impact_data: dict) -> dict:
    impacts = impact_data.get("impacts") if isinstance(impact_data.get("impacts"), list) else []
    what_to_watch = impact_data.get("what_to_watch") if isinstance(impact_data.get("what_to_watch"), list) else []
    top_impacts = impact_data.get("top_impacts") if isinstance(impact_data.get("top_impacts"), list) else []
    top_filing_impacts = impact_data.get("top_filing_impacts") if isinstance(impact_data.get("top_filing_impacts"), list) else []
    risk_impacts = impact_data.get("risk_impacts") if isinstance(impact_data.get("risk_impacts"), list) else []
    recent_impacts = impact_data.get("recent_impacts") if isinstance(impact_data.get("recent_impacts"), list) else []

    def impact_sort_key(item: dict) -> tuple[int, int, str, str]:
        action_hints = item.get("action_hints") if isinstance(item.get("action_hints"), list) else []
        is_risk = (
            "risk_check" in action_hints
            or int(item.get("impact_score") or 0) >= 75
            or str(item.get("direction") or "") == "bearish"
        )
        return (
            1 if is_risk else 0,
            int(item.get("impact_score") or 0),
            str(item.get("source_date") or ""),
            str(item.get("source_title") or ""),
        )

    action_rank = {
        "risk_check": 5,
        "pipeline_required": 4,
        "data_required": 4,
        "review": 3,
        "monitoring": 2,
        "none": 0,
    }
    status_rank = {
        "portfolio_holding": 5,
        "analyzed_candidate": 4,
        "filing_watch": 3,
        "pipeline_required": 3,
        "data_required": 3,
        "radar_candidate": 2,
        "unknown": 0,
    }

    def watch_sort_key(item: dict) -> tuple[int, int, str, str]:
        return (
            action_rank.get(str(item.get("next_action") or "none"), 0),
            status_rank.get(str(item.get("status") or "unknown"), 0),
            str(item.get("code") or ""),
            str(item.get("name") or ""),
        )

    return {
        "generated_at": impact_data.get("generated_at"),
        "summary": impact_data.get("summary") if isinstance(impact_data.get("summary"), dict) else {},
        "top_impacts": (risk_impacts or top_impacts or sorted(
            [item for item in impacts if isinstance(item, dict)],
            key=impact_sort_key,
            reverse=True,
        ))[:5],
        "top_filing_impacts": (top_filing_impacts or sorted(
            [item for item in impacts if isinstance(item, dict) and item.get("source_type") == "filing"],
            key=impact_sort_key,
            reverse=True,
        ))[:5],
        "risk_impacts": risk_impacts[:5],
        "recent_impacts": recent_impacts[:5],
        "top_what_to_watch": sorted(
            [item for item in what_to_watch if isinstance(item, dict)],
            key=watch_sort_key,
            reverse=True,
        )[:5],
        "warnings": impact_data.get("warnings") if isinstance(impact_data.get("warnings"), list) else [],
        "source_status": impact_data.get("source_status") if isinstance(impact_data.get("source_status"), dict) else {},
    }


def _safe_load_portfolio_report() -> tuple[dict, list[str]]:
    warnings = []
    try:
        from config import PORTFOLIO_REPORT_JSON_PATH
        if PORTFOLIO_REPORT_JSON_PATH.exists():
            data = json.loads(PORTFOLIO_REPORT_JSON_PATH.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                return data, warnings
            warnings.append("portfolio_manager_report.json is not a JSON object.")
        else:
            warnings.append("portfolio_manager_report.json not found; using empty portfolio fallback.")
    except Exception as exc:
        warnings.append(f"Portfolio report load failed: {exc}")
    return _default_portfolio_report(), warnings


def _safe_load_position_summary() -> tuple[dict, list[str]]:
    warnings = []
    try:
        from config import PORTFOLIO_POSITIONS_PATH
        from portfolio.state import load_positions, summarize_portfolio
        if not PORTFOLIO_POSITIONS_PATH.exists():
            warnings.append("portfolio_positions.csv not found.")
            return {}, warnings
        return summarize_portfolio(load_positions(PORTFOLIO_POSITIONS_PATH)), warnings
    except Exception as exc:
        warnings.append(f"Portfolio positions summary failed: {exc}")
        return {}, warnings


@app.get("/market/snapshot")
def get_market_snapshot():
    snapshot, warnings = _safe_load_market_snapshot()
    if warnings:
        snapshot.setdefault("warnings", []).extend(warnings)
    return snapshot


@app.post("/market/snapshot/update")
def update_market_snapshot():
    snapshot, warnings = _safe_update_market_snapshot()
    if warnings:
        snapshot.setdefault("warnings", []).extend(warnings)
    return snapshot


# ── Manual Override endpoints ─────────────────────────────────────────────────

class _ManualOverrideBreadth(BaseModel):
    enabled: bool = True
    kospi_advancers: int
    kospi_decliners: int
    kosdaq_advancers: int
    kosdaq_decliners: int
    note: str = ""


class _ManualOverrideFlows(BaseModel):
    enabled: bool = True
    window_days: int = 5
    foreign_net_buy_krw: float
    institution_net_buy_krw: float
    retail_net_buy_krw: float | None = None
    note: str = ""


class _ManualOverridePayload(BaseModel):
    enabled: bool
    as_of: str
    breadth: _ManualOverrideBreadth | None = None
    flows: _ManualOverrideFlows | None = None


def _default_manual_override() -> dict:
    return {"enabled": False, "as_of": "", "breadth": None, "flows": None}


@app.get("/market/manual-override")
def get_market_manual_override():
    try:
        from config import MARKET_MANUAL_OVERRIDE_JSON_PATH
        p = Path(MARKET_MANUAL_OVERRIDE_JSON_PATH)
        if not p.exists():
            return _default_manual_override()
        import json as _json
        return _json.loads(p.read_text(encoding="utf-8"))
    except Exception as exc:
        return {"error": str(exc), **_default_manual_override()}


@app.put("/market/manual-override")
def put_market_manual_override(payload: _ManualOverridePayload):
    try:
        from config import MARKET_MANUAL_OVERRIDE_JSON_PATH
        import json as _json
        p = Path(MARKET_MANUAL_OVERRIDE_JSON_PATH)
        p.parent.mkdir(parents=True, exist_ok=True)
        data_out = payload.model_dump(exclude_none=False)
        # Remove None values for cleaner JSON output
        if data_out.get("breadth") is None:
            data_out.pop("breadth", None)
        if data_out.get("flows") is None:
            data_out.pop("flows", None)
        p.write_text(_json.dumps(data_out, ensure_ascii=False, indent=2), encoding="utf-8")
        return {"ok": True, "path": str(p)}
    except Exception as exc:
        raise HTTPException(status_code=500, detail=str(exc))


@app.get("/events/upcoming")
def get_upcoming_events():
    events_data, warnings = _safe_load_upcoming_events()
    if warnings:
        events_data.setdefault("warnings", []).extend(warnings)
    return events_data


@app.post("/events/upcoming/update")
def update_upcoming_events():
    events_data, warnings = _safe_update_upcoming_events()
    if warnings:
        events_data.setdefault("warnings", []).extend(warnings)
    return events_data


@app.get("/action-queue")
def get_action_queue():
    queue_data, warnings = _safe_load_action_queue()
    if warnings:
        queue_data.setdefault("warnings", []).extend(warnings)
    return queue_data


@app.post("/action-queue/update")
def update_action_queue():
    queue_data, warnings = _safe_update_action_queue()
    if warnings:
        queue_data.setdefault("warnings", []).extend(warnings)
    return queue_data


@app.get("/news-impacts")
def get_news_impacts():
    impact_data, warnings = _safe_load_news_impacts()
    if warnings:
        impact_data.setdefault("warnings", []).extend(warnings)
    return impact_data


@app.post("/news-impacts/update")
def update_news_impacts():
    impact_data, warnings = _safe_update_news_impacts()
    if warnings:
        impact_data.setdefault("warnings", []).extend(warnings)
    return impact_data


@app.patch("/action-queue/items/{item_id}")
def patch_action_queue_item(item_id: str, body: ActionQueueStateUpdateReq):
    warnings = []
    try:
        from insights.action_queue_state import update_action_item_state
        update_action_item_state(item_id, body.model_dump(exclude_unset=True))
    except Exception as exc:
        warnings.append(f"Action Queue state update failed: {exc}")

    queue_data, load_warnings = _safe_load_action_queue()
    warnings.extend(load_warnings)
    if warnings:
        queue_data.setdefault("warnings", []).extend(warnings)
    return queue_data


@app.post("/action-queue/state/cleanup")
def cleanup_action_queue_state():
    warnings = []
    queue_data, load_warnings = _safe_load_action_queue()
    warnings.extend(load_warnings)
    try:
        from insights.action_queue_state import clear_missing_action_state
        valid_ids = {
            str(item.get("id"))
            for item in queue_data.get("items") or []
            if isinstance(item, dict) and item.get("id")
        }
        clear_missing_action_state(valid_ids)
        queue_data, reload_warnings = _safe_load_action_queue()
        warnings.extend(reload_warnings)
    except Exception as exc:
        warnings.append(f"Action Queue state cleanup failed: {exc}")
    if warnings:
        queue_data.setdefault("warnings", []).extend(warnings)
    return queue_data


# ─── History Snapshot API ─────────────────────────────────────────────────────


@app.get("/history/snapshots")
def get_history_snapshots():
    """Return read-only history snapshot summaries."""
    try:
        from backend.history_loader import list_history_snapshots
        snapshots = list_history_snapshots()
        return {
            "snapshots": snapshots,
            "count": len(snapshots),
            "warnings": [],
        }
    except Exception as exc:
        return {
            "snapshots": [],
            "count": 0,
            "warnings": [f"History snapshots unavailable: {exc}"],
        }


@app.get("/history/latest-diff")
def get_history_latest_diff():
    """Return read-only diff for the latest two history snapshots."""
    try:
        from backend.history_loader import build_latest_diff
        return build_latest_diff()
    except Exception as exc:
        return {
            "diff_available": False,
            "from": None,
            "to": None,
            "summary": {},
            "action_queue": {"new": [], "removed": [], "status_changed": []},
            "news_impacts": {"new": [], "removed": []},
            "market_snapshot": {},
            "warnings": [f"History diff unavailable: {exc}"],
            "missing_files": [],
            "schema_warnings": [],
        }


@app.get("/dashboard")
def get_dashboard():
    warnings: list[str] = []
    source_status: dict[str, str] = {}
    artifact_freshness: dict[str, dict] = {}

    from config import (
        ACTION_QUEUE_JSON_PATH,
        MARKET_SNAPSHOT_JSON_PATH,
        NEWS_IMPACTS_JSON_PATH,
        PORTFOLIO_REPORT_JSON_PATH,
        REFRESH_BOARD_STATUS_JSON_PATH,
        UPCOMING_EVENTS_JSON_PATH,
    )

    def _apply_freshness(key: str, data: dict, path: Path | None) -> str:
        f_status, age = _check_artifact_freshness(key, data, path, warnings)
        entry: dict = {"status": f_status}
        if age is not None:
            entry["age_hours"] = round(age, 1)
        artifact_freshness[key] = entry
        return f_status

    market_snapshot, market_warnings = _safe_load_market_snapshot()
    warnings.extend(market_warnings)
    ms_fresh = _apply_freshness("market_snapshot", market_snapshot, MARKET_SNAPSHOT_JSON_PATH)
    source_status["market_snapshot"] = "fallback" if market_warnings else ms_fresh

    portfolio_report, portfolio_warnings = _safe_load_portfolio_report()
    warnings.extend(portfolio_warnings)
    pf_fresh = _apply_freshness("portfolio", portfolio_report, PORTFOLIO_REPORT_JSON_PATH)
    source_status["portfolio_report"] = "fallback" if portfolio_warnings else pf_fresh

    position_summary, position_warnings = _safe_load_position_summary()
    warnings.extend(position_warnings)
    source_status["portfolio_positions"] = "ok" if not position_warnings else "fallback"
    if position_summary:
        portfolio_report.setdefault("summary", {}).setdefault(
            "position_count",
            position_summary.get("position_count", 0),
        )
        portfolio_report["position_summary"] = position_summary

    upcoming_events, event_warnings = _safe_load_upcoming_events()
    warnings.extend(event_warnings)
    ev_fresh = _apply_freshness("upcoming_events", upcoming_events, UPCOMING_EVENTS_JSON_PATH)
    source_status["upcoming_events"] = "fallback" if event_warnings else ev_fresh

    action_queue, action_queue_warnings = _safe_load_action_queue()
    warnings.extend(action_queue_warnings)
    aq_fresh = _apply_freshness("action_queue", action_queue, ACTION_QUEUE_JSON_PATH)
    source_status["action_queue"] = "fallback" if action_queue_warnings else aq_fresh

    news_impacts, news_impact_warnings = _safe_load_news_impacts()
    warnings.extend(news_impact_warnings)
    ni_fresh = _apply_freshness("news_impacts", news_impacts, NEWS_IMPACTS_JSON_PATH)
    source_status["news_impacts"] = "fallback" if news_impact_warnings else ni_fresh

    # refresh_board 마지막 실행 상태
    rb_status_data, rb_load_warnings = _safe_load_refresh_board_status()
    warnings.extend(rb_load_warnings)
    if not rb_status_data:
        source_status["refresh_board"] = "missing"
        artifact_freshness["refresh_board"] = {"status": "missing"}
        refresh_status: dict = {"status": "missing"}
    else:
        rb_fresh = _apply_freshness("refresh_board", rb_status_data, REFRESH_BOARD_STATUS_JSON_PATH)
        source_status["refresh_board"] = "fallback" if rb_load_warnings else rb_fresh
        # partial/error 실행이면 warnings에 요약 추가
        rb_run_status = rb_status_data.get("status", "unknown")
        if rb_run_status in ("partial", "error"):
            rb_summary = rb_status_data.get("summary", {})
            failed = rb_summary.get("failed_steps", [])
            if failed:
                warnings.append(
                    f"Last refresh_board run had errors in: {', '.join(failed)}"
                )
        for dw in rb_status_data.get("dependency_warnings") or []:
            warnings.append(f"refresh_board dependency: {dw}")
        refresh_status = {
            "status": rb_run_status,
            "generated_at": rb_status_data.get("generated_at"),
            "summary": rb_status_data.get("summary", {}),
            "dependency_warnings": rb_status_data.get("dependency_warnings", []),
        }

    return {
        "generated_at": datetime.now().isoformat(timespec="seconds"),
        "market_snapshot": market_snapshot,
        "portfolio": portfolio_report,
        "upcoming_events": upcoming_events,
        "action_queue": action_queue,
        "news_impacts": _compact_news_impacts(news_impacts),
        "warnings": warnings,
        "source_status": source_status,
        "artifact_freshness": artifact_freshness,
        "refresh_status": refresh_status,
    }


@app.get("/portfolio")
def get_portfolio_analysis():
    """Return portfolio_manager_report.json if available, else a default empty structure."""
    from config import PORTFOLIO_REPORT_JSON_PATH
    try:
        if PORTFOLIO_REPORT_JSON_PATH.exists():
            return json.loads(PORTFOLIO_REPORT_JSON_PATH.read_text(encoding="utf-8"))
    except Exception:
        pass
    return _DEFAULT_PORTFOLIO_JSON


class PortfolioUpdateReq2(BaseModel):
    market_regime: str = "neutral"


@app.post("/portfolio/update")
def portfolio_update(req: PortfolioUpdateReq2):
    """Rebuild candidate_registry + portfolio_manager_report.md and .json."""
    from portfolio.update import update_portfolio
    regime = req.market_regime.strip() or "neutral"
    if regime not in {"neutral", "risk_on", "risk_off", "auto"}:
        raise HTTPException(400, f"market_regime은 neutral/risk_on/risk_off 중 하나여야 합니다: {regime}")
    result = update_portfolio(market_regime=regime)
    if not result.get("ok"):
        raise HTTPException(500, result.get("error", "포트폴리오 업데이트 실패"))
    return {
        "message": (
            f"완료 ({result['candidate_count']}개: "
            f"편입 {result['include_count']} / "
            f"관찰 {result['watchlist_count']} / "
            f"데이터보강 {result['data_required_count']} / "
            f"제외 {result['exclude_count']})"
        ),
        **{k: result[k] for k in ("candidate_count", "include_count", "watchlist_count",
                                   "data_required_count", "exclude_count",
                                   "portfolio_report_path", "json_report_path",
                                   "requested_market_regime", "effective_market_regime",
                                   "market_snapshot_used", "warnings")
           if k in result},
    }


@app.get("/portfolio/positions")
def list_portfolio_positions():
    """Return all positions from portfolio_positions.csv with source_status."""
    from portfolio.state import load_positions_with_status
    try:
        result = load_positions_with_status()
        return {
            "items": result["positions"],
            "source_status": {"portfolio_positions": result["source_status"]},
            "warnings": result["warnings"]
        }
    except Exception as exc:
        return {
            "items": [],
            "source_status": {"portfolio_positions": "error"},
            "warnings": [f"Unexpected error loading portfolio positions: {type(exc).__name__}"]
        }


@app.get("/portfolio/positions/{code}")
def get_portfolio_position(code: str):
    """Get a single position by code."""
    from portfolio.state import get_position_by_code
    try:
        position = get_position_by_code(code)
        if position is None:
            return {
                "position": None,
                "source_status": {"portfolio_positions": "not_found"},
                "warnings": []
            }
        return {
            "position": position,
            "source_status": {"portfolio_positions": "ok"},
            "warnings": []
        }
    except Exception as exc:
        return {
            "position": None,
            "source_status": {"portfolio_positions": "error"},
            "warnings": [str(exc)]
        }


class PositionBody(BaseModel):
    code: str
    name: str = ""
    status: str = "unknown"
    current_weight_pct: float = 0.0
    target_weight_pct: float = 0.0
    avg_price: float | None = None
    quantity: int | None = None
    market_value: float | None = None
    memo: str = ""


@app.post("/portfolio/positions")
def add_portfolio_position(body: PositionBody):
    """Add (or update-if-exists) a position."""
    from portfolio.state import add_position
    result = add_position(body.model_dump())
    if not result.get("ok"):
        raise HTTPException(400, result.get("error", "추가 실패"))
    return result


class PositionUpdateBody(BaseModel):
    name: str | None = None
    status: str | None = None
    current_weight_pct: float | None = None
    target_weight_pct: float | None = None
    avg_price: float | None = None
    quantity: int | None = None
    market_value: float | None = None
    memo: str | None = None


@app.put("/portfolio/positions/{code}")
def update_portfolio_position(code: str, body: PositionUpdateBody):
    """Update fields of an existing position."""
    from portfolio.state import update_position
    updates = {k: v for k, v in body.model_dump().items() if v is not None}
    result = update_position(code, updates)
    if not result.get("ok"):
        raise HTTPException(404, result.get("error", "수정 실패"))
    return result


@app.delete("/portfolio/positions/{code}")
def delete_portfolio_position(code: str):
    """Delete a position by code."""
    from portfolio.state import delete_position
    result = delete_position(code)
    if not result.get("ok"):
        raise HTTPException(404, result.get("error", "삭제 실패"))
    return result


# ─── Focused Stocks API ────────────────────────────────────────────────────

from config import FOCUSED_STOCKS_JSON_PATH as _FOCUSED_PATH


def _read_focused() -> dict:
    """Read focused_stocks.json. Returns {'items': []} if missing or error."""
    try:
        if not _FOCUSED_PATH.exists():
            return {"items": []}
        return json.loads(_FOCUSED_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {"items": []}


def _write_focused(data: dict) -> None:
    _FOCUSED_PATH.write_text(
        json.dumps(data, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


class FocusedStockBody(BaseModel):
    name: str = ""
    reason: str = ""
    status: str = "focused"


@app.get("/focused-stocks")
def get_focused_stocks():
    return _read_focused()


@app.put("/focused-stocks/{code}")
def put_focused_stock(code: str, body: FocusedStockBody):
    code = code.strip()
    if not code:
        raise HTTPException(400, "code가 비어 있습니다.")
    data = _read_focused()
    items: list = data.get("items", [])
    now = datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")
    existing = next((i for i in items if i.get("code") == code), None)
    if existing:
        if body.name:
            existing["name"] = body.name
        existing["reason"] = body.reason
        existing["status"] = body.status
        existing["updated_at"] = now
    else:
        items.append({
            "code": code,
            "name": body.name,
            "status": body.status,
            "reason": body.reason,
            "created_at": now,
            "updated_at": now,
            "technical_scenario": None,
        })
    data["items"] = items
    _write_focused(data)
    item = next(i for i in data["items"] if i.get("code") == code)
    return {"ok": True, "item": item}


@app.delete("/focused-stocks/{code}")
def delete_focused_stock(code: str):
    code = code.strip()
    data = _read_focused()
    items: list = data.get("items", [])
    new_items = [i for i in items if i.get("code") != code]
    if len(new_items) == len(items):
        raise HTTPException(404, f"집중 검토 목록에 없는 종목: {code}")
    data["items"] = new_items
    _write_focused(data)
    return {"ok": True}


# ─── Price Scenarios API ───────────────────────────────────────────────────

from config import PRICE_SCENARIOS_JSON_PATH as _PRICE_SCENARIOS_PATH


def _normalize_code(code: str) -> str:
    """Normalize stock code to 6 digits with leading zeros."""
    return code.strip().zfill(6)


def _read_price_scenarios() -> dict:
    """Read price_scenarios.json. Returns {'items': []} if missing or error."""
    try:
        if not _PRICE_SCENARIOS_PATH.exists():
            return {"items": []}
        return json.loads(_PRICE_SCENARIOS_PATH.read_text(encoding="utf-8"))
    except Exception:
        return {"items": []}


def _write_price_scenarios(data: dict) -> None:
    _PRICE_SCENARIOS_PATH.write_text(
        json.dumps(data, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def _parse_optional_number(value) -> float | None:
    """Parse optional number field. Returns None if invalid."""
    if value is None or value == "":
        return None
    try:
        num = float(value)
        return num if num >= 0 else None
    except (ValueError, TypeError):
        return None


class PriceScenarioBody(BaseModel):
    name: str
    analysis_date: str
    buy_zone_low: float | None = None
    buy_zone_high: float | None = None
    target_price: float | None = None
    stop_loss: float | None = None
    current_price_note: str = ""
    technical_note: str = ""
    scenario_note: str = ""


@app.get("/price-scenarios")
def get_price_scenarios():
    """Get all price scenarios."""
    return _read_price_scenarios()


@app.get("/price-scenarios/{code}")
def get_price_scenario(code: str):
    """Get price scenario for a specific stock."""
    code = _normalize_code(code)
    data = _read_price_scenarios()
    items: list = data.get("items", [])
    item = next((i for i in items if i.get("code") == code), None)
    if not item:
        raise HTTPException(404, "Price scenario not found")
    return item


@app.put("/price-scenarios/{code}")
def put_price_scenario(code: str, body: PriceScenarioBody):
    """Save or update price scenario for a stock."""
    code = _normalize_code(code)
    if not code:
        raise HTTPException(400, "code가 비어 있습니다.")
    if not body.name:
        raise HTTPException(400, "name이 필수입니다.")
    if not body.analysis_date:
        raise HTTPException(400, "analysis_date가 필수입니다.")
    
    # Validate date format
    try:
        datetime.strptime(body.analysis_date, "%Y-%m-%d")
    except ValueError:
        raise HTTPException(400, "analysis_date는 YYYY-MM-DD 형식이어야 합니다.")
    
    data = _read_price_scenarios()
    items: list = data.get("items", [])
    now = datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")
    
    # Parse and validate numeric fields
    buy_zone_low = _parse_optional_number(body.buy_zone_low)
    buy_zone_high = _parse_optional_number(body.buy_zone_high)
    target_price = _parse_optional_number(body.target_price)
    stop_loss = _parse_optional_number(body.stop_loss)
    
    existing = next((i for i in items if i.get("code") == code), None)
    if existing:
        # Update existing
        existing["name"] = body.name
        existing["analysis_date"] = body.analysis_date
        existing["buy_zone_low"] = buy_zone_low
        existing["buy_zone_high"] = buy_zone_high
        existing["target_price"] = target_price
        existing["stop_loss"] = stop_loss
        existing["current_price_note"] = body.current_price_note
        existing["technical_note"] = body.technical_note
        existing["scenario_note"] = body.scenario_note
        existing["updated_at"] = now
    else:
        # Create new
        items.append({
            "code": code,
            "name": body.name,
            "analysis_date": body.analysis_date,
            "buy_zone_low": buy_zone_low,
            "buy_zone_high": buy_zone_high,
            "target_price": target_price,
            "stop_loss": stop_loss,
            "current_price_note": body.current_price_note,
            "technical_note": body.technical_note,
            "scenario_note": body.scenario_note,
            "created_at": now,
            "updated_at": now,
        })
    
    data["items"] = items
    try:
        _write_price_scenarios(data)
    except Exception as exc:
        raise HTTPException(500, f"Failed to save price scenario: {exc}")
    
    item = next(i for i in data["items"] if i.get("code") == code)
    return {"ok": True, "item": item}


@app.delete("/price-scenarios/{code}")
def delete_price_scenario(code: str):
    """Delete price scenario for a stock."""
    code = _normalize_code(code)
    data = _read_price_scenarios()
    items: list = data.get("items", [])
    new_items = [i for i in items if i.get("code") != code]
    if len(new_items) == len(items):
        raise HTTPException(404, "Price scenario not found")
    data["items"] = new_items
    _write_price_scenarios(data)
    return {"ok": True}


# ─── Stock Detail API ───────────────────────────────────────────────────────


@app.get("/stocks/{code}/detail")
def get_stock_detail(code: str, name: str = ""):
    """Return assembled stock detail for a single stock.

    Reads from generated artifacts (candidate_registry, radar CSVs, factsheets,
    debate notes, news_source_items, news_impacts, action_queue,
    portfolio_manager_report) — no external API calls, no LLM calls,
    no stock_database.db inclusion filter.

    Missing data → null/[]/missing_sections/warnings.
    pipeline_status summarises work state (needs_pipeline / needs_factsheet_review
    / reviewed), not an investment conclusion.
    buy/sell/order fields are not included.
    """
    from backend.stock_detail import build_stock_detail
    try:
        return build_stock_detail(code=code, name=name)
    except Exception as exc:
        raise HTTPException(500, f"Stock Detail 조립 실패: {exc}")
