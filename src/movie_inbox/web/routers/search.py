"""Search across the personal catalog and external sources.

Shared by Colección (manual add), Curaduría (comparators) and Club (duplicate checks).
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse

from movie_inbox.application.catalog_service import classify_incoming
from movie_inbox.application.search_service import (
    group_external_results,
    rank_catalog_candidates,
    search_catalog_items,
)
from movie_inbox.application.topic_preview_service import (
    TopicPreviewError,
    filmaffinity_topics_index,
    preview_filmaffinity_topic,
)
from movie_inbox.domain.catalog import normalize_item
from movie_inbox.domain.filmaffinity_topics import KIND_TOPIC, filmaffinity_topic_link
from movie_inbox.domain.identity import AuthenticatedIdentity
from movie_inbox.domain.search import external_result_score, parse_search_query
from movie_inbox.infrastructure.external_catalog import (
    external_sources_snapshot,
    filmaffinity_topic_page,
)
from movie_inbox.infrastructure.external_catalog import (
    filmaffinity_topics_index as load_filmaffinity_topics_index,
)
from movie_inbox.web.catalog_api import (
    enrich_selected_result,
    item_from_search_result,
    search_sources,
)
from movie_inbox.web.dependencies import (
    authorized_json,
    require_ready_identity,
    require_token,
    session_catalog_rows,
)

router = APIRouter()


def result_membership(rows: list[dict[str, Any]], result: dict[str, Any]) -> dict[str, Any]:
    """[IP] Si un resultado externo ya está en la colección. Sólo lee, sin red."""

    try:
        incoming = normalize_item(item_from_search_result(result))
    except ValueError:
        return {"state": "missing", "item_id": None}
    verdict, extra = classify_incoming(rows, incoming)
    if verdict in {"duplicate", "strong_match"}:
        return {"state": "present", "item_id": extra.get("existing_id") or None}
    if verdict == "possible_duplicate":
        return {"state": "review", "item_id": None}
    return {"state": "missing", "item_id": None}


@router.get("/api/search", dependencies=[Depends(require_token)])
def search(
    request: Request,
    q: str = "",
    source: str = "all",
    external: bool = True,
    catalog: bool = True,
    membership: bool = False,
    identity: AuthenticatedIdentity = Depends(require_ready_identity),
) -> JSONResponse:
    catalog_results: list[dict[str, Any]] = []
    if catalog:
        _, _, rows = session_catalog_rows(request, identity)
        catalog_results = search_catalog_items(rows, q)
    # [IP7] A FilmAffinity topic (or the topic index) is a listing, not a work:
    # it is announced as such and never sent to the work resolvers.
    topic_link = filmaffinity_topic_link(q)
    results = search_sources(q, source) if external and topic_link is None else []
    intent = parse_search_query(q)
    for result in results:
        result["_search"] = {
            **(result.get("_search") or {}),
            "score": round(external_result_score(intent, result), 1),
        }
    if intent.director_query_key:
        # [Q4] tareas.md: external results carry no `directors` field of
        # their own to check per-row (only single-item metadata fetches
        # populate it, never a source's plain search-result list), so the
        # discovery label is applied once, from the query itself.
        for result in results:
            result["_search"].update(reason="director_match", matched_field="director")
    if membership:
        _, _, member_rows = session_catalog_rows(request, identity)
        for result in results:
            result["_membership"] = result_membership(member_rows, result)
    source_groups = group_external_results(results)
    print(
        f"[catalog-viewer] search query={q!r} source={source} "
        f"catalog={catalog} "
        f"catalog_count={len(catalog_results)} external_count={len(results)} "
        f"result_sources={sorted(set(str(result.get('source') or '') for result in results))}",
        flush=True,
    )
    return JSONResponse(
        {
            "query": q,
            "catalog": {"results": catalog_results, "count": len(catalog_results)},
            "sources": {
                name: {"results": grouped, "count": len(grouped)}
                for name, grouped in source_groups.items()
            },
            "results": results,
            "link": _topic_link_payload(topic_link),
            "external": external_sources_snapshot(),
        }
    )


TOPIC_PREVIEW_PATH = "/api/external/filmaffinity-topic"

_TOPIC_ERROR_STATUS = {
    "not_a_topic": 400,
    "page_out_of_range": 400,
    "rate_limited": 429,
    "not_found": 404,
    "challenge": 503,
    "format_changed": 502,
    "redirected": 502,
    "unavailable": 502,
}


def _topic_link_payload(link: Any) -> dict[str, Any] | None:
    if link is None:
        return None
    return {**link.to_dict(), "preview_path": TOPIC_PREVIEW_PATH}


@router.get(TOPIC_PREVIEW_PATH, dependencies=[Depends(require_token)])
def filmaffinity_topic_preview(
    request: Request,
    url: str = "",
    page: int = 1,
    identity: AuthenticatedIdentity = Depends(require_ready_identity),
) -> JSONResponse:
    """[IP7] A FilmAffinity topic, a page at a time, against the session catalogue.

    Reads only: nothing is written to the catalogue or to collections.
    """

    link = filmaffinity_topic_link(url)
    try:
        if link is None:
            raise TopicPreviewError("not_a_topic", "Ese enlace no es un tema de FilmAffinity.")
        if link.kind == KIND_TOPIC:
            _, _, rows = session_catalog_rows(request, identity)
            payload = preview_filmaffinity_topic(link, page, filmaffinity_topic_page, rows)
        else:
            payload = filmaffinity_topics_index(link, load_filmaffinity_topics_index)
    except TopicPreviewError as error:
        headers = (
            {"Retry-After": str(error.retry_after_seconds)}
            if error.code == "rate_limited" and error.retry_after_seconds
            else None
        )
        return JSONResponse(
            {
                "ok": False,
                "reason": error.code,
                "message": error.message,
                "retry_after_seconds": error.retry_after_seconds,
                "link": _topic_link_payload(link),
            },
            status_code=_TOPIC_ERROR_STATUS.get(error.code, 502),
            headers=headers,
        )
    payload["link"] = _topic_link_payload(link)
    return JSONResponse(payload)


@router.post("/api/search/catalog-candidates")
def search_catalog_candidates(
    request: Request,
    body: dict[str, Any] = Depends(authorized_json),
) -> JSONResponse:
    identity = require_ready_identity(request)
    selected_result = body.get("result")
    raw_result = selected_result if isinstance(selected_result, dict) else body
    enriched = enrich_selected_result(raw_result)
    _, _, rows = session_catalog_rows(request, identity)
    candidates = rank_catalog_candidates(rows, enriched)
    return JSONResponse(
        {
            "candidate": enriched,
            "results": candidates,
            "count": len(candidates),
        }
    )


@router.get("/api/source-health", dependencies=[Depends(require_token)])
def source_health() -> JSONResponse:
    return JSONResponse({"external": external_sources_snapshot()})
