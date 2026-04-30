import FinanceDataReader as fdr
import yfinance as yf
from datetime import datetime, timedelta
import pandas as pd
import logging
import contextlib
import io
import config
from ..cache.manager import get_cache, set_cache

logger = logging.getLogger(__name__)

try:
    from pykrx import stock as pykrx_stock
    _PYKRX_AVAILABLE = True
except Exception:
    _PYKRX_AVAILABLE = False


def get_price_data(code: str) -> pd.DataFrame:
    cache_key = f"price_{code}"
    cached = get_cache(cache_key, "price")
    if cached is not None and isinstance(cached, pd.DataFrame):
        return cached

    end = datetime.now()
    start = end - timedelta(days=365 * config.PRICE_YEARS)

    try:
        df = fdr.DataReader(code, start.strftime('%Y-%m-%d'), end.strftime('%Y-%m-%d'))
        if df is None or df.empty:
            return pd.DataFrame()

        close_col = 'Close' if 'Close' in df.columns else '종가'
        df['MA20'] = df[close_col].rolling(window=20).mean()
        df['MA60'] = df[close_col].rolling(window=60).mean()
        df['MA120'] = df[close_col].rolling(window=120).mean()
        df['MA200'] = df[close_col].rolling(window=200).mean()

        df = df.reset_index()
        set_cache(cache_key, df)
        return df
    except Exception as e:
        logger.warning(f"Price data fetch failed for {code}: {e}")
        return pd.DataFrame()


def get_investor_trend(code: str) -> pd.DataFrame:
    if not _PYKRX_AVAILABLE:
        return pd.DataFrame()

    cache_key = f"investor_{code}"
    cached = get_cache(cache_key, "price")
    if cached is not None and isinstance(cached, pd.DataFrame):
        return cached

    end = datetime.now()
    start = end - timedelta(days=config.INVESTOR_DAYS)

    try:
        with contextlib.redirect_stdout(io.StringIO()):
            df = pykrx_stock.get_market_trading_value_by_date(
                start.strftime("%Y%m%d"), end.strftime("%Y%m%d"), code)
        if df is None or df.empty:
            return pd.DataFrame()

        df = df.reset_index()
        set_cache(cache_key, df)
        return df
    except Exception:
        return pd.DataFrame()


def get_pykrx_fundamentals(code: str) -> dict:
    """pykrx(KRX 공식)로 PER, PBR, EPS, BPS, DIV 수집. yfinance는 폴백."""
    cache_key = f"pykrx_fund_v2_{code}"
    cached = get_cache(cache_key, "valuation")
    if cached is not None:
        return cached

    if _PYKRX_AVAILABLE:
        for days_back in range(0, 5):
            target = (datetime.now() - timedelta(days=days_back)).strftime("%Y%m%d")
            try:
                with contextlib.redirect_stdout(io.StringIO()):
                    df = pykrx_stock.get_market_fundamental_by_date(target, target, code)
                if df is not None and not df.empty:
                    row = df.iloc[-1]
                    result = {
                        "PER": float(row.get("PER", 0)) or None,
                        "PBR": float(row.get("PBR", 0)) or None,
                        "EPS": float(row.get("EPS", 0)) or None,
                        "BPS": float(row.get("BPS", 0)) or None,
                        "DIV": float(row.get("DIV", 0)) or 0.0,  # 이미 % 단위
                        "DPS": float(row.get("DPS", 0)) or None,
                    }
                    set_cache(cache_key, result)
                    return result
            except Exception as e:
                logger.debug(f"pykrx fundamentals failed for {code} (days_back={days_back}): {e}")

    # pykrx 실패 시 yfinance 폴백
    def _safe(val) -> float | None:
        try:
            f = float(val)
            return f if f > 0 else None
        except Exception:
            return None

    for suffix in ['.KS', '.KQ']:
        try:
            info = yf.Ticker(f"{code}{suffix}").info
            if not info or not (info.get('regularMarketPrice') or info.get('currentPrice')):
                continue
            div_yield = info.get('dividendYield')
            result = {
                "PER": _safe(info.get('trailingPE')),
                "PBR": _safe(info.get('priceToBook')),
                "EPS": _safe(info.get('trailingEps')),
                "BPS": None,
                "DIV": round(float(div_yield) * 100, 2) if div_yield else 0.0,
                "DPS": None,
            }
            set_cache(cache_key, result)
            return result
        except Exception as e:
            logger.debug(f"yfinance fundamentals fallback failed for {code}{suffix}: {e}")

    return {}


def get_short_selling(code: str) -> pd.DataFrame:
    if not _PYKRX_AVAILABLE:
        return pd.DataFrame()

    cache_key = f"short_{code}"
    cached = get_cache(cache_key, "price")
    if cached is not None and isinstance(cached, pd.DataFrame):
        return cached

    end = datetime.now()
    start = end - timedelta(days=config.SHORT_DAYS)

    try:
        with contextlib.redirect_stdout(io.StringIO()):
            df = pykrx_stock.get_shorting_balance_by_date(
                start.strftime("%Y%m%d"), end.strftime("%Y%m%d"), code)
        if df is None or df.empty:
            return pd.DataFrame()

        df = df.reset_index()
        set_cache(cache_key, df)
        return df
    except Exception:
        return pd.DataFrame()
