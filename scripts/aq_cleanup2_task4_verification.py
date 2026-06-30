"""
AQ-CLEANUP-2 작업 4: Frontend Summary Cards 검증

Backend API는 정상 동작 확인됨:
- ai_enrichment_available_count: 1
- 제룡산업이 ai_enrichment_available 타입으로 분류됨
- 총 12개 항목 (이전 17개에서 감소)

Frontend 검증 필요:
1. ActionQueueCard preview mode에 "AI 보강 가능" 카드 추가
2. Dashboard TodayWorkSummary에도 추가 여부 결정
"""

import json
from pathlib import Path

def verify_backend_response():
    """Backend API 응답 검증"""
    log_path = Path("logs/aq_direct_backend.json")
    if not log_path.exists():
        print("❌ Backend API 응답 파일 없음")
        return False
    
    with open(log_path, encoding="utf-8-sig") as f:
        data = json.load(f)
    
    summary = data.get("summary", {})
    items = data.get("items", [])
    
    print("=== Backend API 검증 ===")
    print(f"✅ total_items: {summary.get('total_items')}")
    print(f"✅ ai_enrichment_available_count: {summary.get('ai_enrichment_available_count')}")
    print(f"✅ data_required_count: {summary.get('data_required_count')}")
    print(f"✅ pipeline_required_count: {summary.get('pipeline_required_count')}")
    
    # ai_enrichment_available 타입 항목 찾기
    ai_enrich_items = [item for item in items if item.get("type") == "ai_enrichment_available"]
    print(f"\n=== ai_enrichment_available 항목 ===")
    for item in ai_enrich_items:
        print(f"  - {item.get('name')} ({item.get('code')})")
        print(f"    title: {item.get('title')}")
        print(f"    priority: {item.get('priority')}")
    
    # enriched factsheet 종목이 큐에 없는지 확인
    enriched_stocks = ["세아제강지주", "인피니트헬스케어", "카카오페이", "제닉스로보틱스"]
    print(f"\n=== Enriched Factsheet 종목 제거 확인 ===")
    for stock in enriched_stocks:
        found = any(item.get("name") == stock for item in items)
        status = "❌ 큐에 존재 (문제)" if found else "✅ 큐에서 제거됨"
        print(f"  {stock}: {status}")
    
    # raw enum 체크
    print(f"\n=== Raw Enum 체크 ===")
    raw_enum_found = False
    for item in items:
        title = item.get("title", "")
        if "data_required review" in title or "pipeline_required" in title:
            print(f"  ❌ Raw enum 발견: {title}")
            raw_enum_found = True
    if not raw_enum_found:
        print("  ✅ Raw enum 없음")
    
    return True

def check_frontend_files():
    """Frontend 파일 체크"""
    print("\n=== Frontend 파일 체크 ===")
    
    # ActionQueueCard.tsx
    card_path = Path("frontend/components/ActionQueueCard.tsx")
    if card_path.exists():
        content = card_path.read_text(encoding="utf-8")
        has_ai_enrich = "AI 보강" in content or "ai_enrichment_available" in content
        print(f"ActionQueueCard.tsx:")
        print(f"  - ai_enrichment_available 타입 정의: {'✅' if 'ai_enrichment_available_count' in content else '❌'}")
        print(f"  - 'AI 보강 가능' 카드: {'✅' if 'AI 보강' in content else '❌ 누락'}")
    
    # page.tsx (Dashboard)
    page_path = Path("frontend/app/page.tsx")
    if page_path.exists():
        content = page_path.read_text(encoding="utf-8")
        print(f"\nDashboard page.tsx:")
        print(f"  - TodayWorkSummary에 AI 보강 메트릭: {'✅' if 'ai_enrichment' in content else '❌ 누락'}")

if __name__ == "__main__":
    verify_backend_response()
    check_frontend_files()
    
    print("\n=== 다음 단계 ===")
    print("1. ActionQueueCard.tsx에 'AI 보강 가능' 카드 추가")
    print("2. Dashboard TodayWorkSummary에도 추가 여부 결정")
    print("3. Next.js dev 서버 재시작")
    print("4. 브라우저 강제 새로고침 (Ctrl+Shift+R)")
    print("5. UI 검증")
