from __future__ import annotations

import html
import zipfile
from pathlib import Path

import pytest

from market.manual_snapshot_uploads import collect_manual_market_snapshot_uploads, parse_number


def _col_name(index: int) -> str:
    name = ""
    index += 1
    while index:
        index, rem = divmod(index - 1, 26)
        name = chr(65 + rem) + name
    return name


def _write_xlsx(path: Path, sheets: dict[str, list[list[object]]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    sheet_names = list(sheets)
    content_types = """<?xml version="1.0" encoding="UTF-8"?>
<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
  <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
  <Default Extension="xml" ContentType="application/xml"/>
  <Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>
"""
    for idx in range(1, len(sheet_names) + 1):
        content_types += f'  <Override PartName="/xl/worksheets/sheet{idx}.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>\n'
    content_types += "</Types>"

    workbook = """<?xml version="1.0" encoding="UTF-8"?>
<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">
  <sheets>
"""
    rels = """<?xml version="1.0" encoding="UTF-8"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
"""
    for idx, name in enumerate(sheet_names, start=1):
        workbook += f'    <sheet name="{html.escape(name)}" sheetId="{idx}" r:id="rId{idx}"/>\n'
        rels += f'  <Relationship Id="rId{idx}" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet{idx}.xml"/>\n'
    workbook += "  </sheets>\n</workbook>"
    rels += "</Relationships>"

    package_rels = """<?xml version="1.0" encoding="UTF-8"?>
<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">
  <Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/>
</Relationships>"""

    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types)
        zf.writestr("_rels/.rels", package_rels)
        zf.writestr("xl/workbook.xml", workbook)
        zf.writestr("xl/_rels/workbook.xml.rels", rels)
        for sheet_idx, name in enumerate(sheet_names, start=1):
            rows_xml = []
            for row_idx, row in enumerate(sheets[name], start=1):
                cells_xml = []
                for col_idx, value in enumerate(row):
                    if value is None:
                        continue
                    ref = f"{_col_name(col_idx)}{row_idx}"
                    if isinstance(value, (int, float)):
                        cells_xml.append(f'<c r="{ref}"><v>{value}</v></c>')
                    else:
                        cells_xml.append(
                            f'<c r="{ref}" t="inlineStr"><is><t>{html.escape(str(value))}</t></is></c>'
                        )
                rows_xml.append(f'<row r="{row_idx}">{"".join(cells_xml)}</row>')
            worksheet = (
                '<?xml version="1.0" encoding="UTF-8"?>'
                '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
                f'<sheetData>{"".join(rows_xml)}</sheetData></worksheet>'
            )
            zf.writestr(f"xl/worksheets/sheet{sheet_idx}.xml", worksheet)


def _write_index_file(path: Path, *, date_text: str, index_value: str, change_pct: str, adv: int, dec: int, flat: int) -> None:
    _write_xlsx(path, {
        "지수": [
            ["기준일", date_text],
            ["지수값", index_value],
            ["등락률(%)", change_pct],
            ["거래대금(억원)", "1,200"],
            ["상승종목수", adv],
            ["하락종목수", dec],
            ["보합종목수", flat],
        ]
    })


def _write_flow_file(path: Path, *, date_text: str, kospi_foreign: int, kospi_inst: int, kospi_individual: int) -> None:
    _write_xlsx(path, {
        "수급": [
            ["기준일", date_text],
            ["단위: 억원"],
            ["시장", "투자자", "순매수(억원)"],
            ["KOSPI", "외국인", kospi_foreign],
            ["KOSPI", "기관합계", kospi_inst],
            ["KOSPI", "개인", kospi_individual],
            ["KOSDAQ", "외국인", 1],
            ["KOSDAQ", "기관합계", 2],
            ["KOSDAQ", "개인", -3],
        ]
    })


def test_fixed_filenames_latest_date_and_5d_flow_sum(tmp_path):
    _write_index_file(tmp_path / "20260512_코스피.xlsx", date_text="2026-05-12", index_value="2,730.34", change_pct="1.2%", adv=500, dec=400, flat=20)
    _write_index_file(tmp_path / "20260512_코스닥.xlsx", date_text="2026-05-12", index_value="860.5", change_pct="-0.4%", adv=300, dec=500, flat=10)
    for offset, day in enumerate(["20260508", "20260509", "20260510", "20260511", "20260512"], start=1):
        _write_flow_file(
            tmp_path / f"{day}_수급동향.xlsx",
            date_text=f"{day[:4]}-{day[4:6]}-{day[6:]}",
            kospi_foreign=offset * 10,
            kospi_inst=-offset,
            kospi_individual=offset * -9,
        )

    result = collect_manual_market_snapshot_uploads(tmp_path)

    assert result["selected_date"] == "20260512"
    assert result["as_of"] == "2026-05-12"
    assert result["source_files"]["kospi"] == "20260512_코스피.xlsx"
    assert result["flow_window"]["days_found"] == 5
    assert result["flow_window"]["dates"] == ["20260508", "20260509", "20260510", "20260511", "20260512"]
    assert result["markets"]["KOSPI"]["index_value"] == pytest.approx(2730.34)
    assert result["markets"]["KOSPI"]["change_pct"] == pytest.approx(1.2)
    assert result["markets"]["KOSPI"]["trading_value"] == pytest.approx(1200 * 100_000_000)
    assert result["markets"]["KOSPI"]["breadth_score"] == pytest.approx(55.6)
    assert result["markets"]["KOSPI"]["foreign_net_buy_1d"] == pytest.approx(50 * 100_000_000)
    assert result["markets"]["KOSPI"]["foreign_net_buy_5d"] == pytest.approx(150 * 100_000_000)
    assert result["markets"]["KOSPI"]["foreign_net_buy"] == result["markets"]["KOSPI"]["foreign_net_buy_5d"]
    assert (tmp_path / "latest_manual_market_snapshot.json").exists()
    assert result["source_status"]["manual_market_snapshot"] in {"ok", "partial"}


def test_flow_partial_window_and_corrupt_file_do_not_crash(tmp_path):
    _write_index_file(tmp_path / "20260514_코스피.xlsx", date_text="2026-05-14", index_value="2,800", change_pct="0.5%", adv=400, dec=400, flat=30)
    _write_index_file(tmp_path / "20260514_코스닥.xlsx", date_text="2026-05-14", index_value="900", change_pct="0.2%", adv=500, dec=300, flat=10)
    _write_flow_file(tmp_path / "20260512_수급동향.xlsx", date_text="2026-05-12", kospi_foreign=10, kospi_inst=20, kospi_individual=-30)
    (tmp_path / "20260513_수급동향.xlsx").write_text("not an xlsx", encoding="utf-8")
    _write_flow_file(tmp_path / "20260514_수급동향.xlsx", date_text="2026-05-14", kospi_foreign=30, kospi_inst=40, kospi_individual=-70)

    result = collect_manual_market_snapshot_uploads(tmp_path)

    assert result["status"] == "partial"
    assert result["flow_window"]["days_found"] == 3
    assert any("3개만 발견" in warning for warning in result["warnings"])
    assert any("파싱 실패" in warning for warning in result["warnings"])
    assert result["markets"]["KOSPI"]["foreign_net_buy_5d"] == pytest.approx(40 * 100_000_000)


def test_wide_flow_format_and_buy_sell_net(tmp_path):
    _write_index_file(tmp_path / "20260512_코스피.xlsx", date_text="2026-05-12", index_value="2,730", change_pct="1%", adv=1, dec=1, flat=0)
    _write_xlsx(tmp_path / "20260512_수급동향.xlsx", {
        "wide": [
            ["단위: 백만원"],
            ["시장", "외국인", "기관합계", "개인"],
            ["KOSPI", "1,000", "2,000", "-3,000"],
            ["KOSDAQ", "100", "200", "-300"],
        ],
        "buy_sell": [
            ["단위: 억원"],
            ["시장", "투자자", "매수", "매도"],
            ["KOSPI", "외국인", 12, 2],
        ],
    })

    result = collect_manual_market_snapshot_uploads(tmp_path)

    assert result["markets"]["KOSPI"]["foreign_net_buy_1d"] == pytest.approx(1_000 * 1_000_000)
    assert result["markets"]["KOSPI"]["institution_net_buy_1d"] == pytest.approx(2_000 * 1_000_000)
    assert result["markets"]["KOSDAQ"]["individual_net_buy_1d"] == pytest.approx(-300 * 1_000_000)


def test_no_files_returns_no_data(tmp_path):
    result = collect_manual_market_snapshot_uploads(tmp_path)

    assert result["status"] == "no_data"
    assert result["source_status"]["manual_market_snapshot"] == "no_data"
    assert result["flow_window"]["days_found"] == 0


def test_number_parser_handles_commas_units_percent_and_triangle():
    assert parse_number("1,234.5%") == pytest.approx(1234.5)
    assert parse_number("△1,200억원", unit_scale=100_000_000) == pytest.approx(-1200 * 100_000_000)
    assert parse_number("(300)") == pytest.approx(-300)


def test_market_data_manual_upload_components(monkeypatch, tmp_path):
    import market.data as data
    import market.manual_snapshot_uploads as uploads

    upload = collect_manual_market_snapshot_uploads(tmp_path, write_latest=False)
    _write_index_file(tmp_path / "20260512_코스피.xlsx", date_text="2026-05-12", index_value="2,730", change_pct="1%", adv=600, dec=400, flat=0)
    _write_index_file(tmp_path / "20260512_코스닥.xlsx", date_text="2026-05-12", index_value="860", change_pct="1%", adv=300, dec=300, flat=0)
    _write_flow_file(tmp_path / "20260512_수급동향.xlsx", date_text="2026-05-12", kospi_foreign=10, kospi_inst=20, kospi_individual=-30)
    upload = collect_manual_market_snapshot_uploads(tmp_path, write_latest=False)
    monkeypatch.setattr(uploads, "collect_manual_market_snapshot_uploads", lambda: upload)

    base = {
        "inputs": {"breadth": None, "flows": None},
        "components": {
            "breadth": {"score": None, "status": "missing", "source": "pykrx", "reason": ""},
            "flows": {"score": None, "status": "missing", "source": "pykrx", "reason": ""},
        },
        "warnings": ["breadth unavailable: missing", "flows unavailable: missing"],
        "source_status": {},
        "data_freshness": {},
    }
    result = data._apply_manual_snapshot_upload(base)

    assert result["components"]["breadth"]["source"] == "manual_market_snapshot_excel"
    assert result["components"]["flows"]["source"] == "manual_market_snapshot_excel"
    assert result["inputs"]["breadth"] == pytest.approx(56.2)
    assert result["source_status"]["market_data_flows"] == "ok:manual_file"
    assert result["as_of"] == "2026-05-12"


def test_snapshot_includes_manual_market_snapshot_and_manual_korea_assets(monkeypatch, tmp_path):
    import market.snapshot as snap

    manual_snapshot = {
        "status": "ok",
        "as_of": "2026-05-12",
        "selected_date": "20260512",
        "source": "manual_market_snapshot_excel",
        "freshness": "manual_file",
        "source_files": {
            "kospi": "20260512_코스피.xlsx",
            "kosdaq": "20260512_코스닥.xlsx",
            "flows_latest": "20260512_수급동향.xlsx",
        },
        "flow_window": {
            "days_requested": 5,
            "days_found": 5,
            "dates": ["20260508", "20260509", "20260510", "20260511", "20260512"],
            "source_files": [],
            "freshness": "manual_file_5d",
        },
        "markets": {
            "KOSPI": {
                "index_value": 2730.34,
                "change_pct": 1.2,
                "advancers": 600,
                "decliners": 400,
                "breadth_score": 60.0,
                "source_file": "20260512_코스피.xlsx",
                "as_of": "2026-05-12",
                "foreign_net_buy_5d": 10_000_000_000,
                "institution_net_buy_5d": 5_000_000_000,
                "individual_net_buy_5d": -15_000_000_000,
            },
            "KOSDAQ": {
                "index_value": 860.5,
                "change_pct": -0.4,
                "advancers": 300,
                "decliners": 300,
                "breadth_score": 50.0,
                "source_file": "20260512_코스닥.xlsx",
                "as_of": "2026-05-12",
                "foreign_net_buy_5d": 1_000_000_000,
                "institution_net_buy_5d": 2_000_000_000,
                "individual_net_buy_5d": -3_000_000_000,
            },
        },
        "warnings": [],
    }
    market_data = {
        "generated_at": "2026-05-12T17:00:00",
        "as_of": "2026-05-12",
        "inputs": {"kospi_trend": 60, "kosdaq_trend": 55, "breadth": 56.2, "flows": 75.0,
                   "fx": None, "rates": None, "theme_concentration": None},
        "components": {
            "kospi_trend": {"score": 60, "status": "ok", "source": "FinanceDataReader", "reason": ""},
            "kosdaq_trend": {"score": 55, "status": "ok", "source": "FinanceDataReader", "reason": ""},
            "breadth": {"score": 56.2, "source": "manual_market_snapshot_excel", "status": "ok:manual", "reason": "", "latest": {"as_of": "2026-05-12", "advance_ratio": 56.2}},
            "flows": {"score": 75.0, "source": "manual_market_snapshot_excel", "status": "ok:manual", "reason": "", "latest": {"as_of": "2026-05-12", "foreign_institution_net_buy": 18_000_000_000, "window_days": 5}},
            "fx": {"score": None, "status": "missing", "source": "FinanceDataReader", "reason": ""},
            "rates": {"score": None, "status": "missing", "source": "BOK", "reason": ""},
            "theme_concentration": {"score": None, "status": "missing", "source": "local_files", "reason": ""},
        },
        "warnings": [],
        "source_status": {
            "fdr": "ok",
            "pykrx": "missing",
            "flows": "ok:manual",
            "fx": "missing",
            "rates": "missing",
            "market_data_cache": "missing",
            "manual_market_snapshot": "ok",
            "manual_market_snapshot_as_of": "2026-05-12",
            "manual_flow_days_found": 5,
            "manual_flow_dates": ["20260508", "20260509", "20260510", "20260511", "20260512"],
        },
        "cache": {"used": False, "status": "missing", "generated_at": "", "trading_date": "", "age_hours": None},
        "data_freshness": {"market_components_live": False, "uses_stale_market_data": False, "freshness_note": "manual_market_snapshot_excel"},
        "manual_market_snapshot": manual_snapshot,
    }
    monkeypatch.setattr(snap, "_collect_market_data_inputs", lambda lookback_days=60: market_data, raising=False)
    monkeypatch.setattr(snap, "collect_macro_asset_snapshots", lambda: {
        "global_assets": {},
        "korea_assets": {
            "kospi": {"value": None, "as_of": "", "freshness": "missing"},
            "kosdaq": {"value": None, "as_of": "", "freshness": "missing"},
        },
        "source_status": {},
        "warnings": [],
        "cache": {},
    })

    result = snap.build_market_snapshot(
        candidate_registry_path=tmp_path / "c.csv",
        portfolio_positions_path=tmp_path / "p.csv",
        radar_path=tmp_path / "r",
    )

    assert result["manual_market_snapshot"]["selected_date"] == "20260512"
    assert result["source_status"]["manual_market_snapshot"] == "ok"
    assert result["source_status"]["manual_flow_days_found"] == 5
    assert result["korea_market"]["kospi"]["source"] == "manual_market_snapshot_excel"
    assert result["korea_market"]["kospi"]["value"] == pytest.approx(2730.34)
    assert result["inputs"]["flows"] == pytest.approx(75.0)
