"""Registry for official macro event source fetchers."""

from __future__ import annotations

from datetime import datetime
from typing import Callable

from events.macro_sources.bls_cpi import fetch_bls_cpi_events
from events.macro_sources.bok_mpc import fetch_bok_mpc_events
from events.macro_sources.fed_fomc import fetch_fed_fomc_events
from events.macro_sources.schema import normalize_macro_event, validate_macro_event

FETCHERS: dict[str, Callable[[], dict]] = {
    "bls_cpi": fetch_bls_cpi_events,
    "fed_fomc": fetch_fed_fomc_events,
    "bok_mpc": fetch_bok_mpc_events,
}


def _now_iso() -> str:
    return datetime.now().isoformat(timespec="seconds")


def list_macro_sources() -> list[str]:
    return ["bls_cpi", "fed_fomc", "bok_mpc"]


def fetch_all_macro_sources(enabled_sources: list[str] | None = None) -> dict:
    requested = enabled_sources if enabled_sources is not None else list_macro_sources()
    result = {
        "generated_at": _now_iso(),
        "sources": {},
        "events": [],
        "warnings": [],
    }

    for source in requested:
        source_name = str(source or "").strip()
        fetcher = FETCHERS.get(source_name)
        if fetcher is None:
            result["warnings"].append(f"Unknown macro source ignored: {source_name}")
            continue

        accepted_events = []
        source_warnings = []
        status = "error"
        try:
            payload = fetcher()
            if not isinstance(payload, dict):
                raise ValueError("fetcher returned non-dict payload")
            status = str(payload.get("status") or "unknown")
            source_warnings.extend(str(w) for w in payload.get("warnings") or [] if str(w).strip())

            for index, raw_event in enumerate(payload.get("events") or []):
                normalized = normalize_macro_event(raw_event)
                ok, errors = validate_macro_event(normalized)
                if not ok:
                    source_warnings.append(
                        f"{source_name} event {index} validation failed: {'; '.join(errors)}"
                    )
                    continue
                accepted_events.append(normalized)
        except Exception as exc:
            source_warnings.append(f"{source_name} fetch failed: {exc}")
            status = "error"

        result["sources"][source_name] = {
            "status": status,
            "event_count": len(accepted_events),
            "warnings": source_warnings,
        }
        result["events"].extend(accepted_events)
        result["warnings"].extend(source_warnings)

    return result

