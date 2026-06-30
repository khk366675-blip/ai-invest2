"""
종목 DB 데이터 품질 점검 모듈.
LLM 호출 없이 markdown + data dict 기반 규칙으로 진단.
모든 종목에 적용되는 일반 규칙만 사용 — 종목명/업종 하드코딩 없음.
"""

import json
import re
from typing import Optional

# ── 상수 ────────────────────────────────────────────────────────────────────
_HIGH_DIV_THRESHOLD = 15.0  # 고배당 임계값 (%)

# 섹션 헤더 접두사 (실제 헤더는 뒤에 부제목이 붙을 수 있음)
_H_QUARTERLY   = "## 재무 시계열"
_H_VAL_BAND    = "## 밸류에이션 밴드"
_H_PEER        = "## 피어 비교"
_H_SEGMENTS    = "## 사업부문 매출 구성"
_H_DIV_SUSTAIN = "## 배당 지속가능성"
_H_GOV         = "## 지배구조 정보"
_H_NEWS        = "## 최근 뉴스"
_H_INDUSTRY    = "## 동종업계 분석"
_H_CUSTOMER    = "## 고객"   # 접두사 — 고객집중도 / 고객별 매출비중 등 모두 커버

# 분기 테이블 데이터 행: "| 2024.1Q | ..." 형태
_QUARTERLY_ROW_RE = re.compile(r"^\|\s*\d{4}\.[1-4]Q\s*\|[^\n]*", re.MULTILINE)

# 거버넌스 테이블 — 최대주주+특수관계인 합계 지분율
_GOV_OWN_RE = re.compile(r"\|\s*최대주주\+특수관계인 합계\s*\|\s*(\d+\.?\d*)\s*%")

# 프론트매터 파싱
_FM_BLOCK_RE = re.compile(r"^---\n(.*?)\n---", re.DOTALL)
_FM_LINE_RE  = re.compile(r"^([^\s:]+):\s*(.+)$", re.MULTILINE)

# 고객집중도 리스크 태그 키워드
_CUSTOMER_RISK_KEYWORDS = {"고객집중도", "고객집중", "거래처집중도"}


# ── 유틸리티 ─────────────────────────────────────────────────────────────────

def _to_float(val) -> Optional[float]:
    if val is None:
        return None
    if isinstance(val, float):
        return None if val != val else val  # NaN guard
    if isinstance(val, int):
        return float(val)
    s = str(val).replace(",", "").replace("%", "").strip()
    if s in ("-", "", "None", "N/A", "nan"):
        return None
    try:
        return float(s)
    except (ValueError, TypeError):
        return None


_억 = 100_000_000
_조 = 1_000_000_000_000


def parse_korean_number(val) -> Optional[float]:
    """
    한국어 단위 포함 숫자를 float으로 변환. 0 이하 -> None(결측).
    "2,379억" -> 237_900_000_000
    "1.2조"   -> 1_200_000_000_000
    "1조 2,000억" -> 1_200_000_000_000
    "46,200"  -> 46_200.0
    "-" / None -> None
    """
    if val is None:
        return None
    if isinstance(val, (int, float)):
        f = float(val)
        return f if (f == f and f > 0) else None
    s = str(val).replace(",", "").strip()
    if s in ("-", "", "None", "N/A", "nan"):
        return None
    try:
        m = re.match(r"^([\d.]+)\s*조\s*([\d.]+)\s*억$", s)
        if m:
            v = float(m.group(1)) * _조 + float(m.group(2)) * _억
            return v if v > 0 else None
        m = re.match(r"^([\d.]+)\s*조$", s)
        if m:
            v = float(m.group(1)) * _조
            return v if v > 0 else None
        m = re.match(r"^([\d.]+)\s*억$", s)
        if m:
            v = float(m.group(1)) * _억
            return v if v > 0 else None
        v = float(s)
        return v if v > 0 else None
    except (ValueError, TypeError):
        return None


def _parse_frontmatter(text: str) -> dict:
    m = _FM_BLOCK_RE.match(text.strip())
    if not m:
        return {}
    return {
        k.strip(): v.strip().strip('"')
        for k, v in _FM_LINE_RE.findall(m.group(1))
    }


def _has_section(text: str, prefix: str) -> bool:
    """섹션 헤더가 행 첫머리에 존재하는지 확인 (접두사 매칭)."""
    return bool(re.search(r"^" + re.escape(prefix), text, re.MULTILINE))


def _extract_section(text: str, prefix: str) -> str:
    """해당 접두사로 시작하는 섹션 텍스트를 다음 ## 헤더까지 추출."""
    m = re.search(r"^" + re.escape(prefix), text, re.MULTILINE)
    if not m:
        return ""
    seg = text[m.start():]
    end = re.search(r"\n## ", seg[1:])  # 현재 헤더 이후 다음 ##
    if end:
        seg = seg[: end.start() + 1]
    return seg


# ── 파서 ─────────────────────────────────────────────────────────────────────

def _parse_quarterly(text: str) -> dict:
    """재무 시계열 섹션 파싱 — 총 분기 수, 정상/이상/확인필요, 최근 4분기 완성도."""
    empty = {"exists": False, "total": 0, "normal": 0, "anomaly": 0,
             "period_uncertain": 0, "recent4_ok": False}
    if not _has_section(text, _H_QUARTERLY):
        return empty

    seg = _extract_section(text, _H_QUARTERLY)
    rows = _QUARTERLY_ROW_RE.findall(seg)
    total = len(rows)
    anomaly = sum(1 for r in rows if "⚠️ 이상" in r)
    # FACTSHEET-QUALITY-001: "확인 필요" 표시도 비정상 분기로 카운트
    period_uncertain = sum(1 for r in rows if "확인 필요" in r)
    normal = total - anomaly - period_uncertain

    recent4_ok = False
    if len(rows) >= 4:
        recent4_ok = True
        for row in rows[:4]:
            cells = [c.strip() for c in row.split("|")]
            # cells: ['', 분기, 매출, 영업이익, 영업이익률, ...]
            if len(cells) < 4:
                recent4_ok = False
                break
            rev_cell = cells[2]
            op_cell  = cells[3]
            if rev_cell in ("-", "⚠️ 이상", "확인 필요", "") or op_cell in ("-", "⚠️ 이상", "확인 필요", ""):
                recent4_ok = False
                break

    return {
        "exists": True,
        "total": total,
        "normal": normal,
        "anomaly": anomaly,
        "period_uncertain": period_uncertain,
        "recent4_ok": recent4_ok,
    }


def _parse_fin_summary(text: str) -> dict:
    """## 재무 요약 테이블에서 ROE·영업이익률·부채비율 존재 여부 파싱."""
    result = {"roe": None, "op_margin": None, "debt_ratio": None}
    seg = _extract_section(text, "## 재무 요약")
    if not seg:
        return result
    for cells in re.findall(r"\|\s*([^|\n]+)\s*\|\s*([^|\n]+)\s*\|\s*([^|\n]+)\s*\|", seg):
        if any("---" in c for c in cells):
            continue
        if "ROE" in cells[0] or "roe" in cells[0].lower():
            continue
        result["roe"]        = _to_float(cells[0])
        result["op_margin"]  = _to_float(cells[1])
        result["debt_ratio"] = _to_float(cells[2])
        break
    return result


def _parse_div_yield(fm: dict, data: Optional[dict]) -> Optional[float]:
    dy = _to_float(fm.get("배당수익률"))
    if dy is not None:
        return dy
    if data:
        dy = _to_float((data.get("valuation") or {}).get("dividend_yield"))
    return dy


def _parse_risk_tags(fm: dict, data: Optional[dict]) -> list:
    raw = fm.get("리스크태그", "[]")
    try:
        tags = json.loads(raw)
        if isinstance(tags, list):
            return [str(t) for t in tags]
    except Exception:
        pass
    if data:
        all_risks: list = []
        for a in (data.get("ai_summary") or []):
            all_risks.extend(a.get("risk_tags", []))
        return list(set(all_risks))
    return []


def _has_customer_risk(tags: list) -> bool:
    return any(any(kw in str(t) for kw in _CUSTOMER_RISK_KEYWORDS) for t in tags)


def _parse_gov_ownership(text: str) -> Optional[float]:
    """지배구조 섹션에서 최대주주+특수관계인 합계 지분율 추출."""
    seg = _extract_section(text, _H_GOV)
    if not seg:
        return None
    m = _GOV_OWN_RE.search(seg)
    return _to_float(m.group(1)) if m else None


def _count_news(text: str) -> int:
    seg = _extract_section(text, _H_NEWS)
    if not seg:
        return 0
    return len(re.findall(r"^- ", seg, re.MULTILINE))


def _parse_mktcap_from_val_table(text: str) -> Optional[float]:
    """## 밸류에이션 표에서 시가총액 컬럼 값을 추출한다."""
    seg = _extract_section(text, "## 밸류에이션")
    if not seg:
        return None
    lines = [l for l in seg.splitlines() if "|" in l]
    cap_col: Optional[int] = None
    header_done = False
    for line in lines:
        cells = [c.strip() for c in line.split("|")]
        if not header_done:
            if "시가총액" in line:
                for j, c in enumerate(cells):
                    if "시가총액" in c:
                        cap_col = j
                        break
                header_done = True
            continue
        # 구분선 skip
        if all(set(c) <= {"-", " ", ""} for c in cells if c):
            continue
        if cap_col is not None and cap_col < len(cells):
            v = parse_korean_number(cells[cap_col])
            if v is not None:
                return v
    return None


_DIV_GRADE_RE = re.compile(r"^\*\*판정\*\*:\s*(sustainable|watch|risky|unknown)", re.MULTILINE)


def _parse_div_sustain_grade(text: str) -> Optional[str]:
    """## 배당 지속가능성 섹션에서 '**판정**: <grade>' 값을 읽는다."""
    seg = _extract_section(text, _H_DIV_SUSTAIN)
    if not seg:
        return None
    m = _DIV_GRADE_RE.search(seg)
    return m.group(1) if m else None


# ── 메인 분석 함수 ────────────────────────────────────────────────────────────

def analyze_stock_quality(markdown_text: str, data: Optional[dict] = None) -> dict:
    """
    markdown + data dict 기반 종목 DB 데이터 품질 진단.
    LLM 호출 없이 규칙 기반으로만 동작.

    Returns:
        quality_grade: "strong" | "medium" | "weak"
        score: 0-100
        blocking_issues: 투자판단 불가 수준의 데이터 결핍
        warnings: 보강 권고 항목
        missing_sections: 없는 섹션 목록
        positive_factors: 충족된 긍정 항목
        can_generate_report: 항상 True
        report_mode: "NORMAL" | "WATCH" | "DATA_REQUIRED"
        can_debate: True | "limited"
        can_make_investment_decision: True | False
        summary: 한 줄 요약
    """
    fm = _parse_frontmatter(markdown_text)

    # ── A. 기본 시장 데이터 ────────────────────────────────────────────────
    curr_price = parse_korean_number(fm.get("현재가"))
    if curr_price is None and data:
        curr_price = parse_korean_number((data.get("market_data") or {}).get("현재가"))

    # 시가총액: 한국어 단위("2,379억") 포함 파싱 → data dict fallback → 밸류에이션 표 fallback
    mktcap = parse_korean_number(fm.get("시가총액"))
    if mktcap is None and data:
        val_dict = data.get("valuation") or {}
        mktcap = parse_korean_number(val_dict.get("market_cap"))
        if mktcap is None:
            mktcap = parse_korean_number(val_dict.get("market_cap_eok"))
    if mktcap is None:
        mktcap = _parse_mktcap_from_val_table(markdown_text)

    per = _to_float(fm.get("PER"))
    if per is None and data:
        val_dict = data.get("valuation") or {}
        per = _to_float(val_dict.get("PER"))
        if per is None:
            per = _to_float(val_dict.get("per"))

    pbr = _to_float(fm.get("PBR"))
    if pbr is None and data:
        val_dict = data.get("valuation") or {}
        pbr = _to_float(val_dict.get("PBR"))
        if pbr is None:
            pbr = _to_float(val_dict.get("pbr"))

    # ── B. 수익성 데이터 ────────────────────────────────────────────────────
    fin_summary = _parse_fin_summary(markdown_text)
    roe        = fin_summary["roe"] or _to_float(fm.get("ROE"))
    op_margin  = fin_summary["op_margin"]
    debt_ratio = fin_summary["debt_ratio"]

    # data dict 보완
    if data:
        dart = data.get("financials") or {}
        if op_margin is None:
            ttm_rev = _to_float(dart.get("ttm_rev"))
            ttm_op  = _to_float(dart.get("ttm_op"))
            if ttm_rev and ttm_op is not None and ttm_rev > 0:
                op_margin = ttm_op / ttm_rev * 100
        if debt_ratio is None:
            dr = _to_float(dart.get("debt_ratio"))
            if dr is not None:
                # DART debt_ratio는 소수(fraction)로 저장될 수 있음
                debt_ratio = dr * 100 if dr < 10 else dr
        if roe is None:
            roe_frac = _to_float(dart.get("ttm_roe"))
            if roe_frac is not None:
                roe = roe_frac * 100 if abs(roe_frac) < 10 else roe_frac

    # ── C. 분기 재무 시계열 ────────────────────────────────────────────────
    quarterly = _parse_quarterly(markdown_text)

    # ── D. 밸류에이션 맥락 ────────────────────────────────────────────────
    has_val_band = _has_section(markdown_text, _H_VAL_BAND)
    has_peer     = _has_section(markdown_text, _H_PEER)

    # ── E. 사업/고객 정보 ────────────────────────────────────────────────
    has_segments = _has_section(markdown_text, _H_SEGMENTS)
    has_customer = _has_section(markdown_text, _H_CUSTOMER)
    risk_tags    = _parse_risk_tags(fm, data)
    cust_risk    = _has_customer_risk(risk_tags)
    has_backlog  = "수주잔고" in markdown_text

    # ── F. 배당 검증 ────────────────────────────────────────────────────
    div_yield    = _parse_div_yield(fm, data)
    is_high_div  = div_yield is not None and div_yield >= _HIGH_DIV_THRESHOLD
    has_div_sust = _has_section(markdown_text, _H_DIV_SUSTAIN)
    div_grade    = _parse_div_sustain_grade(markdown_text)  # None|risky|watch|sustainable|unknown

    # ── G. 지배구조 ────────────────────────────────────────────────────
    has_gov  = _has_section(markdown_text, _H_GOV)
    gov_own  = _parse_gov_ownership(markdown_text)
    gov_conc = gov_own is not None and gov_own >= 70.0

    # ── H. 뉴스 ────────────────────────────────────────────────────────
    news_cnt = _count_news(markdown_text)

    # ── I. 동종업계 분석 (피어 없을 때 경고용) ───────────────────────
    has_industry = _has_section(markdown_text, _H_INDUSTRY)

    # ── blocking_issues ─────────────────────────────────────────────────
    blocking: list[str] = []

    if not (curr_price and curr_price > 0) or not (mktcap and mktcap > 0):
        missing = [x for x, v in [("현재가", curr_price), ("시가총액", mktcap)] if not (v and v > 0)]
        blocking.append(f"{', '.join(missing)} 없음")

    val_missing = sum(1 for v in [per, pbr, roe] if v is None)
    if val_missing >= 2:
        blocking.append(f"PER/PBR/ROE 중 {val_missing}개 없음")

    if not quarterly["exists"]:
        blocking.append("재무 시계열 섹션 없음")
    else:
        if quarterly["normal"] < 3:
            blocking.append(f"재무 시계열 정상 분기 {quarterly['normal']}개 (3개 미만)")
        if quarterly["anomaly"] >= 2:
            blocking.append(f"재무 시계열 이상 분기 {quarterly['anomaly']}개")
        # FACTSHEET-QUALITY-001: 기간 매핑 불확실 분기가 1개라도 있으면 경고
        if quarterly.get("period_uncertain", 0) >= 1:
            blocking.append(
                f"재무 시계열 기간 매핑 확인 필요 {quarterly['period_uncertain']}개 "
                f"— DART 누적/분기/연간 구분 불명확"
            )
        if quarterly["total"] > 0 and not quarterly["recent4_ok"]:
            blocking.append("최근 4개 분기 매출/영업이익 다수 누락")

    # ── warnings ────────────────────────────────────────────────────────────
    warnings: list[str] = []

    # 밸류에이션 편차 경고 연동 (VALUATION-QUALITY-001)
    if data:
        val_dict = data.get("valuation") or {}
        disc_warns = val_dict.get("discrepancy_warnings") or []
        for dw in disc_warns:
            warnings.append(dw)

    # 밸류에이션 편차 경고 연동 (VALUATION-QUALITY-001)
    if data:
        val_dict = data.get("valuation") or {}
        disc_warns = val_dict.get("discrepancy_warnings") or []
        for dw in disc_warns:
            warnings.append(dw)

    # 배당 경고는 별도 추적해 점수 이중 차감 방지.
    # len(warnings)*8 에서 배당 경고(_n_div_warnings)를 제외하고
    # _div_deduction 테이블만 단독 적용한다.
    _n_div_warnings = 0
    _div_deduction  = 0
    if is_high_div:
        if not has_div_sust:
            warnings.append(f"배당수익률 {div_yield:.1f}% 고배당이나 배당 지속가능성 섹션 없음")
            _n_div_warnings = 1
            _div_deduction  = 12
        elif div_grade in ("risky", "unknown"):
            warnings.append(f"배당수익률 {div_yield:.1f}% 고배당, 지속가능성 판정: {div_grade}")
            _n_div_warnings = 1
            _div_deduction  = 8 if div_grade == "risky" else 10
        else:  # watch or sustainable
            _div_deduction = 3  # 경고 없이 소폭 차감

    if cust_risk and not has_customer:
        warnings.append("리스크태그에 고객집중도 있으나 고객집중도 섹션 없음")

    if not has_val_band and not has_peer:
        warnings.append("밸류에이션 밴드·피어 비교 모두 없음")

    if not has_segments:
        warnings.append("사업부문 매출 구성 없음")

    if not has_customer:
        warnings.append("고객별 매출비중 미공시")

    if has_backlog and not has_customer:
        warnings.append("수주잔고 있으나 고객별 매출비중 없음")

    if gov_conc:
        warnings.append(f"최대주주+특수관계인 {gov_own:.1f}% (지배구조 집중)")

    if news_cnt == 0:
        warnings.append("최근 뉴스 0건")

    if has_industry and not has_peer:
        warnings.append("동종업계 분석만 있고 피어 비교 없음")

    # ── missing_sections & positive_factors ────────────────────────────
    missing: list[str] = []
    positive: list[str] = []

    if not quarterly["exists"]:
        missing.append("재무 시계열")
    if not has_val_band and not has_peer:
        missing.append("밸류에이션 밴드 또는 피어 비교")
    if not has_segments:
        missing.append("사업부문 매출 구성")
    if is_high_div and not has_div_sust:
        missing.append("배당 지속가능성")
    elif is_high_div and has_div_sust and div_grade in ("watch", "sustainable"):
        positive.append(f"고배당({div_yield:.1f}%) 검증 일부 완료 (판정: {div_grade})")
    if cust_risk and not has_customer:
        missing.append("고객집중도")

    if quarterly["exists"] and quarterly["normal"] >= 6:
        positive.append(f"재무 시계열 정상 분기 {quarterly['normal']}개")
    elif quarterly["exists"] and quarterly["normal"] >= 4:
        positive.append(f"재무 시계열 분기 {quarterly['normal']}개")
    if has_val_band:
        positive.append("밸류에이션 밴드 있음")
    if has_peer:
        positive.append("피어 비교 있음")
    if has_segments:
        positive.append("사업부문 매출 구성 있음")
    if has_gov:
        positive.append("지배구조 정보 있음")
    if has_customer:
        positive.append("고객집중도 섹션 있음")

    # -- missing_sections & positive_factors
    missing: list[str] = []
    positive: list[str] = []

    if not quarterly["exists"]:
        missing.append("재무 시계열")
    if not has_val_band and not has_peer:
        missing.append("밸류에이션 밴드 또는 피어 비교")
    if not has_segments:
        missing.append("사업부문 매출 구성")
    if is_high_div and not has_div_sust:
        missing.append("배당 지속가능성")
    elif is_high_div and has_div_sust and div_grade in ("watch", "sustainable"):
        positive.append(f"고배당({div_yield:.1f}%) 검증 일부 완료 (판정: {div_grade})")
    if cust_risk and not has_customer:
        missing.append("고객집중도")

    if quarterly["exists"] and quarterly["normal"] >= 6:
        positive.append(f"재무 시계열 정상 분기 {quarterly['normal']}개")
    elif quarterly["exists"] and quarterly["normal"] >= 4:
        positive.append(f"재무 시계열 분기 {quarterly['normal']}개")
    if has_val_band:
        positive.append("밸류에이션 밴드 있음")
    if has_peer:
        positive.append("피어 비교 있음")
    if has_segments:
        positive.append("사업부문 매출 구성 있음")
    if has_gov:
        positive.append("지배구조 정보 있음")
    if has_customer:
        positive.append("고객집중도 섹션 있음")

    # ── 점수 산정 ────────────────────────────────────────────────────────
    score = 100
    score -= len(blocking) * 25
    score -= (len(warnings) - _n_div_warnings) * 8  # 비배당 경고만 × 8
    score -= _div_deduction                          # 배당 단일 차감

    # 추가 차감 (배당 외 항목)
    if quarterly["exists"] and quarterly["normal"] < 4:
        score -= 10
    if cust_risk and not has_customer:
        score -= 8   # 고객집중도 리스크 있는데 섹션 없음
    if not has_val_band and not has_peer:
        score -= 10  # 밸류에이션 컨텍스트 전무

    score = max(0, min(100, score))

    # ── 등급 ─────────────────────────────────────────────────────────────
    if score >= 80 and not blocking:
        grade = "strong"
    elif score >= 60 and not blocking:
        grade = "medium"
    else:
        grade = "weak"

    # ── 판단 플래그 ────────────────────────────────────────────────────
    if grade == "strong":
        report_mode = "NORMAL"
        can_debate  = True
        can_inv     = True
    elif grade == "medium":
        report_mode = "WATCH"
        can_debate  = True
        can_inv     = True
    else:
        report_mode = "DATA_REQUIRED"
        can_debate  = "limited"
        can_inv     = False

    # ── 요약 ────────────────────────────────────────────────────────────
    parts = []
    if blocking:
        parts.append(f"blocking {len(blocking)}건")
    if warnings:
        parts.append(f"경고 {len(warnings)}건")
    summary = f"{grade.upper()} ({score}/100)"
    if parts:
        summary += f" | {', '.join(parts)}"

    return {
        "quality_grade": grade,
        "score": score,
        "blocking_issues": blocking,
        "warnings": warnings,
        "missing_sections": missing,
        "positive_factors": positive,
        "can_generate_report": True,
        "report_mode": report_mode,
        "can_debate": can_debate,
        "can_make_investment_decision": can_inv,
        "summary": summary,
        "_detail": {
            "curr_price":    curr_price,
            "mktcap":        mktcap,
            "per":           per,
            "pbr":           pbr,
            "roe":           roe,
            "op_margin":     op_margin,
            "debt_ratio":    debt_ratio,
            "quarterly":     quarterly,
            "has_val_band":  has_val_band,
            "has_peer":      has_peer,
            "has_segments":  has_segments,
            "has_customer":  has_customer,
            "cust_risk":     cust_risk,
            "div_yield":     div_yield,
            "is_high_div":   is_high_div,
            "has_div_sust":  has_div_sust,
            "div_grade":     div_grade,
            "has_gov":       has_gov,
            "gov_own":       gov_own,
            "gov_conc":      gov_conc,
            "news_cnt":      news_cnt,
        },
    }


# ── 렌더링 함수 ───────────────────────────────────────────────────────────────

def render_quality_section(quality: dict) -> str:
    """
    quality dict를 markdown "## 데이터 품질 점검" 섹션으로 렌더링.
    writer.py가 "## 관련" 직전에 삽입한다.
    """
    d       = quality.get("_detail", {})
    grade   = quality["quality_grade"]
    score   = quality["score"]
    mode    = quality["report_mode"]
    can_inv = quality["can_make_investment_decision"]
    blocking = quality["blocking_issues"]
    warnings = quality["warnings"]
    missing  = quality["missing_sections"]

    _ICONS = {"strong": "[strong]", "medium": "[medium]", "weak": "[weak]"}
    icon = _ICONS.get(grade, "")

    # ── 기본 시장 데이터 ─────────────────────────────────────────────────
    cp = d.get("curr_price")
    mc = d.get("mktcap")
    if cp is not None and mc is not None:
        mkt_st, mkt_desc = "정상", "현재가·시가총액 확인"
    else:
        absent = [n for n, v in [("현재가", cp), ("시가총액", mc)] if v is None]
        mkt_st, mkt_desc = "부족", f"{', '.join(absent)} 없음"

    # ── 수익성 데이터 ──────────────────────────────────────────────────
    n_profit = sum(1 for v in [d.get("roe"), d.get("op_margin"), d.get("debt_ratio")] if v is not None)
    if n_profit == 3:
        profit_st, profit_desc = "정상", "ROE·영업이익률·부채비율 확인"
    elif n_profit >= 1:
        profit_st, profit_desc = "부분", f"수익성 지표 {3 - n_profit}개 없음"
    else:
        profit_st, profit_desc = "부족", "ROE·영업이익률·부채비율 없음"

    # ── 분기 재무 ──────────────────────────────────────────────────────
    q = d.get("quarterly", {})
    if not q.get("exists"):
        q_st, q_desc = "부족", "재무 시계열 없음"
    elif q.get("anomaly", 0) >= 2:
        q_st, q_desc = "취약", f"이상 분기 {q['anomaly']}개"
    elif q.get("normal", 0) < 3:
        q_st, q_desc = "취약", f"정상 분기 {q['normal']}개만 존재"
    else:
        n = q.get("normal", 0)
        q_st = "정상"
        q_desc = f"정상 분기 {n}개" if n >= 4 else f"분기 {q.get('total', n)}개"

    # ── 밸류에이션 맥락 ────────────────────────────────────────────────
    has_vb = d.get("has_val_band", False)
    has_p  = d.get("has_peer", False)
    if has_vb and has_p:
        val_st, val_desc = "정상", "밸류에이션 밴드·피어 비교 있음"
    elif has_vb or has_p:
        present = "밸류에이션 밴드" if has_vb else "피어 비교"
        val_st, val_desc = "부분", f"{present} 있음"
    else:
        val_st, val_desc = "부족", "밸류에이션 밴드·피어 비교 모두 없음"

    # ── 사업·고객 정보 ────────────────────────────────────────────────
    has_seg  = d.get("has_segments", False)
    has_cust = d.get("has_customer", False)
    cr       = d.get("cust_risk", False)
    if has_seg and has_cust:
        biz_st, biz_desc = "정상", "사업부문·고객집중도 있음"
    elif has_seg:
        suffix = " (리스크태그 있음)" if cr else ""
        biz_st, biz_desc = "부분", f"사업부문 있음, 고객집중도 없음{suffix}"
    elif has_cust:
        biz_st, biz_desc = "부분", "고객집중도 있음, 사업부문 없음"
    else:
        biz_st, biz_desc = "부족", "사업부문·고객집중도 모두 없음"

    # ── 배당 검증 ────────────────────────────────────────────────────
    dy       = d.get("div_yield")
    is_hd    = d.get("is_high_div", False)
    has_ds   = d.get("has_div_sust", False)
    dg       = d.get("div_grade")       # None | risky | watch | sustainable | unknown
    dy_str   = f"{dy:.1f}%" if dy is not None else "-"
    if not is_hd:
        div_st, div_desc = "해당없음", f"배당수익률 {dy_str}"
    elif not has_ds:
        div_st, div_desc = "검증필요", f"고배당({dy_str}) — 지속가능성 섹션 없음"
    elif dg in ("sustainable", "watch"):
        div_st, div_desc = "정상", f"고배당({dy_str}), 판정: {dg}"
    elif dg == "risky":
        div_st, div_desc = "위험", f"고배당({dy_str}), 판정: risky"
    else:
        div_st, div_desc = "검증필요", f"고배당({dy_str}), 판정: {dg or 'unknown'}"

    # ── 지배구조 ────────────────────────────────────────────────────
    has_g  = d.get("has_gov", False)
    g_conc = d.get("gov_conc", False)
    g_own  = d.get("gov_own")
    if not has_g:
        gov_st, gov_desc = "부족", "지배구조 정보 없음"
    elif g_conc:
        gov_st, gov_desc = "집중", f"최대주주+특수관계인 {g_own:.1f}% (집중)"
    else:
        gov_st, gov_desc = "정상", "지배구조 정보 있음"

    # ── 마크다운 조립 ────────────────────────────────────────────────
    out  = "\n## 데이터 품질 점검\n\n"
    out += "| 항목 | 상태 | 설명 |\n"
    out += "|---|---|---|\n"
    out += f"| 기본 시장 데이터 | {mkt_st} | {mkt_desc} |\n"
    out += f"| 수익성 데이터 | {profit_st} | {profit_desc} |\n"
    out += f"| 분기 재무 | {q_st} | {q_desc} |\n"
    out += f"| 밸류에이션 맥락 | {val_st} | {val_desc} |\n"
    out += f"| 사업·고객 정보 | {biz_st} | {biz_desc} |\n"
    out += f"| 배당 검증 | {div_st} | {div_desc} |\n"
    out += f"| 지배구조 | {gov_st} | {gov_desc} |\n"
    out += "\n"
    out += f"**품질 등급**: {grade} {icon}  \n"
    out += f"**점수**: {score}/100  \n"
    out += f"**리포트 모드**: {mode}  \n"
    out += f"**투자판단 가능 여부**: {'true' if can_inv else 'false'}\n"

    all_issues = (
        [f"[blocking] {b}" for b in blocking]
        + warnings
    )
    if all_issues:
        out += "\n**주요 경고**\n"
        for item in all_issues:
            out += f"- {item}\n"

    if missing:
        out += "\n**필수 보강 항목**\n"
        for item in missing:
            out += f"- {item}\n"

    out += "\n"
    return out
