import anthropic
import json
import config
import logging

logger = logging.getLogger(__name__)

def summarize_texts_batch(texts: list[str], context: str = "") -> list[dict]:
    if not texts or not config.ANTHROPIC_API_KEY:
        return []
        
    client = anthropic.Anthropic(api_key=config.ANTHROPIC_API_KEY)
    
    prompt = f"다음은 {context}에 대한 텍스트들입니다. 각 텍스트에 대해 2문장으로 요약하고, 감성을 분류하며, 리스크 태그를 추출해주세요.\n\n"
    for i, t in enumerate(texts):
        prompt += f"[{i}]\n{t}\n\n"
        
    prompt += """
지시사항:
1. 각 항목을 2문장으로 요약하세요.
2. 감성은 'positive', 'neutral', 'negative' 중 하나로 분류하세요.
3. 리스크 태그는 '환율리스크', '실적부진', '경쟁심화', '규제리스크', '지배구조', '기타' 등에서 해당되는 것만 리스트 형식으로 추출하세요. 없으면 빈 리스트를 반환하세요.
4. 반드시 아래 JSON 배열 형식으로만 응답하세요. 마크다운 코드블록이나 다른 설명은 절대 추가하지 마세요.
[
  {
    "index": 0,
    "summary": "...",
    "sentiment": "neutral",
    "risk_tags": []
  }
]
"""
    try:
        message = client.messages.create(
            model=config.AI_MODEL,
            max_tokens=config.AI_MAX_TOKENS,
            messages=[
                {"role": "user", "content": prompt}
            ]
        )
        
        resp_text = message.content[0].text.strip()
        if resp_text.startswith("```json"):
            resp_text = resp_text.split("```json")[1]
        if resp_text.startswith("```"):
            resp_text = resp_text.split("```")[1]
        if resp_text.endswith("```"):
            resp_text = resp_text.rsplit("```", 1)[0]
            
        data = json.loads(resp_text.strip())
        if isinstance(data, list):
            return data
        return []
    except Exception as e:
        logger.warning(f"[summarizer] API Error: {e}")
        return []
