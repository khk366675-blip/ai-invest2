from concurrent.futures import ThreadPoolExecutor, as_completed
import config
from .collectors import stock_info, market, financial, valuation, text_data
from .ai.summarizer import summarize_texts_batch
from .db.storage import save_all
import logging
import pandas as pd

logger = logging.getLogger(__name__)

def build_one(stock_name: str, basic_only: bool = True) -> dict | None:
    """
    종목 데이터 수집 및 분석.
    
    Args:
        stock_name: 종목명
        basic_only: True이면 무료/로컬 데이터만 수집 (AI 호출 없음, 기본값)
        
    Returns:
        수집된 데이터 dict 또는 None
    """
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
            "ai_summary": [],
            "source_status": {},
            "warnings": []
        }

        # DART corp_code 매핑 상태 기록
        if corp_code:
            results["source_status"]["dart_corp_code"] = "ok"
        else:
            results["source_status"]["dart_corp_code"] = "missing"
            results["source_status"]["dart_financials"] = "missing"
            results["source_status"]["dart_disclosures"] = "missing"
            results["warnings"].append(f"DART corp_code 매핑 실패 (종목명: {stock_name})")
            results["warnings"].append("DART corp_code 부재로 재무제표 및 공시 수집 스킵")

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
                    
        # 가격 소스 단일화: 표시·밸류에이션 모두 KRX 현재가(market_data)를 우선 사용한다.
        # (PER/PBR/시가총액과 동일 출처라 정합. market_data 부재 시에만 fdr 종가로 폴백)
        m_data = results.get("market_data") or {}
        curr_price = 0
        if m_data.get('현재가'):
            curr_price = float(m_data['현재가'])
            results["price_source"] = "KRX"
        else:
            price_df = results["price"]
            if isinstance(price_df, pd.DataFrame) and not price_df.empty:
                for _col in ['close', '종가', 'Close']:
                    if _col in price_df.columns:
                        curr_price = float(price_df[_col].iloc[-1])
                        results["price_source"] = "fdr_close"
                        break

        results["valuation"] = valuation.calc_valuation(
            curr_price,
            results.get("market_data", {}),
            results.get("financials", {}),
            info.get("shares", 0)
        )

        # 주가 현황 데이터 보강 (market_data에서 가져옴 — 위 curr_price와 동일 출처)
        results["price_status"] = {
            "현재가": f"{int(m_data.get('현재가', 0)):,}원" if m_data.get('현재가') else "---",
            "52주 고가": f"{int(m_data.get('52주_고가', 0)):,}원" if m_data.get('52주_고가') else "---",
            "52주 저가": f"{int(m_data.get('52주_저가', 0)):,}원" if m_data.get('52주_저가') else "---"
        }
        
        # basic_only가 아닐 때만 LLM 요약 수행
        if not basic_only:
            texts = []
            for d in results["disclosures"]:
                content = d.get('content')
                if content:
                    texts.append(f"'{d.get('report_nm')}'의 [사업의 내용] 전문: {content}")
                    break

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