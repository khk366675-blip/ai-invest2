from concurrent.futures import ThreadPoolExecutor, as_completed
import config
from .collectors import stock_info, market, financial, valuation, text_data
from .ai.summarizer import summarize_texts_batch
from .db.storage import save_all
import logging
import pandas as pd

logger = logging.getLogger(__name__)

def build_one(stock_name: str) -> dict | None:
    try:
        info = stock_info.get_stock_code(stock_name)
        code = info['code']
        corp_code = financial.get_corp_code(stock_name)
        
        results = {
            "info": info,
            "price": None,
            "investor": None,
            "financials": {},
            "market_data": {},
            "pykrx_fund": {},
            "valuation": {},
            "disclosures": [],
            "news": [],
            "ai_summary": []
        }

        with ThreadPoolExecutor(max_workers=config.COLLECTOR_WORKERS) as executor:
            futures = {
                executor.submit(market.get_price_data, code): "price",
                executor.submit(market.get_investor_trend, code): "investor",
                executor.submit(market.get_pykrx_fundamentals, code): "pykrx_fund",
                executor.submit(financial.get_market_data, code): "market_data",
                executor.submit(text_data.get_news, stock_name): "news"
            }
            if corp_code:
                futures[executor.submit(financial.get_dart_financials, corp_code)] = "financials"
                futures[executor.submit(text_data.get_disclosures, corp_code)] = "disclosures"
                
            for future in as_completed(futures):
                key = futures[future]
                try:
                    res = future.result()
                    results[key] = res
                except Exception as e:
                    logger.warning(f"Error fetching {key} for {stock_name}: {e}")
                    
        curr_price = 0
        price_df = results["price"]
        if isinstance(price_df, pd.DataFrame) and not price_df.empty:
            for _col in ['close', '종가', 'Close']:
                if _col in price_df.columns:
                    curr_price = float(price_df[_col].iloc[-1])
                    break
                
        results["valuation"] = valuation.calc_valuation(
            curr_price,
            results.get("market_data", {}), # ✅ 새로 만든 완벽한 데이터 전달!
            results.get("financials", {}),
            info.get("shares", 0)
        )
        # 주가 현황 데이터 보강 (market_data에서 가져옴)
        m_data = results.get("market_data") or {} 
        
        results["price_status"] = {
            "현재가": f"{int(m_data.get('현재가', 0)):,}원" if m_data.get('현재가') else "---",
            "52주 고가": f"{int(m_data.get('52주_고가', 0)):,}원" if m_data.get('52주_고가') else "---",
            "52주 저가": f"{int(m_data.get('52주_저가', 0)):,}원" if m_data.get('52주_저가') else "---"
        }
        texts = []
        # [수정] 내용이 있는 공시와 뉴스를 AI 요약에 포함
        # 가장 최신 사업보고서/분기보고서의 '사업의 내용'을 찾아 AI에게 전달
        for d in results["disclosures"]:
            content = d.get('content')
            if content:
                # content가 이미 "II. 사업의 내용..."으로 시작하므로, report_nm을 추가해서 AI에게 맥락을 제공
                texts.append(f"'{d.get('report_nm')}'의 [사업의 내용] 전문: {content}")
                break # 가장 중요한 사업보고서 내용 하나만으로도 충분하므로 루프 중단

        for n in results["news"][:10]:
            texts.append(f"최근 뉴스: {n.get('title')} (요약: {n.get('summary')})")
            
        if texts:
            ai_results = []
            for i in range(0, len(texts), config.AI_BATCH_SIZE):
                batch = texts[i:i+config.AI_BATCH_SIZE]
                ai_batch = summarize_texts_batch(batch, context=stock_name)
                ai_results.extend(ai_batch)
            results["ai_summary"] = ai_results
            
        save_all(results)
        
        return results
    except Exception as e:
        logger.error(f"Failed to build {stock_name}: {e}", exc_info=True)
        return None
