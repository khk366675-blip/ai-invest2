import pandas as pd
from pathlib import Path
import logging

logger = logging.getLogger(__name__)

def read_candidates(radar_path: Path) -> list[str]:
    """
    RADAR_PATH 폴더 내의 오늘의후보_*.csv 파일들을 모두 읽어
    중복을 제거한 종목명 리스트를 반환합니다.
    """
    csv_files = list(radar_path.glob("오늘의후보_*.csv"))
    if not csv_files:
        raise FileNotFoundError(f"'{radar_path}' 경로에 '오늘의후보_*.csv' 파일이 없습니다.")
    
    all_stocks = set()
    for f in csv_files:
        try:
            df = pd.read_csv(f, dtype={'종목코드': str})
            if '종목명' in df.columns:
                stocks = df['종목명'].dropna().tolist()
                all_stocks.update(stocks)
        except Exception as e:
            logger.warning(f"[reader] WARNING: {f.name} 파일 읽기 실패 - {e}")
            
    return sorted(list(all_stocks))
