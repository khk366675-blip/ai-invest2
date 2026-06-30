"""
종목 DB 풍부화 모듈.
SQLite에 이미 적재된 데이터를 활용하여 markdown 섹션을 추가 생성한다.
모든 함수는 실패 시 빈 문자열을 반환하여 기존 노트 생성을 방해하지 않는다.
"""
import contextlib
import hashlib
import io
import json
import math
import re
import sqlite3
import logging
from datetime import datetime, timedelta
from typing import Optional

import config
from stock_db.cache.manager import get_cache, set_cache

logger = logging.getLogger(__name__)


# ── LLM 캐시 자동 무효화 헬퍼 ─────────────────────────────────────────────────
# 프롬프트 템플릿이 바뀌면 hash가 바뀌어 캐시가 자동 무효화된다.
# JSON 스키마 구조가 바뀌면 schema_version을 수동으로 올린다.

def _short_hash(text: str) -> str:
    return hashlib.sha1(text.encode("utf-8")).hexdigest()[:8]


def _llm_cache_key(feature: str, schema_version: str, prompt: str, code: str, fiscal_year: int) -> str:
    """프롬프트 hash + 스키마 버전을 포함한 캐시 키 생성."""
    return f"{feature}_{schema_version}_{_short_hash(prompt)}_{code}_{fiscal_year}"


_QUARTER_ORDER = {"1Q": 1, "2Q": 2, "3Q": 3, "4Q": 4}


def render_quarterly_financials(stock_code: str, num_quarters: int = 8) -> str:
    """
    SQLite financials 테이블에서 분기 데이터 읽어 markdown 섹션 반환.

    Args:
        stock_code: 종목코드 (예: "214450")
        num_quarters: 표시할 최근 분기 수 (기본 8)

    Returns:
        markdown 섹션 문자열. 데이터 없거나 에러 발생 시 빈 문자열.
    """
    try:
        rows = _fetch_quarterly(stock_code, num_quarters)
        if not rows:
            return ""
        return _render_markdown(rows)
    except Exception as e:
        logger.warning(f"분기 재무 섹션 생성 실패 ({stock_code}): {e}")
        return ""


def _fetch_quarterly(stock_code: str, num_quarters: int) -> list[dict]:
    # FACTSHEET-QUALITY-001: period_type / calc_method / period_warning 도 함께 조회
    sql = """
        SELECT year, report_code, account_nm, thstrm_amount
        FROM financials
        WHERE code = ?
          AND report_code IN ('1Q', '2Q', '3Q', '4Q')
          AND account_nm IN ('rev', 'op', 'ni', 'period_type', 'calc_method',
                             'period_warning', 'data_quality')
        ORDER BY year DESC,
                 CASE report_code
                     WHEN '4Q' THEN 4
                     WHEN '3Q' THEN 3
                     WHEN '2Q' THEN 2
                     WHEN '1Q' THEN 1
                 END DESC
    """

    pivot: dict[tuple, dict] = {}
    _NUMERIC = {"rev", "op", "ni"}
    _TEXT = {"period_type", "calc_method", "period_warning", "data_quality"}

    with sqlite3.connect(str(config.DB_PATH)) as conn:
        for year, quarter, account_nm, amount_str in conn.execute(sql, (stock_code,)):
            key = (year, quarter)
            if key not in pivot:
                pivot[key] = {
                    "year": year, "quarter": quarter,
                    "rev": None, "op": None, "ni": None,
                    "period_type": None, "calc_method": None,
                    "period_warning": None, "stored_data_quality": None,
                }
            if account_nm in _NUMERIC:
                try:
                    pivot[key][account_nm] = float(amount_str)
                except (ValueError, TypeError):
                    pass
            elif account_nm in _TEXT:
                # storage가 'data_quality' 키를 'data_quality' account_nm으로 저장하나,
                # 이 함수 내 dict에서는 'stored_data_quality'로 보관 (UI용 data_quality와 분리)
                target_key = "stored_data_quality" if account_nm == "data_quality" else account_nm
                pivot[key][target_key] = amount_str

    if not pivot:
        return []

    sorted_keys = sorted(
        pivot.keys(),
        key=lambda k: (k[0], _QUARTER_ORDER.get(k[1], 0)),
        reverse=True,
    )

    rows = []
    # 동년 Q1 존재 여부 인덱스 (legacy 4Q 검증용)
    years_with_q1 = {k[0] for k in pivot.keys() if k[1] == "1Q"}

    for key in sorted_keys[:num_quarters]:
        q = pivot[key]
        rev = q["rev"]
        op = q["op"]
        period_type = q.get("period_type")
        stored_dq = q.get("stored_data_quality")
        period_warning = q.get("period_warning") or ""
        calc_method = q.get("calc_method") or ""
        year = q.get("year")
        quarter = q.get("quarter")

        # FACTSHEET-QUALITY-001 가드: uncertain 분기는 확정값으로 표시하지 않음
        is_uncertain = (
            period_type == "uncertain"
            or stored_dq in ("period_uncertain", "negative_revenue")
            or "uncertain" in calc_method
            or "ambiguous" in calc_method
        )

        # Legacy DB 가드: period_type 메타 없는 옛 데이터 중 위험 패턴 자동 탐지
        # 1) 옛 calc_method='annual_minus_quarters' (검증 안 된 4Q) + 동년 Q1 부재
        #    → 4Q가 Q1 매출까지 흡수했을 가능성 → uncertain 처리
        if (
            not is_uncertain
            and quarter == "4Q"
            and calc_method == "annual_minus_quarters"
            and year not in years_with_q1
        ):
            is_uncertain = True
            period_warning = (
                "legacy 4Q: 동년 Q1 데이터가 DB에 없는데 annual_minus_quarters로 계산됨 "
                "→ 4Q가 Q1 매출을 흡수했을 가능성. 다음 파이프라인 실행 시 재산출됨."
            )

        op_margin = None
        if not is_uncertain and rev is not None and rev > 0 and op is not None:
            op_margin = op / rev * 100

        if is_uncertain:
            dq_label = "period_uncertain"
        elif _is_anomaly(rev, op):
            dq_label = "anomaly"
        else:
            dq_label = "ok"

        rows.append({
            "year": q["year"],
            "quarter": q["quarter"],
            "rev": rev,
            "op": op,
            "ni": q["ni"],
            "op_margin": op_margin,
            "data_quality": dq_label,
            "period_warning": period_warning,
            "calc_method": q.get("calc_method") or "",
        })

    return rows


def _render_markdown(rows: list[dict]) -> str:
    anomaly_count = sum(1 for r in rows if r["data_quality"] == "anomaly")
    uncertain_count = sum(1 for r in rows if r["data_quality"] == "period_uncertain")
    total = len(rows)

    out = f"\n## 재무 시계열 (분기, 최근 {total}개)\n\n"

    if uncertain_count > 0:
        out += (
            f"> ⚠️ {total}개 분기 중 {uncertain_count}개가 **확인 필요** 상태입니다. "
            "DART 누적/분기/연간 기준 매핑이 확정되지 않아 단일 분기값을 표시하지 않습니다. "
            "사업보고서 원문에서 직접 확인하세요.\n\n"
        )
    if anomaly_count > 0:
        out += f"> ⚠️ {total}개 분기 중 {anomaly_count}개에서 데이터 이상 감지 (역산 오류 가능성)\n\n"

    out += "| 분기 | 매출(억) | 영업이익(억) | 영업이익률 | YoY 매출 | 상태 |\n"
    out += "|---|---|---|---|---|---|\n"

    for i, row in enumerate(rows):
        label = f"{row['year']}.{row['quarter']}"
        dq = row["data_quality"]

        if dq == "period_uncertain":
            rev_str = "확인 필요"
            op_str = "확인 필요"
            margin_str = "-"
            yoy_str = "-"
            warning = row.get("period_warning") or "기간 매핑 불확실"
            status = f"⚠️ {warning}"
        elif dq == "anomaly":
            rev_str = "⚠️ 이상"
            op_str = "⚠️ 이상"
            margin_str = "-"
            yoy_str = "-"
            status = "역산 이상"
        else:
            rev_val = row["rev"]
            op_val = row["op"]
            rev_str = f"{int(rev_val / 100):,}" if rev_val is not None else "-"
            op_str = f"{int(op_val / 100):,}" if op_val is not None else "-"
            margin_str = f"{row['op_margin']:.1f}%" if row["op_margin"] is not None else "-"

            yoy_str = "-"
            if i + 4 < len(rows):
                prev = rows[i + 4]
                if (
                    prev["data_quality"] == "ok"
                    and prev["quarter"] == row["quarter"]
                    and prev["rev"] is not None
                    and prev["rev"] > 0
                    and rev_val is not None
                ):
                    yoy = (rev_val - prev["rev"]) / prev["rev"] * 100
                    sign = "+" if yoy >= 0 else ""
                    yoy_str = f"{sign}{yoy:.1f}%"

            calc = row.get("calc_method") or ""
            if calc == "annual_minus_q3_9m_cumulative":
                status = "ok (9M 누계 차감)"
            elif calc == "annual_minus_quarters_verified":
                status = "ok (Q1~Q3 검증)"
            elif calc == "thstrm_add_amount_diff":
                status = "ok (누적 차분)"
            elif calc == "thstrm_amount_direct":
                status = "ok"
            elif calc == "thstrm_add_amount_q1":
                status = "ok"
            else:
                status = "ok"

        out += f"| {label} | {rev_str} | {op_str} | {margin_str} | {yoy_str} | {status} |\n"

    out += "\n> 데이터 출처: SQLite financials (현행 포맷) | 단위: 억원\n"
    if uncertain_count > 0:
        out += "> 확인 필요 분기: DART 누적/분기 컬럼(thstrm_amount / thstrm_add_amount)에서 단일 분기값을 안전하게 도출할 수 없음 — 반기/누적값을 분기로 잘못 매핑할 위험 회피\n"
    if anomaly_count > 0:
        out += "> 음수 또는 비정상 분기는 DART 누적치 역산 한계로 인한 데이터 이슈\n"
    out += "\n"

    return out


def _is_anomaly(rev: Optional[float], op: Optional[float]) -> bool:
    if rev is None or rev <= 0:
        return True
    if op is not None:
        op_margin = op / rev * 100
        if op_margin < -100 or op_margin > 100:
            return True
    return False


# ── valuation_history ─────────────────────────────────────────────────────────

def _ensure_valuation_history_table(conn: sqlite3.Connection) -> None:
    conn.execute("""
        CREATE TABLE IF NOT EXISTS valuation_history (
            code TEXT NOT NULL,
            date TEXT NOT NULL,
            per  REAL,
            pbr  REAL,
            PRIMARY KEY (code, date)
        )
    """)
    conn.commit()


def fetch_valuation_history(stock_code: str, years: int = 5) -> int:
    """
    pykrx에서 일자별 PER/PBR을 가져와 valuation_history 테이블에 누적.

    Returns: 새로 삽입된 행 수

    원칙:
    - 캐시 키 'val_hist_v1_{code}_{today}', TTL 1일 → 오늘 이미 수집했으면 즉시 0 반환
    - 증분 수집: valuation_history의 max(date) 다음 날부터 오늘까지
    - INSERT OR IGNORE → 기존 (code, date) 중복 스킵
    - PER/PBR 둘 다 NaN/0인 행은 저장하지 않음
    - pykrx 실패 시 0 반환, 예외 전파 안 함
    """
    today = datetime.now()
    today_iso = today.strftime("%Y-%m-%d")
    today_krx = today.strftime("%Y%m%d")

    cache_key = f"val_hist_v1_{stock_code}_{today_iso}"
    if get_cache(cache_key, "price") is not None:
        return 0

    try:
        with sqlite3.connect(str(config.DB_PATH)) as conn:
            _ensure_valuation_history_table(conn)

            row = conn.execute(
                "SELECT MAX(date) FROM valuation_history WHERE code = ?",
                (stock_code,),
            ).fetchone()
            max_date = row[0] if row and row[0] else None

            if max_date:
                start_dt = datetime.strptime(max_date, "%Y-%m-%d") + timedelta(days=1)
            else:
                start_dt = today - timedelta(days=365 * years)

            if start_dt.date() > today.date():
                set_cache(cache_key, {"inserted": 0})
                return 0

            start_krx = start_dt.strftime("%Y%m%d")

            try:
                from pykrx import stock as krx_stock
                with contextlib.redirect_stdout(io.StringIO()):
                    fund_df = krx_stock.get_market_fundamental_by_date(
                        start_krx, today_krx, stock_code
                    )
            except Exception as e:
                logger.warning(f"pykrx fundamental 수집 실패 ({stock_code}): {e}")
                return 0

            if fund_df is None or fund_df.empty:
                set_cache(cache_key, {"inserted": 0})
                return 0

            inserted = 0
            for idx, r in fund_df.iterrows():
                date_iso = idx.strftime("%Y-%m-%d") if hasattr(idx, "strftime") else str(idx)[:10]

                try:
                    per_v = float(r.get("PER", 0) or 0)
                    pbr_v = float(r.get("PBR", 0) or 0)
                except (TypeError, ValueError):
                    per_v = pbr_v = 0.0

                per_nan = per_v == 0 or math.isnan(per_v)
                pbr_nan = pbr_v == 0 or math.isnan(pbr_v)
                if per_nan and pbr_nan:
                    continue

                per_final = per_v if not per_nan else None
                pbr_final = pbr_v if not pbr_nan else None

                cur = conn.execute(
                    "INSERT OR IGNORE INTO valuation_history (code, date, per, pbr) VALUES (?, ?, ?, ?)",
                    (stock_code, date_iso, per_final, pbr_final),
                )
                inserted += cur.rowcount

            conn.commit()

        set_cache(cache_key, {"inserted": inserted})
        return inserted

    except Exception as e:
        logger.warning(f"fetch_valuation_history 실패 ({stock_code}): {e}")
        return 0


def render_valuation_band(stock_code: str) -> str:
    """
    valuation_history에서 5년 PER/PBR 밴드 계산하여 markdown 섹션 반환.
    fetch_valuation_history()를 먼저 실행하여 DB를 최신 상태로 유지.
    실패 시 빈 문자열 반환.
    """
    try:
        fetch_valuation_history(stock_code)

        today = datetime.now()
        five_years_ago = (today - timedelta(days=365 * 5)).strftime("%Y-%m-%d")

        with sqlite3.connect(str(config.DB_PATH)) as conn:
            _ensure_valuation_history_table(conn)
            rows = conn.execute(
                """
                SELECT date, per, pbr
                FROM valuation_history
                WHERE code = ? AND date >= ?
                ORDER BY date
                """,
                (stock_code, five_years_ago),
            ).fetchall()

        if not rows:
            return ""

        dates = [r[0] for r in rows]
        pers = [r[1] for r in rows if r[1] is not None and r[1] > 0]
        pbrs = [r[2] for r in rows if r[2] is not None and r[2] > 0]

        if not pers and not pbrs:
            return ""

        data_start = dates[0]
        data_end = dates[-1]
        total_days = (
            datetime.strptime(data_end, "%Y-%m-%d")
            - datetime.strptime(data_start, "%Y-%m-%d")
        ).days
        insufficient = total_days < 365

        curr_per = rows[-1][1]
        curr_pbr = rows[-1][2]
        n_days = len(rows)

        def _fmt(v):
            return f"{v:.2f}" if v is not None else "-"

        def _pct(val, values):
            if val is None or not values:
                return "-"
            count_le = sum(1 for v in values if v <= val)
            return f"{count_le / len(values) * 100:.1f}%"

        section = "\n## 밸류에이션 밴드 (KRX 5년)\n\n"

        if insufficient:
            section += (
                f"> ⚠️ 데이터 부족: {data_start} ~ {data_end} "
                f"({n_days}개 거래일) — 상장 기간 1년 미만\n\n"
            )

        section += "| 지표 | 현재 | 5년 평균 | 5년 최고 | 5년 최저 | 현재 분위 |\n"
        section += "|---|---|---|---|---|---|\n"

        per_avg = sum(pers) / len(pers) if pers else None
        per_max = max(pers) if pers else None
        per_min = min(pers) if pers else None
        section += (
            f"| PER | {_fmt(curr_per)} | {_fmt(per_avg)} | "
            f"{_fmt(per_max)} | {_fmt(per_min)} | {_pct(curr_per, pers)} |\n"
        )

        pbr_avg = sum(pbrs) / len(pbrs) if pbrs else None
        pbr_max = max(pbrs) if pbrs else None
        pbr_min = min(pbrs) if pbrs else None
        section += (
            f"| PBR | {_fmt(curr_pbr)} | {_fmt(pbr_avg)} | "
            f"{_fmt(pbr_max)} | {_fmt(pbr_min)} | {_pct(curr_pbr, pbrs)} |\n"
        )

        section += "\n> 분위 50% 미만 = 역사적 저평가 영역\n"
        section += (
            f"> 데이터 출처: KRX (pykrx) | "
            f"기간: {data_start} ~ {data_end} | {n_days}개 거래일\n\n"
        )

        return section

    except Exception as e:
        logger.warning(f"밸류에이션 밴드 섹션 생성 실패 ({stock_code}): {e}")
        return ""


# ── business_segments ─────────────────────────────────────────────────────────

_START_MARKERS = [
    'II. 사업의 내용', 'Ⅱ. 사업의 내용', '2. 사업의 내용',
    'II.사업의 내용', '2.사업의 내용', '제2장. 사업의 내용',
]
_END_MARKERS = [
    'III. 재무에 관한 사항', 'Ⅲ. 재무에 관한 사항', '3. 재무에 관한 사항',
    'III.재무에 관한 사항', '3.재무에 관한 사항', '제3장. 재무에 관한 사항',
    'III. 재무에관한사항',
]
_MAX_SECTION_CHARS = 30_000

_SEGMENT_PROMPT = """다음은 한국 상장사의 사업보고서 '사업의 내용' 섹션이다.
이 텍스트에서 사업부문 또는 제품별 매출 구성을 추출하라.

추출 규칙:
1. 매출 비중 표가 있으면 우선 사용
2. 매출 비중이 명시된 사업부문/제품만 추출 (단순 언급은 무시)
3. 비중은 % 단위 숫자로 (소수점 1자리)
4. YoY 성장률이 명시된 경우만 yoy_growth에 기록, 없으면 null
5. note에는 해당 세그먼트의 핵심 제품명 1~2개 (선택)
6. 추출 불가능하거나 표가 없으면 빈 배열 반환

반드시 다음 JSON 형식으로만 응답 (설명 텍스트 금지):
{{
  "segments": [
    {{"segment_name": "메디컬 에스테틱", "revenue_share": 65.3, "yoy_growth": 28.5, "note": "리쥬비-에스, 리엔톡스"}},
    ...
  ]
}}

본문:
{section_text}"""


def _ensure_business_segments_table(conn: sqlite3.Connection) -> None:
    conn.execute("""
        CREATE TABLE IF NOT EXISTS business_segments (
            code          TEXT    NOT NULL,
            fiscal_year   INTEGER NOT NULL,
            segment_name  TEXT    NOT NULL,
            revenue_share REAL,
            yoy_growth    REAL,
            note          TEXT,
            extracted_at  TEXT,
            PRIMARY KEY (code, fiscal_year, segment_name)
        )
    """)
    conn.commit()


_CROSSREF_WORDS = ('참고', '참조', '기재', '바랍니다', '하시기')
_MIN_SECTION_CHARS = 5_000


def _extract_business_section(report_text: str) -> str:
    """사업보고서 전문에서 '사업의 내용' 섹션 추출, 최대 30,000자.

    교차참조 오포착 방지:
    - 마커 직후 100자 안에 참고/참조 등 교차참조 어휘가 있으면 해당 매칭 스킵
    - 추출된 본문이 5,000자 미만이면 빈 문자열 반환 (내용 없는 섹션)
    """
    if not report_text:
        return ""

    candidates = []
    for sm in _START_MARKERS:
        pos = 0
        while True:
            idx = report_text.find(sm, pos)
            if idx == -1:
                break
            # 교차참조 필터: 마커 뒤 100자에 참고/참조 어휘가 있으면 스킵
            snippet = report_text[idx + len(sm): idx + len(sm) + 100]
            if any(w in snippet for w in _CROSSREF_WORDS):
                pos = idx + 1
                continue
            candidates.append((idx, sm))
            pos = idx + 1

    if not candidates:
        return ""

    best_start, best_end, best_len = -1, -1, 0
    for start_idx, sm in candidates:
        end_idx = len(report_text)
        for em in _END_MARKERS:
            ei = report_text.find(em, start_idx + len(sm))
            if ei != -1 and ei < end_idx:
                end_idx = ei
        span = end_idx - start_idx
        if span > best_len:
            best_len, best_start, best_end = span, start_idx, end_idx

    if best_start == -1:
        return ""

    section = report_text[best_start:best_end][:_MAX_SECTION_CHARS]
    if len(section) < _MIN_SECTION_CHARS:
        return ""
    return section


def _get_annual_report_text(stock_code: str) -> tuple[str, int]:
    """
    stock_code → DART 최신 사업보고서의 '사업의 내용' 섹션 텍스트.
    Returns: (section_text, fiscal_year) — 실패 시 ("", 0)
    """
    try:
        with sqlite3.connect(str(config.DB_PATH)) as conn:
            row = conn.execute(
                "SELECT name FROM stocks WHERE code = ?", (stock_code,)
            ).fetchone()
        if not row:
            return "", 0
        stock_name = row[0]

        from stock_db.collectors.financial import get_corp_code
        corp_code = get_corp_code(stock_name)
        if not corp_code or not config.DART_API_KEY:
            return "", 0

        import OpenDartReader
        dart = OpenDartReader(config.DART_API_KEY)

        end_dt = datetime.now()
        start_dt = end_dt - timedelta(days=365 * 2)

        with contextlib.redirect_stdout(io.StringIO()):
            df = dart.list(
                corp_code,
                start=start_dt.strftime("%Y%m%d"),
                end=end_dt.strftime("%Y%m%d"),
                kind='A',
            )

        if df is None or df.empty:
            return "", 0

        target_rcept_no = None
        fiscal_year = 0
        for _, row_data in df.iterrows():
            report_nm = row_data.get('report_nm', '')
            if '사업보고서' in report_nm and '정정' not in report_nm:
                target_rcept_no = row_data.get('rcept_no')
                m = re.search(r'\((\d{4})\.\d{2}\)', report_nm)
                if m:
                    fiscal_year = int(m.group(1))
                break

        if not target_rcept_no or not fiscal_year:
            return "", 0

        import warnings
        from bs4 import XMLParsedAsHTMLWarning, BeautifulSoup
        warnings.filterwarnings('ignore', category=XMLParsedAsHTMLWarning)

        with contextlib.redirect_stdout(io.StringIO()):
            html_content = dart.document(target_rcept_no)

        soup = BeautifulSoup(html_content, 'lxml')
        summary_el = soup.find('SUMMARY')
        if summary_el:
            summary_el.decompose()

        full_text = soup.get_text(separator='\n', strip=True)
        full_text = ' '.join(full_text.split())

        return _extract_business_section(full_text), fiscal_year

    except Exception as e:
        logger.warning(f"_get_annual_report_text 실패 ({stock_code}): {e}")
        return "", 0


def fetch_business_segments(stock_code: str, fiscal_year: int) -> list[dict]:
    """
    DART 사업보고서 본문에서 LLM으로 세그먼트별 매출 비중 추출.
    캐시 키: segments_v1_{code}_{fiscal_year}, TTL 'financial' (90일).
    실패 시 빈 리스트, 예외 전파 안 함.
    """
    cache_key = f"segments_v1_{stock_code}_{fiscal_year}"
    cached = get_cache(cache_key, "financial")
    if cached is not None:
        return cached

    try:
        section_text, actual_year = _get_annual_report_text(stock_code)
        if not section_text:
            return []  # 본문 추출 실패 → 캐시 저장 안 함 (재시도 가능하게)

        year_to_save = actual_year if actual_year else fiscal_year

        import anthropic
        client = anthropic.Anthropic(api_key=config.ANTHROPIC_API_KEY)
        prompt = _SEGMENT_PROMPT.format(section_text=section_text)

        response = client.messages.create(
            model="claude-haiku-4-5-20251001",
            max_tokens=1500,
            messages=[{"role": "user", "content": prompt}],
        )
        text = response.content[0].text

        start_idx = text.find('{')
        end_idx = text.rfind('}')
        if start_idx == -1 or end_idx == -1:
            return []  # LLM 응답 파싱 실패 → 캐시 저장 안 함

        data = json.loads(text[start_idx:end_idx + 1])
        segments = data.get("segments", [])

        if not segments:
            # 세그먼트 없음: 투자지주·단일사업 종목은 반복 LLM 호출 방지를 위해 빈 리스트 캐시
            set_cache(cache_key, [])
            return []

        total = sum(s.get("revenue_share") or 0 for s in segments)
        if total < 50 or total > 105:
            logger.warning(f"세그먼트 합계 이상 ({stock_code}, {total:.1f}%) — 폐기")
            return []  # 유효성 실패 → 캐시 저장 안 함 (재시도 가능하게)

        _save_business_segments(stock_code, year_to_save, segments)
        set_cache(cache_key, segments)
        return segments

    except Exception as e:
        logger.warning(f"fetch_business_segments 실패 ({stock_code}): {e}")
        return []


def _save_business_segments(stock_code: str, fiscal_year: int, segments: list[dict]) -> None:
    extracted_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with sqlite3.connect(str(config.DB_PATH)) as conn:
        _ensure_business_segments_table(conn)
        for s in segments:
            conn.execute(
                """
                INSERT OR REPLACE INTO business_segments
                    (code, fiscal_year, segment_name, revenue_share, yoy_growth, note, extracted_at)
                VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    stock_code, fiscal_year,
                    s.get("segment_name", ""),
                    s.get("revenue_share"),
                    s.get("yoy_growth"),
                    s.get("note", ""),
                    extracted_at,
                ),
            )
        conn.commit()


def render_business_segments(stock_code: str) -> str:
    """
    business_segments 테이블에서 최신 fiscal_year 데이터 읽어 markdown 섹션 반환.
    데이터 없으면 fetch_business_segments()로 수집 시도.
    세그먼트 1개 이하이거나 실패 시 빈 문자열.
    """
    try:
        with sqlite3.connect(str(config.DB_PATH)) as conn:
            _ensure_business_segments_table(conn)
            row = conn.execute(
                "SELECT MAX(fiscal_year) FROM business_segments WHERE code = ?",
                (stock_code,),
            ).fetchone()
            latest_year = row[0] if row and row[0] else None

        if latest_year is None:
            fiscal_year = datetime.now().year - 1
            segments = fetch_business_segments(stock_code, fiscal_year)
            if not segments:
                return ""
            latest_year = fiscal_year

        with sqlite3.connect(str(config.DB_PATH)) as conn:
            rows = conn.execute(
                """
                SELECT segment_name, revenue_share, yoy_growth, note, extracted_at
                FROM business_segments
                WHERE code = ? AND fiscal_year = ?
                ORDER BY revenue_share DESC
                """,
                (stock_code, latest_year),
            ).fetchall()

        if len(rows) <= 1:
            return ""

        extracted_at = rows[0][4][:10] if rows[0][4] else ""

        section = f"\n## 사업부문 매출 구성 (FY{latest_year})\n\n"
        section += "| 사업부문 | 매출 비중 | YoY | 비고 |\n"
        section += "|---|---|---|---|\n"

        for seg_name, rev_share, yoy, note, _ in rows:
            share_str = f"{rev_share:.1f}%" if rev_share is not None else "-"
            if yoy is not None:
                sign = "+" if yoy >= 0 else ""
                yoy_str = f"{sign}{yoy:.1f}%"
            else:
                yoy_str = "-"
            note_str = note if note else "-"
            section += f"| {seg_name} | {share_str} | {yoy_str} | {note_str} |\n"

        section += f"\n> 데이터 출처: DART 사업보고서 (LLM 파싱) | 추출일: {extracted_at}\n"
        section += "> ⚠️ LLM 추출이므로 정확한 수치는 원문 확인 권장\n\n"

        return section

    except Exception as e:
        logger.warning(f"사업부문 섹션 생성 실패 ({stock_code}): {e}")
        return ""


# ── governance ────────────────────────────────────────────────────────────────

def _ensure_governance_table(conn: sqlite3.Connection) -> None:
    conn.execute("""
        CREATE TABLE IF NOT EXISTS governance_snapshot (
            code                      TEXT NOT NULL,
            snapshot_date             TEXT NOT NULL,
            largest_holder_name       TEXT,
            largest_holder_share      REAL,
            related_party_total_share REAL,
            foreign_share             REAL,
            executive_changes_json    TEXT,
            raw_summary               TEXT,
            extracted_at              TEXT,
            PRIMARY KEY (code, snapshot_date)
        )
    """)
    conn.commit()


def _mask_name(name: str) -> str:
    """한국 인명은 성씨 1자 + 'OO' 마스킹. 외국명·법인명은 원본 유지."""
    if not name:
        return name
    if '가' <= name[0] <= '힣':
        return name[0] + "OO"
    return name


def _parse_float_val(val) -> Optional[float]:
    if val is None:
        return None
    try:
        s = str(val).replace(',', '').strip()
        if s in ('', '-', 'nan', 'None'):
            return None
        return float(s)
    except (ValueError, TypeError):
        return None


_LARGEST_HOLDER_RELATES = ['본인', '최대주주', '지배회사', '최대주주 본인']
_TOTAL_NMS = {'계', '소계', '합계'}


def _fetch_largest_holder(dart, corp_code: str, fiscal_year: int) -> tuple:
    """
    dart.report(..., '최대주주', ...) 파싱.
    Returns: (largest_holder_name, largest_holder_share, related_party_total, snapshot_date)

    최대주주 식별 우선순위:
    1. relate가 _LARGEST_HOLDER_RELATES 중 하나인 행 (순서대로 첫 번째)
    2. 위에서 없으면 nm이 _TOTAL_NMS가 아닌 행 중 trmend_posesn_stock_qota_rt 최대 행
    """
    try:
        df = dart.report(corp_code, '최대주주', fiscal_year, reprt_code='11011')
        if df is None or df.empty:
            return None, None, None, ""

        largest_name = largest_share = related_total = None
        snapshot_date = ""

        relate_col = 'relate' if 'relate' in df.columns else None
        nm_col = 'nm' if 'nm' in df.columns else None
        stock_knd_col = 'stock_knd' if 'stock_knd' in df.columns else None
        share_col = 'trmend_posesn_stock_qota_rt'

        # 스냅샷 날짜 먼저 추출
        if 'stlm_dt' in df.columns:
            for _, row in df.iterrows():
                dt = str(row.get('stlm_dt', '') or '').strip()
                if dt:
                    snapshot_date = dt
                    break

        rows_list = list(df.iterrows())

        # 1단계: relate 우선순위 매칭
        for target_relate in _LARGEST_HOLDER_RELATES:
            for _, row in rows_list:
                relate = str(row.get(relate_col, '') or '').strip() if relate_col else ''
                if relate == target_relate:
                    nm = str(row.get(nm_col, '') or '').strip() if nm_col else ''
                    largest_name = nm
                    largest_share = _parse_float_val(row.get(share_col))
                    break
            if largest_name:
                break

        # 2단계: relate로 못 찾으면 지분율 최대 행 (합계 행 제외)
        if not largest_name:
            best_share = -1.0
            for _, row in rows_list:
                nm = str(row.get(nm_col, '') or '').strip() if nm_col else ''
                if nm in _TOTAL_NMS:
                    continue
                val = _parse_float_val(row.get(share_col))
                if val is not None and val > best_share:
                    best_share = val
                    largest_name = nm
                    largest_share = val

        # 특수관계인 합계: nm이 _TOTAL_NMS이고 보통주인 행
        for _, row in rows_list:
            nm = str(row.get(nm_col, '') or '').strip() if nm_col else ''
            stock_knd = str(row.get(stock_knd_col, '') or '').strip() if stock_knd_col else ''
            if nm in _TOTAL_NMS:
                # stock_knd 컬럼 없는 경우도 허용 (첫 번째 합계 행 사용)
                if not stock_knd_col or stock_knd == '보통주':
                    related_total = _parse_float_val(row.get(share_col))
                    break

        return largest_name, largest_share, related_total, snapshot_date

    except Exception as e:
        logger.warning(f"최대주주 조회 실패 ({corp_code}, FY{fiscal_year}): {e}")
        return None, None, None, ""


def _fetch_executive_changes(dart, corp_code: str, fiscal_year: int) -> list[dict]:
    """
    당해/전년도 임원 보고서 비교로 신규 진입(선임 추정)/퇴출(사임·해임 추정) 탐지.
    날짜는 "FY{year} 결산일 기준" 텍스트로 표기.
    최대 10건.
    """
    changes: list[dict] = []
    try:
        def _get_officer_map(year: int) -> dict[str, str]:
            try:
                df = dart.report(corp_code, '임원', year, reprt_code='11011')
                if df is None or df.empty or 'nm' not in df.columns:
                    return {}
                result = {}
                for _, row in df.iterrows():
                    nm = str(row.get('nm', '') or '').strip()
                    ofcps = str(row.get('ofcps', '') or '').strip() or '-'
                    if nm and nm != '계':
                        result[nm] = ofcps
                return result
            except Exception:
                return {}

        curr = _get_officer_map(fiscal_year)
        prev = _get_officer_map(fiscal_year - 1)

        for nm in sorted(set(curr) - set(prev)):
            changes.append({
                "date": f"FY{fiscal_year} 결산일 기준",
                "name": nm,
                "position": curr[nm],
                "change": "선임 추정",
            })
        for nm in sorted(set(prev) - set(curr)):
            changes.append({
                "date": f"FY{fiscal_year - 1} 결산일 기준",
                "name": nm,
                "position": prev[nm],
                "change": "퇴출 추정",
            })
    except Exception as e:
        logger.warning(f"임원 변동 추정 실패 ({corp_code}): {e}")

    return changes[:10]


def _fetch_foreign_share_pykrx(stock_code: str) -> Optional[float]:
    """pykrx 외국인 한도소진율 조회. 최근 5거래일 역탐색. 실패 시 None."""
    try:
        from pykrx import stock as krx_stock
        for days_back in range(0, 5):
            target = (datetime.now() - timedelta(days=days_back)).strftime("%Y%m%d")
            with contextlib.redirect_stdout(io.StringIO()):
                df = krx_stock.get_exhaustion_rates_of_foreign_investment_by_date(
                    target, target, stock_code
                )
            if df is None or df.empty:
                continue
            for col in ['한도소진율', '소진율']:
                if col in df.columns:
                    val = _parse_float_val(df[col].iloc[-1])
                    if val is not None:
                        return round(val, 2)
        return None
    except Exception as e:
        logger.debug(f"외국인 지분율 조회 실패 ({stock_code}): {e}")
        return None


def fetch_governance_data(stock_code: str) -> dict:
    """
    DART에서 지배구조 데이터 수집.
    캐시 키: governance_v1_{code}, TTL 'financial' (90일).
    실패 시 빈 dict, 예외 전파 안 함.
    """
    cache_key = f"governance_v1_{stock_code}"
    cached = get_cache(cache_key, "financial")
    if cached is not None:
        return cached

    try:
        with sqlite3.connect(str(config.DB_PATH)) as conn:
            row = conn.execute(
                "SELECT name FROM stocks WHERE code = ?", (stock_code,)
            ).fetchone()
        if not row:
            return {}
        stock_name = row[0]

        from stock_db.collectors.financial import get_corp_code
        corp_code = get_corp_code(stock_name)
        if not corp_code or not config.DART_API_KEY:
            return {}

        import OpenDartReader
        dart = OpenDartReader(config.DART_API_KEY)

        fiscal_year = datetime.now().year - 1  # FY2025

        l_name, l_share, rel_total, snap_date = _fetch_largest_holder(dart, corp_code, fiscal_year)
        if l_name is None:
            fiscal_year -= 1
            l_name, l_share, rel_total, snap_date = _fetch_largest_holder(dart, corp_code, fiscal_year)

        if l_name is None:
            return {}  # 빈 결과는 캐시 저장 안 함 → 다음 실행 시 재시도

        exec_changes = _fetch_executive_changes(dart, corp_code, fiscal_year)
        foreign_share = _fetch_foreign_share_pykrx(stock_code)

        masked = _mask_name(l_name)
        chg_count = len(exec_changes)
        raw_summary = (
            f"최대주주 {masked} 외 특수관계인 지분율 {rel_total:.1f}%, "
            f"임원 변동 {chg_count}건 추정"
            if rel_total is not None
            else f"최대주주 {masked}, 임원 변동 {chg_count}건 추정"
        )

        result = {
            "snapshot_date": snap_date,
            "largest_holder_name": l_name,
            "largest_holder_share": l_share,
            "related_party_total_share": rel_total,
            "foreign_share": foreign_share,
            "executive_changes": exec_changes,
            "raw_summary": raw_summary,
        }

        _save_governance_snapshot(stock_code, result)
        set_cache(cache_key, result)
        return result

    except Exception as e:
        logger.warning(f"fetch_governance_data 실패 ({stock_code}): {e}")
        return {}


def _save_governance_snapshot(stock_code: str, data: dict) -> None:
    extracted_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with sqlite3.connect(str(config.DB_PATH)) as conn:
        _ensure_governance_table(conn)
        conn.execute(
            """
            INSERT OR REPLACE INTO governance_snapshot
                (code, snapshot_date, largest_holder_name, largest_holder_share,
                 related_party_total_share, foreign_share, executive_changes_json,
                 raw_summary, extracted_at)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                stock_code,
                data.get("snapshot_date", ""),
                data.get("largest_holder_name"),
                data.get("largest_holder_share"),
                data.get("related_party_total_share"),
                data.get("foreign_share"),
                json.dumps(data.get("executive_changes", []), ensure_ascii=False),
                data.get("raw_summary", ""),
                extracted_at,
            ),
        )
        conn.commit()


def render_governance(stock_code: str) -> str:
    """
    governance_snapshot에서 최신 데이터 읽어 markdown 섹션 반환.
    데이터 없으면 fetch_governance_data()로 수집 시도.
    largest_holder_name이 없으면 빈 문자열.
    """
    try:
        with sqlite3.connect(str(config.DB_PATH)) as conn:
            _ensure_governance_table(conn)
            db_row = conn.execute(
                """
                SELECT snapshot_date, largest_holder_name, largest_holder_share,
                       related_party_total_share, foreign_share,
                       executive_changes_json, extracted_at
                FROM governance_snapshot
                WHERE code = ?
                ORDER BY snapshot_date DESC
                LIMIT 1
                """,
                (stock_code,),
            ).fetchone()

        if db_row:
            snap_date, l_name, l_share, rel_total, foreign, exec_json, extracted_at = db_row
            exec_changes = json.loads(exec_json) if exec_json else []
        else:
            data = fetch_governance_data(stock_code)
            if not data or not data.get("largest_holder_name"):
                return ""
            snap_date = data.get("snapshot_date", "")
            l_name = data.get("largest_holder_name")
            l_share = data.get("largest_holder_share")
            rel_total = data.get("related_party_total_share")
            foreign = data.get("foreign_share")
            exec_changes = data.get("executive_changes", [])
            extracted_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        if not l_name:
            return ""

        section = "\n## 지배구조 정보 (DART 자동)\n\n"
        section += "| 항목 | 값 |\n|---|---|\n"
        section += f"| 최대주주 | {_mask_name(l_name)} |\n"
        if l_share is not None:
            section += f"| 최대주주 지분율 | {l_share:.1f}% |\n"
        if rel_total is not None:
            section += f"| 최대주주+특수관계인 합계 | {rel_total:.1f}% |\n"
        if foreign is not None:
            section += f"| 외국인 한도소진율 | {foreign:.1f}% |\n"

        if exec_changes:
            section += "\n> ⚠️ DART는 인사 변동 이력을 직접 제공하지 않아 임원 보고서 비교로 추정한 결과입니다\n\n"
            section += "**최근 임원 변동 추정 (최대 10건)**\n\n"
            section += "| 기준 | 성명 | 직위 | 변동 |\n|---|---|---|---|\n"
            for ch in exec_changes:
                section += (
                    f"| {ch.get('date', '-')} "
                    f"| {_mask_name(ch.get('name', ''))} "
                    f"| {ch.get('position', '-')} "
                    f"| {ch.get('change', '-')} |\n"
                )

        section += f"\n> 데이터 출처: DART | 기준일: {snap_date}\n\n"
        return section

    except Exception as e:
        logger.warning(f"지배구조 섹션 생성 실패 ({stock_code}): {e}")
        return ""


# ── peer_comparison ───────────────────────────────────────────────────────────

_PEERS_YAML_PATH = __file__  # resolved below after import
from pathlib import Path as _Path
_PEERS_YAML_PATH = _Path(__file__).parent.parent / "peers.yaml"


def _ensure_peer_groups_table(conn: sqlite3.Connection) -> None:
    conn.execute("""
        CREATE TABLE IF NOT EXISTS peer_groups (
            code        TEXT NOT NULL,
            peer_code   TEXT NOT NULL,
            group_basis TEXT,
            added_at    TEXT,
            PRIMARY KEY (code, peer_code)
        )
    """)
    conn.commit()


def _sync_peers_yaml() -> None:
    """peers.yaml → peer_groups 테이블 동기화.
    같은 code의 기존 manual_yaml 행 삭제 후 재삽입.
    파일 없거나 오류 시 무시.
    """
    if not _PEERS_YAML_PATH.exists():
        return
    try:
        import yaml
        with open(_PEERS_YAML_PATH, encoding="utf-8") as f:
            data = yaml.safe_load(f)
        if not data or not isinstance(data, dict):
            return

        now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with sqlite3.connect(str(config.DB_PATH)) as conn:
            _ensure_peer_groups_table(conn)
            for code, peers in data.items():
                code = str(code).zfill(6)
                conn.execute(
                    "DELETE FROM peer_groups WHERE code = ? AND group_basis = 'manual_yaml'",
                    (code,),
                )
                if not peers:
                    continue
                for peer_code in peers:
                    peer_code = str(peer_code).zfill(6)
                    if peer_code == code:
                        continue
                    conn.execute(
                        """INSERT OR REPLACE INTO peer_groups
                               (code, peer_code, group_basis, added_at)
                           VALUES (?, ?, 'manual_yaml', ?)""",
                        (code, peer_code, now),
                    )
            conn.commit()
    except Exception as e:
        logger.warning(f"peers.yaml 동기화 실패: {e}")


def _identify_peers(stock_code: str, max_peers: int = 5) -> tuple[list[str], str]:
    """DB 내 피어 후보 자동 식별.

    Returns: (피어 종목코드 리스트, group_basis)

    현재 구현:
      - manual_yaml / manual 등록 종목 반환 (group_basis='manual_yaml')
      - sector/industry 기반 자동 식별은 미구현 (stocks 테이블 sector 컬럼이 비어있음).
        sector 데이터가 채워지면 아래 TODO 구간을 활성화할 것.
    """
    # ── manual_yaml / manual 등록 피어 ──────────────────────────────────────
    try:
        with sqlite3.connect(str(config.DB_PATH)) as conn:
            _ensure_peer_groups_table(conn)
            rows = conn.execute(
                """SELECT peer_code FROM peer_groups
                   WHERE code = ?
                   ORDER BY group_basis, added_at""",
                (stock_code,),
            ).fetchall()
        if rows:
            peers = [r[0] for r in rows][:max_peers]
            return peers, "manual_yaml"
    except Exception as e:
        logger.warning(f"peer_groups 조회 실패 ({stock_code}): {e}")

    # TODO: sector/industry 자동 매칭 (stocks.sector/industry 컬럼 활성화 시 구현)
    # 우선순위 1: sector + industry 동일
    # 우선순위 2: sector 동일
    # 우선순위 3: industry 동일

    return [], "no_peers"


def _calc_peer_stats(peer_codes: list[str]) -> dict:
    """valuations 테이블에서 피어 지표 평균/중앙값 계산.

    유효 피어 수(지표별로 독립 계산) 2개 미만이면 빈 dict 반환.
    None/0/음수는 제외 (지표별 합리적 범위).
    """
    if not peer_codes:
        return {}

    placeholders = ",".join("?" * len(peer_codes))
    try:
        with sqlite3.connect(str(config.DB_PATH)) as conn:
            rows = conn.execute(
                f"""SELECT code, per, pbr, ev_ebitda, ttm_roe, debt_ratio, ttm_rev, ttm_op
                    FROM valuations
                    WHERE code IN ({placeholders})""",
                peer_codes,
            ).fetchall()
    except Exception as e:
        logger.warning(f"피어 통계 조회 실패: {e}")
        return {}

    if not rows:
        return {}

    def _collect(idx: int, lo: float = 0.0, hi: float = 1e9) -> list[float]:
        vals = []
        for r in rows:
            v = r[idx]
            if v is not None and v > lo and v < hi:
                vals.append(v)
        return vals

    def _stats(vals: list[float]) -> dict:
        if not vals:
            return {"mean": None, "median": None}
        mean = sum(vals) / len(vals)
        s = sorted(vals)
        n = len(s)
        median = s[n // 2] if n % 2 else (s[n // 2 - 1] + s[n // 2]) / 2
        return {"mean": round(mean, 4), "median": round(median, 4)}

    per_vals = _collect(1, 0, 500)
    pbr_vals = _collect(2, 0, 200)
    ev_vals = _collect(3, 0, 500)
    roe_vals = _collect(4, -1, 10)        # ttm_roe: 소수 단위 (-100%~1000%)
    dr_vals = _collect(5, 0, 100)         # debt_ratio: 소수 단위
    rev_vals = _collect(6, 0)
    op_vals_raw = [(r[7], r[6]) for r in rows if r[7] is not None and r[6] is not None and r[6] > 0]
    opm_vals = [op / rev * 100 for op, rev in op_vals_raw if op / rev * 100 > -200]

    n_peers = len(rows)
    if n_peers < 2:
        return {}

    return {
        "n_peers": n_peers,
        "per": _stats(per_vals),
        "pbr": _stats(pbr_vals),
        "ev_ebitda": _stats(ev_vals),
        "ttm_roe": _stats(roe_vals),
        "debt_ratio": _stats(dr_vals),
        "op_margin": _stats(opm_vals),
    }


def render_peer_comparison(stock_code: str) -> str:
    """피어 비교 markdown 섹션 반환.

    호출 흐름:
    1. peers.yaml 동기화
    2. _identify_peers()로 피어 식별 — 2개 미만이면 빈 문자열
    3. _calc_peer_stats()로 피어 통계 계산
    4. 본 종목 valuations 조회
    5. markdown 표 생성
    """
    try:
        _sync_peers_yaml()

        peer_codes, group_basis = _identify_peers(stock_code)
        if len(peer_codes) < 2:
            return ""

        stats = _calc_peer_stats(peer_codes)
        if not stats:
            return ""

        # 본 종목 valuations
        with sqlite3.connect(str(config.DB_PATH)) as conn:
            my_row = conn.execute(
                "SELECT per, pbr, ev_ebitda, ttm_roe, debt_ratio, ttm_rev, ttm_op FROM valuations WHERE code = ?",
                (stock_code,),
            ).fetchone()
            peer_names = conn.execute(
                f"SELECT code, name FROM stocks WHERE code IN ({','.join('?'*len(peer_codes))})",
                peer_codes,
            ).fetchall()

        if not my_row:
            return ""

        my_per, my_pbr, my_ev, my_roe, my_dr, my_rev, my_op = my_row
        my_opm = (my_op / my_rev * 100) if my_rev and my_op and my_rev > 0 else None

        name_map = {code: name for code, name in peer_names}
        peer_label = ", ".join(name_map.get(c, c) for c in peer_codes)

        def _diff_label(my_val, peer_mean, lower_is_better: bool) -> str:
            if my_val is None or peer_mean is None or peer_mean == 0:
                return "-"
            diff_pct = (my_val - peer_mean) / abs(peer_mean) * 100
            if abs(diff_pct) <= 5:
                return f"{diff_pct:+.1f}% (중립)"
            sign = "+" if diff_pct > 0 else ""
            if lower_is_better:
                label = "저평가/안정" if diff_pct < 0 else "고평가/취약"
            else:
                label = "우수" if diff_pct > 0 else "부진"
            return f"{sign}{diff_pct:.1f}% ({label})"

        def _fmt_val(v, pct: bool = False) -> str:
            if v is None:
                return "-"
            return f"{v*100:.2f}%" if pct else f"{v:.2f}"

        rows_md = []

        def _row(label, my_val, stat_key, lower_is_better, pct=False):
            s = stats.get(stat_key, {})
            mean = s.get("mean")
            median = s.get("median")
            if my_val is None and mean is None:
                return
            diff = _diff_label(my_val, mean, lower_is_better)
            my_str = _fmt_val(my_val, pct)
            mean_str = _fmt_val(mean, pct)
            med_str = _fmt_val(median, pct)
            rows_md.append(f"| {label} | {my_str} | {mean_str} | {med_str} | {diff} |")

        _row("PER",      my_per,  "per",        lower_is_better=True)
        _row("PBR",      my_pbr,  "pbr",        lower_is_better=True)
        _row("EV/EBITDA", my_ev,  "ev_ebitda",  lower_is_better=True)
        _row("ROE",      my_roe,  "ttm_roe",    lower_is_better=False, pct=True)
        _row("영업이익률", my_opm, "op_margin",  lower_is_better=False)
        _row("부채비율",  my_dr,   "debt_ratio", lower_is_better=True, pct=True)

        if not rows_md:
            return ""

        section = f"\n## 피어 비교 (수동 등록)\n\n"
        section += f"**비교 기준**: {group_basis} | **피어 종목**: {peer_label}\n\n"
        section += "| 지표 | 본 종목 | 피어 평균 | 피어 중앙값 | 차이 |\n"
        section += "|---|---|---|---|---|\n"
        section += "\n".join(rows_md) + "\n"
        section += f"\n> 데이터 출처: SQLite valuations | 피어 {stats['n_peers']}종목 기준\n"
        section += "> ⚠️ DB 내 등록 종목 한정 비교, 실제 동종업계 전체 평균과 다를 수 있음\n\n"

        return section

    except Exception as e:
        logger.warning(f"피어 비교 섹션 생성 실패 ({stock_code}): {e}")
        return ""


# ── customer_concentration ────────────────────────────────────────────────────
# 스키마 구조(컬럼·JSON 필드)가 바뀔 때만 수동으로 올린다.
# 프롬프트 텍스트 변경은 _short_hash로 자동 무효화된다.
_CC_SCHEMA_VERSION = "v4"

_CUSTOMER_PROMPT = """다음은 한국 상장사의 사업보고서 '사업의 내용' 섹션이다.
이 텍스트에서 고객집중도 관련 정보를 추출하라.

탐색 대상 신호어:
주요 고객, 주요 매출처, 주요 거래처, 주요 발주처, 수주, 계약, 공급계약, 납품,
매출 비중, 지역별 매출, 수출, 내수, 단일 고객, 특수관계자 매출,
대리점, 유통채널, OEM, ODM, 프로젝트,
수주총액, 기납품액, 수주잔고, 계약금액, 잔액

추출 원칙:
- 입력 원문에 명시된 정보만 추출한다. 추정·환각 절대 금지.
- 종목명이나 업종에서 고객을 추론하지 않는다.
- 특정 산업 예시를 임의로 추가하지 않는다.

revenue_share 규칙:
- 고객별 매출비중이 명시된 경우에만 revenue_share에 입력한다 (소수점 1자리, % 단위).
- 매출비중이 없으면 반드시 null. 절대 추정하지 않는다.

수주 금액 규칙:
- 고객별 매출비중이 없어도 수주총액/기납품액/수주잔고가 있으면 추출한다.
- 숫자를 원문 그대로 추출하고 단위를 amount_unit에 저장한다 ("천원", "백만원", "억원", "USD" 등).
- 수주잔고 합계와 전사 매출액이 모두 있으면 backlog_share_of_sales를 % 단위로 계산한다.
  예: 수주잔고 3,720 / 전사매출 74,512 = 5.0. 없으면 null.
- 고객명이 없고 프로젝트명만 있으면 customer_name="unknown".
- 소비재·플랫폼 기업은 채널 또는 지역 중심으로 추출한다.

익명·포괄 표현 필터:
- "세계 유수의 업체", "주요 고객사", "국내외 고객", "글로벌 고객", "다양한 거래처" 등
  익명·포괄 표현만 있고 프로젝트명·계약금액·수주잔고·매출비중 등 정량/구체 정보가 없으면 해당 항목을 items에 포함하지 말 것.
- 단, 지역별 매출비중, 채널별 비중, 수주금액, 계약금액, 수주잔고가 있으면 고객명이 없어도 포함 가능.
- 이 조건에 해당해 추출할 항목이 없으면 items=[], extraction_mode="none"으로 반환.

extraction_mode 선택:
- "customer": 특정 고객사·발주처가 명시된 경우
- "project": 프로젝트 수주·계약 중심 서술
- "region": 지역별 매출 중심 서술
- "channel": 유통채널·대리점·OEM 중심 서술
- "none": 고객집중도 관련 정보가 전혀 없는 경우

amount_basis 선택:
- "contract": 수주총액/계약금액 중심
- "delivered": 기납품액 중심
- "backlog": 수주잔고 중심
- "revenue": 매출비중 중심
- "unknown": 기준 불명

data_quality 기준:
- revenue_share 있음 → "verified"
- contract_amount 또는 backlog_amount 있음 → "partial_numeric"
- 고객/프로젝트명만 있음 → "partial"
- 지역/채널만 있음 → "weak"
- 정보 없음 → "unknown"

concentration_grade 기준 (단일 고객/프로젝트 최대치 기준):
- revenue_share >= 50% 항목 존재 → "high"
- revenue_share >= 30% 항목 존재 → "medium"
- revenue_share 없음이나 backlog_share_of_sales >= 50% → "unknown_with_concentration_risk"
- 숫자 정보 없음 → "unknown"

고객집중도 관련 정보가 전혀 없으면 items=[], extraction_mode="none"으로 반환.

반드시 다음 JSON 형식으로만 응답 (설명 텍스트 금지):
{{
  "items": [
    {{
      "customer_name": "고객명 (없으면 unknown)",
      "customer_type": "고객 유형 1~3단어",
      "revenue_share": null,
      "contract_amount": null,
      "delivered_amount": null,
      "backlog_amount": null,
      "backlog_share_of_sales": null,
      "amount_unit": "천원",
      "amount_basis": "contract|delivered|backlog|revenue|unknown",
      "project_name": "프로젝트명 (없으면 unknown)",
      "region": "지역 (없으면 빈 문자열)",
      "evidence": "원문 근거 50자 이내",
      "source_type": "dart_numeric|dart_text|llm_inferred",
      "data_quality": "verified|partial_numeric|partial|weak|unknown"
    }}
  ],
  "extraction_mode": "customer|project|region|channel|none",
  "concentration_grade": "high|medium|unknown_with_concentration_risk|unknown",
  "summary": "2~3문장 요약. 고객별 매출비중이 없으면 '고객별 매출비중은 미공시' 명시. 수주잔고/전사매출 비율이 있으면 '수주잔고는 전사 매출 대비 X%' 표기."
}}

본문:
{section_text}"""


_DIAG_PATTERNS = {
    "percent":           "%",
    "sales":             "매출",
    "share":             "비중",
    "main_customer":     "주요 고객",
    "main_sales_point":  "주요 매출처",
    "vendor":            "거래처",
    "order":             "수주",
    "contract_amount":   "계약금액",
    "million_won":       "백만원",
    "hundred_million":   "억원",
}

_DIAGNOSTIC_MESSAGES = {
    "no_numeric_disclosure":           "원문에 고객별 매출비중이 없거나 비공개 가능성",
    "llm_failed_to_parse":             "원문에 수치 표현 있음 — LLM 파싱 미흡, 원문 직접 확인 권장",
    "extraction_missed_numeric_table": "보고서 30,000자 초과 잘림 — 매출 표가 후반부에 위치 가능성",
    "unknown":                         "원인 불명",
}

# 포괄적(generic) 지역 표현 집합 — item 필터 기준
_GENERIC_REGIONS: frozenset[str] = frozenset({
    "", "-", "unknown", "전 지역", "전지역", "글로벌", "전세계", "국내외",
    "전국", "global", "worldwide", "domestic/overseas",
})


def _is_no_material_item(item: dict) -> bool:
    """실질 정보 없는 item 여부.

    customer_name·project_name이 익명/공백이고,
    numeric 수치(revenue_share·contract·delivered·backlog)가 하나도 없고,
    region도 포괄 표현이면 True → 저장/렌더링 제외.
    project_name이나 contract/backlog 중 하나라도 있으면 False (유지).
    """
    cust   = (item.get("customer_name") or "").strip().lower()
    proj   = (item.get("project_name")  or "").strip().lower()
    region = (item.get("region")        or "").strip()

    return (
        cust in ("", "unknown", "-")
        and proj in ("", "unknown", "-")
        and region in _GENERIC_REGIONS
        and item.get("revenue_share")   is None
        and item.get("contract_amount") is None
        and item.get("delivered_amount") is None
        and item.get("backlog_amount")  is None
    )


def _diagnose_revenue_share(section_text: str) -> dict:
    """revenue_share가 전부 null일 때 원인 추정 진단 dict 반환."""
    counts = {k: section_text.count(v) for k, v in _DIAG_PATTERNS.items()}
    has_percent      = counts["percent"] > 3
    has_sales_terms  = (
        counts["sales"] + counts["share"] + counts["main_customer"]
        + counts["main_sales_point"] + counts["vendor"] + counts["order"]
    ) > 5
    has_amount_terms = counts["million_won"] + counts["hundred_million"] + counts["contract_amount"] > 3

    if has_percent or has_amount_terms:
        likely_reason = "llm_failed_to_parse"
    elif len(section_text) >= _MAX_SECTION_CHARS:
        likely_reason = "extraction_missed_numeric_table"
    else:
        likely_reason = "no_numeric_disclosure"

    return {
        "all_revenue_share_null": True,
        "input_has_percent":      has_percent,
        "input_has_sales_terms":  has_sales_terms,
        "input_has_amount_terms": has_amount_terms,
        "pattern_counts":         counts,
        "likely_reason":          likely_reason,
    }


def _ensure_customer_concentration_table(conn: sqlite3.Connection) -> None:
    conn.execute("""
        CREATE TABLE IF NOT EXISTS customer_concentration (
            code                      TEXT    NOT NULL,
            fiscal_year               INTEGER NOT NULL,
            customer_name             TEXT    NOT NULL,
            customer_type             TEXT,
            revenue_share             REAL,
            contract_amount           REAL,
            delivered_amount          REAL,
            backlog_amount            REAL,
            backlog_share_of_sales    REAL,
            amount_unit               TEXT,
            amount_basis              TEXT,
            project_name              TEXT    NOT NULL,
            region                    TEXT,
            evidence                  TEXT,
            source_type               TEXT,
            data_quality              TEXT,
            concentration_grade       TEXT,
            concentration_summary     TEXT,
            extraction_mode           TEXT,
            revenue_share_diagnostic  TEXT,
            extracted_at              TEXT,
            PRIMARY KEY (code, fiscal_year, customer_name, project_name)
        )
    """)
    for _col in (
        "extraction_mode TEXT",
        "revenue_share_diagnostic TEXT",
        "contract_amount REAL",
        "delivered_amount REAL",
        "backlog_amount REAL",
        "backlog_share_of_sales REAL",
        "amount_unit TEXT",
        "amount_basis TEXT",
    ):
        try:
            conn.execute(f"ALTER TABLE customer_concentration ADD COLUMN {_col}")
        except Exception:
            pass
    conn.commit()


def fetch_customer_concentration(stock_code: str, fiscal_year: int) -> dict:
    """
    DART 사업보고서 본문에서 LLM으로 고객집중도 정보 추출.
    캐시 키: _llm_cache_key 기반 자동 무효화 (프롬프트 hash + 스키마 버전 포함).
    DEBUG_CUSTOMER_CONCENTRATION=True 이면 캐시 스킵.
    실패 시 빈 dict, 예외 전파 안 함.
    """
    _feature = "customer_concentration"
    _prompt_hash = _short_hash(_CUSTOMER_PROMPT)
    _debug_mode = getattr(config, "DEBUG_CUSTOMER_CONCENTRATION", False)
    cache_key = _llm_cache_key(_feature, _CC_SCHEMA_VERSION, _CUSTOMER_PROMPT, stock_code, fiscal_year)

    logger.info(
        "[%s] code=%s fy=%s schema=%s prompt_hash=%s cache_key=...%s debug_mode=%s",
        _feature, stock_code, fiscal_year, _CC_SCHEMA_VERSION, _prompt_hash, cache_key[-12:], _debug_mode,
    )

    cached = None if _debug_mode else get_cache(cache_key, "financial")
    if cached is not None:
        logger.info("[%s] code=%s cache_hit=True llm_called=False", _feature, stock_code)
        return cached

    try:
        section_text, actual_year = _get_annual_report_text(stock_code)
        if not section_text:
            logger.warning(
                "[customer_concentration] skipped code=%s fy=%s "
                "reason=empty_business_section "
                "(사업의 내용 본문 추출 실패 — 별도 첨부/교차참조 구조 가능성)",
                stock_code, fiscal_year,
            )
            return {}

        year_to_save = actual_year if actual_year else fiscal_year

        # 디버그 파일 저장 (LLM 호출 전 입력 텍스트)
        _debug_dir = config.DATA_DIR / "debug" / "customer_concentration"
        _debug_stem = f"{stock_code}_{year_to_save}_{_CC_SCHEMA_VERSION}_{_prompt_hash}"
        try:
            _debug_dir.mkdir(parents=True, exist_ok=True)
            (_debug_dir / f"{_debug_stem}_input.txt").write_text(
                section_text, encoding="utf-8"
            )
        except Exception as e:
            logger.debug("디버그 입력 파일 저장 실패 (%s): %s", stock_code, e)

        logger.info("[%s] code=%s cache_hit=False llm_called=True", _feature, stock_code)
        import anthropic
        client = anthropic.Anthropic(api_key=config.ANTHROPIC_API_KEY)
        prompt = _CUSTOMER_PROMPT.format(section_text=section_text)

        response = client.messages.create(
            model="claude-haiku-4-5-20251001",
            max_tokens=4000,
            messages=[{"role": "user", "content": prompt}],
        )
        text = response.content[0].text

        if response.stop_reason == "max_tokens":
            logger.warning(f"fetch_customer_concentration 응답 잘림 ({stock_code}) — max_tokens 초과")
            return {}

        start_idx = text.find('{')
        end_idx = text.rfind('}')
        if start_idx == -1 or end_idx == -1:
            return {}

        data = json.loads(text[start_idx:end_idx + 1])
        raw_items = data.get("items", [])
        concentration_grade = data.get("concentration_grade", "unknown")
        extraction_mode = data.get("extraction_mode", "customer")
        summary = data.get("summary", "")

        # 실질 정보 없는 item 필터링 (익명·포괄 표현 + 정량 수치 전무)
        items = [it for it in raw_items if not _is_no_material_item(it)]
        filtered_out_count = len(raw_items) - len(items)
        if filtered_out_count > 0:
            logger.info(
                "[customer_concentration] code=%s filtered_out=%d raw=%d "
                "(익명·포괄 표현 전용 항목 제거)",
                stock_code, filtered_out_count, len(raw_items),
            )

        # 디버그 파일 저장 (LLM 원본 응답 + 필터 결과)
        try:
            (_debug_dir / f"{_debug_stem}_response.json").write_text(
                json.dumps(
                    {
                        "stop_reason": response.stop_reason,
                        "raw_text": text,
                        "raw_items_count": len(raw_items),
                        "filtered_items_count": len(items),
                        "filtered_out_count": filtered_out_count,
                    },
                    ensure_ascii=False, indent=2,
                ),
                encoding="utf-8",
            )
        except Exception as e:
            logger.debug("디버그 응답 파일 저장 실패 (%s): %s", stock_code, e)

        if not items or extraction_mode == "none":
            # 명시적으로 고객 없음을 확인한 경우 빈 결과 캐시 (LLM 확인 완료)
            set_cache(cache_key, {})
            return {}

        # revenue_share 전부 null이면 원인 진단
        all_null = all(item.get("revenue_share") is None for item in items)
        diagnostic = _diagnose_revenue_share(section_text) if all_null else None

        result = {
            "items": items,
            "concentration_grade": concentration_grade,
            "extraction_mode": extraction_mode,
            "summary": summary,
            "fiscal_year": year_to_save,
            "diagnostic": diagnostic,
        }

        _save_customer_concentration(stock_code, year_to_save, result)
        set_cache(cache_key, result)
        return result

    except Exception as e:
        logger.warning(f"fetch_customer_concentration 실패 ({stock_code}): {e}")
        return {}


def _save_customer_concentration(stock_code: str, fiscal_year: int, data: dict) -> None:
    extracted_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    grade = data.get("concentration_grade", "unknown")
    extraction_mode = data.get("extraction_mode", "customer")
    summary = data.get("summary", "")
    diag = data.get("diagnostic") or {}
    likely_reason = diag.get("likely_reason") if diag else None
    with sqlite3.connect(str(config.DB_PATH)) as conn:
        _ensure_customer_concentration_table(conn)
        # 재추출 시 stale 행 제거 (items=[] 포함 — unknown-only 잔재 정리)
        conn.execute(
            "DELETE FROM customer_concentration WHERE code = ? AND fiscal_year = ?",
            (stock_code, fiscal_year),
        )
        for item in data.get("items", []):
            conn.execute(
                """
                INSERT OR REPLACE INTO customer_concentration
                    (code, fiscal_year, customer_name, customer_type, revenue_share,
                     contract_amount, delivered_amount, backlog_amount,
                     backlog_share_of_sales, amount_unit, amount_basis,
                     project_name, region, evidence, source_type, data_quality,
                     concentration_grade, concentration_summary, extraction_mode,
                     revenue_share_diagnostic, extracted_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    stock_code, fiscal_year,
                    item.get("customer_name", "unknown"),
                    item.get("customer_type", ""),
                    item.get("revenue_share"),
                    item.get("contract_amount"),
                    item.get("delivered_amount"),
                    item.get("backlog_amount"),
                    item.get("backlog_share_of_sales"),
                    item.get("amount_unit", ""),
                    item.get("amount_basis", "unknown"),
                    item.get("project_name", "unknown"),
                    item.get("region", ""),
                    item.get("evidence", ""),
                    item.get("source_type", "dart_text"),
                    item.get("data_quality", "unknown"),
                    grade,
                    summary,
                    extraction_mode,
                    likely_reason,
                    extracted_at,
                ),
            )
        conn.commit()


def render_customer_concentration(stock_code: str) -> str:
    """
    customer_concentration 테이블에서 최신 fiscal_year 데이터 읽어 markdown 섹션 반환.
    데이터 없으면 fetch_customer_concentration()로 수집 시도.
    항목 없으면 빈 문자열.

    품질 경고: ai_analysis.risk_tags에 '고객집중도'가 있는데 섹션이 없으면 warning 로그.
    """
    try:
        with sqlite3.connect(str(config.DB_PATH)) as conn:
            _ensure_customer_concentration_table(conn)
            row = conn.execute(
                "SELECT MAX(fiscal_year) FROM customer_concentration WHERE code = ?",
                (stock_code,),
            ).fetchone()
            latest_year = row[0] if row and row[0] else None

        if latest_year is None:
            fiscal_year = datetime.now().year - 1
            result = fetch_customer_concentration(stock_code, fiscal_year)
            if not result or not result.get("items"):
                _warn_if_concentration_risk_tag(stock_code)
                return ""
            # 캐시 히트여도 DB가 비어있으면 재저장 (수동 삭제·마이그레이션 후 복구)
            year_to_save = result.get("fiscal_year", fiscal_year)
            _save_customer_concentration(stock_code, year_to_save, result)
            latest_year = year_to_save

        with sqlite3.connect(str(config.DB_PATH)) as conn:
            rows = conn.execute(
                """
                SELECT customer_name, customer_type, project_name, region,
                       revenue_share, data_quality, concentration_grade,
                       concentration_summary, extraction_mode,
                       revenue_share_diagnostic,
                       contract_amount, backlog_amount,
                       backlog_share_of_sales, amount_unit, extracted_at
                FROM customer_concentration
                WHERE code = ? AND fiscal_year = ?
                ORDER BY
                    COALESCE(backlog_amount, -1) DESC,
                    COALESCE(contract_amount, -1) DESC,
                    COALESCE(revenue_share, -1) DESC
                """,
                (stock_code, latest_year),
            ).fetchall()

        if not rows:
            _warn_if_concentration_risk_tag(stock_code)
            return ""

        # render-time 필터: 이전 스키마에서 남은 unknown-only 행 제거
        # (fetch 단계에서 _is_no_material_item이 걸러지지만 DB migration 이전 잔재 방어)
        rows = [
            r for r in rows
            if not (
                (r[0] or "").strip().lower() in ("", "unknown", "-")
                and (r[2] or "").strip().lower() in ("", "unknown", "-")
                and (r[3] or "").strip() in _GENERIC_REGIONS
                and r[4] is None    # revenue_share
                and r[10] is None   # contract_amount
                and r[11] is None   # backlog_amount
            )
        ]
        if not rows:
            logger.info(
                "[customer_concentration] code=%s "
                "reason=no_material_customer_concentration_items "
                "(DB에 실질 정보 없는 항목만 존재 — 섹션 생략)",
                stock_code,
            )
            return ""

        # 컬럼 인덱스: 0=cust_name 1=cust_type 2=proj 3=region 4=rev_share 5=dq
        #              6=grade 7=summary 8=mode 9=diag 10=contract 11=backlog
        #              12=backlog_pct 13=unit 14=extracted_at
        grade = rows[0][6] or "unknown"
        summary_text = rows[0][7] or ""
        extraction_mode = rows[0][8] or "customer"
        revenue_share_diagnostic = rows[0][9]
        extracted_at = rows[0][14][:10] if rows[0][14] else ""

        grade_label = {
            "high": "높음", "medium": "중간",
            "unknown_with_concentration_risk": "집중도 위험(미확인)",
        }.get(grade, "미확인")
        mode_label = {
            "customer": "고객사", "project": "프로젝트", "region": "지역별",
            "channel": "채널", "none": "없음",
        }.get(extraction_mode, extraction_mode)

        _MAX_DISPLAY = 7
        total_count = len(rows)
        display_rows = rows[:_MAX_DISPLAY]
        omitted_count = total_count - len(display_rows)

        # 정렬 기준 레이블 (첫 번째 데이터 있는 열 기준)
        if any(r[11] is not None for r in rows):
            sort_label = "수주잔고 상위"
        elif any(r[10] is not None for r in rows):
            sort_label = "수주총액 상위"
        else:
            sort_label = "매출비중 상위"

        omit_label = "프로젝트" if extraction_mode == "project" else "고객"

        section = f"\n## 고객집중도 (FY{latest_year})\n\n"
        section += (
            f"> 집중도 등급: **{grade_label}** | 추출 유형: {mode_label} | "
            f"데이터 출처: DART 사업보고서 (LLM 파싱) | 추출일: {extracted_at}\n\n"
        )

        if total_count > _MAX_DISPLAY:
            section += (
                f"> 총 {total_count}개 {omit_label} 중 {sort_label} {len(display_rows)}개 표시\n\n"
            )

        section += "| 고객/발주처 | 프로젝트 | 지역 | 수주총액 | 수주잔고 | 매출비중 | 근거수준 |\n"
        section += "|---|---|---|---:|---:|---:|---|\n"

        for cust_name, _cust_type, proj_name, region, rev_share, dq, *rest in display_rows:
            # rest[0]=grade [1]=summary [2]=mode [3]=diag [4]=contract [5]=backlog [6]=bps [7]=unit [8]=at
            contract_v  = rest[4]   # contract_amount
            backlog_v   = rest[5]   # backlog_amount
            unit        = rest[7] or ""  # amount_unit

            share_str    = f"{rev_share:.1f}%" if rev_share is not None else "-"
            contract_str = f"{int(contract_v):,}" if contract_v is not None else "-"
            backlog_str  = f"{int(backlog_v):,}" if backlog_v is not None else "-"
            amt_suffix   = f" {unit}" if unit and (contract_v is not None or backlog_v is not None) else ""
            proj_str     = proj_name if proj_name and proj_name != "unknown" else "-"
            region_str   = region or "-"

            section += (
                f"| {cust_name} | {proj_str} | {region_str} "
                f"| {contract_str}{amt_suffix} | {backlog_str}{amt_suffix} "
                f"| {share_str} | {dq} |\n"
            )

        if omitted_count > 0:
            section += f"\n> 외 {omitted_count}개 {omit_label} 생략\n"

        if summary_text:
            section += f"\n{summary_text}\n"

        has_revenue_numeric = any(r[4] is not None for r in rows)
        has_contract_numeric = any(r[10] is not None or r[11] is not None for r in rows)

        if not has_revenue_numeric:
            if has_contract_numeric:
                section += "\n> 고객별 매출비중은 미공시 — 단, 프로젝트별 수주총액·수주잔고는 공시됨\n"
            elif revenue_share_diagnostic == "llm_failed_to_parse":
                section += "\n> 원문에 수치 표현 있음 — LLM 파싱 미흡 가능성, 원문 직접 확인 권장\n"
            elif revenue_share_diagnostic == "extraction_missed_numeric_table":
                section += "\n> 보고서 30,000자 초과 잘림 — 매출/수주 표가 후반부에 위치 가능성, 원문 직접 확인 권장\n"
            else:
                section += "\n> 정량 고객·수주 정보 미확인 — 원문 확인 필요\n"

        # 수주잔고/전사매출 비율이 있으면 별도 안내
        backlog_pcts = [r[12] for r in rows if r[12] is not None]
        if backlog_pcts:
            total_bps = max(backlog_pcts)
            section += (
                f"> 수주잔고는 전사 매출 대비 최대 **{total_bps:.1f}%** "
                "(고객별 매출비중과 다름 — 전사 수주잔고 / 전사 매출 기준)\n"
            )

        section += "> ⚠️ LLM 추출이므로 정확한 정보는 원문 확인 권장\n\n"

        return section

    except Exception as e:
        logger.warning(f"고객집중도 섹션 생성 실패 ({stock_code}): {e}")
        return ""


def _warn_if_concentration_risk_tag(stock_code: str) -> None:
    try:
        with sqlite3.connect(str(config.DB_PATH)) as conn:
            row = conn.execute(
                "SELECT risk_tags FROM ai_analysis WHERE code = ?", (stock_code,)
            ).fetchone()
        if row and row[0]:
            tags = json.loads(row[0]) if row[0].startswith('[') else [row[0]]
            if any('고객집중도' in str(t) for t in tags):
                logger.warning(
                    f"품질 점검 경고 ({stock_code}): risk_tags에 '고객집중도' 있으나 "
                    "customer_concentration 섹션 데이터 없음"
                )
    except Exception:
        pass


# ── industry_analysis ─────────────────────────────────────────────────────────

_INDUSTRY_PROMPT = """다음 한국 상장사에 대한 동종업계 분석을 작성하라.

종목명: {stock_name}
사업부문 매출 구성:
{segments_text}
{group_context}
다음 JSON 형식으로만 응답하라 (설명 텍스트 금지):

{{
  "industry_label": "한국 시장에서 통용되는 업종 분류 1개 (예: '메디컬 에스테틱', '반도체 메모리', '게임 퍼블리셔')",
  "competitor_companies": ["한국 상장사 중 동일 업종 경쟁사 3~5개 회사명만"],
  "competitive_position": "이 회사의 시장 내 포지션 1~2문장 (시장점유율, 규모, 위상 중심)",
  "key_differentiator": "주요 차별화 요소 1~2문장 (제품 특성, 기술, 시장 전략 중심)"
}}

규칙:
- competitor_companies는 한국 상장사 회사명만 (영문명, 비상장, 외국기업 제외)
- competitor_companies에 분석 대상 회사 자신, 그 모회사·자회사·동일 그룹 계열사를 절대 포함하지 마라
- 2023년 이후 사명이 변경된 회사는 반드시 현재(최신) 정확한 사명을 사용하라 (예: 옛 '대우조선해양' → 현재 '한화오션')
- 사업부문 매출 구성 데이터가 비어있으면 종목명만으로 추론
- 추론이 어려운 경우 빈 배열 또는 빈 문자열 반환
- 환각 금지. 확실하지 않으면 빈 값"""


# 2023년 이후 주요 사명 변경(LLM이 옛 이름을 뱉는 경우 결정적으로 보정). 필요 시 확장.
_RENAMED_COMPANIES = {
    "대우조선해양": "한화오션",
    "현대오일뱅크": "HD현대오일뱅크",
    "현대중공업지주": "HD현대",
    "두산중공업": "두산에너빌리티",
}


def _norm_corp_token(name: str) -> str:
    """비교용 정규화: 법인격 표기·공백 제거."""
    if not name:
        return ""
    t = name
    for junk in ("㈜", "(주)", "주식회사", "(유)", " ", "\t"):
        t = t.replace(junk, "")
    return t.strip()


def _sanitize_competitors(competitors: list, stock_name: str, largest_holder_name: str) -> list:
    """LLM이 뱉은 경쟁사 목록에서 (1) 옛 사명 보정, (2) 자기 자신, (3) 동일 그룹
    계열사를 결정적으로 제거한다. 자회사 전체 목록이 없으므로 최대주주 그룹 토큰
    기준 필터 + 자기명 부분일치로 잡아낸다(완전하진 않으니 프롬프트 지시와 병행)."""
    if not competitors:
        return []
    self_tok = _norm_corp_token(stock_name)
    group_tok = _norm_corp_token(largest_holder_name)
    cleaned, seen = [], set()
    for c in competitors:
        if not c or not isinstance(c, str):
            continue
        name = _RENAMED_COMPANIES.get(c.strip(), c.strip())  # 옛 사명 → 현재 사명
        tok = _norm_corp_token(name)
        if not tok:
            continue
        # 자기 자신(양방향 부분일치) 제거
        if self_tok and (tok in self_tok or self_tok in tok):
            continue
        # 동일 그룹 계열사 제거(최대주주 그룹 토큰 공유)
        if group_tok and len(group_tok) >= 2 and (group_tok in tok or tok in group_tok):
            continue
        if tok in seen:
            continue
        seen.add(tok)
        cleaned.append(name)
    return cleaned


def _ensure_industry_analysis_table(conn: sqlite3.Connection) -> None:
    conn.execute("""
        CREATE TABLE IF NOT EXISTS industry_analysis (
            code                      TEXT NOT NULL,
            fiscal_year               INTEGER NOT NULL,
            industry_label            TEXT,
            competitor_companies_json TEXT,
            competitive_position      TEXT,
            key_differentiator        TEXT,
            extracted_at              TEXT,
            PRIMARY KEY (code, fiscal_year)
        )
    """)
    conn.commit()


def fetch_industry_analysis(stock_code: str, fiscal_year: int) -> dict:
    """
    종목명 + 사업부문 매출 구성을 LLM에 입력하여 정성 동종업계 분석 추출.
    캐시 키: industry_v1_{code}_{fiscal_year}, TTL 'financial' (90일).
    실패 시 빈 dict, 예외 전파 안 함.
    빈 결과는 캐시에 저장하지 않음.
    """
    cache_key = f"industry_v1_{stock_code}_{fiscal_year}"
    cached = get_cache(cache_key, "financial")
    if cached is not None:
        return cached

    try:
        with sqlite3.connect(str(config.DB_PATH)) as conn:
            row = conn.execute(
                "SELECT name FROM stocks WHERE code = ?", (stock_code,)
            ).fetchone()
        if not row:
            return {}
        stock_name = row[0]

        with sqlite3.connect(str(config.DB_PATH)) as conn:
            _ensure_business_segments_table(conn)
            seg_rows = conn.execute(
                """
                SELECT segment_name, revenue_share
                FROM business_segments
                WHERE code = ? AND fiscal_year = (
                    SELECT MAX(fiscal_year) FROM business_segments WHERE code = ?
                )
                ORDER BY revenue_share DESC
                """,
                (stock_code, stock_code),
            ).fetchall()

        if seg_rows:
            segments_text = "\n".join(
                f"- {nm}: {share:.1f}%" if share is not None else f"- {nm}"
                for nm, share in seg_rows
            )
        else:
            segments_text = "(데이터 없음 — 종목명만으로 추론)"

        # 지배구조(최대주주) 주입 — LLM이 자기 자회사/계열사를 경쟁사로 환각하는 것 방지
        largest_holder = ""
        try:
            gov = fetch_governance_data(stock_code)
            largest_holder = (gov or {}).get("largest_holder_name", "") or ""
        except Exception:
            largest_holder = ""
        if largest_holder:
            group_context = (
                f"\n최대주주: {largest_holder}\n"
                f"→ 위 최대주주가 속한 그룹의 계열사·모회사·자회사는 경쟁사에서 반드시 제외하라.\n"
            )
        else:
            group_context = ""

        import anthropic
        client = anthropic.Anthropic(api_key=config.ANTHROPIC_API_KEY)
        prompt = _INDUSTRY_PROMPT.format(
            stock_name=stock_name, segments_text=segments_text, group_context=group_context
        )

        response = client.messages.create(
            model="claude-haiku-4-5-20251001",
            max_tokens=800,
            messages=[{"role": "user", "content": prompt}],
        )
        text = response.content[0].text

        start_idx = text.find('{')
        end_idx = text.rfind('}')
        if start_idx == -1 or end_idx == -1:
            return {}

        data = json.loads(text[start_idx:end_idx + 1])

        industry_label = data.get("industry_label", "")
        competitor_companies = data.get("competitor_companies", [])
        competitive_position = data.get("competitive_position", "")
        key_differentiator = data.get("key_differentiator", "")

        # 후처리: 자기 자신·동일 그룹 계열사 제거 + 옛 사명 보정 (프롬프트 지시의 안전망)
        competitor_companies = _sanitize_competitors(
            competitor_companies, stock_name, largest_holder
        )

        if not industry_label and not competitor_companies:
            return {}

        result = {
            "industry_label": industry_label,
            "competitor_companies": competitor_companies,
            "competitive_position": competitive_position,
            "key_differentiator": key_differentiator,
        }

        _save_industry_analysis(stock_code, fiscal_year, result)
        set_cache(cache_key, result)
        return result

    except Exception as e:
        logger.warning(f"fetch_industry_analysis 실패 ({stock_code}): {e}")
        return {}


def _save_industry_analysis(stock_code: str, fiscal_year: int, data: dict) -> None:
    extracted_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    with sqlite3.connect(str(config.DB_PATH)) as conn:
        _ensure_industry_analysis_table(conn)
        conn.execute(
            """
            INSERT OR REPLACE INTO industry_analysis
                (code, fiscal_year, industry_label, competitor_companies_json,
                 competitive_position, key_differentiator, extracted_at)
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                stock_code,
                fiscal_year,
                data.get("industry_label", ""),
                json.dumps(data.get("competitor_companies", []), ensure_ascii=False),
                data.get("competitive_position", ""),
                data.get("key_differentiator", ""),
                extracted_at,
            ),
        )
        conn.commit()


def render_industry_analysis(stock_code: str) -> str:
    """
    industry_analysis 테이블에서 최신 데이터 읽어 markdown 섹션 반환.
    없으면 fetch_industry_analysis()로 수집 시도.
    industry_label이 없으면 빈 문자열.
    """
    try:
        with sqlite3.connect(str(config.DB_PATH)) as conn:
            _ensure_industry_analysis_table(conn)
            db_row = conn.execute(
                """
                SELECT fiscal_year, industry_label, competitor_companies_json,
                       competitive_position, key_differentiator, extracted_at
                FROM industry_analysis
                WHERE code = ?
                ORDER BY fiscal_year DESC
                LIMIT 1
                """,
                (stock_code,),
            ).fetchone()

        if db_row:
            fiscal_year, label, comp_json, position, differentiator, extracted_at = db_row
            competitors = json.loads(comp_json) if comp_json else []
        else:
            with sqlite3.connect(str(config.DB_PATH)) as conn:
                seg_row = conn.execute(
                    "SELECT MAX(fiscal_year) FROM business_segments WHERE code = ?",
                    (stock_code,),
                ).fetchone()
            fiscal_year = (seg_row[0] if seg_row and seg_row[0] else None) or (datetime.now().year - 1)

            data = fetch_industry_analysis(stock_code, fiscal_year)
            if not data:
                return ""

            label = data.get("industry_label", "")
            competitors = data.get("competitor_companies", [])
            position = data.get("competitive_position", "")
            differentiator = data.get("key_differentiator", "")
            extracted_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        if not label:
            return ""

        # 렌더 시점 정제: 과거(스테일) 저장행도 자기/계열사 제거 + 옛 사명 보정.
        # (DB-우선 읽기라 fetch의 정제가 적용 안 된 행을 여기서 한 번 더 거른다)
        try:
            with sqlite3.connect(str(config.DB_PATH)) as _conn:
                _nrow = _conn.execute("SELECT name FROM stocks WHERE code = ?", (stock_code,)).fetchone()
            _sname = _nrow[0] if _nrow else ""
            _holder = (fetch_governance_data(stock_code) or {}).get("largest_holder_name", "") or ""
            competitors = _sanitize_competitors(competitors, _sname, _holder)
        except Exception as _se:
            logger.debug(f"competitor 렌더 정제 실패({stock_code}): {_se}")

        today_str = extracted_at[:10] if extracted_at else ""

        section = "\n## 동종업계 분석 (참고용)\n\n"
        section += f"**업종**: {label}\n"

        if competitors:
            section += f"**주요 경쟁사**: {', '.join(competitors)}\n"

        if position:
            section += f"\n**시장 내 포지션**\n{position}\n"

        if differentiator:
            section += f"\n**주요 차별화 요소**\n{differentiator}\n"

        section += f"\n> 데이터 출처: LLM 정성 분석 (Haiku) | 추출일: {today_str}\n"
        section += "> ⚠️ LLM 정성 추론 결과입니다. 실제 피어 비교 및 밸류에이션 판단에는 사용하지 말고, peers.yaml 기반 피어 비교 섹션을 우선 사용하세요.\n\n"

        return section

    except Exception as e:
        logger.warning(f"동종업계 분석 섹션 생성 실패 ({stock_code}): {e}")
        return ""


# ── dividend_sustainability ───────────────────────────────────────────────────

def _ensure_dividend_analysis_table(conn: sqlite3.Connection) -> None:
    conn.execute("""
        CREATE TABLE IF NOT EXISTS dividend_analysis (
            code                    TEXT    NOT NULL,
            fiscal_year             INTEGER NOT NULL,
            dividend_yield          REAL,
            dividends_paid          REAL,
            ttm_ni                  REAL,
            ttm_ocf                 REAL,
            payout_ratio            REAL,
            ocf_coverage_ratio      REAL,
            sustainability_grade    TEXT,
            special_dividend_likely INTEGER,
            data_quality            TEXT,
            reason                  TEXT,
            extracted_at            TEXT,
            PRIMARY KEY (code, fiscal_year)
        )
    """)
    conn.commit()


def _div_risky_reason(div_yield: float, payout: Optional[float], cov: Optional[float]) -> str:
    parts = []
    if div_yield >= 15:
        parts.append(f"배당수익률 {div_yield:.1f}% 비정상 고배당")
    if payout is not None and payout > 100:
        parts.append(f"배당성향 {payout:.0f}% 초과")
    if cov is not None and cov < 1.0:
        parts.append(f"OCF 커버리지 {cov:.1f}x (1x 미만)")
    return "; ".join(parts) if parts else "risky"


def fetch_dividend_analysis(stock_code: str) -> dict:
    """
    valuations 테이블에서 배당 지속가능성 지표를 읽어 계산 후 dividend_analysis에 저장.
    dividend_yield가 없으면 빈 dict 반환.
    외부 API 호출 없음 — SQLite 재조회만.

    단위:
      dividends_paid, ttm_ni, ttm_ocf: 백만원 (millions KRW)
      dividend_yield: % (예: 30.69)
    """
    try:
        with sqlite3.connect(str(config.DB_PATH)) as conn:
            _ensure_dividend_analysis_table(conn)
            row = conn.execute(
                """SELECT dividend_yield, ttm_ni, ttm_ocf, dividends_paid
                   FROM valuations WHERE code = ?""",
                (stock_code,),
            ).fetchone()

        if not row:
            return {}

        div_yield, ttm_ni, ttm_ocf, dividends_paid = row

        if div_yield is None:
            return {}

        # ── 계산 ───────────────────────────────────────────────────────��────
        payout: Optional[float] = None
        if dividends_paid and dividends_paid > 0 and ttm_ni is not None and ttm_ni > 0:
            payout = dividends_paid / ttm_ni * 100

        cov: Optional[float] = None
        if dividends_paid and dividends_paid > 0 and ttm_ocf is not None:
            cov = ttm_ocf / dividends_paid

        # special_dividend_likely
        special = (
            div_yield >= 15
            or (payout is not None and payout > 100)
            or (cov is not None and cov < 1.0)
            or (dividends_paid is not None and ttm_ni is not None and dividends_paid > ttm_ni)
        )

        # data_quality
        trio = [dividends_paid, ttm_ni, ttm_ocf]
        if all(x is not None for x in trio):
            dq = "verified"
        elif any(x is not None for x in trio):
            dq = "partial"
        else:
            dq = "unknown"

        # sustainability_grade
        is_risky = (
            div_yield >= 15
            or (payout is not None and payout > 100)
            or (cov is not None and cov < 1.0)
        )
        if is_risky:
            grade = "risky"
            reason = _div_risky_reason(div_yield, payout, cov)
        elif dq == "unknown":
            grade = "unknown"
            reason = "배당금 지급액/현금흐름 데이터 없어 검증 불가"
        elif (
            div_yield < 8
            and payout is not None and payout <= 70
            and cov is not None and cov >= 1.5
        ):
            grade = "sustainable"
            reason = f"배당성향 {payout:.0f}%, OCF 커버리지 {cov:.1f}x — 지속 가능"
        elif (
            div_yield < 15
            and (payout is None or payout <= 100)
            and (cov is None or cov >= 1.0)
        ):
            grade = "watch"
            reason = "배당 수준 주의 — 정기 모니터링 필요"
        else:
            grade = "unknown"
            reason = "데이터 불완전으로 판정 불가"

        # ── 저장 ────────────────────────────────────────────────────────────
        fiscal_year = datetime.now().year - 1
        extracted_at = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        with sqlite3.connect(str(config.DB_PATH)) as conn:
            _ensure_dividend_analysis_table(conn)
            conn.execute(
                """INSERT OR REPLACE INTO dividend_analysis
                       (code, fiscal_year, dividend_yield, dividends_paid, ttm_ni, ttm_ocf,
                        payout_ratio, ocf_coverage_ratio, sustainability_grade,
                        special_dividend_likely, data_quality, reason, extracted_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    stock_code, fiscal_year, div_yield, dividends_paid, ttm_ni, ttm_ocf,
                    payout, cov, grade,
                    1 if special else 0,
                    dq, reason, extracted_at,
                ),
            )

        return {
            "dividend_yield":       div_yield,
            "dividends_paid":       dividends_paid,
            "ttm_ni":               ttm_ni,
            "ttm_ocf":              ttm_ocf,
            "payout_ratio":         payout,
            "ocf_coverage_ratio":   cov,
            "sustainability_grade": grade,
            "special_dividend_likely": special,
            "data_quality":         dq,
            "reason":               reason,
        }
    except Exception as e:
        logger.warning(f"배당 지속가능성 분석 실패 ({stock_code}): {e}")
        return {}


def render_dividend_sustainability(stock_code: str) -> str:
    """
    배당 지속가능성 섹션 렌더링.
    dividend_yield < 3 이면 생략. >= 15 이면 데이터 부족이어도 반드시 출력.
    """
    try:
        data = fetch_dividend_analysis(stock_code)
        if not data:
            return ""

        dy: float = data["dividend_yield"]
        if dy < 3.0:
            return ""

        dp  = data.get("dividends_paid")
        ni  = data.get("ttm_ni")
        ocf = data.get("ttm_ocf")
        payout = data.get("payout_ratio")
        cov    = data.get("ocf_coverage_ratio")
        grade  = data.get("sustainability_grade", "unknown")
        special = data.get("special_dividend_likely", False)
        dq      = data.get("data_quality", "unknown")

        # ── 단위 환산: 백만원 → 억원 ──────────────────────────────────────
        def to_eok(val: Optional[float]) -> str:
            if val is None:
                return "-"
            return f"{val / 100:,.0f}억"

        # ── 판단 레이블 ────────────────────────────────────────────────────
        def dy_label(v: float) -> str:
            if v >= 15:  return "비정상 고배당"
            if v >= 8:   return "고배당"
            if v >= 5:   return "준고배당"
            return "정상"

        def payout_label(p: Optional[float]) -> str:
            if p is None:  return "-"
            if p > 100:    return "초과 (위험)"
            if p > 70:     return "높음 (주의)"
            return "정상"

        def cov_label(c: Optional[float]) -> str:
            if c is None:  return "-"
            if c < 1.0:    return f"{c:.1f}x (불충분)"
            if c < 1.5:    return f"{c:.1f}x (주의)"
            return f"{c:.1f}x (양호)"

        _GRADE_LABELS = {
            "sustainable": "sustainable",
            "watch":       "watch",
            "risky":       "risky",
            "unknown":     "unknown",
        }

        section  = "\n## 배당 지속가능성\n\n"
        section += "| 항목 | 값 | 판단 |\n"
        section += "|---|---:|---|\n"
        section += f"| 배당수익률 | {dy:.2f}% | {dy_label(dy)} |\n"
        section += f"| 배당금 지급액 (연간) | {to_eok(dp)} | - |\n"
        section += f"| TTM 순이익 | {to_eok(ni)} | - |\n"
        section += f"| TTM 영업현금흐름 | {to_eok(ocf)} | - |\n"
        section += f"| 배당성향 | {f'{payout:.0f}%' if payout is not None else '-'} | {payout_label(payout)} |\n"
        section += f"| OCF 커버리지 | {cov_label(cov)} | |\n"
        section += "\n"
        section += f"**판정**: {_GRADE_LABELS.get(grade, grade)}  \n"
        if dq == "unknown":
            special_str = "판단불가"
        else:
            special_str = "높음" if special else "낮음"
        section += f"**특별배당 가능성**: {special_str}\n"

        # ── 경고 ──────────────────────────────────────────────────────────
        warns: list[str] = []
        if dy >= 15:
            warns.append("> 배당수익률이 15% 이상으로, 특별배당·일회성 배당·계산 오류 가능성 검증 필요")
        if dq == "unknown":
            warns.append("> 배당금 지급액 또는 현금흐름 데이터 부족으로 지속가능성 검증 불가")
        if warns:
            section += "\n" + "\n".join(warns) + "\n"

        section += "\n> 데이터 출처: DART 사업보고서 현금흐름표 + valuations | 단위: 억원\n\n"
        return section

    except Exception as e:
        logger.warning(f"배당 지속가능성 섹션 생성 실패 ({stock_code}): {e}")
        return ""
