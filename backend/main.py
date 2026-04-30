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
from datetime import datetime
from pathlib import Path

import pandas as pd
import yaml
from dotenv import load_dotenv
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

load_dotenv(Path(__file__).parent.parent / ".env")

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

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],   # Vercel 도메인으로 좁히려면 여기 수정
    allow_methods=["*"],
    allow_headers=["*"],
)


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


# ─── 후보 종목 ─────────────────────────────────────────────

@app.get("/candidates")
def get_candidates():
    result: dict = {}
    for csv in RADAR.glob("오늘의후보_*.csv"):
        key = csv.stem.split("_")[-1]   # A, B, C, D
        try:
            df = pd.read_csv(csv, dtype={"종목코드": str})
            result[key] = df.to_dict("records")
        except Exception:
            result[key] = []
    return result


# ─── 실행 엔드포인트 ────────────────────────────────────────

class RunReq(BaseModel):
    stock: str = ""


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


@app.post("/run/radar_a")
def run_radar_a():
    return _run([sys.executable, str(BASE / "Radar_A.py")])

@app.post("/run/radar_b")
def run_radar_b():
    return _run([sys.executable, str(BASE / "Radar_B.py")])

@app.post("/run/radar_c")
def run_radar_c():
    return _run([sys.executable, str(BASE / "Radar_C.py")])

@app.post("/run/radar_d")
def run_radar_d():
    return _run([sys.executable, str(BASE / "Radar_D.py")])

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


@app.get("/prices")
def get_prices(tickers: str = ""):
    """최신 종가 조회 (pykrx). tickers: 콤마 구분 종목코드"""
    from pykrx import stock as krx_stock
    from datetime import date, timedelta

    if not tickers.strip():
        return {}

    ticker_list = [t.strip() for t in tickers.split(",") if t.strip()]
    today_str = date.today().strftime("%Y%m%d")
    start_str = (date.today() - timedelta(days=14)).strftime("%Y%m%d")

    result = {}
    for ticker in ticker_list:
        try:
            df = krx_stock.get_market_ohlcv_by_date(start_str, today_str, ticker)
            if not df.empty:
                result[ticker] = int(df["종가"].iloc[-1])
        except Exception:
            pass
    return result


@app.get("/health")
def health():
    return {"status": "ok", "base": str(BASE)}
