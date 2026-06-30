import sqlite3
import json
import logging
from datetime import datetime
import pandas as pd
import config
from . import schema

logger = logging.getLogger(__name__)

def save_all(data: dict) -> None:
    if not data or not data.get("info"):
        return
        
    code = data["info"].get("code")
    if not code:
        return
        
    now_str = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    
    conn = sqlite3.connect(config.DB_PATH)
    try:
        schema.initialize_db(conn)
        cursor = conn.cursor()
        
        # 1. stocks
        try:
            info = data["info"]
            cursor.execute("""
                INSERT OR REPLACE INTO stocks (code, name, market, sector, industry, listing_date, market_cap, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """, (code, info.get("name"), info.get("market"), info.get("sector"), info.get("industry"), 
                  info.get("listing_date"), info.get("market_cap"), now_str))
        except Exception as e:
            logger.warning(f"DB save error [stocks] for {code}: {e}")
            
        # 2. prices
        try:
            price_df = data.get("price")
            if isinstance(price_df, pd.DataFrame) and not price_df.empty:
                if 'date' not in price_df.columns:
                    price_df = price_df.reset_index()
                
                col_map = {
                    "날짜": "date", "시가": "open", "고가": "high", "저가": "low", "종가": "close", "거래량": "volume",
                    "Open": "open", "High": "high", "Low": "low", "Close": "close", "Volume": "volume"
                }
                price_df = price_df.rename(columns=col_map)
                
                if 'date' in price_df.columns and pd.api.types.is_datetime64_any_dtype(price_df['date']):
                    price_df['date'] = price_df['date'].dt.strftime('%Y-%m-%d')
                    
                records = []
                for _, row in price_df.iterrows():
                    records.append((
                        code, str(row.get('date', '')), row.get('open'), row.get('high'), row.get('low'),
                        row.get('close'), row.get('volume'), row.get('MA20'), row.get('MA60'),
                        row.get('MA120'), row.get('MA200')
                    ))
                    
                cursor.executemany("""
                    INSERT OR REPLACE INTO prices (code, date, open, high, low, close, volume, ma20, ma60, ma120, ma200)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, records)
        except Exception as e:
            logger.warning(f"DB save error [prices] for {code}: {e}")
            
        # 3. financials — get_dart_financials의 processed quarterly 데이터를 저장
        # FACTSHEET-QUALITY-001: period_type / period_warning 같은 메타 필드도 저장
        # (단, period_warning이 빈 문자열인 경우는 저장 생략하여 노이즈 최소화)
        try:
            dart_fin = data.get("financials", {})
            fin_records = []
            _META_KEYS_ALWAYS_SAVE = {"period_type", "data_quality", "calc_method"}
            for q in dart_fin.get("quarterly", []):
                year = q.get("year")
                q_label = q.get("quarter")  # "1Q" / "2Q" / "3Q" / "4Q"
                for metric, val in q.items():
                    if metric in ("year", "quarter"):
                        continue
                    if val is None:
                        continue
                    # 빈 문자열 메타 필드(period_warning="")는 저장 생략
                    if isinstance(val, str) and val == "" and metric not in _META_KEYS_ALWAYS_SAVE:
                        continue
                    fin_records.append((code, year, q_label, metric, str(val), None, None))
            if fin_records:
                cursor.executemany("""
                    INSERT OR REPLACE INTO financials (code, year, report_code, account_nm, thstrm_amount, frmtrm_amount, bfefrmtrm_amount)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                """, fin_records)
        except Exception as e:
            logger.warning(f"DB save error [financials] for {code}: {e}")

        # 4. valuations — TTM 지표 포함, market_cap은 정수(억원)로 저장
        try:
            val = data.get("valuation", {})
            dart_fin = data.get("financials", {})
            if val:
                cursor.execute("""
                    INSERT OR REPLACE INTO valuations
                        (code, per, pbr, ev_ebitda, dividend_yield, market_cap,
                         ttm_rev, ttm_op, ttm_ni, ttm_ocf, ttm_roe, debt_ratio, ttm_icr,
                         updated_at)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    code,
                    val.get("PER"), val.get("PBR"), val.get("EV_EBITDA"),
                    val.get("dividend_yield"),
                    val.get("market_cap_eok"),          # 정수 억원 (문자열 아님)
                    dart_fin.get("ttm_rev"),
                    dart_fin.get("ttm_op"),
                    dart_fin.get("ttm_ni"),
                    dart_fin.get("ttm_ocf"),
                    dart_fin.get("ttm_roe"),
                    dart_fin.get("debt_ratio"),
                    dart_fin.get("ttm_icr"),
                    now_str,
                ))
        except Exception as e:
            logger.warning(f"DB save error [valuations] for {code}: {e}")
            
        # 5. investor_trends
        try:
            inv_df = data.get("investor")
            if isinstance(inv_df, pd.DataFrame) and not inv_df.empty:
                if '날짜' in inv_df.columns:
                    inv_df = inv_df.rename(columns={'날짜': 'date'})
                elif 'date' not in inv_df.columns:
                    inv_df = inv_df.reset_index()
                    if 'index' in inv_df.columns: inv_df = inv_df.rename(columns={'index':'date'})
                    if '날짜' in inv_df.columns: inv_df = inv_df.rename(columns={'날짜':'date'})
                
                if 'date' in inv_df.columns and pd.api.types.is_datetime64_any_dtype(inv_df['date']):
                    inv_df['date'] = inv_df['date'].dt.strftime('%Y-%m-%d')
                    
                records = []
                for _, row in inv_df.iterrows():
                    records.append((
                        code, str(row.get('date', '')), row.get('외국인순매수'), row.get('기관순매수'), row.get('개인순매수')
                    ))
                cursor.executemany("""
                    INSERT OR REPLACE INTO investor_trends (code, date, foreign_net, institution_net, individual_net)
                    VALUES (?, ?, ?, ?, ?)
                """, records)
        except Exception as e:
            logger.warning(f"DB save error [investor_trends] for {code}: {e}")
            
        # 6. disclosures
        try:
            discs = data.get("disclosures", [])
            corp_code = ""
            disc_records = []
            for d in discs:
                cc = d.get('corp_code', '')
                if not corp_code and cc: corp_code = cc
                disc_records.append((cc, d.get('rcept_dt', ''), d.get('report_nm', ''), d.get('flr_nm', '')))
            if disc_records:
                cursor.executemany("""
                    INSERT OR REPLACE INTO disclosures (corp_code, rcept_dt, report_nm, flr_nm)
                    VALUES (?, ?, ?, ?)
                """, disc_records)
        except Exception as e:
            logger.warning(f"DB save error [disclosures] for {code}: {e}")
            
        # 7. news + ai_analysis
        try:
            news = data.get("news", [])
            ai_list = data.get("ai_summary", [])
            
            news_records = []
            for i, n in enumerate(news):
                ai_dict = ai_list[i] if i < len(ai_list) else {}
                news_records.append((
                    code, n.get('date', ''), n.get('title', ''), n.get('link', ''), n.get('summary', ''),
                    ai_dict.get('summary', ''), ai_dict.get('sentiment', '')
                ))
            if news_records:
                cursor.executemany("""
                    INSERT OR REPLACE INTO news (code, date, title, link, summary, ai_summary, sentiment)
                    VALUES (?, ?, ?, ?, ?, ?, ?)
                """, news_records)
                
            if ai_list:
                sentiments = [a.get('sentiment', 'neutral') for a in ai_list]
                pos = sentiments.count('positive')
                neg = sentiments.count('negative')
                overall = "positive" if pos > neg else ("negative" if neg > pos else "neutral")
                
                all_risks = []
                for a in ai_list:
                    all_risks.extend(a.get('risk_tags', []))
                risk_tags = json.dumps(list(set(all_risks)), ensure_ascii=False)
                
                summaries = " ".join([a.get('summary', '') for a in ai_list])
                
                cursor.execute("""
                    INSERT OR REPLACE INTO ai_analysis (code, overall_sentiment, risk_tags, summary, updated_at)
                    VALUES (?, ?, ?, ?, ?)
                """, (code, overall, risk_tags, summaries, now_str))
                
        except Exception as e:
            logger.warning(f"DB save error [news/ai] for {code}: {e}")
            
        conn.commit()
    except Exception as e:
        logger.error(f"DB save general error for {code}: {e}")
    finally:
        conn.close()
