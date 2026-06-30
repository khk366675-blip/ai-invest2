# -*- coding: utf-8 -*-
# insights/news_impact.py
# -----------------------
# Generates news impact analysis summaries from DART filings and Naver RSS.
# See AGENTS.md for detailed business policies and rules.

import os
import csv
import json
from datetime import datetime
from pathlib import Path
import config

# Module-level paths that can be patched in tests
CANDIDATE_REGISTRY_CSV = config.CANDIDATE_REGISTRY_CSV
PORTFOLIO_POSITIONS_PATH = config.PORTFOLIO_POSITIONS_PATH
UPCOMING_EVENTS_JSON_PATH = config.UPCOMING_EVENTS_JSON_PATH
RADAR_PATH = config.RADAR_PATH
NEWS_SOURCE_ITEMS_JSON_PATH = config.NEWS_SOURCE_ITEMS_JSON_PATH
NEWS_IMPACTS_JSON_PATH = config.NEWS_IMPACTS_JSON_PATH
NEWS_IMPACTS_MD_PATH = config.NEWS_IMPACTS_MD_PATH

# Score caps and mappings
NAVER_NEWS_IMPACT_SCORE_CAP = 35

FILING_IMPACT_SCORES = {
    "positive_contract": 65,
    "dilution_risk": 75,
    "disclosure_risk": 75,
    "unknown": 30,
    "review_source": 30
}

def sort_impacts_for_display(impacts):
    """
    Sorts news impacts prioritizing risk checks (action_hint contains 'risk_check') 
    and then sorting by impact_score descending.
    """
    def get_sort_key(x):
        hints = x.get("action_hints") or []
        is_risk = 1 if "risk_check" in hints else 0
        score = x.get("impact_score") or 0
        date_str = x.get("source_date") or x.get("date") or ""
        return (is_risk, score, date_str)

    return sorted(impacts, key=get_sort_key, reverse=True)

def _naver_news_passes_gate(item):
    """
    Naver gate conditions (C-2C — immutable):
    1. source == "naver_news" AND source_type == "news"
    2. metadata.review_only == True AND metadata.direct_action_allowed == False
    3. match_status in {"medium", "strong"} — weak/rejected/unknown -> blocked
    4. news_quality in {"medium", "high"} -> low/reject -> blocked
    5. title is non-empty
    """
    if item.get("source") != "naver_news":
        return False
    if item.get("source_type") != "news":
        return False
        
    meta = item.get("metadata") or {}
    review_only = meta.get("review_only")
    direct_action_allowed = meta.get("direct_action_allowed")
    
    # review_only must be True and direct_action_allowed must be False
    if review_only is not True or direct_action_allowed is not False:
        return False
        
    match_status = meta.get("match_status")
    if match_status not in {"medium", "strong"}:
        return False
        
    news_quality = meta.get("news_quality")
    if news_quality not in {"medium", "high"}:
        return False
        
    title = item.get("title") or ""
    if not title.strip():
        return False
        
    return True

def _naver_news_to_impact(item):
    """
    Maps a gated Naver news item to a News Impact object.
    """
    meta = item.get("metadata") or {}
    confidence = meta.get("match_confidence") or 0.0
    
    # Calculate score base on confidence but cap at NAVER_NEWS_IMPACT_SCORE_CAP (35)
    raw_score = int(confidence * 50)
    score = min(raw_score, NAVER_NEWS_IMPACT_SCORE_CAP)
    if score < 10:
        score = 30 # Default safety fallback but capped
    score = min(score, NAVER_NEWS_IMPACT_SCORE_CAP)
    
    return {
        "id": item.get("id") or f"nsi_{item.get('code')}_{item.get('date')}",
        "source": "naver_news",
        "source_type": "news",
        "source_title": item.get("title"),
        "source_date": item.get("date"),
        "code": item.get("code"),
        "name": item.get("name"),
        "url": item.get("url") or "",
        "impact_score": score,
        "direction": "unknown",
        "action_hints": ["review_source"],
        "review_only": True,
        "direct_action_allowed": False,
        "what_it_means": ["Naver 뉴스 제목/요약 기반 검토 후보입니다. 원문을 직접 확인하세요."],
        "warnings": ["Naver 뉴스는 title/description 기반이며 DART 공시보다 신뢰도가 낮습니다."],
        "metadata": {
            "source_reliability": "title_description_only",
            "lower_confidence_than_dart": True,
            "action_queue_urgency_allowed": False,
            "review_only": True,
            "direct_action_allowed": False,
            "url": item.get("url") or ""
        }
    }

def build_news_impacts():
    """
    Collects DART filings, Naver news, candidates registry, portfolio positions,
    and upcoming events to build the news impacts and what-to-watch targets.
    """
    result = {
        "generated_at": datetime.now().strftime("%Y-%m-%dT%H:%M:%S"),
        "version": "0.1",
        "mode": "schema_only",
        "summary": {
            "what_to_watch_count": 0,
            "data_required_count": 0,
            "filing_impact_count": 0,
            "dart_filing_count": 0,
            "high_impact_filing_count": 0,
            "risk_filing_count": 0,
            "risk_impact_count": 0,
            "review_impact_count": 0,
            "recent_impact_count": 0,
            "actionable_impact_count": 0,
            "naver_news_impact_count": 0
        },
        "impacts": [],
        "what_to_watch": [],
        "warnings": [],
        "source_status": {
            "candidate_registry": "missing",
            "portfolio_positions": "missing",
            "upcoming_events": "missing",
            "radar_outputs": "missing",
            "news_source_items": "missing"
        },
        "coverage": {
            "db_required": False
        }
    }

    # 1. Parse news source items
    source_items_path = Path(NEWS_SOURCE_ITEMS_JSON_PATH)
    source_items_data = {"items": [], "sources": {}}
    if source_items_path.exists():
        try:
            with open(source_items_path, "r", encoding="utf-8") as f:
                source_items_data = json.load(f)
            result["source_status"]["news_source_items"] = "ok"
        except Exception as e:
            result["source_status"]["news_source_items"] = "error"
            result["warnings"].append(f"news_source_items.json 파싱 실패: {e}")
    else:
        result["source_status"]["news_source_items"] = "missing"

    # Propagate sources status to news_source_status if available
    for src_name, src_val in source_items_data.get("sources", {}).items():
        result["source_status"][f"news_source_{src_name}"] = src_val.get("status", "ok")

    raw_items = source_items_data.get("items") or []
    
    # Process filings and news items
    seen_ids = set()
    for item in raw_items:
        item_id = item.get("id")
        if not item_id:
            continue
        if item_id in seen_ids:
            continue
            
        src = item.get("source")
        src_type = item.get("source_type")
        
        # Google news is blocked by default
        if src == "google_news":
            continue
            
        if src == "dart_filings" or src_type == "filing":
            seen_ids.add(item_id)
            meta = item.get("metadata") or {}
            importance = meta.get("importance_hint") or "unknown"
            
            # Map score
            score = FILING_IMPACT_SCORES.get(importance, 30)
            
            # Action hints
            action = meta.get("action_hint") or "review"
            action_hints = [action]
            if importance in ("dilution_risk", "disclosure_risk") or action == "risk_check":
                if "risk_check" not in action_hints:
                    action_hints.append("risk_check")
            
            direction = meta.get("direction_hint") or "unknown"
            
            impact = {
                "id": item_id,
                "source": "dart_filings",
                "source_type": "filing",
                "source_title": item.get("title") or "",
                "source_date": item.get("date") or "",
                "code": item.get("code") or "",
                "name": item.get("name") or "",
                "url": item.get("url") or "",
                "impact_score": score,
                "direction": direction,
                "action_hints": action_hints,
                "metadata": {
                    "rcept_no": meta.get("rcept_no") or "",
                    "url": item.get("url") or "",
                    "importance_hint": importance
                }
            }
            result["impacts"].append(impact)
            
        elif src == "naver_news" and _naver_news_passes_gate(item):
            seen_ids.add(item_id)
            impact = _naver_news_to_impact(item)
            result["impacts"].append(impact)

    # 2. What to Watch building
    watch_dict = {}

    # helper to find or create watch item
    def get_or_create_watch(code, name):
        if not code:
            return None
        if code not in watch_dict:
            watch_dict[code] = {
                "code": code,
                "name": name or "",
                "status": "candidate",
                "source": "",
                "next_action": "review",
                "reason": "",
                "warnings": [],
                "related_filings": []
            }
        return watch_dict[code]

    # Parse candidate registry
    registry_path = Path(CANDIDATE_REGISTRY_CSV)
    if registry_path.exists():
        try:
            with open(registry_path, "r", encoding="utf-8-sig") as f:
                reader = csv.DictReader(f)
                for row in reader:
                    code = row.get("code")
                    if not code:
                        continue
                    name = row.get("name")
                    action = row.get("action") or ""
                    
                    watch = get_or_create_watch(code, name)
                    watch["source"] = "candidate_registry"
                    
                    # Map action to status
                    if action == "watchlist":
                        watch["status"] = "analyzed_candidate"
                        watch["next_action"] = "review"
                    elif action == "data_required":
                        watch["status"] = "data_required"
                        watch["next_action"] = "pipeline_required"
                    else:
                        watch["status"] = "candidate"
                        watch["next_action"] = "review"
                        
                    if row.get("quality_score"):
                        try: watch["quality_score"] = int(row.get("quality_score"))
                        except: pass
                        
                    if row.get("investment_score"):
                        try: watch["investment_score"] = int(row.get("investment_score"))
                        except: pass
                        
                    if row.get("risk_score"):
                        try: watch["risk_score"] = int(row.get("risk_score"))
                        except: pass

            result["source_status"]["candidate_registry"] = "ok"
        except Exception as e:
            result["source_status"]["candidate_registry"] = "error"
            result["warnings"].append(f"candidate_registry.csv 로드 에러: {e}")
    else:
        result["source_status"]["candidate_registry"] = "missing"

    # Parse portfolio positions
    positions_path = Path(PORTFOLIO_POSITIONS_PATH)
    if positions_path.exists():
        try:
            with open(positions_path, "r", encoding="utf-8-sig") as f:
                reader = csv.DictReader(f)
                for row in reader:
                    code = row.get("ticker")
                    if not code:
                        continue
                    name = row.get("name")
                    
                    watch = get_or_create_watch(code, name)
                    watch["status"] = "portfolio_holding"
                    watch["next_action"] = "risk_check"
                    watch["source"] = "portfolio_positions"
                    
                    weight_str = row.get("current_weight_pct")
                    if weight_str:
                        try: watch["current_weight_pct"] = float(weight_str)
                        except: pass
                        
            result["source_status"]["portfolio_positions"] = "ok"
        except Exception as e:
            result["source_status"]["portfolio_positions"] = "error"
            result["warnings"].append(f"portfolio_positions.csv 로드 에러: {e}")
    else:
        result["source_status"]["portfolio_positions"] = "missing"

    # Parse radar outputs (오늘의후보_*.csv)
    radar_outputs_dir = Path(RADAR_PATH)
    if radar_outputs_dir.exists() and radar_outputs_dir.is_dir():
        has_csv = False
        for csv_file in radar_outputs_dir.glob("오늘의후보_*.csv"):
            has_csv = True
            try:
                with open(csv_file, "r", encoding="utf-8-sig") as f:
                    reader = csv.DictReader(f)
                    for row in reader:
                        code = row.get("code") or row.get("종목코드")
                        if not code:
                            continue
                        name = row.get("name") or row.get("종목명")
                        
                        watch = get_or_create_watch(code, name)
                        
                        # Only set status if it's not holding
                        if watch["status"] != "portfolio_holding":
                            watch["status"] = "radar_candidate"
                            watch["next_action"] = "review"
                            
                        watch["source"] = "radar_outputs"
                        
                        # Special check for Radar_F / needs_pipeline
                        needs_pipeline = row.get("needs_pipeline") or ""
                        if needs_pipeline.lower() == "true" or "오늘의후보_F.csv" in csv_file.name:
                            watch["status"] = "pipeline_required"
                            watch["next_action"] = "pipeline_required"
                            watch["reason"] = "pipeline 검토 필요"
                            
                        # event match warnings
                        event_match = row.get("event_match_status") or ""
                        rejected_count = row.get("rejected_event_count") or "0"
                        if event_match == "rejected" or int(rejected_count) > 0:
                            watch["reason"] = "뉴스 매칭 재검증 필요"
                            if "뉴스 매칭 재검증 필요" not in watch["warnings"]:
                                watch["warnings"].append("뉴스 매칭 재검증 필요")
            except:
                pass
        if has_csv:
            result["source_status"]["radar_outputs"] = "ok"
        else:
            result["source_status"]["radar_outputs"] = "missing"
    else:
        result["source_status"]["radar_outputs"] = "missing"

    # Parse upcoming events
    events_path = Path(UPCOMING_EVENTS_JSON_PATH)
    if events_path.exists():
        try:
            with open(events_path, "r", encoding="utf-8") as f:
                events_data = json.load(f)
            
            for event in events_data.get("events") or []:
                codes = event.get("related_codes") or []
                names = event.get("related_names") or []
                
                for idx, c in enumerate(codes):
                    name = names[idx] if idx < len(names) else ""
                    watch = get_or_create_watch(c, name)
                    
                    if watch["status"] not in ("portfolio_holding", "pipeline_required"):
                        watch["next_action"] = "risk_check"
                        
                    watch["source"] = "upcoming_events"
                    
            result["source_status"]["upcoming_events"] = "ok"
        except Exception as e:
            result["source_status"]["upcoming_events"] = "error"
            result["warnings"].append(f"upcoming_events.json 로드 에러: {e}")
    else:
        result["source_status"]["upcoming_events"] = "missing"

    # Enrich what_to_watch reason & filings using DART/Naver impacts
    seen_related_filings = {}
    for imp in result["impacts"]:
        code = imp.get("code")
        if not code:
            continue
            
        watch = watch_dict.get(code)
        if not watch:
            # If not in candidate universe, create a filing_watch target
            watch = get_or_create_watch(code, imp.get("name"))
            watch["status"] = "filing_watch"
            watch["source"] = imp.get("source") or "dart_filings"
            watch["next_action"] = "review"

        # Dedup filings
        if code not in seen_related_filings:
            seen_related_filings[code] = set()
            
        url = imp.get("url") or ""
        rcept_no = imp.get("metadata", {}).get("rcept_no") or ""
        importance = imp.get("metadata", {}).get("importance_hint") or "unknown"
        
        filing_key = url if url else imp.get("source_title")
        
        if filing_key not in seen_related_filings[code]:
            seen_related_filings[code].add(filing_key)
            
            watch["related_filings"].append({
                "title": imp.get("source_title") or "",
                "date": imp.get("source_date") or "",
                "url": url,
                "importance_hint": importance,
                "impact_score": imp.get("impact_score") or 30,
                "direction": imp.get("direction") or "unknown",
                "action_hint": imp.get("action_hints")[0] if imp.get("action_hints") else "review"
            })
            
        # Update next_action to risk_check if the filing requires a risk check
        if "risk_check" in imp.get("action_hints", []):
            watch["next_action"] = "risk_check"

        # Update watch reason
        title = imp.get("source_title") or ""
        date_str = imp.get("source_date") or ""
        
        if imp.get("source") == "naver_news":
            # Gated Naver news
            watch["reason"] = f"뉴스 원문 확인 필요: {title}"
        else:
            # DART filings
            if watch["reason"]:
                watch["reason"] += f" / DART 공시: {title} ({date_str})"
            else:
                watch["reason"] = f"DART 공시: {title} ({date_str})"
                
            if importance in ("disclosure_risk", "dilution_risk"):
                warning_msg = f"DART risk filing detected: {importance}"
                if warning_msg not in watch["warnings"]:
                    watch["warnings"].append(warning_msg)

    # 3. Add details for What to Watch statistics
    what_to_watch_list = list(watch_dict.values())
    
    # Calculate stats per watch item
    for watch in what_to_watch_list:
        code = watch["code"]
        filings = watch.get("related_filings") or []
        
        if filings:
            scores = [f.get("impact_score") or 0 for f in filings]
            watch["max_impact_score"] = max(scores) if scores else 30
            watch["filing_impact_count"] = len(filings)
            
            risk_count = sum(1 for f in filings if f.get("importance_hint") in ("disclosure_risk", "dilution_risk"))
            if risk_count > 0:
                watch["risk_filing_count"] = risk_count
                
            dates = [f.get("date") for f in filings if f.get("date")]
            if dates:
                watch["latest_filing_date"] = max(dates)
        else:
            # Clean empty keys
            watch["related_filings"] = []

    result["what_to_watch"] = what_to_watch_list

    # 4. Generate sorted displays lists
    sorted_all_impacts = sort_impacts_for_display(result["impacts"])
    
    result["top_impacts"] = sorted_all_impacts[:10]
    result["top_filing_impacts"] = [i for i in sorted_all_impacts if i.get("source_type") == "filing"][:10]
    result["risk_impacts"] = [i for i in sorted_all_impacts if "risk_check" in (i.get("action_hints") or [])]
    result["recent_impacts"] = sorted_all_impacts[:5] # Mock simple top recent

    # 5. Populate summary statistics
    summary = result["summary"]
    summary["what_to_watch_count"] = len(result["what_to_watch"])
    summary["data_required_count"] = sum(1 for w in result["what_to_watch"] if w.get("status") == "data_required")
    
    filing_impacts = [i for i in result["impacts"] if i.get("source_type") == "filing"]
    summary["filing_impact_count"] = len(filing_impacts)
    summary["dart_filing_count"] = len(filing_impacts)
    
    summary["high_impact_filing_count"] = sum(1 for i in filing_impacts if (i.get("impact_score") or 0) >= 70)
    summary["risk_filing_count"] = sum(1 for i in filing_impacts if "risk_check" in (i.get("action_hints") or []))
    summary["risk_impact_count"] = sum(1 for i in result["impacts"] if "risk_check" in (i.get("action_hints") or []))
    summary["review_impact_count"] = sum(1 for i in result["impacts"] if "review" in (i.get("action_hints") or []))
    
    # Recent impacts (e.g. all for now)
    summary["recent_impact_count"] = len(result["impacts"])
    summary["actionable_impact_count"] = len(result["impacts"])
    summary["naver_news_impact_count"] = sum(1 for i in result["impacts"] if i.get("source") == "naver_news")

    return result

def build_news_impacts_markdown(result):
    """
    Renders news impacts results into Markdown report.
    """
    summary = result["summary"]
    lines = [
        "# News Impact",
        "",
        "## Summary",
        f"- What to Watch Count: {summary['what_to_watch_count']}",
        f"- Data Required Count: {summary['data_required_count']}",
        f"- DART Filing Count: {summary['dart_filing_count']}",
        f"- Risk Filing Count: {summary['risk_filing_count']}",
        f"- Naver News Impact Count: {summary['naver_news_impact_count']}",
        "",
        "## What to Watch",
    ]

    for item in result["what_to_watch"]:
        lines.append(f"### {item['name']} ({item['code']})")
        lines.append(f"- Status: {item['status']}")
        lines.append(f"- Next Action: {item['next_action']}")
        if item.get("reason"):
            lines.append(f"- Reason: {item['reason']}")
        if item.get("warnings"):
            lines.append(f"- Warnings: {', '.join(item['warnings'])}")
        lines.append("")

    lines.append("## Filing Impacts")
    filing_impacts = [i for i in result["impacts"] if i.get("source_type") == "filing"]
    if filing_impacts:
        for imp in filing_impacts:
            url_str = f" [원문]({imp['url']})" if imp.get("url") else ""
            lines.append(f"- **{imp['name']} ({imp['code']})**: {imp['source_title']} (Score: {imp['impact_score']}){url_str}")
    else:
        lines.append("공시 임팩트 내역 없음")
        
    lines.append("")
    lines.append("## Impacts")
    if result["impacts"]:
        for imp in result["impacts"]:
            lines.append(f"- {imp['name']} ({imp['code']}): {imp['source_title']} (Source: {imp['source']}, Score: {imp['impact_score']})")
    else:
        lines.append("임팩트 내역 없음")
        
    lines.append("")
    lines.append("## Warnings")
    if result["warnings"]:
        for w in result["warnings"]:
            lines.append(f"- ⚠️ {w}")
    else:
        lines.append("경고 없음")

    lines.append("")
    lines.append("## Source Status")
    for src, status in result["source_status"].items():
        lines.append(f"- {src}: {status}")

    lines.append("")
    lines.append("## Coverage")
    lines.append(f"- DB Required: {result['coverage']['db_required']}")

    return "\n".join(lines)

def write_news_impacts():
    """
    Saves news impacts as JSON and MD, returning the results dictionary.
    """
    result = build_news_impacts()
    
    # Save JSON
    json_path = Path(NEWS_IMPACTS_JSON_PATH)
    json_path.parent.mkdir(parents=True, exist_ok=True)
    with open(json_path, "w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, indent=2)
        
    # Save MD
    md_path = Path(NEWS_IMPACTS_MD_PATH)
    md_path.parent.mkdir(parents=True, exist_ok=True)
    markdown_content = build_news_impacts_markdown(result)
    with open(md_path, "w", encoding="utf-8") as f:
        f.write(markdown_content)
        
    return result
