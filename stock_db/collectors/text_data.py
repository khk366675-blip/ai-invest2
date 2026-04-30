import config
from ..cache.manager import get_cache, set_cache
import OpenDartReader
import feedparser
from bs4 import BeautifulSoup
import re
from datetime import datetime
import requests # Added for Naver News scraping
import logging
import urllib.parse

logger = logging.getLogger(__name__)

def _clean_html(raw_html: str) -> str:
    cleanr = re.compile('<.*?>')
    cleantext = re.sub(cleanr, '', raw_html)
    return cleantext

def get_disclosures(corp_code: str) -> list[dict]:
    if not corp_code or not config.DART_API_KEY:
        return []
        
    cache_key = f"disc_{corp_code}"
    cached = get_cache(cache_key, "disclosure")
    if cached is not None:
        return cached
        
    try:
        dart = OpenDartReader(config.DART_API_KEY)
        end = datetime.now()
        start = end.replace(year=end.year - 1)
        
        start_str = start.strftime("%Y%m%d")
        end_str = end.strftime("%Y%m%d")
        
        df = dart.list(corp_code, start=start_str, end=end_str, kind='A')
        if df is None or df.empty:
            df = dart.list(corp_code, start=start_str, end=end_str)
            
        if df is None or df.empty:
            return []
            
        # 가장 최신 사업/분기/반기 보고서의 rcept_no를 찾습니다.
        target_rcept_no = None
        if 'report_nm' in df.columns and 'rcept_no' in df.columns:
            for _, row in df.iterrows():
                report_name = row.get('report_nm', '')
                if any(k in report_name for k in ['사업보고서', '분기보고서', '반기보고서']):
                    target_rcept_no = row.get('rcept_no')
                    break # 가장 최신 보고서 하나만 사용

        res = []
        for _, row in df.head(config.MAX_DISC_ITEMS).iterrows():
            rcept_no = row.get('rcept_no')
            disclosure_item = {
                "corp_code": corp_code,
                "report_nm": row.get('report_nm', ''),
                "rcept_dt": row.get('rcept_dt', ''),
                "corp_name": row.get('corp_name', ''),
                "flr_nm": row.get('flr_nm', ''),
                "content": ""
            }

            # 위에서 찾은 타겟 보고서일 경우에만 본문 내용을 추출합니다.
            if rcept_no and rcept_no == target_rcept_no:
                try:
                    import warnings
                    from bs4 import XMLParsedAsHTMLWarning
                    warnings.filterwarnings('ignore', category=XMLParsedAsHTMLWarning)

                    html_content = dart.document(rcept_no)
                    soup = BeautifulSoup(html_content, 'lxml-xml')

                    # DART XML의 <SUMMARY>는 목차 — 구조적으로 제거해 오탐 감소
                    summary_el = soup.find('SUMMARY')
                    if summary_el:
                        summary_el.decompose()

                    full_text = soup.get_text(separator='\n', strip=True)

                    # 회사마다 로마자·아라비아·유니코드 표기 혼용 → 다중 후보 지원
                    START_MARKERS = [
                        'II. 사업의 내용', 'Ⅱ. 사업의 내용', '2. 사업의 내용',
                        'II.사업의 내용',  '2.사업의 내용',  '제2장. 사업의 내용',
                    ]
                    END_MARKERS = [
                        'III. 재무에 관한 사항', 'Ⅲ. 재무에 관한 사항', '3. 재무에 관한 사항',
                        'III.재무에 관한 사항', '3.재무에 관한 사항', '제3장. 재무에 관한 사항',
                        'III. 재무에관한사항',
                    ]

                    # 모든 시작 마커 위치 수집
                    candidates = []
                    for sm in START_MARKERS:
                        pos = 0
                        while True:
                            idx = full_text.find(sm, pos)
                            if idx == -1:
                                break
                            candidates.append((idx, sm))
                            pos = idx + 1

                    # 가장 긴 구간을 선택 — 목차/참조는 항상 짧고 실제 본문은 길다
                    best_start, best_end, best_len = -1, -1, 0
                    for start_idx, sm in candidates:
                        end_idx = len(full_text)
                        for em in END_MARKERS:
                            ei = full_text.find(em, start_idx + len(sm))
                            if ei != -1 and ei < end_idx:
                                end_idx = ei
                        span = end_idx - start_idx
                        if span > best_len:
                            best_len, best_start, best_end = span, start_idx, end_idx

                    if best_start != -1:
                        section_text = full_text[best_start:best_end]
                        cleaned_text = ' '.join(section_text.split())
                        disclosure_item['content'] = cleaned_text[:6000]
                except Exception as e:
                    logger.warning(f"Failed to parse disclosure content for {corp_code}: {e}")
            
            res.append(disclosure_item)
            
        set_cache(cache_key, res)
        return res
    except Exception as e:
        logger.warning(f"Failed to get disclosures for {corp_code}: {e}")
        return []

def _get_naver_news(company_name: str) -> list[dict]:
    """
    네이버 뉴스 검색 결과를 스크래핑하여 가져옵니다.
    """
    search_url = f"https://search.naver.com/search.naver?where=news&query={urllib.parse.quote(company_name)}&sm=tab_opt&sort=1&photo=0&field=0&pd=0&ds=&de=&docid=&related=0&mynews=0&office_type=0&office_section_code=0&news_office_checked=&nso=so%3Add%2Cp%3Aall&is_sug_officeid=0"
    headers = {'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/58.0.3029.110 Safari/537.36'}
    
    news_items = []
    try:
        response = requests.get(search_url, headers=headers, timeout=5)
        response.raise_for_status() # Raise an HTTPError for bad responses (4xx or 5xx)
        soup = BeautifulSoup(response.text, 'html.parser')
        
        news_sections = soup.select('div.news_area')
        for section in news_sections[:config.MAX_NEWS_ITEMS]:
            title_tag = section.select_one('a.news_title')
            summary_tag = section.select_one('div.news_dsc')
            date_tag = section.select_one('span.info') # Or span.info.press
            
            title = title_tag.get_text(strip=True) if title_tag else "제목 없음"
            link = title_tag['href'] if title_tag and 'href' in title_tag.attrs else "#"
            summary = summary_tag.get_text(strip=True) if summary_tag else ""
            date_str = date_tag.get_text(strip=True) if date_tag else ""
            
            # 날짜 파싱 (예: "1시간 전", "2024.04.28.")
            if "시간 전" in date_str or "분 전" in date_str:
                date_formatted = datetime.now().strftime("%Y-%m-%d")
            elif re.match(r'\d{4}\.\d{2}\.\d{2}\.', date_str):
                date_formatted = datetime.strptime(date_str, "%Y.%m.%d.").strftime("%Y-%m-%d")
            else:
                date_formatted = date_str # Fallback to raw string
            
            news_items.append({
                "title": title,
                "summary": summary,
                "date": date_formatted,
                "link": link
            })
    except requests.exceptions.RequestException as e:
        logger.warning(f"Failed to get Naver news for {company_name} due to network error: {e}")
    except Exception as e:
        logger.warning(f"Failed to parse Naver news for {company_name}: {e}")
        
    return news_items

def get_news(company_name: str) -> list[dict]:
    if not company_name:
        return []
        
    cache_key = f"news_{company_name}"
    cached = get_cache(cache_key, "news")
    if cached is not None:
        return cached
        
    res = []
    # 1. Try Google RSS first
    try:
        encoded = urllib.parse.quote(company_name)
        rss_url = f"https://news.google.com/rss/search?q={encoded}&hl=ko&gl=KR&ceid=KR:ko"
        agent = 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/58.0.3029.110 Safari/537.36'
        
        feed = feedparser.parse(rss_url, agent=agent)
        
        if feed.bozo:
            logger.warning(f"Failed to parse Google news feed for {company_name}. Reason: {feed.bozo_exception}")
        
        if feed.entries:
            for entry in feed.entries[:config.MAX_NEWS_ITEMS]:
                res.append({
                    "title": _clean_html(entry.get('title', '')),
                    "summary": _clean_html(entry.get('summary', '')),
                    "date": entry.get('published', ''),
                    "link": entry.get('link', '')
                })
            logger.info(f"Successfully fetched {len(res)} news items from Google RSS for {company_name}.")
        else:
            logger.info(f"No news entries found for {company_name} from Google RSS. Trying Naver News.")
            
    except Exception as e:
        logger.warning(f"Failed to get news for {company_name} via Google RSS: {e}. Trying Naver News.")
    
    # 2. If Google RSS failed or returned empty, try Naver News
    if not res:
        naver_news_items = _get_naver_news(company_name)
        if naver_news_items:
            res.extend(naver_news_items)
            logger.info(f"Successfully fetched {len(res)} news items from Naver News for {company_name}.")
        else:
            logger.warning(f"No news items found for {company_name} from Naver News either.")

    set_cache(cache_key, res)
    return res
