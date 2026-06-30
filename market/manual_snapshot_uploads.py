"""
Parse fixed-name Excel market snapshot uploads.

No paid APIs, no LLM calls, and no source Excel files are modified.
The parser reads only files directly inside MARKET_SNAPSHOT_UPLOAD_DIR.
"""

from __future__ import annotations

import json
import math
import re
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Any
from xml.etree import ElementTree as ET

try:
    from config import MARKET_SNAPSHOT_UPLOAD_DIR, MARKET_SNAPSHOT_UPLOAD_LATEST_JSON_PATH
except Exception:  # pragma: no cover - fallback for ad-hoc execution
    _ROOT = Path(__file__).resolve().parent.parent
    MARKET_SNAPSHOT_UPLOAD_DIR = _ROOT / "data" / "market_snapshot_uploads"
    MARKET_SNAPSHOT_UPLOAD_LATEST_JSON_PATH = MARKET_SNAPSHOT_UPLOAD_DIR / "latest_manual_market_snapshot.json"


FILENAME_RE = re.compile(r"^(\d{8})_(코스피|코스닥|수급동향)\.xlsx$")
MARKETS = ("KOSPI", "KOSDAQ")
FLOW_INVESTORS = ("foreign", "institution", "individual")
FLOW_DAYS_REQUESTED = 5
SOURCE = "manual_market_snapshot_excel"

INDEX_FIELD_ALIASES = {
    "index_value": ("지수값", "종가", "현재가", "지수", "지수종가", "지수현재가"),
    "change_pct": ("등락률", "등락률(%)", "대비율", "전일대비율", "등락율", "전일대비"),
    "trading_value": ("거래대금", "거래대금(백만)", "거래대금(억원)", "거래대금(원)", "거래대금(백만원)"),
    "advancers": ("상승", "상승종목수", "상승 종목수"),
    "decliners": ("하락", "하락종목수", "하락 종목수"),
    "unchanged": ("보합", "보합종목수", "보합 종목수"),
}

MARKET_ALIASES = {
    "KOSPI": ("KOSPI", "코스피", "유가증권", "유가증권시장"),
    "KOSDAQ": ("KOSDAQ", "코스닥"),
}
MARKET_KIND_TO_KEY = {"코스피": "kospi", "코스닥": "kosdaq"}

MARKET_COL_ALIASES = ("시장", "시장구분", "구분", "지수명", "시장명")
INVESTOR_COL_ALIASES = ("투자자", "투자자구분", "투자자별", "매매주체")
NET_COL_ALIASES = ("순매수", "순매수금액", "순매수대금", "순매수거래대금", "순매수(억원)", "순매수(백만원)")
BUY_COL_ALIASES = ("매수", "매수금액", "매수대금", "매수거래대금")
SELL_COL_ALIASES = ("매도", "매도금액", "매도대금", "매도거래대금")

INVESTOR_ALIASES = {
    "individual": ("개인", "개인투자자"),
    "foreign": ("외국인", "외국인합계", "외국인투자자"),
    "institution": ("기관", "기관합계"),
}
INSTITUTION_DETAIL_ALIASES = ("금융투자", "보험", "투신", "사모", "은행", "기타금융", "연기금", "연기금등")


def _blank_market() -> dict:
    return {
        "index_value": None,
        "change_pct": None,
        "trading_value": None,
        "foreign_net_buy": None,
        "institution_net_buy": None,
        "individual_net_buy": None,
        "foreign_net_buy_1d": None,
        "institution_net_buy_1d": None,
        "individual_net_buy_1d": None,
        "foreign_net_buy_5d": None,
        "institution_net_buy_5d": None,
        "individual_net_buy_5d": None,
        "advancers": None,
        "decliners": None,
        "unchanged": None,
        "breadth_score": None,
    }


def _blank_result() -> dict:
    return {
        "as_of": None,
        "selected_date": None,
        "source": SOURCE,
        "freshness": "missing",
        "status": "no_data",
        "source_files": {"kospi": None, "kosdaq": None, "flows_latest": None},
        "flow_window": {
            "days_requested": FLOW_DAYS_REQUESTED,
            "days_found": 0,
            "dates": [],
            "source_files": [],
            "freshness": "missing",
        },
        "markets": {market: _blank_market() for market in MARKETS},
        "source_status": {"manual_market_snapshot": "no_data"},
        "warnings": [],
        "parsed_at": datetime.now().isoformat(timespec="seconds"),
    }


def _normalize_text(value: object) -> str:
    text = str(value or "").strip().lower()
    return re.sub(r"[\s_()\[\]{}%·ㆍ/\\-]+", "", text)


def _contains_alias(value: object, aliases: tuple[str, ...] | list[str]) -> bool:
    normalized = _normalize_text(value)
    if not normalized:
        return False
    return any(_normalize_text(alias) in normalized for alias in aliases)


def _parse_date(date_text: str) -> str | None:
    try:
        return datetime.strptime(date_text, "%Y%m%d").date().isoformat()
    except Exception:
        return None


def _compact_date_text(value: object) -> str | None:
    text = str(value or "")
    if not any(marker in text for marker in ("-", "/", ".", "년", "월")):
        return None
    match = re.search(r"(20\d{2})\s*(?:[-./]|년)\s*(\d{1,2})\s*(?:[-./]|월)\s*(\d{1,2})", text)
    if not match:
        return None
    year, month, day = match.groups()
    try:
        return f"{int(year):04d}{int(month):02d}{int(day):02d}"
    except Exception:
        return None


def _find_internal_dates(sheets: list[dict[str, Any]]) -> set[str]:
    dates: set[str] = set()
    for sheet in sheets:
        for row in sheet.get("rows", []):
            for cell in row:
                compact = _compact_date_text(cell)
                if compact:
                    dates.add(compact)
    return dates


def _filename_date(path: Path) -> str | None:
    match = FILENAME_RE.match(path.name)
    return match.group(1) if match else None


def _detect_market(value: object) -> str | None:
    normalized = _normalize_text(value)
    if not normalized:
        return None
    for market, aliases in MARKET_ALIASES.items():
        if any(_normalize_text(alias) in normalized for alias in aliases):
            return market
    return None


def _detect_investor(value: object) -> str | None:
    normalized = _normalize_text(value)
    if not normalized:
        return None
    if any(_normalize_text(alias) == normalized or _normalize_text(alias) in normalized for alias in INVESTOR_ALIASES["institution"]):
        return "institution"
    for key in ("foreign", "individual"):
        if any(_normalize_text(alias) == normalized or _normalize_text(alias) in normalized for alias in INVESTOR_ALIASES[key]):
            return key
    if any(_normalize_text(alias) == normalized or _normalize_text(alias) in normalized for alias in INSTITUTION_DETAIL_ALIASES):
        return "institution_detail"
    return None


def _unit_scale_from_texts(values: list[object]) -> tuple[float, str | None]:
    joined = " ".join(str(v or "") for v in values)
    normalized = _normalize_text(joined)
    if "억원" in normalized:
        return 100_000_000.0, "억원"
    if "백만원" in normalized or "백만" in normalized:
        return 1_000_000.0, "백만원"
    if "천원" in normalized:
        return 1_000.0, "천원"
    if "원" in normalized:
        return 1.0, "원"
    return 1.0, None


def parse_number(value: object, *, unit_scale: float = 1.0) -> float | None:
    if value is None:
        return None
    if isinstance(value, (int, float)):
        if isinstance(value, float) and not math.isfinite(value):
            return None
        return float(value) * unit_scale

    text = str(value).strip()
    if not text or text in {"-", "—", "N/A", "na", "nan"}:
        return None
    negative = False
    if "(" in text and ")" in text:
        negative = True
    if "△" in text or "▲-" in text:
        negative = True
    cleaned = (
        text.replace(",", "")
        .replace("%", "")
        .replace("억원", "")
        .replace("백만원", "")
        .replace("백만", "")
        .replace("천원", "")
        .replace("원", "")
        .replace("(", "")
        .replace(")", "")
        .replace("△", "")
        .replace("▲", "")
    )
    match = re.search(r"[-+]?\d+(?:\.\d+)?", cleaned)
    if not match:
        return None
    try:
        number = float(match.group(0))
    except Exception:
        return None
    if negative and number > 0:
        number *= -1
    return number * unit_scale


def _col_to_index(col: str) -> int:
    number = 0
    for char in col:
        number = number * 26 + (ord(char.upper()) - ord("A") + 1)
    return number - 1


def _cell_ref_to_pos(ref: str) -> tuple[int, int]:
    match = re.match(r"([A-Z]+)(\d+)", ref)
    if not match:
        return 0, 0
    return int(match.group(2)) - 1, _col_to_index(match.group(1))


def _xml_root(zf: zipfile.ZipFile, name: str) -> ET.Element | None:
    try:
        return ET.fromstring(zf.read(name))
    except Exception:
        return None


def _ns_tag(tag: str) -> str:
    return f"{{http://schemas.openxmlformats.org/spreadsheetml/2006/main}}{tag}"


def _rel_tag(tag: str) -> str:
    return f"{{http://schemas.openxmlformats.org/officeDocument/2006/relationships}}{tag}"


def _pkg_rel_tag(tag: str) -> str:
    return f"{{http://schemas.openxmlformats.org/package/2006/relationships}}{tag}"


def _read_shared_strings(zf: zipfile.ZipFile) -> list[str]:
    root = _xml_root(zf, "xl/sharedStrings.xml")
    if root is None:
        return []
    strings: list[str] = []
    for item in root.findall(_ns_tag("si")):
        parts = [node.text or "" for node in item.iter(_ns_tag("t"))]
        strings.append("".join(parts))
    return strings


def _sheet_paths(zf: zipfile.ZipFile) -> list[tuple[str, str]]:
    workbook = _xml_root(zf, "xl/workbook.xml")
    rels_root = _xml_root(zf, "xl/_rels/workbook.xml.rels")
    if workbook is None or rels_root is None:
        return []
    rels: dict[str, str] = {}
    for rel in rels_root.findall(_pkg_rel_tag("Relationship")):
        rel_id = rel.attrib.get("Id")
        target = rel.attrib.get("Target", "")
        if rel_id and target:
            rels[rel_id] = "xl/" + target.lstrip("/")
    paths: list[tuple[str, str]] = []
    sheets = workbook.find(_ns_tag("sheets"))
    if sheets is None:
        return paths
    for sheet in sheets.findall(_ns_tag("sheet")):
        name = sheet.attrib.get("name", "Sheet")
        rel_id = sheet.attrib.get(_rel_tag("id"))
        target = rels.get(str(rel_id))
        if target:
            paths.append((name, target))
    return paths


def read_xlsx_rows(path: Path) -> list[dict[str, Any]]:
    sheets: list[dict[str, Any]] = []
    with zipfile.ZipFile(path) as zf:
        shared_strings = _read_shared_strings(zf)
        for sheet_name, sheet_path in _sheet_paths(zf):
            root = _xml_root(zf, sheet_path)
            if root is None:
                continue
            cells: dict[tuple[int, int], object] = {}
            max_row = 0
            max_col = 0
            for cell in root.iter(_ns_tag("c")):
                ref = cell.attrib.get("r", "A1")
                row_idx, col_idx = _cell_ref_to_pos(ref)
                cell_type = cell.attrib.get("t", "")
                value: object = None
                if cell_type == "s":
                    raw = cell.find(_ns_tag("v"))
                    try:
                        value = shared_strings[int(raw.text or "0")] if raw is not None else None
                    except Exception:
                        value = None
                elif cell_type == "inlineStr":
                    value = "".join(node.text or "" for node in cell.iter(_ns_tag("t")))
                else:
                    raw = cell.find(_ns_tag("v"))
                    if raw is not None:
                        value = parse_number(raw.text) if raw.text is not None else None
                        if value is None:
                            value = raw.text
                cells[(row_idx, col_idx)] = value
                max_row = max(max_row, row_idx)
                max_col = max(max_col, col_idx)
            rows = [
                [cells.get((row_idx, col_idx)) for col_idx in range(max_col + 1)]
                for row_idx in range(max_row + 1)
            ]
            sheets.append({"name": sheet_name, "rows": rows})
    return sheets


def _find_col(row: list[object], aliases: tuple[str, ...] | list[str]) -> int | None:
    for idx, cell in enumerate(row):
        if _contains_alias(cell, aliases):
            return idx
    return None


def _find_cols(row: list[object], aliases: tuple[str, ...] | list[str]) -> list[int]:
    return [idx for idx, cell in enumerate(row) if _contains_alias(cell, aliases)]


def _first_number_after_label(rows: list[list[object]], aliases: tuple[str, ...]) -> tuple[float | None, str | None]:
    for row_idx, row in enumerate(rows):
        for col_idx, cell in enumerate(row):
            if not _contains_alias(cell, aliases):
                continue
            scale, unit = _unit_scale_from_texts([cell])
            for next_col in range(col_idx + 1, min(len(row), col_idx + 6)):
                number = parse_number(row[next_col], unit_scale=scale)
                if number is not None:
                    return number, unit
            if row_idx + 1 < len(rows) and col_idx < len(rows[row_idx + 1]):
                number = parse_number(rows[row_idx + 1][col_idx], unit_scale=scale)
                if number is not None:
                    return number, unit
    return None, None


def _parse_listing_breadth(rows: list[list[object]]) -> dict | None:
    for row_idx, row in enumerate(rows):
        code_col = _find_col(row, ("종목코드", "단축코드"))
        name_col = _find_col(row, ("종목명", "한글종목명"))
        change_col = _find_col(row, ("등락률", "등락율", "전일대비율"))
        if code_col is None or name_col is None or change_col is None:
            continue
        trading_col = _find_col(row, ("거래대금", "거래대금(백만)", "거래대금(억원)", "거래대금(원)", "거래대금(백만원)"))
        trading_scale = _unit_scale_from_texts([row[trading_col]])[0] if trading_col is not None else 1.0
        advancers = decliners = unchanged = 0
        trading_values: list[float] = []
        for data_row in rows[row_idx + 1:]:
            if change_col >= len(data_row):
                continue
            change = parse_number(data_row[change_col])
            if change is None:
                continue
            if change > 0:
                advancers += 1
            elif change < 0:
                decliners += 1
            else:
                unchanged += 1
            if trading_col is not None and trading_col < len(data_row):
                trading_value = parse_number(data_row[trading_col], unit_scale=trading_scale)
                if trading_value is not None:
                    trading_values.append(trading_value)
        if advancers + decliners + unchanged == 0:
            return None
        parsed = {
            "advancers": advancers,
            "decliners": decliners,
            "unchanged": unchanged,
        }
        if trading_values:
            parsed["trading_value"] = float(sum(trading_values))
        return parsed
    return None


def _parse_index_file(path: Path, market: str, date_text: str) -> tuple[dict, list[str]]:
    warnings: list[str] = []
    parsed = _blank_market()
    parsed["source_file"] = path.name
    parsed["as_of"] = _parse_date(date_text)
    try:
        sheets = read_xlsx_rows(path)
    except Exception as exc:
        return parsed, [f"{path.name} 파싱 실패: {exc}"]
    internal_dates = _find_internal_dates(sheets)
    if internal_dates and date_text not in internal_dates:
        warnings.append(f"{path.name}: 파일명 날짜 {date_text}와 내부 날짜 {', '.join(sorted(internal_dates))}가 다릅니다.")

    for sheet in sheets:
        rows = sheet.get("rows", [])
        if not rows:
            continue
        listing_breadth = _parse_listing_breadth(rows)
        if listing_breadth is not None:
            parsed.update(listing_breadth)
            if parsed.get("index_value") is None:
                warnings.append(f"{path.name}: 종목별 표에서 breadth를 계산했지만 지수값은 찾지 못했습니다.")
            continue
        for field, aliases in INDEX_FIELD_ALIASES.items():
            if parsed.get(field) is not None:
                continue
            value, _unit = _first_number_after_label(rows, aliases)
            if value is not None:
                parsed[field] = value

        for row_idx, row in enumerate(rows):
            matched_fields = {
                field: _find_col(row, aliases)
                for field, aliases in INDEX_FIELD_ALIASES.items()
            }
            if sum(col is not None for col in matched_fields.values()) < 2:
                continue
            unit_scale_by_col = {
                col: _unit_scale_from_texts([row[col]])[0]
                for col in matched_fields.values()
                if col is not None
            }
            for data_row in rows[row_idx + 1: row_idx + 12]:
                if not any(parse_number(cell) is not None for cell in data_row):
                    continue
                for field, col in matched_fields.items():
                    if col is None or parsed.get(field) is not None or col >= len(data_row):
                        continue
                    parsed[field] = parse_number(data_row[col], unit_scale=unit_scale_by_col.get(col, 1.0))
                break

    for field in ("advancers", "decliners", "unchanged"):
        value = parsed.get(field)
        parsed[field] = int(value) if value is not None else None

    advancers = parsed.get("advancers")
    decliners = parsed.get("decliners")
    if advancers is not None and decliners is not None and advancers + decliners > 0:
        parsed["breadth_score"] = round(advancers / (advancers + decliners) * 100, 1)
    else:
        parsed["breadth_score"] = None
        warnings.append(f"{path.name}: 상승/하락 종목 수가 부족해 breadth_score를 계산하지 못했습니다.")

    for field in ("index_value", "change_pct"):
        if parsed.get(field) is None:
            warnings.append(f"{path.name}: {field} 값을 찾지 못했습니다.")
    return parsed, warnings


def _parse_flow_file(path: Path, date_text: str) -> tuple[dict[str, dict[str, float | None]], list[str]]:
    warnings: list[str] = []
    values: dict[str, dict[str, float | None]] = {
        market: {investor: None for investor in FLOW_INVESTORS}
        for market in MARKETS
    }
    institution_detail_sums: dict[str, float] = {market: 0.0 for market in MARKETS}
    institution_detail_seen: dict[str, bool] = {market: False for market in MARKETS}

    try:
        sheets = read_xlsx_rows(path)
    except Exception as exc:
        return values, [f"{path.name} 파싱 실패: {exc}"]
    internal_dates = _find_internal_dates(sheets)
    if internal_dates and date_text not in internal_dates:
        warnings.append(f"{path.name}: 파일명 날짜 {date_text}와 내부 날짜 {', '.join(sorted(internal_dates))}가 다릅니다.")

    unit_warning_emitted = False
    for sheet in sheets:
        rows = sheet.get("rows", [])
        sheet_market = _detect_market(sheet.get("name", ""))
        default_market = sheet_market or "KOSPI"
        last_market = sheet_market
        for row_idx, row in enumerate(rows):
            if not row:
                continue
            market_col = _find_col(row, MARKET_COL_ALIASES)
            investor_col = _find_col(row, INVESTOR_COL_ALIASES)
            net_cols = _find_cols(row, NET_COL_ALIASES)
            if len(net_cols) > 1:
                money_cols = [col for col in net_cols if "대금" in str(row[col])]
                net_cols = money_cols or net_cols
            buy_col = _find_col(row, BUY_COL_ALIASES)
            sell_col = _find_col(row, SELL_COL_ALIASES)
            investor_value_cols = {
                "foreign": _find_col(row, INVESTOR_ALIASES["foreign"]),
                "institution": _find_col(row, INVESTOR_ALIASES["institution"]),
                "individual": _find_col(row, INVESTOR_ALIASES["individual"]),
            }
            header_like = (
                (investor_col is not None and (net_cols or (buy_col is not None and sell_col is not None)))
                or (market_col is not None and any(col is not None for col in investor_value_cols.values()))
            )
            if not header_like:
                detected = next((_detect_market(cell) for cell in row if _detect_market(cell)), None)
                if detected:
                    last_market = detected
                continue

            unit_context = [
                cell
                for context_row in rows[max(0, row_idx - 3): row_idx + 1]
                for cell in context_row
            ]
            header_unit_scale, header_unit = _unit_scale_from_texts(unit_context)
            if header_unit is None and not unit_warning_emitted:
                warnings.append(f"{path.name}: 수급 단위를 찾지 못해 원 단위 raw value로 저장했습니다.")
                unit_warning_emitted = True

            for data_row in rows[row_idx + 1:]:
                if not any(cell not in (None, "") for cell in data_row):
                    continue
                row_market = _detect_market(data_row[market_col]) if market_col is not None and market_col < len(data_row) else None
                if row_market:
                    last_market = row_market
                market = row_market or last_market or default_market
                if market not in MARKETS:
                    continue

                # Wide format: market row has investor columns.
                wide_used = False
                for investor, col in investor_value_cols.items():
                    if col is None or col >= len(data_row):
                        continue
                    amount = parse_number(data_row[col], unit_scale=header_unit_scale)
                    if amount is not None:
                        values[market][investor] = amount
                        wide_used = True
                if wide_used:
                    continue

                if investor_col is None or investor_col >= len(data_row):
                    continue
                investor = _detect_investor(data_row[investor_col])
                if investor is None:
                    continue
                amount: float | None = None
                if net_cols:
                    for col in net_cols:
                        if col < len(data_row):
                            amount = parse_number(data_row[col], unit_scale=header_unit_scale)
                            if amount is not None:
                                break
                elif buy_col is not None and sell_col is not None and buy_col < len(data_row) and sell_col < len(data_row):
                    buy = parse_number(data_row[buy_col], unit_scale=header_unit_scale)
                    sell = parse_number(data_row[sell_col], unit_scale=header_unit_scale)
                    if buy is not None and sell is not None:
                        amount = buy - sell
                if amount is None:
                    continue
                if investor == "institution_detail":
                    institution_detail_sums[market] += amount
                    institution_detail_seen[market] = True
                elif investor in FLOW_INVESTORS:
                    values[market][investor] = amount

    for market in MARKETS:
        if values[market]["institution"] is None and institution_detail_seen[market]:
            values[market]["institution"] = institution_detail_sums[market]
        for investor in FLOW_INVESTORS:
            if values[market][investor] is None:
                warnings.append(f"{path.name}: {market} {investor} 순매수 값을 찾지 못했습니다.")
    return values, warnings


def _scan_upload_files(upload_dir: Path, warnings: list[str]) -> dict[str, dict[str, Path]]:
    files: dict[str, dict[str, Path]] = {"코스피": {}, "코스닥": {}, "수급동향": {}}
    try:
        upload_dir.mkdir(parents=True, exist_ok=True)
    except Exception as exc:
        warnings.append(f"시장 snapshot 업로드 폴더 생성 실패: {exc}")
        return files

    try:
        base = upload_dir.resolve()
    except Exception:
        base = upload_dir
    try:
        entries = list(upload_dir.iterdir())
    except Exception as exc:
        warnings.append(f"시장 snapshot 업로드 폴더 읽기 실패: {exc}")
        return files

    for entry in entries:
        try:
            if not entry.is_file() or entry.suffix.lower() != ".xlsx":
                continue
            if entry.parent.resolve() != base:
                continue
        except Exception:
            continue
        match = FILENAME_RE.match(entry.name)
        if not match:
            continue
        date_text, kind = match.groups()
        files[kind][date_text] = entry
    return files


def _merge_index_market(target: dict, parsed: dict) -> None:
    for field in ("index_value", "change_pct", "trading_value", "advancers", "decliners", "unchanged", "breadth_score", "source_file", "as_of"):
        if parsed.get(field) is not None:
            target[field] = parsed[field]


def _sum_optional(values: list[float | None]) -> float | None:
    present = [value for value in values if value is not None]
    if not present:
        return None
    return float(sum(present))


def _status_for_result(result: dict) -> str:
    has_any_market_value = any(
        any(market.get(field) is not None for field in ("index_value", "breadth_score", "foreign_net_buy_5d", "institution_net_buy_5d"))
        for market in result.get("markets", {}).values()
        if isinstance(market, dict)
    )
    source_files = result.get("source_files", {})
    has_missing_expected = not source_files.get("kospi") or not source_files.get("kosdaq") or result.get("flow_window", {}).get("days_found", 0) < FLOW_DAYS_REQUESTED
    if not has_any_market_value:
        return "no_data"
    return "partial" if has_missing_expected or result.get("warnings") else "ok"


def collect_manual_market_snapshot_uploads(
    upload_dir: Path | str | None = None,
    *,
    write_latest: bool = True,
    latest_json_path: Path | str | None = None,
) -> dict:
    result = _blank_result()
    upload_path = Path(upload_dir) if upload_dir is not None else Path(MARKET_SNAPSHOT_UPLOAD_DIR)
    files = _scan_upload_files(upload_path, result["warnings"])

    index_dates = set(files["코스피"].keys()) | set(files["코스닥"].keys())
    flow_dates_all = set(files["수급동향"].keys())
    if index_dates:
        selected_date = max(index_dates)
    elif flow_dates_all:
        selected_date = max(flow_dates_all)
    else:
        result["warnings"].append("시장 snapshot 업로드 Excel 파일이 없습니다.")
        return _finalize_result(result, upload_path, write_latest, latest_json_path)

    result["selected_date"] = selected_date
    result["as_of"] = _parse_date(selected_date)

    for kind, market in (("코스피", "KOSPI"), ("코스닥", "KOSDAQ")):
        path = files[kind].get(selected_date)
        source_key = MARKET_KIND_TO_KEY[kind]
        if path is None:
            result["warnings"].append(f"{selected_date}_{kind}.xlsx 파일이 없습니다.")
            result["source_status"][f"manual_market_snapshot_{source_key}"] = "missing"
            continue
        result["source_files"][source_key] = path.name
        parsed, warnings = _parse_index_file(path, market, selected_date)
        result["warnings"].extend(warnings)
        _merge_index_market(result["markets"][market], parsed)
        result["source_status"][f"manual_market_snapshot_{source_key}"] = "ok"

    flow_dates_desc = sorted((date_text for date_text in flow_dates_all if date_text <= selected_date), reverse=True)
    selected_flow_dates_desc = flow_dates_desc[:FLOW_DAYS_REQUESTED]
    selected_flow_dates = sorted(selected_flow_dates_desc)
    flow_files = [files["수급동향"][date_text] for date_text in selected_flow_dates]
    result["flow_window"] = {
        "days_requested": FLOW_DAYS_REQUESTED,
        "days_found": len(flow_files),
        "dates": selected_flow_dates,
        "source_files": [path.name for path in flow_files],
        "freshness": "manual_file_5d" if len(flow_files) >= FLOW_DAYS_REQUESTED else ("manual_file_partial" if flow_files else "missing"),
    }
    if flow_files:
        result["source_files"]["flows_latest"] = flow_files[-1].name
    if len(flow_files) < FLOW_DAYS_REQUESTED:
        result["warnings"].append(f"최근 5거래일 수급동향 파일 중 {len(flow_files)}개만 발견됨")

    daily_flow_values: dict[str, dict[str, list[float | None]]] = {
        market: {investor: [] for investor in FLOW_INVESTORS}
        for market in MARKETS
    }
    latest_flow_by_market: dict[str, dict[str, float | None]] | None = None
    for path in flow_files:
        date_text = _filename_date(path) or selected_date
        parsed_flows, warnings = _parse_flow_file(path, date_text)
        result["warnings"].extend(warnings)
        latest_flow_by_market = parsed_flows
        for market in MARKETS:
            for investor in FLOW_INVESTORS:
                daily_flow_values[market][investor].append(parsed_flows[market][investor])

    if latest_flow_by_market:
        for market in MARKETS:
            market_result = result["markets"][market]
            for investor in FLOW_INVESTORS:
                one_day = latest_flow_by_market[market][investor]
                five_day = _sum_optional(daily_flow_values[market][investor])
                market_result[f"{investor}_net_buy_1d"] = one_day
                market_result[f"{investor}_net_buy_5d"] = five_day
                market_result[f"{investor}_net_buy"] = five_day
        result["source_status"]["manual_market_snapshot_flows"] = "ok" if len(flow_files) >= FLOW_DAYS_REQUESTED else "partial"
    else:
        result["source_status"]["manual_market_snapshot_flows"] = "missing"

    return _finalize_result(result, upload_path, write_latest, latest_json_path)


def _finalize_result(
    result: dict,
    upload_path: Path,
    write_latest: bool,
    latest_json_path: Path | str | None,
) -> dict:
    status = _status_for_result(result)
    result["status"] = status
    result["freshness"] = "manual_file" if status in {"ok", "partial"} else "missing"
    result["source_status"]["manual_market_snapshot"] = status
    result["parsed_at"] = datetime.now().isoformat(timespec="seconds")
    if write_latest:
        target = Path(latest_json_path) if latest_json_path is not None else upload_path / "latest_manual_market_snapshot.json"
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception as exc:
            result.setdefault("warnings", []).append(f"latest_manual_market_snapshot.json 저장 실패: {exc}")
            result["source_status"]["manual_market_snapshot_latest_json"] = "error"
    return result
