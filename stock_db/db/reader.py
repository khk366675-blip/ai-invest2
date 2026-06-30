"""
stock_db/db/reader.py
---------------------
SQLite financials DB reader for Basic Factsheet generation.

Reads financial data from the new pivot format:
- account_nm: rev, op, ni, equity, debt, etc.
- thstrm_amount: current period value
- report_code: 1Q, 2Q, 3Q, 4Q
"""

import sqlite3
import logging
from pathlib import Path
from typing import Optional
import config

logger = logging.getLogger(__name__)


def _get_db_connection() -> Optional[sqlite3.Connection]:
    """Get database connection. Returns None if DB doesn't exist."""
    if not config.DB_PATH.exists():
        logger.warning(f"Database not found: {config.DB_PATH}")
        return None
    
    try:
        conn = sqlite3.connect(config.DB_PATH)
        conn.row_factory = sqlite3.Row  # Enable column access by name
        return conn
    except Exception as e:
        logger.error(f"Failed to connect to database: {e}")
        return None


def has_financial_data(code: str) -> bool:
    """
    Check if financial data exists for the given stock code.
    
    Args:
        code: 6-digit stock code (e.g., "088130")
        
    Returns:
        True if data exists, False otherwise
    """
    conn = _get_db_connection()
    if not conn:
        return False
    
    try:
        cursor = conn.cursor()
        cursor.execute("""
            SELECT COUNT(*) as count
            FROM financials
            WHERE code = ?
        """, (code,))
        
        result = cursor.fetchone()
        return result['count'] > 0 if result else False
    except Exception as e:
        logger.warning(f"Error checking financial data for {code}: {e}")
        return False
    finally:
        conn.close()


def read_quarterly_financials(code: str, num_quarters: int = 8) -> list[dict]:
    """
    Read quarterly financial data from SQLite DB (new pivot format).
    
    Args:
        code: 6-digit stock code
        num_quarters: Number of recent quarters to return (default: 8)
        
    Returns:
        List of quarterly data dicts, sorted from oldest to newest.
        Each dict contains: year, quarter, rev, op, ni, ocf, equity, debt, etc.
        Returns empty list if no data found.
    """
    conn = _get_db_connection()
    if not conn:
        return []
    
    try:
        cursor = conn.cursor()
        
        # Get distinct year/report_code combinations
        cursor.execute("""
            SELECT DISTINCT year, report_code
            FROM financials
            WHERE code = ?
            ORDER BY year DESC, 
                     CASE report_code 
                         WHEN '4Q' THEN 4 
                         WHEN '3Q' THEN 3 
                         WHEN '2Q' THEN 2 
                         WHEN '1Q' THEN 1 
                         ELSE 0 
                     END DESC
            LIMIT ?
        """, (code, num_quarters))
        
        periods = cursor.fetchall()
        
        if not periods:
            logger.debug(f"No financial data found for {code}")
            return []
        
        # Reverse to get oldest to newest
        periods = list(reversed(periods))
        
        # For each period, collect all metrics
        quarterly_data = []
        
        for period in periods:
            year = period['year']
            report_code = period['report_code']
            
            # Get all metrics for this period
            cursor.execute("""
                SELECT account_nm, thstrm_amount
                FROM financials
                WHERE code = ? AND year = ? AND report_code = ?
            """, (code, year, report_code))
            
            metrics = cursor.fetchall()
            
            # Build quarter dict
            quarter_dict = {
                'year': year,
                'quarter': report_code,
            }
            
            # Parse metrics
            for metric in metrics:
                account_nm = metric['account_nm']
                value_str = metric['thstrm_amount']
                
                # Skip metadata fields
                if account_nm in ['calc_method', 'data_quality']:
                    quarter_dict[account_nm] = value_str
                    continue
                
                # Convert numeric fields
                try:
                    value = float(value_str) if value_str else None
                    quarter_dict[account_nm] = value
                except (ValueError, TypeError):
                    quarter_dict[account_nm] = None
            
            quarterly_data.append(quarter_dict)
        
        logger.debug(f"Read {len(quarterly_data)} quarters for {code}")
        return quarterly_data
        
    except Exception as e:
        logger.error(f"Error reading quarterly financials for {code}: {e}", exc_info=True)
        return []
    finally:
        conn.close()


def read_latest_metrics(code: str) -> dict:
    """
    Read latest financial metrics for ROE, operating margin, debt ratio calculation.
    
    Args:
        code: 6-digit stock code
        
    Returns:
        Dict with keys:
        - ttm_rev: TTM revenue (sum of last 4 quarters)
        - ttm_op: TTM operating income
        - ttm_ni: TTM net income
        - ttm_roe: TTM ROE (ttm_ni / latest_equity)
        - op_margin: Operating margin (ttm_op / ttm_rev * 100)
        - debt_ratio: Debt ratio (latest_debt / latest_equity * 100)
        - latest_equity: Latest equity
        - latest_debt: Latest debt
        
        Returns empty dict if insufficient data.
    """
    quarterly = read_quarterly_financials(code, num_quarters=4)
    
    if len(quarterly) < 4:
        logger.debug(f"Insufficient quarters for TTM calculation: {code} (found {len(quarterly)})")
        return {}
    
    try:
        # Calculate TTM (last 4 quarters)
        ttm_rev = sum(q.get('rev', 0) or 0 for q in quarterly)
        ttm_op = sum(q.get('op', 0) or 0 for q in quarterly)
        ttm_ni = sum(q.get('ni', 0) or 0 for q in quarterly)
        
        # Get latest balance sheet items (from most recent quarter)
        latest = quarterly[-1]
        latest_equity = latest.get('equity')
        latest_debt = latest.get('debt')
        
        # Calculate ratios
        result = {
            'ttm_rev': ttm_rev if ttm_rev > 0 else None,
            'ttm_op': ttm_op if ttm_op != 0 else None,
            'ttm_ni': ttm_ni if ttm_ni != 0 else None,
            'latest_equity': latest_equity,
            'latest_debt': latest_debt,
        }
        
        # ROE = TTM NI / Latest Equity
        if ttm_ni and latest_equity and latest_equity > 0:
            result['ttm_roe'] = (ttm_ni / latest_equity) * 100  # Already in percentage
        else:
            result['ttm_roe'] = None
        
        # Operating Margin = TTM OP / TTM Rev * 100
        if ttm_op is not None and ttm_rev and ttm_rev > 0:
            result['op_margin'] = (ttm_op / ttm_rev) * 100
        else:
            result['op_margin'] = None
        
        # Debt Ratio = Latest Debt / Latest Equity * 100
        if latest_debt and latest_equity and latest_equity > 0:
            result['debt_ratio'] = (latest_debt / latest_equity) * 100
        else:
            result['debt_ratio'] = None
        
        logger.debug(f"Calculated metrics for {code}: ROE={result.get('ttm_roe')}, OP_margin={result.get('op_margin')}, Debt_ratio={result.get('debt_ratio')}")
        return result
        
    except Exception as e:
        logger.error(f"Error calculating metrics for {code}: {e}", exc_info=True)
        return {}


def get_quarterly_summary(code: str, num_quarters: int = 8) -> Optional[str]:
    """
    Generate markdown table of quarterly financials for factsheet.
    
    Args:
        code: 6-digit stock code
        num_quarters: Number of quarters to include
        
    Returns:
        Markdown table string, or None if no data
    """
    quarterly = read_quarterly_financials(code, num_quarters)
    
    if not quarterly:
        return None
    
    # Build markdown table
    lines = []
    lines.append("| 기간 | 매출액 | 영업이익 | 당기순이익 | 영업이익률 |")
    lines.append("|---|---|---|---|---|")
    
    for q in quarterly:
        year = q.get('year', '?')
        quarter = q.get('quarter', '?')
        rev = q.get('rev')
        op = q.get('op')
        ni = q.get('ni')
        
        # Format values
        rev_str = f"{rev:,.0f}" if rev else "-"
        op_str = f"{op:,.0f}" if op else "-"
        ni_str = f"{ni:,.0f}" if ni else "-"
        
        # Calculate operating margin
        if op is not None and rev and rev > 0:
            op_margin = (op / rev) * 100
            margin_str = f"{op_margin:.1f}%"
        else:
            margin_str = "-"
        
        lines.append(f"| {year} {quarter} | {rev_str} | {op_str} | {ni_str} | {margin_str} |")
    
    return "\n".join(lines)
