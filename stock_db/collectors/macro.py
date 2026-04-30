import yfinance as yf
import requests
import pandas as pd
from datetime import datetime
import config
from ..cache.manager import get_cache, set_cache

def get_exchange_rate() -> dict:
    cache_key = "macro_exchange_rate"
    cached = get_cache(cache_key, "macro")
    if cached is not None:
        return cached
        
    try:
        ticker = yf.Ticker("KRW=X")
        hist = ticker.history(period="1d")
        if not hist.empty:
            res = {
                "rate": float(hist['Close'].iloc[-1]),
                "date": hist.index[-1].strftime("%Y-%m-%d")
            }
            set_cache(cache_key, res)
            return res
    except:
        pass
    return {}

def get_global_indices() -> dict:
    cache_key = "macro_global_indices"
    cached = get_cache(cache_key, "macro")
    if cached is not None:
        return cached
        
    symbols = {
        "코스피": "^KS11",
        "나스닥": "^IXIC",
        "S&P500": "^GSPC"
    }
    
    res = {}
    for name, sym in symbols.items():
        try:
            ticker = yf.Ticker(sym)
            hist = ticker.history(period="2d")
            if len(hist) >= 2:
                prev = float(hist['Close'].iloc[-2])
                curr = float(hist['Close'].iloc[-1])
                change_pct = (curr - prev) / prev * 100
                res[name] = {
                    "price": curr,
                    "change_pct": change_pct
                }
        except:
            pass
            
    set_cache(cache_key, res)
    return res

def get_bok_indicator(stat_code: str, item_code: str) -> pd.DataFrame:
    cache_key = f"bok_{stat_code}_{item_code}"
    cached = get_cache(cache_key, "macro")
    if cached is not None and isinstance(cached, pd.DataFrame):
        return cached
        
    if not config.BOK_API_KEY:
        return pd.DataFrame()
        
    try:
        url = f"https://ecos.bok.or.kr/api/StatisticSearch/{config.BOK_API_KEY}/json/kr/1/100/{stat_code}/M/202001/202512/{item_code}"
        resp = requests.get(url, timeout=5)
        data = resp.json()
        
        rows = data.get("StatisticSearch", {}).get("row", [])
        if not rows:
            return pd.DataFrame()
            
        df = pd.DataFrame(rows)
        set_cache(cache_key, df)
        return df
    except:
        return pd.DataFrame()
