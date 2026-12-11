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
