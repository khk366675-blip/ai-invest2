"""
stock_db/price_scenario_ai.py
------------------------------
Price Scenario AI Suggest Backend (TASK 12).

Generates AI-powered price scenario suggestions using Claude Sonnet.
Uses input pack from price_scenario_ai_input.py.

Key principles:
- Requires explicit user confirmation (confirm=true)
- Uses Claude Sonnet as default model (not Haiku)
- AI can re-rank, select, and adjust technical candidates
- AI cannot invent prices without technical basis
- No automatic saving to price_scenarios.json
- No automatic trading/order/portfolio actions
"""

from __future__ import annotations

import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Any

try:
    from config import ANTHROPIC_API_KEY
    from stock_db.price_scenario_ai_input import build_price_scenario_ai_input_pack
except Exception:
    ANTHROPIC_API_KEY = ""
    build_price_scenario_ai_input_pack = None  # type: ignore

logger = logging.getLogger(__name__)

# Model configuration (Sonnet as default, not Haiku)
DEFAULT_MODEL = "claude-sonnet-4-20250514"
FALLBACK_MODEL = "claude-haiku-4-5-20251001"

# Token limits
MAX_INPUT_CHARS = 100_000
MAX_OUTPUT_TOKENS = 4_000

# Cost estimation (conservative, Sonnet-based)
ESTIMATED_COST_USD = 0.08

# Require confirmation
REQUIRE_CONFIRM = True


def _build_ai_prompt(input_pack: dict) -> str:
    """
    Build AI prompt from input pack.
    
    Prompt structure:
    - Role and purpose
    - Input pack summary
    - AI adjustment principles
    - Output JSON schema
    - Constraints
    """
    code = input_pack.get("code", "")
    name = input_pack.get("name", "")
    
    # Extract key sections
    current_price_ctx = input_pack.get("current_price_context", {})
    technical_candidates = input_pack.get("technical_candidates", {})
    saved_scenario = input_pack.get("saved_price_scenario")
    stock_context = input_pack.get("stock_context", {})
    market_context = input_pack.get("market_context", {})
    investors_risk = input_pack.get("investors_risk_context", {})
    event_impact = input_pack.get("event_impact_context", {})
    event_summary = event_impact.get("summary", {}) or {}
    constraints = input_pack.get("constraints", {})


    
    # Build prompt
    prompt_parts = []
    
    # Role
    prompt_parts.append("""# Role

You are a price scenario assistant AI for a personal investment decision support app.

Your purpose is NOT to make final investment decisions, automatic trading, or order placement.
Your purpose IS to create a draft price scenario (entry/target/stop prices) for the user to review.

You MUST base your suggestions on the technical_candidates provided in the input pack.
You MUST NOT invent completely new prices without reference to technical candidates.

You CAN:
- Re-rank technical candidates based on thesis/risk/market context
- Select some candidates and skip others
- Adjust candidate prices slightly or moderately around technical anchors
- Convert multiple candidates into price ranges
- Adjust entry prices more conservatively when market risk is high
- Adjust target prices more aggressively when stock thesis is strong and risk is limited
- Adjust stop loss to match real invalidation conditions rather than simple calculations

You CANNOT:
- Invent prices unrelated to technical_candidates, current_price, MA, Fib, ATR, high/low, Report/Debate evidence
- Suggest 2x/3x targets without basis
- Make buy/sell conclusions
- Decide portfolio weights
- Auto-save results
- Auto-trade or auto-order
""")
    
    # Input pack summary
    prompt_parts.append(f"""# Input Pack Summary

## Stock
- Code: {code}
- Name: {name}

## Current Price Context
- Current Price: {current_price_ctx.get('current_price')} 원
- Source: {current_price_ctx.get('price_source')}
- As Of: {current_price_ctx.get('as_of')}
- Error: {current_price_ctx.get('price_error') or 'None'}

## Technical Candidates
- Market Phase: {technical_candidates.get('market_phase')}
- Latest Close: {technical_candidates.get('latest_close')} 원
- MA20: {technical_candidates.get('ma20')} 원
- MA60: {technical_candidates.get('ma60')} 원
- MA120: {technical_candidates.get('ma120')} 원
- ATR14: {technical_candidates.get('atr14')} 원
- Recent Return 20D: {technical_candidates.get('recent_return_20d')}%
- Recent Return 60D: {technical_candidates.get('recent_return_60d')}%
- 120D High/Low: {technical_candidates.get('high_120d')} / {technical_candidates.get('low_120d')} 원
- 52W High/Low: {technical_candidates.get('high_52w')} / {technical_candidates.get('low_52w')} 원
- Drawdown from 120D High: {technical_candidates.get('drawdown_from_120d_high')}%
- Fib 0.382/0.5/0.618: {technical_candidates.get('fib_382')} / {technical_candidates.get('fib_500')} / {technical_candidates.get('fib_618')} 원
- Volume Summary: {technical_candidates.get('volume_summary')}

### Entry Price Candidates (normalized — all <= current_price)
{json.dumps(technical_candidates.get('normalized_entry_candidates') or technical_candidates.get('entry_price_candidates'), ensure_ascii=False, indent=2)}

### Breakout / Confirmation Levels (above current_price — NOT general entry prices)
{json.dumps(technical_candidates.get('breakout_or_confirmation_levels'), ensure_ascii=False, indent=2)}

### Removed or Reclassified Entry Candidates (original entries reclassified by normalization)
{json.dumps(technical_candidates.get('removed_or_reclassified_entry_candidates'), ensure_ascii=False, indent=2)}

### Entry Normalization Note
{technical_candidates.get('entry_normalization_note') or 'N/A'}

### Target Price Candidates
{json.dumps(technical_candidates.get('target_price_candidates'), ensure_ascii=False, indent=2)}

### Stop Loss Candidate
{json.dumps(technical_candidates.get('stop_loss_candidate'), ensure_ascii=False, indent=2)}

### Auto Draft Basis
{technical_candidates.get('auto_draft_basis')}

### Risk Management Note
{technical_candidates.get('risk_management_note')}

## Saved Price Scenario
{json.dumps(saved_scenario, ensure_ascii=False, indent=2) if saved_scenario else 'None'}

## Stock Context
- Factsheet Status: {stock_context.get('factsheet_status')}
- Factsheet Type: {stock_context.get('factsheet_type')}
- Factsheet Summary: {stock_context.get('factsheet_summary') or 'None'}
- Report Available: {stock_context.get('report_available')}
- Report Summary: {stock_context.get('report_summary') or 'None'}
- Debate Available: {stock_context.get('debate_available')}
- Debate Summary: {stock_context.get('debate_summary') or 'None'}
- Focused: {stock_context.get('focused')}
- Focused Reason: {stock_context.get('focused_reason') or 'None'}
- Action Queue Items: {stock_context.get('action_queue_items')}

## Market Context
- Market Regime: {market_context.get('market_regime')}
- Risk Meter: {market_context.get('risk_meter')}
- Risk Label: {market_context.get('risk_label')}
- Korea Meter: {market_context.get('korea_meter')}
- Global Risk: {market_context.get('global_risk')}
- Korea Health: {market_context.get('korea_health')}
- FX Pressure: {market_context.get('fx_pressure')}
- Commodity Pressure: {market_context.get('commodity_pressure')}
- Macro Summary: {market_context.get('macro_summary', {}).get('one_line') if isinstance(market_context.get('macro_summary'), dict) else 'None'}

## Investors Risk Context
- Risk Score: {investors_risk.get('score')} / {investors_risk.get('max_score')} (higher is riskier)
- Risk Label: {investors_risk.get('label')}
- Summary: {investors_risk.get('summary', '')[:500]}...
- Top Risk Views: {investors_risk.get('top_risk_views')}

## Event Impact Context (빅이벤트 상승/하락 여력 - 참고자료)
- Status: {event_impact.get('status')}
- Source File: {event_impact.get('source_file') or 'N/A'}
- Created At: {event_impact.get('created_at') or 'N/A'}
- Event Risk Level: {event_summary.get('event_risk_level') or 'N/A'}
- Event Opportunity Level: {event_summary.get('event_opportunity_level') or 'N/A'}
- Max Upside Potential: {event_summary.get('max_upside_pct') or 'N/A'}%
- Max Downside Potential: {event_summary.get('max_downside_pct') or 'N/A'}%
- Weighted Expected Bias: {event_summary.get('weighted_expected_bias') or 'N/A'}%

### Top Upside Scenarios
{json.dumps(event_summary.get('top_upside_scenarios'), ensure_ascii=False, indent=2) if event_summary.get('top_upside_scenarios') else 'None'}

### Top Downside Scenarios
{json.dumps(event_summary.get('top_downside_scenarios'), ensure_ascii=False, indent=2) if event_summary.get('top_downside_scenarios') else 'None'}

### Near-term Events
{json.dumps(event_summary.get('top_near_term_events'), ensure_ascii=False, indent=2) if event_summary.get('top_near_term_events') else 'None'}

## Constraints
{constraints.get('rules', '')}
""")
    
    # AI adjustment principles
    prompt_parts.append("""# AI Adjustment Principles

## CRITICAL — Entry Price Normalization (PRICE-SCENARIO-FIX-001)

**General entry prices (entry_prices[]) MUST be <= current_price.**

- Any price above current_price is NOT a general entry price. It is a "breakout / confirmation / 상단 기준선".
- The input pack already provides `normalized_entry_candidates` (filtered to <= current_price)
  and `breakout_or_confirmation_levels` (filtered to > current_price).
- Use `normalized_entry_candidates` as your primary anchors for entry_prices.
- If you MUST include a price above current_price in entry_prices (e.g. for a breakout buy
  strategy), you MUST:
   1. Set `adjustment_type` to `"breakout_confirmation"` for that entry.
   2. Use a label that includes one of: "돌파 확인가", "추세 돌파 진입가", "상단 기준선", "반등 확인선".
   3. Note in the entry's `note` that it is NOT a general buy entry.
- The following labels are FORBIDDEN for any entry above current_price:
   "1차 매수 진입가", "매수 관심구간", "분할매수 진입가", "1차 관심가", "2차 관심가", "3차 관심가".
- If the user's current_price is already below all technical entry anchors, you should:
   1. Use current_price (or a price near it) as the primary entry.
   2. Note in `positioning_note` that "현재가가 산출 진입가보다 낮아 진입가를 현재가 기준으로 보정".
   3. Move the original technical anchors to `breakout_or_confirmation_levels` or mention them
      in `invalidation_conditions` / `note` as 반등 확인선.
- NEVER present an entry above current_price as 매수 관심구간 or 1차/2차/3차 매수 진입가 without
  explicit breakout_confirmation labeling. This creates a logical contradiction visible to the user.

1. **Technical Anchors**: Use technical_candidates as your primary reference.
   - Entry candidates: MA20, MA60, Fib levels, MA120 — but only if at or below current_price
   - Target candidates: 120D high, 52W high, 52W high +10%
   - Stop loss: 120D low -4%, entry3 -2ATR

2. **Market & Event Risk Integration**:
   - Higher investors_risk score (>60) → prefer more conservative entry, tighter invalidation, clearer stop conditions
   - Risk-off market regime → prefer pullback entry over chase, lower entry prices, more realistic targets
   - Risk-on market regime → can be more aggressive on targets if stock thesis is strong
   - Event impact scenarios are reference data, not confirmed forecasts.
   - Use event impact to adjust aggressiveness, risk controls, and confidence, not to invent unsupported prices.
   - If event downside is high and near-term, prefer conservative entry and explicit invalidation.
   - If event upside is high but technical price is extended, do not chase blindly; label as event-driven upside scenario.
   - If event data is missing or stale (e.g. date is missing or only D-Day exists), mention data limitation in positioning_note/data_limitations.
   - Event impact must be considered together with technical anchors, Report, Debate, Macro, and Investors Risk. Do not make buy/sell decisions based solely on event impact.

3. **Stock Thesis Integration**:
   - Strong Report/Debate thesis + limited risk → can adjust targets more aggressively
   - Weak or missing thesis → stick closer to technical anchors
   - Factsheet quality issues → note data limitations

4. **Adjustment Examples** (allowed):
   - MA20 241,000원 → 235,000~241,000원 range
   - MA60 208,000원 → promote to primary entry
   - Fib 0.5 195,500원 → 195,000~196,000원 range
   - 325,500원 target → keep as aggressive target but note lower confidence
   - Stop loss 91,000원 too far → suggest MA60 break or Fib 0.5 break as risk management line

5. **Adjustment Examples** (forbidden):
   - 325,500원 target → suddenly 450,000원 target (no basis)
   - "2x possible" without technical evidence
   - Stop loss unrelated to current price/MA/high/low

6. **Confidence Levels**:
   - high: strong technical + strong thesis + favorable market
   - medium: decent technical + partial thesis + neutral market
   - low: weak technical + missing thesis + unfavorable market

7. **Data Limitations**:
   - If source_status shows "partial" or "error", note it in data_limitations
   - If Factsheet/Report/Debate missing, note it
   - If price data insufficient, note it
""")
    
    # Output schema
    prompt_parts.append("""# Output JSON Schema

You MUST return ONLY valid JSON in this exact structure:

```json
{
  "code": "005930",
  "name": "삼성전자",
  "ai_scenario": {
    "entry_prices": [
      {
        "label": "1차 관심가",
        "price": 241000,
        "price_range_low": 235000,
        "price_range_high": 241000,
        "basis": "MA20 근처 눌림 구간",
        "adjustment_type": "technical_anchor_adjusted",
        "confidence": "medium",
        "note": "MA20 241,000원 기준, 235,000~241,000원 구간으로 조정. 시장 리스크가 높아 보수적 진입 선호."
      },
      {
        "label": "2차 관심가",
        "price": 208000,
        "price_range_low": 205000,
        "price_range_high": 210000,
        "basis": "MA60 핵심 지지선",
        "adjustment_type": "technical_anchor_selected",
        "confidence": "high",
        "note": "MA60 208,000원은 중기 추세 지지선. 이 구간 이탈 시 추세 약화 신호."
      }
    ],
    "target_prices": [
      {
        "label": "1차 목표가",
        "price": 296000,
        "basis": "120일 고점 재확인",
        "adjustment_type": "technical_anchor_selected",
        "confidence": "medium",
        "note": "현재 120일 고점. 돌파 시 추가 상승 여력 확인 필요."
      },
      {
        "label": "2차 목표가",
        "price": 325500,
        "basis": "52주 고점 +10%",
        "adjustment_type": "technical_anchor_selected",
        "confidence": "low",
        "note": "공격적 목표가. 시장 리스크 높아 확신도 낮음. 1차 목표 달성 후 재평가 권장."
      }
    ],
    "stop_loss": {
      "price": 191000,
      "risk_warning_price": 208000,
      "basis": "Fib 0.5 하회 및 MA60 이탈 관리",
      "adjustment_type": "risk_management_adjusted",
      "confidence": "medium",
      "note": "최종 손절가는 191,000원(Fib 0.5 근처). 다만 MA60 208,000원 이탈 시 1차 리스크 경고로 포지션 재검토 권장."
    },
    "market_phase": "과열/급등 구간",
    "risk_level": "높음",
    "positioning_note": "현재 과열/급등 구간이며 시장 리스크 점수 61/100로 높음. 추격 매수보다 눌림 대기 선호. 진입 시 분할 진입 권장.",
    "invalidation_conditions": [
      "MA60 208,000원 이탈 시 중기 추세 약화",
      "Fib 0.5 195,000원 하회 시 추세 전환 가능성",
      "거래량 급감 + 가격 하락 동반 시 주의"
    ],
    "adjustment_summary": "기술적 후보를 기준으로 시장 리스크와 현재 국면을 반영해 조정. 진입가는 보수적으로, 목표가는 현실적으로, 손절가는 명확한 무효화 조건으로 설정.",
    "event_impact_note": "PCE 지표 발표 및 한은 금리 발표가 임박해 있으며, 비둘기적 결과 시 +3~7%의 단기 상승 모멘텀이 가능하지만 매파적 금리 인상 시 -2~4%의 단기 하락 압력을 받을 수 있음. 따라서 지표 확인 전까지는 분할 매수 진입가 하단에서 대기하는 것이 유리함.",
    "event_sensitive_conditions": [
      "5월 28일 한국은행 매파적 금리 인상 시 지수 및 주가 약보합 가능성",
      "PCE 예상 상회 시 금리 부담 증대로 단기 눌림 구간 진입 예상"
    ],
    "data_limitations": [
      "Factsheet 없음 - 재무/밸류에이션 검증 불가",
      "Report/Debate 없음 - 투자 thesis 확인 불가"
    ]
  },
  "source_input_summary": {
    "used_current_price": 296000,
    "used_market_regime": "risk_on",
    "used_investors_risk_score": 61,
    "used_technical_candidates_count": 6,
    "used_stock_context": "partial"
  },
  "warnings": [],
  "model": "claude-sonnet-4-20250514",
  "estimated_cost_usd": 0.08,
  "generated_at": "2026-05-14T12:34:56"
}
```

**Field Descriptions**:

- `entry_prices`: 1-3 entry price candidates (re-ranked/adjusted from technical_candidates)
  - `label`: "1차 관심가" / "2차 관심가" / "3차 관심가" — ONLY for prices <= current_price.
    For prices > current_price use "돌파 확인가" / "반등 확인선" / "추세 돌파 진입가" / "상단 기준선".
  - `price`: primary entry price (int) — must be <= current_price unless adjustment_type === "breakout_confirmation"
  - `price_range_low/high`: optional range (int or null) — both must be <= current_price for general entries
  - `basis`: technical basis (e.g., "MA20 근처", "Fib 0.5", "current_price_adjusted")
  - `adjustment_type`: "technical_anchor_selected" | "technical_anchor_adjusted" | "range_converted" | "current_price_adjusted" | "breakout_confirmation"
  - `confidence`: "high" | "medium" | "low"
  - `note`: explanation (Korean, 1-2 sentences) — for breakout_confirmation, must state it is NOT a general 매수 진입가

- `target_prices`: 1-3 target price candidates
  - Same structure as entry_prices
  - `label`: "1차 목표가", "2차 목표가", "3차 목표가"

- `stop_loss`: stop loss candidate
  - `price`: final stop loss price (int)
  - `risk_warning_price`: optional early warning price (int or null)
  - `basis`: technical basis
  - `adjustment_type`: "technical_anchor_selected" | "risk_management_adjusted"
  - `confidence`: "high" | "medium" | "low"
  - `note`: explanation

- `market_phase`: current market phase (from technical_candidates)
- `risk_level`: "높음" | "중간" | "낮음"
- `positioning_note`: overall positioning guidance (Korean, 2-3 sentences)
- `invalidation_conditions`: list of invalidation conditions (Korean, 1-2 sentences each)
- `adjustment_summary`: summary of adjustments made (Korean, 2-3 sentences)
- `event_impact_note`: summary of upcoming events impact on the price scenarios (Korean, 2-3 sentences)
- `event_sensitive_conditions`: list of event-driven key conditions to watch (Korean, 1-2 sentences each)
- `data_limitations`: list of data limitations (Korean, 1 sentence each)


**CRITICAL**: Return ONLY the JSON object. No markdown code blocks, no explanations, no extra text.
""")
    
    return "\n\n".join(prompt_parts)


def _call_anthropic_api(prompt: str, model: str) -> dict:
    """
    Call Anthropic API with the given prompt.
    
    Returns:
        Response dict with "content" key containing the AI response text.
    """
    if not ANTHROPIC_API_KEY:
        raise ValueError("ANTHROPIC_API_KEY not set")
    
    try:
        import anthropic
    except ImportError:
        raise ImportError("anthropic package not installed. Run: pip install anthropic")
    
    client = anthropic.Anthropic(api_key=ANTHROPIC_API_KEY)
    
    try:
        response = client.messages.create(
            model=model,
            max_tokens=MAX_OUTPUT_TOKENS,
            messages=[
                {"role": "user", "content": prompt}
            ],
        )
        
        # Extract text content
        content = ""
        for block in response.content:
            if hasattr(block, "text"):
                content += block.text
        
        return {"content": content}
        
    except Exception as exc:
        logger.error(f"Anthropic API call failed: {exc}", exc_info=True)
        raise


def _parse_ai_response(response_text: str) -> dict:
    """
    Parse AI response text as JSON.
    
    Handles:
    - Markdown code blocks (```json ... ```)
    - Extra whitespace
    - Invalid JSON
    """
    text = response_text.strip()
    
    # Remove markdown code blocks
    if text.startswith("```json"):
        text = text[7:]
    elif text.startswith("```"):
        text = text[3:]
    
    if text.endswith("```"):
        text = text[:-3]
    
    text = text.strip()
    
    try:
        return json.loads(text)
    except json.JSONDecodeError as exc:
        logger.error(f"JSON parse failed: {exc}")
        logger.error(f"Response text: {text[:500]}")
        raise ValueError(f"AI response is not valid JSON: {exc}")


def _validate_ai_scenario(scenario: dict, input_pack: dict) -> list[str]:
    """
    Validate AI scenario response.
    
    Returns:
        List of warnings (empty if no issues)
    """
    warnings: list[str] = []
    
    if not isinstance(scenario, dict):
        warnings.append("AI scenario is not a dict")
        return warnings
    
    ai_scenario = scenario.get("ai_scenario", {})
    if not isinstance(ai_scenario, dict):
        warnings.append("ai_scenario field is missing or not a dict")
        return warnings
    
    # Check required fields
    entry_prices = ai_scenario.get("entry_prices")
    target_prices = ai_scenario.get("target_prices")
    stop_loss = ai_scenario.get("stop_loss")
    
    if not entry_prices or not isinstance(entry_prices, list):
        warnings.append("entry_prices is missing or not a list")
    
    if not target_prices or not isinstance(target_prices, list):
        warnings.append("target_prices is missing or not a list")
    
    if not stop_loss or not isinstance(stop_loss, dict):
        warnings.append("stop_loss is missing or not a dict")
    
    # Validate price values
    technical = input_pack.get("technical_candidates", {})
    current_price = input_pack.get("current_price_context", {}).get("current_price")
    
    if entry_prices and isinstance(entry_prices, list):
        for idx, entry in enumerate(entry_prices):
            if not isinstance(entry, dict):
                continue
            price = entry.get("price")
            if price is None or not isinstance(price, (int, float)):
                warnings.append(f"entry_prices[{idx}].price is missing or not a number")
            elif price <= 0:
                warnings.append(f"entry_prices[{idx}].price is <= 0")

            # PRICE-SCENARIO-FIX-001: general entry must be <= current_price
            if current_price and price and isinstance(price, (int, float)):
                adjustment_type = (entry.get("adjustment_type") or "").lower()
                label = str(entry.get("label") or "")
                breakout_keywords = ("돌파", "확인", "반등", "상단 기준")
                forbidden_labels = ("1차 매수 진입가", "매수 관심구간", "분할매수 진입가",
                                    "1차 관심가", "2차 관심가", "3차 관심가")
                is_breakout = (
                    adjustment_type == "breakout_confirmation"
                    or any(keyword in label for keyword in breakout_keywords)
                )
                if price > current_price:
                    if not is_breakout:
                        warnings.append(
                            f"entry_prices[{idx}].price ({price}) > current_price ({current_price}) "
                            f"이나 adjustment_type/label이 breakout_confirmation으로 표시되지 않음. "
                            f"일반 매수 진입가가 모순됨 (label='{label}')."
                        )
                    elif any(fl in label for fl in forbidden_labels):
                        warnings.append(
                            f"entry_prices[{idx}].label='{label}'가 breakout 가격임에도 "
                            f"일반 매수 진입가 라벨을 사용함."
                        )

            # Check if price is within reasonable range
            if current_price and price:
                if price > current_price * 1.5:
                    warnings.append(f"entry_prices[{idx}].price ({price}) is >50% above current price ({current_price})")
                elif price < current_price * 0.3:
                    warnings.append(f"entry_prices[{idx}].price ({price}) is <70% below current price ({current_price})")
    
    if target_prices and isinstance(target_prices, list):
        for idx, target in enumerate(target_prices):
            if not isinstance(target, dict):
                continue
            price = target.get("price")
            if price is None or not isinstance(price, (int, float)):
                warnings.append(f"target_prices[{idx}].price is missing or not a number")
            elif price <= 0:
                warnings.append(f"target_prices[{idx}].price is <= 0")
            
            # Check if price is within reasonable range
            if current_price and price:
                if price < current_price * 0.8:
                    warnings.append(f"target_prices[{idx}].price ({price}) is below current price ({current_price})")
                elif price > current_price * 3:
                    warnings.append(f"target_prices[{idx}].price ({price}) is >3x current price ({current_price}) - extreme target")
    
    if stop_loss and isinstance(stop_loss, dict):
        price = stop_loss.get("price")
        if price is None or not isinstance(price, (int, float)):
            warnings.append("stop_loss.price is missing or not a number")
        elif price <= 0:
            warnings.append("stop_loss.price is <= 0")
        
        # Check if stop loss is below current price
        if current_price and price:
            if price >= current_price:
                warnings.append(f"stop_loss.price ({price}) is >= current price ({current_price}) - illogical")
            elif price < current_price * 0.3:
                warnings.append(f"stop_loss.price ({price}) is <70% below current price ({current_price}) - extreme stop")
    
    return warnings


def suggest_price_scenario_with_ai(
    code: str,
    name: str | None,
    model: str | None,
    confirm: bool,
) -> dict:
    """
    Suggest price scenario using AI (paid API call).
    
    Args:
        code: Stock code (6 digits)
        name: Stock name (optional)
        model: Model to use (optional, defaults to DEFAULT_MODEL)
        confirm: User confirmation (required)
        
    Returns:
        Result dict with status, suggestion, warnings, etc.
    """
    # Normalize code
    code = code.strip().zfill(6)
    
    # Check confirmation
    if not confirm:
        return {
            "status": "confirm_required",
            "message": "비용이 발생할 수 있는 AI 작업입니다. confirm=true로 다시 호출하세요.",
            "estimated_cost_usd": ESTIMATED_COST_USD,
            "saved": False,
        }
    
    # Check API key
    if not ANTHROPIC_API_KEY:
        return {
            "status": "unavailable",
            "message": "AI API key가 설정되어 있지 않습니다. .env에서 ANTHROPIC_API_KEY를 설정하세요.",
            "saved": False,
        }
    
    # Build input pack
    try:
        if build_price_scenario_ai_input_pack is None:
            raise ImportError("price_scenario_ai_input module not available")
        
        input_pack = build_price_scenario_ai_input_pack(code, name)
    except Exception as exc:
        logger.error(f"Failed to build input pack: {exc}", exc_info=True)
        return {
            "status": "error",
            "message": f"입력 pack 생성 실패: {str(exc)}",
            "saved": False,
        }
    
    # Check if input pack has sufficient data
    warnings: list[str] = []
    source_status = input_pack.get("source_status", {})
    
    if source_status.get("current_price") not in ("ok", "ok:fdr", "ok:pykrx_fallback"):
        warnings.append("현재가 조회 실패 - AI 제안이 부정확할 수 있습니다.")
    
    if source_status.get("technical_candidates") != "ok":
        warnings.append("기술적 후보 계산 실패 - AI 제안이 제한적일 수 있습니다.")
    
    # Build prompt
    try:
        prompt = _build_ai_prompt(input_pack)
    except Exception as exc:
        logger.error(f"Failed to build prompt: {exc}", exc_info=True)
        return {
            "status": "error",
            "message": f"AI prompt 생성 실패: {str(exc)}",
            "saved": False,
        }
    
    # Check prompt length
    if len(prompt) > MAX_INPUT_CHARS:
        warnings.append(f"Prompt 길이 {len(prompt)} 초과 (최대 {MAX_INPUT_CHARS}). 일부 내용이 잘릴 수 있습니다.")
        prompt = prompt[:MAX_INPUT_CHARS]
    
    # Select model
    model = model or DEFAULT_MODEL
    if model not in (DEFAULT_MODEL, FALLBACK_MODEL):
        warnings.append(f"Unknown model {model}, using default {DEFAULT_MODEL}")
        model = DEFAULT_MODEL
    
    # Call AI
    try:
        logger.info(f"Calling Anthropic API with model {model} for {code}")
        response = _call_anthropic_api(prompt, model)
        response_text = response.get("content", "")
    except Exception as exc:
        logger.error(f"AI API call failed: {exc}", exc_info=True)
        return {
            "status": "error",
            "message": f"AI API 호출 실패: {str(exc)}",
            "saved": False,
        }
    
    # Parse response
    try:
        suggestion = _parse_ai_response(response_text)
    except Exception as exc:
        logger.error(f"AI response parse failed: {exc}", exc_info=True)
        return {
            "status": "error",
            "message": f"AI 응답 파싱 실패: {str(exc)}",
            "raw_response": response_text[:500],
            "saved": False,
        }
    
    # Validate response
    validation_warnings = _validate_ai_scenario(suggestion, input_pack)
    warnings.extend(validation_warnings)
    
    # Add metadata
    suggestion["model"] = model
    suggestion["estimated_cost_usd"] = ESTIMATED_COST_USD
    suggestion["generated_at"] = datetime.now().isoformat(timespec="seconds")
    
    # Build input pack summary
    input_pack_summary = {
        "used_current_price": input_pack.get("current_price_context", {}).get("current_price"),
        "used_market_regime": input_pack.get("market_context", {}).get("market_regime"),
        "used_investors_risk_score": input_pack.get("investors_risk_context", {}).get("score"),
        "used_technical_candidates_count": len(input_pack.get("technical_candidates", {}).get("entry_price_candidates") or []) + \
                                           len(input_pack.get("technical_candidates", {}).get("target_price_candidates") or []) + \
                                           (1 if input_pack.get("technical_candidates", {}).get("stop_loss_candidate") else 0),
        "used_stock_context": source_status.get("stock_context", "unknown"),
    }
    
    return {
        "status": "ok",
        "suggestion": suggestion,
        "input_pack_summary": input_pack_summary,
        "model": model,
        "estimated_cost_usd": ESTIMATED_COST_USD,
        "saved": False,
        "warnings": warnings,
    }
