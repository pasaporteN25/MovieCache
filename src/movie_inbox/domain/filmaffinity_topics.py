"""[IP7] FilmAffinity topics: what a pasted address is, and what a row may say.

Pure rules, no I/O. A topic ("Ajedrez", "Adopción") is a label FilmAffinity's
editors put on many films; it is a listing, never a work. Recognising its
address here is what keeps it out of the work search: before IP7 pasting one
was routed to FilmAffinity's film resolver, which found nothing and said
nothing.

What a topic row may contribute to identity is fixed here too, so it cannot
drift: its title, its year and its own FilmAffinity film address. The topic's
name, its tags, the row's directors and its type are for showing only
(invariant 3 in CLAUDE.md).
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Any
from urllib.parse import parse_qs, urlparse

from movie_inbox.domain.catalog import external_source_name

TOPIC_PAGE_SIZE = 30
# 90 rows at most, three requests: the cap agreed in the analysis of 2026-10-27.
TOPIC_MAX_PAGES = 3
TOPIC_MAX_ROWS = TOPIC_PAGE_SIZE * TOPIC_MAX_PAGES

KIND_TOPIC = "filmaffinity_topic"
KIND_TOPICS_INDEX = "filmaffinity_topics_index"

MEMBERSHIP_LABELS = {
    "present": "Ya la tenés",
    "missing": "Te falta",
    "review": "Revisar",
}

# The only fields of a topic row that reach catalog_membership.
TOPIC_ROW_IDENTITY_FIELDS = ("title", "year", "filmaffinity_url")

_LANGUAGE_PATH = re.compile(r"^/([a-z]{2})/(topics|movietopic)\.php$", flags=re.IGNORECASE)
_TOPIC_ID = re.compile(r"^\d{1,12}$")


@dataclass(frozen=True)
class FilmAffinityTopicLink:
    """A pasted FilmAffinity address that names a topic or the topic index.

    `url` keeps the country the person pasted, for "Abrir en FilmAffinity";
    presentation parameters (`nodoc`, `orderby`, `chv`, `p`) are dropped, since
    only `topic=ID` names the topic.
    """

    kind: str
    url: str
    topic_id: str = ""

    def to_dict(self) -> dict[str, str]:
        return {"kind": self.kind, "topic_id": self.topic_id, "url": self.url}


def filmaffinity_topic_link(value: Any) -> FilmAffinityTopicLink | None:
    raw = str(value or "").strip()
    if not raw or external_source_name(raw) != "filmaffinity":
        return None
    try:
        parsed = urlparse(raw)
    except ValueError:
        return None
    match = _LANGUAGE_PATH.match(parsed.path)
    if not match:
        return None
    country = match.group(1).casefold()
    page = match.group(2).casefold()
    if page == "topics":
        return FilmAffinityTopicLink(
            kind=KIND_TOPICS_INDEX,
            url=f"https://www.filmaffinity.com/{country}/topics.php",
        )
    topic_values = parse_qs(parsed.query).get("topic", [])
    topic_id = topic_values[0].strip() if topic_values else ""
    if not _TOPIC_ID.match(topic_id):
        return None
    return FilmAffinityTopicLink(
        kind=KIND_TOPIC,
        url=f"https://www.filmaffinity.com/{country}/movietopic.php?topic={topic_id}",
        topic_id=topic_id,
    )


def topic_row_identity(row: Mapping[str, Any]) -> dict[str, str]:
    """What of a topic row is compared against the catalogue, and nothing else."""

    return {
        field_name: str(row.get(field_name) or "").strip()
        for field_name in TOPIC_ROW_IDENTITY_FIELDS
    }


# [IP8] Importing a topic as a private collection (owner's decision of 2026-12-10).
TOPIC_IMPORT_DEFAULT_ROWS = 90
TOPIC_IMPORT_MAX_ROWS = 150
# No more than one request to FilmAffinity every 2 seconds (analysis §3).
TOPIC_REQUEST_INTERVAL_SECONDS = 2.0
TOPIC_ITEM_ID_PREFIX = "filmaffinity:film"
TOPIC_COLLECTION_SOURCE_LABEL = "FilmAffinity"

# The fields of a topic row that an imported item keeps. Posters, average
# ratings, synopses, cast, directors and the topic's own tags never do.
TOPIC_ITEM_FIELDS = ("id", "title", "year", "kind", "filmaffinity_url")

_SERIES_TYPES = ("serie", "miniserie")


def topic_import_limit(value: Any) -> int:
    """How many films one import reads: 90 unless asked, never more than 150."""

    if value is None or value == "":
        return TOPIC_IMPORT_DEFAULT_ROWS
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError("The topic import limit must be a whole number")
    if not 1 <= value <= TOPIC_IMPORT_MAX_ROWS:
        raise ValueError(f"The topic import limit must be between 1 and {TOPIC_IMPORT_MAX_ROWS}")
    return int(value)


def topic_import_item(row: Mapping[str, Any]) -> dict[str, str] | None:
    """The collection item a topic row becomes, or None when it cannot be one.

    Only the facts in TOPIC_ITEM_FIELDS. The id is the FilmAffinity film id, so
    the same film in two imports is the same item. The kind comes from the
    row's type for presentation; it never decides identity (catalog_membership
    does not read it).
    """

    film_id = str(row.get("film_id") or "").strip()
    title = str(row.get("title") or "").strip()
    url = str(row.get("filmaffinity_url") or "").strip()
    if not film_id.isdigit() or not title or not url:
        return None
    types = [str(kind).casefold() for kind in row.get("types") or []]
    series = any(kind.startswith(_SERIES_TYPES) for kind in types)
    return {
        "id": f"{TOPIC_ITEM_ID_PREFIX}{film_id}",
        "title": title,
        "year": str(row.get("year") or "").strip(),
        "kind": "serie" if series else "pelicula",
        "filmaffinity_url": url,
    }


def topic_origin_notice(
    name: str, url: str, imported_on: str, *, partial_rows: int | None = None
) -> str:
    """What every collection imported from a topic says about where it came from."""

    label = f"«{name}»" if name else "sin nombre"
    parts = [
        f"Selección del tema {label} de FilmAffinity ({url}), importada el {imported_on}.",
        "Lista incompleta: FilmAffinity excluye de los temas los documentales "
        "y las fichas sin nota media.",
    ]
    if partial_rows is not None:
        parts.append(
            f"Importación parcial: FilmAffinity cortó la lectura después de {partial_rows} fichas."
        )
    return " ".join(parts)
