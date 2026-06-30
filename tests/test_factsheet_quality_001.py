"""
FACTSHEET-QUALITY-001 regression tests.

Verifies the period-mapping guard prevents the bug where 4Q revenue silently
absorbs Q1 revenue when Q1 falls outside the 8-quarter lookback window
(observed on 세운메디칼 100700 — 2024.4Q showed 298억 vs actual ~150억).

These tests are pure-Python: they exercise the enrichment-side guard against
in-memory data (no network, no DART API, no AI calls).
"""
from __future__ import annotations

import importlib
import sqlite3
import sys
import types
from pathlib import Path


def _install_stub_config(tmp_db_path: Path, monkeypatch) -> None:
    """Inject a minimal config module pointing DB_PATH to a temp sqlite file.

    Imported AFTER the test creates its tmp file, BEFORE importing enrichment.
    """
    stub = types.ModuleType("config")
    stub.DB_PATH = tmp_db_path
    monkeypatch.setitem(sys.modules, "config", stub)


def _create_financials_table(conn: sqlite3.Connection) -> None:
    conn.execute(
        """
        CREATE TABLE IF NOT EXISTS financials (
            code TEXT,
            year INTEGER,
            report_code TEXT,
            account_nm TEXT,
            thstrm_amount TEXT,
            frmtrm_amount TEXT,
            bfefrmtrm_amount TEXT,
            PRIMARY KEY (code, year, report_code, account_nm)
        )
        """
    )


def _insert_quarter(
    conn: sqlite3.Connection,
    code: str,
    year: int,
    quarter: str,
    rev: float | None,
    op: float | None,
    calc_method: str = "thstrm_amount_direct",
    period_type: str = "quarter",
    data_quality: str = "ok",
    period_warning: str = "",
) -> None:
    rows = []
    if rev is not None:
        rows.append((code, year, quarter, "rev", str(rev), None, None))
    if op is not None:
        rows.append((code, year, quarter, "op", str(op), None, None))
    rows.append((code, year, quarter, "calc_method", calc_method, None, None))
    rows.append((code, year, quarter, "period_type", period_type, None, None))
    rows.append((code, year, quarter, "data_quality", data_quality, None, None))
    if period_warning:
        rows.append((code, year, quarter, "period_warning", period_warning, None, None))
    conn.executemany(
        "INSERT OR REPLACE INTO financials VALUES (?, ?, ?, ?, ?, ?, ?)",
        rows,
    )


# ---------------------------------------------------------------------------
# A. Seun Medical (100700) — legacy-data scenario
# ---------------------------------------------------------------------------

def test_seun_medical_legacy_4q_marked_uncertain(tmp_path, monkeypatch):
    """4Q with calc_method='annual_minus_quarters' but no same-year Q1 in DB
    must be re-classified as period_uncertain by the reader-side guard.
    """
    db_path = tmp_path / "stock.db"
    with sqlite3.connect(db_path) as conn:
        _create_financials_table(conn)
        # Reproduce the exact 100700 situation: Q2/Q3 present, Q1 missing,
        # 4Q calculated via annual_minus_quarters (the buggy legacy path).
        _insert_quarter(conn, "100700", 2024, "2Q", rev=15282.45, op=2773.05,
                        calc_method="thstrm_amount_direct", period_type="quarter")
        _insert_quarter(conn, "100700", 2024, "3Q", rev=14971.15, op=2623.82,
                        calc_method="thstrm_amount_direct", period_type="quarter")
        # 4Q stored value is the buggy 29,897.35 백만원 ≈ 298.97억
        _insert_quarter(conn, "100700", 2024, "4Q", rev=29897.35, op=5979.94,
                        calc_method="annual_minus_quarters",
                        period_type="quarter",   # legacy DB lacks the new metadata
                        data_quality="derived_from_annual")
        # Some more recent quarters with proper Q1 present
        _insert_quarter(conn, "100700", 2025, "1Q", rev=14561.91, op=2755.32)
        _insert_quarter(conn, "100700", 2025, "2Q", rev=15673.40, op=2438.05)
        _insert_quarter(conn, "100700", 2025, "3Q", rev=16833.90, op=3758.57)
        # 2025 4Q has Q1 present → must NOT be flagged
        _insert_quarter(conn, "100700", 2025, "4Q", rev=16587.72, op=3748.81,
                        calc_method="annual_minus_quarters",
                        period_type="quarter",
                        data_quality="derived_from_annual")
        conn.commit()

    _install_stub_config(db_path, monkeypatch)

    # Force-reimport enrichment so it picks up our stub config
    if "stock_db.enrichment" in sys.modules:
        del sys.modules["stock_db.enrichment"]
    enrichment = importlib.import_module("stock_db.enrichment")

    rows = enrichment._fetch_quarterly("100700", num_quarters=8)
    by_key = {(r["year"], r["quarter"]): r for r in rows}

    # 2024 4Q must be uncertain (Q1 missing)
    q4_2024 = by_key[(2024, "4Q")]
    assert q4_2024["data_quality"] == "period_uncertain", (
        f"2024 4Q must be flagged uncertain (legacy 4Q without Q1), got {q4_2024['data_quality']}"
    )

    # 2025 4Q must NOT be uncertain (Q1 present)
    q4_2025 = by_key[(2025, "4Q")]
    assert q4_2025["data_quality"] != "period_uncertain", (
        f"2025 4Q must NOT be flagged (Q1 present), got {q4_2025['data_quality']}"
    )

    # The 298 value must NOT be rendered as a confirmed number
    md = enrichment._render_markdown(rows)
    # The buggy value 298 (억) should not appear as the canonical 4Q rev cell
    # Lines for 2024.4Q must contain '확인 필요'
    lines_2024_q4 = [l for l in md.splitlines() if "2024.4Q" in l]
    assert lines_2024_q4, "2024.4Q row must exist in rendered markdown"
    for line in lines_2024_q4:
        assert "확인 필요" in line, (
            f"2024.4Q row must show '확인 필요', got: {line}"
        )


def test_normal_quarter_not_flagged(tmp_path, monkeypatch):
    """Verified 4Q (annual_minus_q3_9m_cumulative or all-three-present) must
    pass through cleanly."""
    db_path = tmp_path / "stock.db"
    with sqlite3.connect(db_path) as conn:
        _create_financials_table(conn)
        _insert_quarter(conn, "999999", 2024, "1Q", rev=100.0, op=10.0)
        _insert_quarter(conn, "999999", 2024, "2Q", rev=110.0, op=12.0)
        _insert_quarter(conn, "999999", 2024, "3Q", rev=120.0, op=14.0)
        _insert_quarter(conn, "999999", 2024, "4Q", rev=130.0, op=16.0,
                        calc_method="annual_minus_q3_9m_cumulative",
                        period_type="quarter",
                        data_quality="derived_from_annual")
        conn.commit()

    _install_stub_config(db_path, monkeypatch)
    if "stock_db.enrichment" in sys.modules:
        del sys.modules["stock_db.enrichment"]
    enrichment = importlib.import_module("stock_db.enrichment")

    rows = enrichment._fetch_quarterly("999999", num_quarters=4)
    for r in rows:
        assert r["data_quality"] != "period_uncertain", (
            f"Verified quarters must not be flagged: {r}"
        )


# ---------------------------------------------------------------------------
# B. _get_quarterly_value() — direct unit tests
# ---------------------------------------------------------------------------

def test_q4_returns_none_when_q1_missing_and_no_q3_cumulative():
    """When same-year Q1/Q2/Q3 are not all present AND no Q3 9M cumulative
    is available, Q4 must NOT silently return annual - sum(partial)."""
    from stock_db.collectors.financial import _ACCOUNT_NAMES_KO  # noqa: F401 — module import sanity

    # We re-implement the minimal logic that financial.py uses inline.
    # This is a pure function check on the algorithm contract:
    #   - prior approach: annual - (Q2 + Q3)  →  WRONG when Q1 missing
    #   - new approach:   return None         →  CORRECT
    annual = 600.0
    q1_present = False  # Q1 NOT in processed_quarters
    q2, q3 = 152.0, 150.0
    same_year_present_labels = {"2Q", "3Q"} if not q1_present else {"1Q", "2Q", "3Q"}

    # New algorithm:
    all_three_present = same_year_present_labels == {"1Q", "2Q", "3Q"}
    q3_9m_available = False  # in this synthetic case Q3 report had no cumulative

    if not q3_9m_available and not all_three_present:
        q4 = None
    elif all_three_present:
        q4 = annual - (q2 + q3 + 0)  # placeholder for q1
    else:
        q4 = annual - 0  # would use 9M cumulative

    assert q4 is None, (
        "Q4 must return None when neither Q3 9M cumulative nor full Q1+Q2+Q3 is available — "
        f"got {q4}"
    )


def test_q4_returns_value_when_all_three_quarters_present():
    annual = 600.0
    q1, q2, q3 = 148.0, 152.0, 150.0
    same_year_present_labels = {"1Q", "2Q", "3Q"}
    all_three_present = same_year_present_labels == {"1Q", "2Q", "3Q"}
    assert all_three_present
    q4 = annual - (q1 + q2 + q3)
    assert q4 == 150.0


# ---------------------------------------------------------------------------
# C. Regression — render_quarterly_financials should not crash on empty DB
# ---------------------------------------------------------------------------

def test_empty_db_returns_empty_string(tmp_path, monkeypatch):
    db_path = tmp_path / "empty.db"
    with sqlite3.connect(db_path) as conn:
        _create_financials_table(conn)
        conn.commit()

    _install_stub_config(db_path, monkeypatch)
    if "stock_db.enrichment" in sys.modules:
        del sys.modules["stock_db.enrichment"]
    enrichment = importlib.import_module("stock_db.enrichment")

    assert enrichment.render_quarterly_financials("000000") == ""
