import sqlite3

def initialize_db(conn: sqlite3.Connection) -> None:
    cursor = conn.cursor()
    
    queries = [
        """
        CREATE TABLE IF NOT EXISTS stocks (
            code TEXT PRIMARY KEY,
            name TEXT,
            market TEXT,
            sector TEXT,
            industry TEXT,
            listing_date TEXT,
            market_cap INTEGER,
            updated_at TEXT
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS prices (
            code TEXT,
            date TEXT,
            open INTEGER,
            high INTEGER,
            low INTEGER,
            close INTEGER,
            volume INTEGER,
            ma20 REAL,
            ma60 REAL,
            ma120 REAL,
            ma200 REAL,
            PRIMARY KEY (code, date)
        )
        """,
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
        """,
        """
        CREATE TABLE IF NOT EXISTS valuations (
            code TEXT PRIMARY KEY,
            per REAL,
            pbr REAL,
            psr REAL,
            ev_ebitda REAL,
            dividend_yield REAL,
            market_cap INTEGER,
            ev INTEGER,
            updated_at TEXT
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS investor_trends (
            code TEXT,
            date TEXT,
            foreign_net INTEGER,
            institution_net INTEGER,
            individual_net INTEGER,
            PRIMARY KEY (code, date)
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS disclosures (
            corp_code TEXT,
            rcept_dt TEXT,
            report_nm TEXT,
            flr_nm TEXT,
            PRIMARY KEY (corp_code, rcept_dt, report_nm)
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS news (
            code TEXT,
            date TEXT,
            title TEXT,
            link TEXT,
            summary TEXT,
            ai_summary TEXT,
            sentiment TEXT,
            PRIMARY KEY (code, link)
        )
        """,
        """
        CREATE TABLE IF NOT EXISTS ai_analysis (
            code TEXT PRIMARY KEY,
            overall_sentiment TEXT,
            risk_tags TEXT,
            summary TEXT,
            updated_at TEXT
        )
        """
    ]
    
    for q in queries:
        cursor.execute(q)

    # 기존 DB에 TTM 컬럼이 없을 경우를 위한 마이그레이션
    ttm_cols = [
        "ttm_rev REAL", "ttm_op REAL", "ttm_ni REAL", "ttm_ocf REAL",
        "ttm_roe REAL", "debt_ratio REAL", "ttm_icr REAL",
    ]
    for col_def in ttm_cols:
        try:
            cursor.execute(f"ALTER TABLE valuations ADD COLUMN {col_def}")
        except Exception:
            pass  # 이미 존재하는 컬럼

    conn.commit()
