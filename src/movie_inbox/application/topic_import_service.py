"""[IP8] Read a FilmAffinity topic for an import, a page at a time, up to a cap.

Like the preview (IP7), the pages come through an injected loader: this layer
does not import `external` (tests/test_layering.py). Nothing is written here;
`ImportService.create_topic_draft` turns what was read into a draft.

What a read keeps of each row is `topic_import_item`: title, year, kind and the
film's FilmAffinity address. A refusal half-way (a 429, an anti-bot page, a
changed format on page 2) does not discard the pages already read: the read is
returned marked `partial`, with the reason, so the draft says it is incomplete
instead of passing for the whole topic.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from movie_inbox.application.topic_preview_service import TopicPageLoader, TopicPreviewError
from movie_inbox.domain.filmaffinity_topics import (
    KIND_TOPIC,
    TOPIC_PAGE_SIZE,
    FilmAffinityTopicLink,
    topic_import_item,
)


@dataclass(frozen=True)
class TopicImportRead:
    topic_id: str
    name: str
    url: str
    limit: int
    items: tuple[dict[str, str], ...] = field(default_factory=tuple)
    listable_count: int | None = None
    pages_read: int = 0
    partial: bool = False
    partial_reason: str = ""
    partial_message: str = ""


def read_topic_for_import(
    link: FilmAffinityTopicLink,
    limit: int,
    load_page: TopicPageLoader,
    pause: Callable[[], None] = lambda: None,
) -> TopicImportRead:
    """Up to `limit` films of a topic, in FilmAffinity's own order.

    `pause` runs before each page after the first that had to be asked for
    (not one served from the cache), so the site gets one request every couple
    of seconds at most. A failure on page 1 raises TopicPreviewError: there is
    nothing to keep. A failure later returns what was read, marked partial.
    """

    if link.kind != KIND_TOPIC or not link.topic_id:
        raise TopicPreviewError("not_a_topic", "Ese enlace no es un tema de FilmAffinity.")
    pages_wanted = max(1, math.ceil(limit / TOPIC_PAGE_SIZE))
    items: list[dict[str, str]] = []
    seen: set[str] = set()
    name = ""
    listable: int | None = None
    pages_read = 0
    previous_was_fetched = False
    for page in range(1, pages_wanted + 1):
        if previous_was_fetched:
            pause()
        try:
            loaded, cache_hit = load_page(link.topic_id, page)
        except TopicPreviewError as error:
            if page == 1:
                raise
            return TopicImportRead(
                link.topic_id,
                name,
                link.url,
                limit,
                tuple(items),
                listable,
                pages_read,
                partial=True,
                partial_reason=error.code,
                partial_message=error.message,
            )
        previous_was_fetched = not cache_hit
        pages_read += 1
        if page == 1:
            name = str(loaded.get("name") or "")
            count = loaded.get("listable_count")
            listable = count if isinstance(count, int) else None
        for raw in loaded.get("rows") or []:
            item = topic_import_item(raw)
            if item is None or item["id"] in seen:
                continue
            seen.add(item["id"])
            items.append(item)
            if len(items) >= limit:
                break
        last_page = int(loaded.get("last_page") or page)
        if len(items) >= limit or page >= last_page:
            break
    return TopicImportRead(link.topic_id, name, link.url, limit, tuple(items), listable, pages_read)


def topic_read_summary(read: TopicImportRead) -> dict[str, Any]:
    return {
        "topic_id": read.topic_id,
        "name": read.name,
        "url": read.url,
        "limit": read.limit,
        "rows_read": len(read.items),
        "listable_count": read.listable_count,
        "pages_read": read.pages_read,
        "partial": read.partial,
        "partial_reason": read.partial_reason,
        "partial_message": read.partial_message,
    }
