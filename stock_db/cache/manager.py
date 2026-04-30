import json
import hashlib
import time
from pathlib import Path
import pandas as pd
import logging
import config

logger = logging.getLogger(__name__)

def _get_cache_path(key: str) -> Path:
    hashed = hashlib.md5(key.encode("utf-8")).hexdigest()
    return config.CACHE_DIR / f"{hashed}.json"

def get_cache(key: str, ttl_type: str):
    path = _get_cache_path(key)
    if not path.exists():
        return None
        
    try:
        with open(path, "r", encoding="utf-8") as f:
            cache_data = json.load(f)
            
        ts = cache_data.get("ts", 0)
        data = cache_data.get("data")
        
        ttl = config.TTL.get(ttl_type, 3600)
        if time.time() - ts > ttl:
            return None
            
        # DataFrame 복원 (list of dict -> pd.DataFrame)
        if isinstance(data, dict) and data.get("__type") == "DataFrame":
            return pd.DataFrame(data.get("records", []))
            
        return data
    except Exception as e:
        logger.debug(f"Cache read error for {key}: {e}")
        return None

def set_cache(key: str, data):
    path = _get_cache_path(key)
    
    # DataFrame 처리
    if isinstance(data, pd.DataFrame):
        cache_value = {
            "__type": "DataFrame",
            "records": data.to_dict(orient="records")
        }
    else:
        cache_value = data
        
    cache_data = {
        "ts": time.time(),
        "data": cache_value
    }
    
    try:
        with open(path, "w", encoding="utf-8") as f:
            json.dump(cache_data, f, ensure_ascii=False, default=str)
    except Exception as e:
        logger.warning(f"Cache write error for {key}: {e}")
