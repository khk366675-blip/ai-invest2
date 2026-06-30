"""
ai_enrichment.py
----------------
AI Enrichment 모듈 (COST-2 수정).
Basic Factsheet를 기존 유료 pipeline으로 full enriched Factsheet 생성.

핵심 원칙:
- 사용자 명시적 승인 없이는 절대 실행 안 됨
- source_hash 기반 재실행 필요 여부 판단
- 비용 추정 제공
- 실패 시 기존 Factsheet 보존
- COST 이전의 기존 유료 pipeline 경로 사용 (build_one + save_stock_note)
"""
import json
import logging
from datetime import datetime
from pathlib import Path
from typing import Optional, Dict, Any

import config
from stock_db.source_hash import generate_source_hash

try:
    import yaml
except Exception:  # pragma: no cover - PyYAML is available in normal app/test envs
    yaml = None

logger = logging.getLogger(__name__)

# 모델별 단가 (USD per 1M tokens, 2026-05 기준 추정)
MODEL_PRICING = {
    "claude-haiku-4-5-20251001": {
        "input": 0.25,
        "output": 1.25,
    },
    "claude-sonnet-4-20250514": {
        "input": 3.0,
        "output": 15.0,
    },
}

DEFAULT_MODEL = "claude-haiku-4-5-20251001"


def get_factsheet_enrichment_state(factsheet_path: Path | None) -> Dict[str, Any]:
    """
    Read Factsheet frontmatter and classify AI enrichment state.

    This is a free, filesystem-only check. It must never call AI APIs.
    """
    if factsheet_path is None or not isinstance(factsheet_path, Path):
        return {
            "factsheet_exists": False,
            "factsheet_type": "unknown",
            "is_enriched": False,
            "ai_enrichment_used": False,
            "metadata_parse_ok": False,
            "metadata": {},
            "warnings": ["Factsheet 파일을 찾을 수 없습니다."],
        }

    if not factsheet_path.exists():
        return {
            "factsheet_exists": False,
            "factsheet_type": "unknown",
            "is_enriched": False,
            "ai_enrichment_used": False,
            "metadata_parse_ok": False,
            "metadata": {},
            "warnings": ["Factsheet 파일을 찾을 수 없습니다."],
        }

    warnings: list[str] = []
    try:
        content = factsheet_path.read_text(encoding="utf-8")
        metadata = _parse_factsheet_metadata(content)
    except Exception as exc:
        return {
            "factsheet_exists": True,
            "factsheet_type": "unknown",
            "is_enriched": False,
            "ai_enrichment_used": False,
            "metadata_parse_ok": False,
            "metadata": {},
            "warnings": [f"Factsheet metadata 파싱 실패: {exc}"],
        }

    if not metadata:
        warnings.append("Factsheet metadata가 없거나 비어 있습니다.")

    factsheet_type = str(metadata.get("factsheet_type") or "unknown").strip().lower()
    if factsheet_type not in {"basic", "enriched"}:
        factsheet_type = "unknown"

    nested = metadata.get("ai_enrichment")
    nested = nested if isinstance(nested, dict) else {}
    flat_used = _as_bool(metadata.get("ai_enrichment_used"))
    nested_used = _as_bool(nested.get("used"))
    generated_at = (
        _clean_optional_text(metadata.get("ai_enrichment_generated_at"))
        or _clean_optional_text(nested.get("generated_at"))
    )
    model = (
        _clean_optional_text(metadata.get("ai_enrichment_model"))
        or _clean_optional_text(nested.get("model"))
    )
    ai_source_hash = (
        _clean_optional_text(metadata.get("ai_enrichment_source_hash"))
        or _clean_optional_text(nested.get("source_hash"))
    )
    data_source_hash = _clean_optional_text(metadata.get("data_source_hash"))

    ai_enrichment_used = flat_used or nested_used
    is_enriched = factsheet_type == "enriched" or ai_enrichment_used or bool(generated_at)

    if is_enriched and factsheet_type == "unknown":
        factsheet_type = "enriched"

    needs_rerun: bool | None
    if not is_enriched:
        cache_status = "not_enriched"
        needs_rerun = False
        status_label = "AI 보강 안 됨"
    elif data_source_hash and ai_source_hash:
        if data_source_hash == ai_source_hash:
            cache_status = "source_unchanged"
            needs_rerun = False
            status_label = "AI 보강 완료"
        else:
            cache_status = "source_changed"
            needs_rerun = True
            status_label = "기초 데이터 변경으로 재보강 가능"
    else:
        cache_status = "enriched_unknown_source"
        needs_rerun = None
        status_label = "AI 보강 완료"
        warnings.append("AI 보강 source_hash 비교 정보가 부족합니다.")

    return {
        "factsheet_exists": True,
        "factsheet_type": factsheet_type,
        "is_enriched": is_enriched,
        "ai_enrichment_used": ai_enrichment_used,
        "metadata_parse_ok": bool(metadata),
        "metadata": metadata,
        "generated_at": generated_at,
        "model": model,
        "data_source_hash": data_source_hash,
        "ai_source_hash": ai_source_hash,
        "cache_status": cache_status,
        "needs_rerun": needs_rerun,
        "status_label": status_label,
        "warnings": warnings,
    }


def get_enrichment_status(code: str, factsheet_path: Path) -> Dict[str, Any]:
    """
    AI 보강 가능 상태 조회 (무료, 유료 API 호출 없음).
    
    Args:
        code: 종목코드
        factsheet_path: Factsheet 파일 경로
        
    Returns:
        status dict
    """
    if not config.FACTSHEET_AI_ENRICHMENT_ENABLED:
        return {
            "ok": False,
            "code": code,
            "factsheet_exists": factsheet_path.exists(),
            "can_run": False,
            "cache_status": "disabled",
            "warnings": ["FACTSHEET_AI_ENRICHMENT_ENABLED=false. .env에서 활성화 필요."],
        }
    
    if not factsheet_path.exists():
        return {
            "ok": False,
            "code": code,
            "factsheet_exists": False,
            "can_run": False,
            "cache_status": "factsheet_missing",
            "warnings": ["Factsheet 파일이 없습니다. 먼저 Basic Factsheet를 생성하세요."],
        }
    
    state = get_factsheet_enrichment_state(factsheet_path)
    metadata = state.get("metadata") if isinstance(state.get("metadata"), dict) else {}
    factsheet_type = state.get("factsheet_type", "unknown")
    current_source_hash = state.get("data_source_hash")
    has_enrichment = bool(state.get("is_enriched"))
    previous_source_hash = state.get("ai_source_hash")
    cache_status = str(state.get("cache_status") or "not_enriched")
    
    # 비용 추정 (full paid pipeline 기준)
    model = DEFAULT_MODEL
    estimated_input_tokens = 50000  # 공시/뉴스 본문 + 사업보고서 섹션
    estimated_output_tokens = 8000  # AI 요약 + 각종 분석 섹션
    estimated_cost = _estimate_cost(model, estimated_input_tokens, estimated_output_tokens)
    
    return {
        "ok": True,
        "code": code,
        "name": metadata.get("종목명", ""),
        "factsheet_exists": True,
        "has_factsheet": True,
        "factsheet_type": factsheet_type,
        "has_enrichment": has_enrichment,
        "is_enriched": has_enrichment,
        "ai_enrichment_used": bool(state.get("ai_enrichment_used")),
        "can_run": True,
        "cache_status": cache_status,
        "source_hash": current_source_hash,
        "data_source_hash": current_source_hash,
        "previous_enrichment_source_hash": previous_source_hash,
        "ai_source_hash": previous_source_hash,
        "generated_at": state.get("generated_at"),
        "needs_rerun": state.get("needs_rerun"),
        "status_label": state.get("status_label"),
        "model": model,
        "estimated_input_tokens": estimated_input_tokens,
        "estimated_output_tokens": estimated_output_tokens,
        "estimated_cost": estimated_cost,
        "enrichment_targets": [
            "AI 공시/뉴스 분석",
            "AI 요약",
            "재무 시계열",
            "밸류에이션 밴드",
            "사업부문 매출 구성",
            "지배구조 정보",
            "동종업계 분석",
            "고객집중도 분석",
            "데이터 품질 점검",
        ],
        "warnings": state.get("warnings") or [],
    }


def run_ai_enrichment(
    code: str,
    factsheet_path: Path,
    confirm: bool = False,
    force: bool = False,
    model: Optional[str] = None,
) -> Dict[str, Any]:
    """
    AI 보강 실행 (유료 API 호출).
    기존 유료 pipeline 경로 사용: build_one(basic_only=False) + save_stock_note()
    
    Args:
        code: 종목코드
        factsheet_path: Factsheet 파일 경로
        confirm: 사용자 승인 (True 필수)
        force: 강제 재실행 (source_hash 동일해도 실행)
        model: 사용할 모델 (현재 미사용, 향후 확장용)
        
    Returns:
        result dict
    """
    # 1. 승인 확인
    if not confirm:
        return {
            "ok": False,
            "code": code,
            "error": "confirm=true 필수. 사용자 승인이 필요합니다.",
        }
    
    # 2. 환경변수 확인
    if not config.FACTSHEET_AI_ENRICHMENT_ENABLED:
        return {
            "ok": False,
            "code": code,
            "error": "FACTSHEET_AI_ENRICHMENT_ENABLED=false. .env에서 활성화 필요.",
        }
    
    # 3. API key 확인
    if not config.ANTHROPIC_API_KEY:
        return {
            "ok": False,
            "code": code,
            "error": "ANTHROPIC_API_KEY 없음. .env에서 설정 필요.",
        }
    
    # 4. Factsheet 존재 확인
    if not factsheet_path.exists():
        return {
            "ok": False,
            "code": code,
            "error": "Factsheet 파일이 없습니다. 먼저 Basic Factsheet를 생성하세요.",
        }
    
    # 5. Factsheet metadata 파싱
    content = factsheet_path.read_text(encoding="utf-8")
    metadata = _parse_factsheet_metadata(content)
    
    state = get_factsheet_enrichment_state(factsheet_path)
    current_source_hash = state.get("data_source_hash")
    previous_source_hash = state.get("ai_source_hash")
    stock_name = metadata.get("종목명", "")
    
    if not stock_name:
        return {
            "ok": False,
            "code": code,
            "error": "Factsheet에서 종목명을 찾을 수 없습니다.",
        }
    
    # 6. source_hash 동일 + force=false면 재실행 금지
    if not force and current_source_hash and previous_source_hash:
        if current_source_hash == previous_source_hash:
            return {
                "ok": False,
                "code": code,
                "error": "원자료 변경 없음. 재보강 불필요. force=true로 강제 실행 가능.",
                "cache_status": "source_unchanged",
            }
    
    # 7. 기존 Basic Factsheet 백업
    backup_path = factsheet_path.with_suffix(".md.backup")
    try:
        backup_path.write_text(content, encoding="utf-8")
        logger.info(f"[{code}] Basic Factsheet 백업 완료: {backup_path}")
    except Exception as e:
        logger.warning(f"[{code}] 백업 실패: {e}")
    
    # 8. 기존 유료 pipeline 실행
    try:
        logger.info(f"[{code}] AI 보강 시작 (full paid pipeline)")
        
        # ── COST 이전의 기존 유료 pipeline 경로 ──
        # build_one(basic_only=False) → save_stock_note()
        from stock_db.main import build_one
        from obsidian.writer import save_stock_note
        
        # basic_only=False로 유료 pipeline 실행
        result = build_one(stock_name, basic_only=False)
        
        if not result:
            raise ValueError(f"build_one() 실패: {stock_name}")
        
        # 새 source_hash 생성
        new_source_hash = generate_source_hash(result)
        
        # Full enriched factsheet 생성 (metadata 포함)
        # save_stock_note는 이미 enriched factsheet를 완전히 생성함
        # 별도 metadata 업데이트 불필요
        output_path = save_stock_note(result)
        
        # metadata에 ai_enrichment 정보 추가
        _update_enriched_metadata(output_path, new_source_hash, DEFAULT_MODEL)
        
        logger.info(f"[{code}] AI 보강 완료: {output_path}")
        
        # 백업 파일 삭제 (성공 시)
        if backup_path.exists():
            backup_path.unlink()
        
        return {
            "ok": True,
            "code": code,
            "message": "AI 기초자료 보강 완료 (full enriched factsheet)",
            "factsheet_type": "enriched",
            "model": DEFAULT_MODEL,
            "sections_added": [
                "AI 공시/뉴스 분석",
                "AI 요약",
                "재무 시계열",
                "밸류에이션 밴드",
                "사업부문 매출 구성",
                "지배구조 정보",
                "동종업계 분석",
                "고객집중도 분석",
                "데이터 품질 점검",
            ],
            "generated_at": datetime.now().isoformat(timespec="seconds"),
        }
        
    except Exception as e:
        logger.error(f"[{code}] AI 보강 실패: {e}", exc_info=True)
        
        # 실패 시 백업에서 복원
        if backup_path.exists():
            try:
                backup_content = backup_path.read_text(encoding="utf-8")
                factsheet_path.write_text(backup_content, encoding="utf-8")
                logger.info(f"[{code}] Basic Factsheet 복원 완료")
                backup_path.unlink()
            except Exception as restore_err:
                logger.error(f"[{code}] 복원 실패: {restore_err}")
        
        return {
            "ok": False,
            "code": code,
            "error": f"AI 보강 실패: {str(e)}",
        }


def _parse_factsheet_metadata(content: str) -> Dict[str, Any]:
    """Factsheet YAML frontmatter 파싱."""
    if not content.startswith("---"):
        return {}
    
    parts = content.split("---", 2)
    if len(parts) < 3:
        return {}
    
    frontmatter = parts[1]
    if yaml is not None:
        try:
            loaded = yaml.safe_load(frontmatter) or {}
            return loaded if isinstance(loaded, dict) else {}
        except Exception:
            pass

    metadata = {}
    
    # 간단한 YAML 파싱 (nested dict 지원)
    current_dict = metadata
    stack = [metadata]
    
    for line in frontmatter.split("\n"):
        line = line.rstrip()
        if not line or line.startswith("#"):
            continue
        
        # 들여쓰기 레벨 계산
        indent = len(line) - len(line.lstrip())
        line = line.strip()
        
        if ":" in line:
            key, value = line.split(":", 1)
            key = key.strip()
            value = value.strip()
            
            # nested dict 시작
            if not value:
                new_dict = {}
                current_dict[key] = new_dict
                stack.append(new_dict)
                current_dict = new_dict
            else:
                # 값 파싱
                if value.lower() in ("true", "false"):
                    value = value.lower() == "true"
                elif value.lower() == "null":
                    value = None
                elif value.startswith('"') and value.endswith('"'):
                    value = value[1:-1]
                else:
                    try:
                        value = float(value) if "." in value else int(value)
                    except ValueError:
                        pass
                
                current_dict[key] = value
    
    return metadata


def _as_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    text = str(value or "").strip().lower()
    return text in {"true", "1", "yes", "y"}


def _clean_optional_text(value: Any) -> str | None:
    if isinstance(value, datetime):
        return value.isoformat(timespec="seconds")
    text = str(value or "").strip()
    if not text or text.lower() in {"none", "null", "nan"}:
        return None
    return text


def _estimate_cost(model: str, input_tokens: int, output_tokens: int) -> float:
    """비용 추정 (USD)."""
    if model not in MODEL_PRICING:
        return 0.0
    
    pricing = MODEL_PRICING[model]
    input_cost = (input_tokens / 1_000_000) * pricing["input"]
    output_cost = (output_tokens / 1_000_000) * pricing["output"]
    
    return round(input_cost + output_cost, 4)


def _update_enriched_metadata(factsheet_path: Path, source_hash: str, model: str) -> None:
    """
    Enriched factsheet의 metadata 업데이트.
    Flat key 구조 사용 (nested object 회피).
    """
    try:
        content = factsheet_path.read_text(encoding="utf-8")
        
        if not content.startswith("---\n"):
            logger.warning(f"Factsheet에 YAML frontmatter가 없습니다: {factsheet_path}")
            return
        
        parts = content.split("---", 2)
        if len(parts) < 3:
            logger.warning(f"Factsheet YAML frontmatter 파싱 실패: {factsheet_path}")
            return
        
        frontmatter = parts[1].strip()
        body = parts[2]
        
        # Parse existing frontmatter
        metadata = {}
        for line in frontmatter.split("\n"):
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            if ":" in line:
                key, value = line.split(":", 1)
                key = key.strip()
                value = value.strip()
                
                # 값 타입 복원
                if not value:
                    # 빈 값은 None
                    metadata[key] = None
                elif value.lower() in ("true", "false"):
                    # bool
                    metadata[key] = value.lower() == "true"
                elif value.lower() == "null":
                    # null
                    metadata[key] = None
                elif value.startswith('"') and value.endswith('"'):
                    # quoted string - 따옴표 제거
                    metadata[key] = value[1:-1]
                elif value.startswith('[') and value.endswith(']'):
                    # list - 그대로 유지 (JSON 형식)
                    try:
                        metadata[key] = json.loads(value)
                    except:
                        metadata[key] = value
                else:
                    # 숫자 또는 일반 문자열
                    try:
                        if "." in value:
                            metadata[key] = float(value)
                        else:
                            metadata[key] = int(value)
                    except ValueError:
                        metadata[key] = value
        
        # Update metadata with flat keys
        now_iso = datetime.now().isoformat(timespec="seconds")
        metadata["factsheet_type"] = "enriched"
        metadata["ai_enrichment_used"] = True  # bool로 저장
        metadata["ai_enrichment_model"] = model
        metadata["ai_enrichment_generated_at"] = now_iso  # ISO string (quote될 것)
        metadata["ai_enrichment_source_hash"] = source_hash
        metadata["ai_enrichment_estimated_cost"] = None  # None으로 저장 (null 또는 빈 값)
        
        # Remove old nested ai_enrichment if exists
        keys_to_remove = []
        for key in metadata.keys():
            if key.startswith("ai_enrichment") and key not in [
                "ai_enrichment_used",
                "ai_enrichment_model",
                "ai_enrichment_generated_at",
                "ai_enrichment_source_hash",
                "ai_enrichment_estimated_cost",
            ]:
                keys_to_remove.append(key)
        for key in keys_to_remove:
            del metadata[key]
        
        # Render frontmatter
        from obsidian.writer_basic import _render_frontmatter
        frontmatter_text = _render_frontmatter(metadata)
        
        # Reassemble with proper spacing
        updated_content = f"---\n{frontmatter_text}\n---\n{body}"
        
        # Write to temp file first
        temp_path = factsheet_path.with_suffix(".md.tmp")
        temp_path.write_text(updated_content, encoding="utf-8")
        
        # Replace original
        temp_path.replace(factsheet_path)
        
        logger.info(f"Enriched metadata 업데이트 완료: {factsheet_path}")
        
    except Exception as e:
        logger.error(f"Enriched metadata 업데이트 실패: {e}", exc_info=True)
        raise
