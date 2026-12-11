"""[IP7] Preview a FilmAffinity topic against the catalogue, without writing anything.

The page itself comes through an injected loader (this layer does not import
`external`, tests/test_layering.py). Each row is compared with the same rule a
collection uses -- `catalog_membership` over a `CatalogComparisonIndex` -- and
with nothing else: only the row's title, year and FilmAffinity address reach
it (`topic_row_identity`). The topic's name, its tags, the directors and the
type a row shows never decide identity (invariant 3).
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from typing import Any

from movie_inbox.domain.filmaffinity_topics import (
    KIND_TOPIC,
    KIND_TOPICS_INDEX,
    MEMBERSHIP_LABELS,
    TOPIC_MAX_PAGES,
    TOPIC_MAX_ROWS,
    TOPIC_PAGE_SIZE,
    FilmAffinityTopicLink,
    topic_row_identity,
)
from movie_inbox.domain.work_identity import CatalogComparisonIndex, catalog_membership

# What FilmAffinity itself says under every topic list.
INCOMPLETE_NOTICE = (
    "Lista incompleta: FilmAffinity excluye de los temas los documentales "
    "y las fichas sin nota media."
)
REVIEW_CANDIDATES_SHOWN = 3

TopicPageLoader = Callable[[str, int], tuple[Mapping[str, Any], bool]]
TopicsIndexLoader = Callable[[], tuple[Mapping[str, Any], bool]]


class TopicPreviewError(Exception):
    """The topic could not be shown, with a stable code and a message for a person.

    Codes: not_a_topic, page_out_of_range, rate_limited, challenge,
    format_changed, redirected, not_found, unavailable.
    """

    def __init__(self, code: str, message: str, retry_after_seconds: int = 0) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.retry_after_seconds = retry_after_seconds


def preview_filmaffinity_topic(
    link: FilmAffinityTopicLink,
    page: int,
    load_page: TopicPageLoader,
    catalog_items: Sequence[Mapping[str, Any]],
) -> dict[str, Any]:
    if link.kind != KIND_TOPIC or not link.topic_id:
        raise TopicPreviewError("not_a_topic", "Ese enlace no es un tema de FilmAffinity.")
    if not 1 <= page <= TOPIC_MAX_PAGES:
        raise TopicPreviewError(
            "page_out_of_range",
            f"La vista previa muestra hasta {TOPIC_MAX_ROWS} fichas ({TOPIC_MAX_PAGES} páginas).",
        )
    loaded, cache_hit = load_page(link.topic_id, page)
    prepared = CatalogComparisonIndex(catalog_items)
    counts = {"present": 0, "missing": 0, "review": 0}
    rows = []
    for raw in loaded.get("rows") or []:
        membership = _membership(raw, prepared)
        counts[membership["state"]] += 1
        rows.append(_row(raw, membership))
    last_page = int(loaded.get("last_page") or page)
    more_on_site = last_page > page
    next_page = page + 1 if more_on_site and page < TOPIC_MAX_PAGES else None
    return {
        "ok": True,
        "kind": KIND_TOPIC,
        "topic": {
            "id": link.topic_id,
            "name": str(loaded.get("name") or ""),
            "url": link.url,
            "listable_count": loaded.get("listable_count"),
            "topic_count": loaded.get("topic_count"),
        },
        "notice": INCOMPLETE_NOTICE,
        "page": page,
        "page_size": TOPIC_PAGE_SIZE,
        "max_rows": TOPIC_MAX_ROWS,
        "next_page": next_page,
        "limit_reached": more_on_site and next_page is None,
        "counts": counts,
        "rows": rows,
        "cache_hit": cache_hit,
    }


def filmaffinity_topics_index(
    link: FilmAffinityTopicLink, load_index: TopicsIndexLoader
) -> dict[str, Any]:
    if link.kind != KIND_TOPICS_INDEX:
        raise TopicPreviewError("not_a_topic", "Ese enlace no es el índice de temas.")
    loaded, cache_hit = load_index()
    topics = [
        {
            "id": str(topic.get("topic_id") or ""),
            "name": str(topic.get("name") or ""),
            "count": topic.get("count"),
            "url": f"https://www.filmaffinity.com/es/movietopic.php?topic={topic.get('topic_id')}",
        }
        for topic in loaded.get("topics") or []
        if isinstance(topic, Mapping) and topic.get("topic_id")
    ]
    return {
        "ok": True,
        "kind": KIND_TOPICS_INDEX,
        "url": link.url,
        "topics": topics,
        "cache_hit": cache_hit,
    }


def _membership(raw: Mapping[str, Any], prepared: CatalogComparisonIndex) -> dict[str, Any]:
    identity = topic_row_identity(raw)
    if not identity["title"]:
        verdict: dict[str, Any] = {"state": "review", "item_id": "", "candidates": []}
    else:
        verdict = catalog_membership(identity, prepared)
        if verdict["state"] == "missing" and not identity["year"]:
            # A title with no year is not enough to say "you do not have it".
            verdict = {**verdict, "state": "review"}
    return {
        "state": verdict["state"],
        "label": MEMBERSHIP_LABELS[verdict["state"]],
        "item_id": verdict.get("item_id") or None,
        "candidates": [
            {
                "id": str(candidate.get("id") or ""),
                "title": str(candidate.get("title") or ""),
                "year": str(candidate.get("year") or ""),
            }
            for candidate in (verdict.get("candidates") or [])[:REVIEW_CANDIDATES_SHOWN]
        ],
    }


def _row(raw: Mapping[str, Any], membership: dict[str, Any]) -> dict[str, Any]:
    film_id = str(raw.get("film_id") or "").strip()
    return {
        "position": raw.get("position"),
        "title": str(raw.get("title") or ""),
        "year": str(raw.get("year") or ""),
        "directors": [str(name) for name in raw.get("directors") or []],
        "types": [str(kind) for kind in raw.get("types") or []],
        "filmaffinity_id": f"film{film_id}" if film_id else "",
        "filmaffinity_url": str(raw.get("filmaffinity_url") or ""),
        "membership": membership,
    }
