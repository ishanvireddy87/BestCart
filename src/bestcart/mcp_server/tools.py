"""The MCP tools as plain functions over the API's Service, so they can be tested directly.

Every result is JSON with integer paise and live/synthetic labels. Expected failures raise
ValueError, which the MCP layer reports to the client as a tool error.
"""

from datetime import date
from typing import Any

from fastapi import HTTPException

from bestcart.api.app import ModelNotConfigured, Service


def list_platforms(service: Service) -> dict[str, Any]:
    adapters = service.deps.adapters
    return {
        "platforms": [
            {"platform": name, "synthetic": adapters[name].synthetic} for name in sorted(adapters)
        ]
    }


def compare_prices(
    service: Service,
    request_text: str = "",
    as_of: str | None = None,
    thread_id: str | None = None,
    answer: str | None = None,
) -> dict[str, Any]:
    """Start a comparison, or continue one that asked a question (thread_id plus answer)."""
    if (thread_id is None) != (answer is None):
        raise ValueError("thread_id and answer must be given together")
    if thread_id is None and not request_text.strip():
        raise ValueError("request_text is required")
    try:
        if thread_id is not None:
            response = service.answer(thread_id, str(answer))
        else:
            response = service.compare(request_text, date.fromisoformat(as_of) if as_of else None)
    except HTTPException as exc:
        raise ValueError(exc.detail) from exc
    except ModelNotConfigured as exc:
        raise ValueError(f"model not configured: {exc}") from exc
    return response.model_dump(mode="json")


def explain_ranking(service: Service, history_id: int) -> dict[str, Any]:
    """A saved comparison with each platform's extra cost over the cheapest. No model call."""
    try:
        record = service.history_item(history_id)
    except HTTPException as exc:
        raise ValueError(exc.detail) from exc
    totals = [p.total_paise for p in record.platforms if p.total_paise is not None]
    cheapest = min(totals, default=None)
    ranking = []
    rank = 0
    for platform in record.platforms:
        total = platform.total_paise
        if total is not None:
            rank += 1
        ranking.append(
            {
                "rank": None if total is None else rank,
                "platform": platform.platform,
                "synthetic": platform.synthetic,
                "total_paise": total,
                "extra_vs_cheapest_paise": None if total is None else total - cheapest,
                "missing": list(platform.missing),
                "problem": platform.problem,
            }
        )
    return {
        "history_id": history_id,
        "request_text": record.request_text,
        "as_of": record.as_of.isoformat(),
        "explanation": record.explanation,
        "explanation_source": record.explanation_source,
        "ranking": ranking,
        "warnings": list(record.warnings),
        "data": {
            "live": sorted(p.platform for p in record.platforms if not p.synthetic),
            "synthetic": sorted(p.platform for p in record.platforms if p.synthetic),
        },
    }
