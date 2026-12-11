"""FilmAffinity search client, and the reader of its topic pages ([IP7])."""

from __future__ import annotations

import re
from html.parser import HTMLParser
from typing import Any
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, quote, urljoin, urlparse

from movie_inbox.domain.catalog import external_source_name
from movie_inbox.domain.filmaffinity_topics import TOPIC_PAGE_SIZE
from movie_inbox.domain.search import parse_search_query
from movie_inbox.domain.titles import infer_year
from movie_inbox.external.common import (
    clean_text,
    fetch_text,
    fetch_text_and_final_url,
    retry_after_seconds,
)
from movie_inbox.external.query_variants import (
    VARIANT_RETRY_TIMEOUT_SECONDS,
    alias_variants,
    needs_alias_retry,
    with_alias_identity,
)

_FILM_PATH = re.compile(r"^/([a-z]{2})/film(\d+)\.html$", flags=re.IGNORECASE)


class FilmAffinityAdapter:
    name = "filmaffinity"
    label = "FilmAffinity"

    def search(self, query: str) -> list[dict[str, Any]]:
        intent = parse_search_query(query)
        if intent.source == self.name:
            return self._from_pasted_url(intent.canonical_url)
        if intent.source:
            return []
        search_text = intent.title or intent.director_query or query
        results = self._fetch(search_text)
        if not needs_alias_retry(intent, results):
            return results
        # [Q3] tareas.md: the only source with no fallback of its own -- a
        # Wikidata-confirmed alias (prioritized towards its Spanish market
        # title, see query_variants._priority_order) gets one retry each.
        for variant in alias_variants(self.name, search_text):
            try:
                found = self._fetch(variant.title, timeout=VARIANT_RETRY_TIMEOUT_SECONDS)
            except Exception:
                continue
            # The row comes back titled in Spanish and is about to be scored
            # against a query that is not: carry the alias across or the retry
            # finds the film and the floor throws it away.
            annotated = with_alias_identity(found, variant)
            if not needs_alias_retry(intent, annotated):
                return annotated
        return results

    def _from_pasted_url(self, canonical: str) -> list[dict[str, Any]]:
        """[IP] A pasted film address resolves to that film only, never a listing."""
        match = _FILM_PATH.match(urlparse(canonical).path)
        if not match:
            return []
        page_url = f"https://www.filmaffinity.com/{match.group(1)}/film{match.group(2)}.html"
        single = _result_from_film_page(fetch_text(page_url))
        if single is None:
            return []
        single["url"] = page_url
        return [single]

    def _fetch(self, text: str, timeout: float = 8.0) -> list[dict[str, Any]]:
        body = fetch_text(
            f"https://www.filmaffinity.com/es/search.php?stext={quote(text)}",
            timeout=timeout,
        )
        single = _result_from_film_page(body)
        if single is not None:
            return [single]
        parser = FilmAffinityParser()
        parser.feed(body)
        return parser.results[:8]


class FilmAffinityParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.results: list[dict[str, Any]] = []
        self.current_href = ""
        self.capture_title = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = {key.lower(): value or "" for key, value in attrs}
        href = attributes.get("href", "")
        if tag == "a" and "/film" in href:
            self.current_href = href
            self.capture_title = True
        if tag in {"div", "span"} and "mc-title" in attributes.get("class", ""):
            self.capture_title = True

    def handle_endtag(self, tag: str) -> None:
        if tag == "a":
            self.capture_title = False

    def handle_data(self, data: str) -> None:
        title = clean_text(data)
        url = self.absolute_url(self.current_href)
        if not self.capture_title or not self.current_href or len(title) < 2:
            return
        if any(existing["url"] == url for existing in self.results):
            return
        self.results.append(
            {
                "source": "filmaffinity",
                "title": title,
                "original_title": "",
                "spanish_title": title,
                "english_title": "",
                "alternative_titles": [],
                "year": infer_year(title),
                "url": url,
                "description": "",
            }
        )

    @staticmethod
    def absolute_url(href: str) -> str:
        return href if href.startswith("http") else "https://www.filmaffinity.com" + href


def _result_from_film_page(body: str) -> dict[str, Any] | None:
    """One result from a search that resolved straight to a film's own page.

    Measured against the live site, not assumed: searching "Sen to Chihiro no
    kamikakushi" or "Addio zio Tom" does not return a listing at all -- the
    site serves the film's page. Reading that page with the listing parser
    produced its navigation ("Ficha", "Imagenes") and its related-films rail
    as if they were search results, so the film Movie Inbox was looking for
    arrived titled "Ficha" and scored 10.2, under the 28.0 relevance floor.
    Every other row was a different Ghibli film. The source had the answer at
    the top of the response and contributed nothing.

    The page says what it is, so this reads it with the parser that already
    exists for it, which recovers the original title -- the one field that
    makes such a row score at all against a query in its own language.
    """

    parser = FilmAffinityMetadataParser()
    parser.feed(body)
    if not parser.is_film_page:
        return None
    title = parser.display_title or parser.original_title
    if not title:
        return None
    return {
        "source": "filmaffinity",
        "title": title,
        "original_title": parser.original_title,
        "spanish_title": parser.display_title,
        "english_title": "",
        "alternative_titles": [],
        "year": parser.year or infer_year(title),
        "url": parser.canonical_film_url,
        "description": parser.description,
    }


class FilmAffinityMetadataParser(HTMLParser):
    """Reads the schema.org microdata on a FilmAffinity film detail page.

    Most fields (year, genre, cast, director, synopsis) carry an itemprop
    attribute. "Titulo original" and "Guion" (writers) do not -- those are
    read positionally, by pairing each <dt> label with the <dd> that follows.
    """

    _NAME_TARGETS = {"director": "directors", "actor": "cast"}

    # A search that resolves to a single film does not return a listing: the
    # site serves the film's own page, which says so in its Open Graph tags
    # (og:type "video.", og:url the film's canonical address). Capturing them
    # is what lets a caller tell the two responses apart.
    _FILM_PAGE_URL = re.compile(r"^https://www\.filmaffinity\.com/[a-z]{2}/film\d+\.html$")

    def __init__(self) -> None:
        super().__init__()
        # HTMLParser keeps its own state in underscore attributes of this same
        # instance, and patch releases add to them: 3.11.16 and 3.14.7 added
        # `_pending`, which this parser used to overwrite with a string. State
        # here stays in plain names; tests/test_external_html_parsers.py checks.
        self.display_title = ""
        self.original_title = ""
        self.canonical_film_url = ""
        self.og_type = ""
        self.year = ""
        self.description = ""
        self.genres: list[str] = []
        self.directors: list[str] = []
        self.writers: list[str] = []
        self.cast: list[str] = []
        self.pending_field = ""
        self.name_target = ""
        self.in_dt = False
        self.current_dt = ""
        self.in_writers_dd = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = {key.lower(): value or "" for key, value in attrs}
        itemprop = attributes.get("itemprop", "")
        if tag == "meta":
            self._read_open_graph(attributes)
        # Tag-shaped state (dt/dd pairing, the h1 title, writer links) and
        # itemprop-shaped state are independent -- a tag can carry both (a
        # <dd itemprop="datePublished"> must update pending_field from the second
        # block even though the first already matched on tag == "dd").
        if tag == "h1" and attributes.get("id") == "main-title":
            self.pending_field = "display_title"
        if tag == "dt":
            self.in_dt = True
        if tag == "dd":
            self.in_writers_dd = self.current_dt == "Guion"
            if self.current_dt == "Título original":
                self.pending_field = "original_title"
        if tag == "a" and self.in_writers_dd:
            title_attr = attributes.get("title", "").strip()
            if title_attr:
                self.writers.append(title_attr)

        if itemprop == "datePublished":
            self.pending_field = "year"
        elif itemprop == "genre":
            self.pending_field = "genre"
        elif itemprop == "description":
            self.pending_field = "description"
        elif itemprop in self._NAME_TARGETS:
            self.name_target = self._NAME_TARGETS[itemprop]
        elif itemprop == "name" and self.name_target:
            self.pending_field = self.name_target

    def _read_open_graph(self, attributes: dict[str, str]) -> None:
        name = attributes.get("property", "")
        content = attributes.get("content", "").strip()
        if name == "og:type":
            self.og_type = content
        elif name == "og:url" and self._FILM_PAGE_URL.match(content):
            self.canonical_film_url = content

    @property
    def is_film_page(self) -> bool:
        """Whether the body parsed is a film's own page rather than a listing.

        A listing declares og:type "website" and points og:url back at the
        search; a film page declares "video." and points at itself."""
        return bool(self.canonical_film_url and self.og_type.startswith("video"))

    def handle_endtag(self, tag: str) -> None:
        if tag == "dt":
            self.in_dt = False
        elif tag == "dd":
            self.in_writers_dd = False

    def handle_data(self, data: str) -> None:
        text = clean_text(data)
        if not text:
            return
        if self.in_dt:
            self.current_dt = text
            return
        if self.pending_field == "display_title":
            self.display_title = text
        elif self.pending_field == "original_title":
            self.original_title = text
        elif self.pending_field == "year":
            self.year = text
        elif self.pending_field == "genre":
            self.genres.append(text)
        elif self.pending_field == "description":
            self.description = f"{self.description} {text}".strip()
        elif self.pending_field in self._NAME_TARGETS.values():
            getattr(self, self.pending_field).append(text)
        self.pending_field = ""


def fetch_filmaffinity_metadata(url: str) -> dict[str, Any]:
    if external_source_name(url) != "filmaffinity":
        return {}
    parser = FilmAffinityMetadataParser()
    parser.feed(fetch_text(url))
    title = parser.display_title or parser.original_title
    if not title:
        return {}
    return {
        "url": url,
        "filmaffinity_url": url,
        "title": title,
        "original_title": parser.original_title,
        "spanish_title": parser.display_title,
        "year": parser.year,
        "description": parser.description,
        "genres": parser.genres,
        "directors": parser.directors,
        "writers": parser.writers,
        "cast": parser.cast[:20],
    }


# --------------------------------------------------------------------------
# [IP7] Topics: `topics.php` (the index) and `movietopic.php?topic=ID` (one
# topic, 30 films a page). Read only when a person asks, one request per page.
# Measured against the live site on 2026-10-27 and 2026-12-10, see
# docs/analisis/filmaffinity-topics-2026-10-27.md. The pages belong to a third
# party and change, so every reader below fails loudly -- with a code a
# person can be told about -- rather than answer "this topic has no films".
# --------------------------------------------------------------------------

FILMAFFINITY_BASE_URL = "https://www.filmaffinity.com"
TOPICS_INDEX_URL = f"{FILMAFFINITY_BASE_URL}/es/topics.php"


class FilmAffinityTopicError(Exception):
    """A topic page that could not be read as one, and why.

    `code` is stable and machine-readable: format_changed, challenge,
    redirected, rate_limited, not_found, page_out_of_range, unavailable.
    `message` is for the person who pasted the link.
    """

    def __init__(self, code: str, message: str, retry_after_seconds: int = 0) -> None:
        super().__init__(message)
        self.code = code
        self.message = message
        self.retry_after_seconds = retry_after_seconds


def filmaffinity_topic_page_url(topic_id: str, page: int = 1) -> str:
    """The list view (title, year, director per film), ordered as the site does.

    The address a person pastes (`...?topic=ID&nodoc`) answers 303 to this one;
    asking for it directly saves the hop.
    """

    url = (
        f"{FILMAFFINITY_BASE_URL}/es/movietopic.php?topic={topic_id}"
        "&orderby=avg-desc&chv=list&nodoc"
    )
    return url if page <= 1 else f"{url}&p={page}"


_CHALLENGE_MARKERS = (
    "challenge-platform",
    "cf_chl_opt",
    "cf-chl-",
    "<title>just a moment",
    "<title>attention required",
)


def looks_like_challenge(body: str) -> bool:
    lowered = body[:20_000].casefold()
    return any(marker in lowered for marker in _CHALLENGE_MARKERS)


_SPANISH_NUMBER = re.compile(r"\d[\d.]*")


def _spanish_int(text: str) -> int | None:
    match = _SPANISH_NUMBER.search(text)
    if not match:
        return None
    try:
        return int(match.group(0).replace(".", ""))
    except ValueError:
        return None


def _class_tokens(attributes: dict[str, str]) -> set[str]:
    return set(attributes.get("class", "").split())


_TOPIC_HREF = re.compile(r"movietopic\.php\?(?:[^\"']*&)?topic=(\d+)")
_FILM_HREF = re.compile(r"/([a-z]{2})/film(\d+)\.html")


class FilmAffinityTopicParser(HTMLParser):
    """One page of a topic in the list view (`chv=list`).

    Per film: `div.movie-card[data-movie-id]`, the title in `div.mc-title > a`,
    the year in `span.mc-year`, the kind in `span.type` ("Miniserie",
    "Cortometraje"...), the directors as `a[title]` inside `div.mc-director`.
    The header carries `h1#main-title` ("Topic: Ajedrez") and
    `div.active-filter span.count` ("63 / 136": listable / tagged).
    """

    def __init__(self) -> None:
        super().__init__()
        # Plain names only: HTMLParser keeps its state in underscore attributes
        # of this same instance (tests/test_external_html_parsers.py).
        self.topic_name = ""
        self.listable_count: int | None = None
        self.topic_count: int | None = None
        self.last_page = 1
        self.rows: list[dict[str, Any]] = []
        self.cards_seen = 0
        self.capture = ""
        self.capture_text = ""
        self.in_active_filter = False
        self.in_pager = False
        self.in_title_block = False
        self.title_taken = False
        self.credit_mode = ""

    @property
    def current(self) -> dict[str, Any] | None:
        return self.rows[-1] if self.rows else None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = {key.lower(): value or "" for key, value in attrs}
        classes = _class_tokens(attributes)
        if tag == "h1" and attributes.get("id") == "main-title":
            self.capture, self.capture_text = "topic_name", ""
        elif tag == "div" and "active-filter" in classes:
            self.in_active_filter = True
        elif tag == "span" and "count" in classes and self.in_active_filter:
            self.capture, self.capture_text = "count", ""
        elif tag == "nav" and "pager-bs" in classes:
            self.in_pager = True
        elif tag == "a" and self.in_pager:
            page_values = parse_qs(urlparse(attributes.get("href", "")).query).get("p", [])
            if page_values and page_values[0].isdigit():
                self.last_page = max(self.last_page, int(page_values[0]))
        if tag == "div" and "movie-card" in classes and attributes.get("data-movie-id"):
            self.cards_seen += 1
            self.rows.append(
                {
                    "film_id": attributes["data-movie-id"].strip(),
                    "title": "",
                    "year": "",
                    "directors": [],
                    "types": [],
                    "filmaffinity_url": "",
                }
            )
            self.in_title_block = False
            self.title_taken = False
            self.credit_mode = ""
            return
        row = self.current
        if row is None:
            return
        if tag == "div" and "mc-title" in classes:
            self.in_title_block = True
        elif tag == "a" and self.in_title_block and not self.title_taken:
            href_match = _FILM_HREF.search(attributes.get("href", ""))
            if href_match:
                row["filmaffinity_url"] = (
                    f"{FILMAFFINITY_BASE_URL}/{href_match.group(1).casefold()}"
                    f"/film{href_match.group(2)}.html"
                )
            self.capture, self.capture_text = "title", ""
        elif tag == "span" and "mc-year" in classes:
            self.capture, self.capture_text = "year", ""
        elif tag == "span" and "type" in classes:
            self.capture, self.capture_text = "type", ""
        elif tag == "div" and "mc-director" in classes:
            self.credit_mode = "director"
        elif tag == "div" and "mc-cast" in classes:
            self.credit_mode = ""
        elif tag == "a" and self.credit_mode == "director":
            name = clean_text(attributes.get("title", ""))
            if name and name not in row["directors"]:
                row["directors"].append(name)

    def handle_endtag(self, tag: str) -> None:
        if tag == "nav":
            self.in_pager = False
        if not self.capture:
            if tag == "div" and self.in_active_filter and self.listable_count is not None:
                self.in_active_filter = False
            return
        if (self.capture, tag) not in {
            ("topic_name", "h1"),
            ("count", "span"),
            ("title", "a"),
            ("year", "span"),
            ("type", "span"),
        }:
            return
        text = clean_text(self.capture_text)
        field_name, self.capture, self.capture_text = self.capture, "", ""
        row = self.current
        if field_name == "topic_name":
            self.topic_name = re.sub(r"^topic\s*:\s*", "", text, flags=re.IGNORECASE)
        elif field_name == "count":
            listable, _, tagged = text.partition("/")
            self.listable_count = _spanish_int(listable)
            self.topic_count = _spanish_int(tagged) if tagged else None
        elif row is not None and field_name == "title":
            row["title"] = text
            self.title_taken = True
            self.in_title_block = False
        elif row is not None and field_name == "year":
            row["year"] = text if re.fullmatch(r"\d{4}", text) else ""
        elif row is not None and field_name == "type" and text and text not in row["types"]:
            row["types"].append(text)

    def handle_data(self, data: str) -> None:
        if self.capture:
            self.capture_text += data


class FilmAffinityTopicsIndexParser(HTMLParser):
    """`topics.php`: every topic as `a.topic` with its name and a badge count."""

    def __init__(self) -> None:
        super().__init__()
        self.topics: list[dict[str, Any]] = []
        self.has_index_container = False
        self.capture = ""
        self.name_text = ""
        self.badge_text = ""

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = {key.lower(): value or "" for key, value in attrs}
        classes = _class_tokens(attributes)
        if tag == "div" and "all-topics" in classes:
            self.has_index_container = True
        elif tag == "a" and "topic" in classes:
            match = _TOPIC_HREF.search(attributes.get("href", ""))
            if match:
                self.topics.append({"topic_id": match.group(1), "name": "", "count": None})
                self.capture, self.name_text, self.badge_text = "name", "", ""
        elif tag == "span" and "badge" in classes and self.capture == "name":
            self.capture = "badge"

    def handle_endtag(self, tag: str) -> None:
        if tag == "span" and self.capture == "badge":
            self.capture = "after_badge"
        elif tag == "a" and self.capture:
            topic = self.topics[-1]
            topic["name"] = clean_text(self.name_text)
            topic["count"] = _spanish_int(self.badge_text)
            self.capture = ""

    def handle_data(self, data: str) -> None:
        if self.capture in {"name", "after_badge"}:
            self.name_text += data
        elif self.capture == "badge":
            self.badge_text += data


def _fetch_topic_html(url: str, timeout: float) -> tuple[str, str]:
    """One request; every way it can fail becomes a FilmAffinityTopicError."""

    try:
        body, final_url = fetch_text_and_final_url(url, timeout=timeout)
    except HTTPError as error:
        if error.code == 429:
            # fetch_text_and_final_url already noted it (note_rate_limit).
            seconds = retry_after_seconds(error.headers)
            raise FilmAffinityTopicError(
                "rate_limited", f"FilmAffinity pide esperar {seconds} s.", seconds
            ) from error
        if error.code == 404:
            raise FilmAffinityTopicError(
                "not_found", "FilmAffinity no tiene una página para ese tema."
            ) from error
        if error.code in {403, 503}:
            raise FilmAffinityTopicError(
                "challenge",
                "FilmAffinity respondió con una verificación anti-bot en lugar del tema. "
                "Probá de nuevo más tarde.",
            ) from error
        raise FilmAffinityTopicError(
            "unavailable", f"FilmAffinity respondió HTTP {error.code}."
        ) from error
    except (URLError, TimeoutError, OSError) as error:
        raise FilmAffinityTopicError(
            "unavailable", "No se pudo consultar FilmAffinity (sin respuesta)."
        ) from error
    if looks_like_challenge(body):
        raise FilmAffinityTopicError(
            "challenge",
            "FilmAffinity respondió con una verificación anti-bot en lugar del tema. "
            "Probá de nuevo más tarde.",
        )
    return body, final_url


def _same_topic_page(final_url: str, topic_id: str, page: int) -> bool:
    parsed = urlparse(final_url)
    if not parsed.path.endswith("/movietopic.php"):
        return False
    query = parse_qs(parsed.query)
    final_page = (query.get("p") or ["1"])[0]
    return (query.get("topic") or [""])[0] == topic_id and final_page == str(page)


def fetch_filmaffinity_topic_page(
    topic_id: str, page: int = 1, timeout: float = 8.0
) -> dict[str, Any]:
    """One page (30 films) of a topic, or a FilmAffinityTopicError.

    Never an empty list in place of an error: zero films is returned only when
    the page itself says the topic lists none ("Total 0 / N").
    """

    topic_id = str(topic_id or "").strip()
    if not topic_id.isdigit():
        raise ValueError("A FilmAffinity topic id is a number")
    page = max(1, int(page))
    url = filmaffinity_topic_page_url(topic_id, page)
    body, final_url = _fetch_topic_html(url, timeout)
    redirected_to = urljoin(url, final_url) if final_url else url
    if redirected_to != url and not _same_topic_page(redirected_to, topic_id, page):
        raise FilmAffinityTopicError(
            "redirected",
            "FilmAffinity redirigió el pedido a otra página; no se muestra como si fuera el tema.",
        )
    parser = FilmAffinityTopicParser()
    parser.feed(body)
    parser.close()
    rows = [row for row in parser.rows if row["title"] and row["filmaffinity_url"]]
    if not rows:
        if parser.cards_seen or parser.listable_count is None:
            raise _format_changed()
        if page > 1 and parser.listable_count <= (page - 1) * TOPIC_PAGE_SIZE:
            raise FilmAffinityTopicError("page_out_of_range", "Ese tema no tiene tantas páginas.")
        if parser.listable_count > 0:
            # The header promises films this page does not hold.
            raise _format_changed()
    first_position = (page - 1) * TOPIC_PAGE_SIZE
    return {
        "topic_id": topic_id,
        "name": parser.topic_name,
        "page": page,
        "last_page": max(parser.last_page, page),
        "listable_count": parser.listable_count,
        "topic_count": parser.topic_count,
        "rows": [
            {**row, "position": first_position + index} for index, row in enumerate(rows, start=1)
        ],
    }


def _format_changed() -> FilmAffinityTopicError:
    return FilmAffinityTopicError(
        "format_changed",
        "FilmAffinity cambió el formato de la página del tema; no se pudo leer la lista.",
    )


def fetch_filmaffinity_topics_index(timeout: float = 10.0) -> dict[str, Any]:
    """Every topic FilmAffinity lists, with its tagged count, or an error."""

    body, final_url = _fetch_topic_html(TOPICS_INDEX_URL, timeout)
    if final_url and urlparse(urljoin(TOPICS_INDEX_URL, final_url)).path != "/es/topics.php":
        raise FilmAffinityTopicError(
            "redirected",
            "FilmAffinity redirigió el pedido a otra página; no se muestra como el índice.",
        )
    parser = FilmAffinityTopicsIndexParser()
    parser.feed(body)
    parser.close()
    topics = [topic for topic in parser.topics if topic["name"]]
    if not topics or not parser.has_index_container:
        raise _format_changed()
    return {"url": TOPICS_INDEX_URL, "topics": topics}
