"""[IP7] Reading FilmAffinity topics: recognition, parser, errors, cache, cooldown.

Hand-written responses (tests/filmaffinity_topic_fixtures.py), no network:
`fetch_text_and_final_url` is replaced where the parser is under test, and
`urlopen` itself where the HTTP behaviour (303, 429, 403, 404) is.
"""

from __future__ import annotations

import io
import unittest
from email.message import Message
from typing import Any
from unittest.mock import patch
from urllib.error import HTTPError

from movie_inbox.domain.filmaffinity_topics import (
    KIND_TOPIC,
    KIND_TOPICS_INDEX,
    TOPIC_ROW_IDENTITY_FIELDS,
    filmaffinity_topic_link,
    topic_row_identity,
)
from movie_inbox.domain.search import parse_search_query
from movie_inbox.external import common
from movie_inbox.external.filmaffinity import (
    FilmAffinityAdapter,
    FilmAffinityTopicError,
    fetch_filmaffinity_topic_page,
    fetch_filmaffinity_topics_index,
)
from movie_inbox.external.registry import ExternalSourceService, SourceCoolingDown
from movie_inbox.search_lab.recorded_responses import replay_recorded_responses
from tests.filmaffinity_topic_fixtures import (
    BROKEN_FORMAT_HTML,
    CARDS_WITHOUT_TITLES_HTML,
    CHALLENGE_HTML,
    EMPTY_TOPIC_HTML,
    INDEX_HTML,
    INDEX_URL,
    LAST_PAGE_HTML,
    PAGE_1_HTML,
    PAGE_1_URL,
    PAGE_2_HTML,
    PAGE_2_URL,
    PAGE_3_URL,
    TOPIC_ID,
    topic_page,
)

FETCH = "movie_inbox.external.filmaffinity.fetch_text_and_final_url"


class RecordedPages:
    """Serves {url: html}; any other URL fails the test instead of the network."""

    def __init__(self, pages: dict[str, str], final_urls: dict[str, str] | None = None) -> None:
        self.pages = pages
        self.final_urls = final_urls or {}
        self.requested: list[str] = []

    def __call__(self, url: str, **_: Any) -> tuple[str, str]:
        self.requested.append(url)
        if url not in self.pages:
            raise AssertionError(f"unrecorded request: {url}")
        return self.pages[url], self.final_urls.get(url, url)


class FakeResponse(io.BytesIO):
    def __init__(self, body: str, final_url: str) -> None:
        super().__init__(body.encode("utf-8"))
        self.final_url = final_url
        self.headers = Message()
        self.headers["Content-Type"] = "text/html; charset=utf-8"

    def geturl(self) -> str:
        return self.final_url


def http_error(url: str, code: int, retry_after: str = "") -> HTTPError:
    headers = Message()
    if retry_after:
        headers["Retry-After"] = retry_after
    return HTTPError(url, code, "error", headers, io.BytesIO(b""))


class TopicLinkRecognitionTests(unittest.TestCase):
    def test_a_topic_address_keeps_only_its_id_and_the_pasted_country(self) -> None:
        link = filmaffinity_topic_link(
            "https://www.filmaffinity.com/ar/movietopic.php?topic=149274&orderby=avg-desc&chv=grid&nodoc&p=2"
        )
        assert link is not None
        self.assertEqual(link.kind, KIND_TOPIC)
        self.assertEqual(link.topic_id, TOPIC_ID)
        self.assertEqual(link.url, "https://www.filmaffinity.com/ar/movietopic.php?topic=149274")

    def test_the_entry_address_with_nodoc_is_a_topic(self) -> None:
        link = filmaffinity_topic_link(
            "https://www.filmaffinity.com/es/movietopic.php?topic=149274&nodoc"
        )
        assert link is not None
        self.assertEqual(link.to_dict()["topic_id"], TOPIC_ID)

    def test_the_topic_index_is_recognised_as_such(self) -> None:
        link = filmaffinity_topic_link("https://www.filmaffinity.com/es/topics.php")
        assert link is not None
        self.assertEqual(link.kind, KIND_TOPICS_INDEX)
        self.assertEqual(link.topic_id, "")

    def test_other_addresses_are_not_topics(self) -> None:
        for value in (
            "https://www.filmaffinity.com/es/film723978.html",
            "https://www.filmaffinity.com/es/movietopic.php",
            "https://www.filmaffinity.com/es/movietopic.php?topic=abc",
            "https://example.org/es/movietopic.php?topic=149274",
            "Ajedrez",
            "",
        ):
            with self.subTest(value=value):
                self.assertIsNone(filmaffinity_topic_link(value))

    def test_a_pasted_topic_is_still_routed_to_filmaffinity_but_makes_no_request(self) -> None:
        url = "https://www.filmaffinity.com/es/movietopic.php?topic=149274&nodoc"
        self.assertEqual(parse_search_query(url).source, "filmaffinity")
        with replay_recorded_responses({}) as log:
            self.assertEqual(FilmAffinityAdapter().search(url), [])
        self.assertEqual(log.urls, [])

    def test_only_title_year_and_film_address_are_identity(self) -> None:
        row = {
            "title": "El séptimo sello",
            "year": "1957",
            "filmaffinity_url": "https://www.filmaffinity.com/es/film723978.html",
            "directors": ["Ingmar Bergman"],
            "types": ["Miniserie"],
            "topic": "Ajedrez",
            "film_id": "723978",
        }
        self.assertEqual(tuple(topic_row_identity(row)), TOPIC_ROW_IDENTITY_FIELDS)


class TopicPageParserTests(unittest.TestCase):
    def fetch(self, pages: dict[str, str], page: int = 1, **kwargs: Any) -> dict[str, Any]:
        recorded = RecordedPages(pages, **kwargs)
        with patch(FETCH, recorded):
            result = fetch_filmaffinity_topic_page(TOPIC_ID, page)
        self.assertEqual(len(recorded.requested), 1, "one request per page")
        return result

    def test_page_one_reads_title_year_directors_type_and_address(self) -> None:
        result = self.fetch({PAGE_1_URL: PAGE_1_HTML})
        self.assertEqual(result["name"], "Ajedrez")
        self.assertEqual((result["listable_count"], result["topic_count"]), (63, 136))
        self.assertEqual(result["last_page"], 3)
        rows = result["rows"]
        self.assertEqual([row["position"] for row in rows], [1, 2, 3, 4])
        self.assertEqual(
            rows[0],
            {
                "film_id": "723978",
                "title": "El séptimo sello",
                "year": "1957",
                "directors": ["Ingmar Bergman"],
                "types": [],
                "filmaffinity_url": "https://www.filmaffinity.com/es/film723978.html",
                "position": 1,
            },
        )
        self.assertEqual(rows[1]["types"], ["Miniserie"])
        self.assertEqual(rows[1]["directors"], ["Scott Frank", "Allan Scott"])
        self.assertEqual(rows[2]["types"], ["Cortometraje", "Animación"])
        self.assertEqual(rows[3]["year"], "")
        # Cast and related topics are on the page and never in a row.
        self.assertNotIn("Max von Sydow", repr(rows))
        self.assertNotIn("Siglo XIV", repr(rows))

    def test_page_two_is_its_own_address_and_numbers_on(self) -> None:
        result = self.fetch({PAGE_2_URL: PAGE_2_HTML}, page=2)
        self.assertEqual([row["position"] for row in result["rows"]], [31, 32])
        self.assertEqual(result["rows"][0]["title"], "Rondó")

    def test_the_last_page_has_no_page_after_it(self) -> None:
        result = self.fetch({PAGE_3_URL: LAST_PAGE_HTML}, page=3)
        self.assertEqual(result["last_page"], 3)
        self.assertEqual(len(result["rows"]), 1)

    def test_an_empty_topic_is_empty_only_because_the_page_says_so(self) -> None:
        result = self.fetch({PAGE_1_URL: EMPTY_TOPIC_HTML})
        self.assertEqual(result["rows"], [])
        self.assertEqual(result["listable_count"], 0)

    def test_a_changed_format_is_an_error_and_not_an_empty_topic(self) -> None:
        for name, body in (
            ("redesign", BROKEN_FORMAT_HTML),
            ("cards without titles", CARDS_WITHOUT_TITLES_HTML),
            ("header promises films that are not there", topic_page("", count="63 / 136")),
            ("blank body", ""),
        ):
            with self.subTest(name), self.assertRaises(FilmAffinityTopicError) as raised:
                self.fetch({PAGE_1_URL: body})
            self.assertEqual(raised.exception.code, "format_changed")
            self.assertIn("cambió el formato", raised.exception.message)

    def test_a_page_past_the_end_says_so(self) -> None:
        with self.assertRaises(FilmAffinityTopicError) as raised:
            self.fetch({PAGE_3_URL: topic_page("", count="40 / 50")}, page=3)
        self.assertEqual(raised.exception.code, "page_out_of_range")

    def test_an_anti_bot_challenge_is_named(self) -> None:
        with self.assertRaises(FilmAffinityTopicError) as raised:
            self.fetch({PAGE_1_URL: CHALLENGE_HTML})
        self.assertEqual(raised.exception.code, "challenge")


class TopicPageHttpTests(unittest.TestCase):
    """Through the real fetch helper, with urlopen replaced."""

    def open_with(self, outcome: Any) -> Any:
        def fake_urlopen(request: Any, timeout: float | None = None) -> Any:
            if isinstance(outcome, Exception):
                raise outcome
            return outcome(request.full_url)

        return patch.object(common, "urlopen", fake_urlopen)

    def test_a_303_to_the_same_topic_page_is_followed(self) -> None:
        reordered = PAGE_1_URL.replace("orderby=avg-desc&", "") + "&orderby=avg-desc"
        with self.open_with(lambda url: FakeResponse(PAGE_1_HTML, reordered)):
            result = fetch_filmaffinity_topic_page(TOPIC_ID, 1)
        self.assertEqual(len(result["rows"]), 4)

    def test_a_303_somewhere_else_is_an_error(self) -> None:
        for name, target in (
            ("home page", "https://www.filmaffinity.com/es/main.html"),
            ("another topic", PAGE_1_URL.replace("149274", "945094")),
            ("another page", PAGE_2_URL),
        ):
            with (
                self.subTest(name),
                self.open_with(lambda url, target=target: FakeResponse(PAGE_1_HTML, target)),
                self.assertRaises(FilmAffinityTopicError) as raised,
            ):
                fetch_filmaffinity_topic_page(TOPIC_ID, 1)
            self.assertEqual(raised.exception.code, "redirected")

    def test_a_429_is_noted_and_reported_with_its_seconds(self) -> None:
        cursor = common.rate_limit_cursor()
        with (
            self.open_with(http_error(PAGE_1_URL, 429, retry_after="30")),
            self.assertRaises(FilmAffinityTopicError) as raised,
        ):
            fetch_filmaffinity_topic_page(TOPIC_ID, 1)
        self.assertEqual(raised.exception.code, "rate_limited")
        self.assertEqual(raised.exception.retry_after_seconds, 30)
        self.assertEqual(raised.exception.message, "FilmAffinity pide esperar 30 s.")
        self.assertEqual(common.rate_limited_seconds(("filmaffinity.com",), cursor), 30)

    def test_other_http_answers_have_their_own_codes(self) -> None:
        for status, code in ((404, "not_found"), (403, "challenge"), (500, "unavailable")):
            with (
                self.subTest(status=status),
                self.open_with(http_error(PAGE_1_URL, status)),
                self.assertRaises(FilmAffinityTopicError) as raised,
            ):
                fetch_filmaffinity_topic_page(TOPIC_ID, 1)
            self.assertEqual(raised.exception.code, code)

    def test_the_request_goes_to_the_list_view_with_the_generic_user_agent(self) -> None:
        seen: list[Any] = []

        def fake_urlopen(request: Any, timeout: float | None = None) -> Any:
            seen.append(request)
            return FakeResponse(PAGE_1_HTML, request.full_url)

        with patch.object(common, "urlopen", fake_urlopen):
            fetch_filmaffinity_topic_page(TOPIC_ID, 1)
        self.assertEqual([request.full_url for request in seen], [PAGE_1_URL])
        self.assertEqual(seen[0].get_header("User-agent"), common.GENERIC_USER_AGENT)


class TopicsIndexTests(unittest.TestCase):
    def test_the_index_lists_every_topic_with_its_count(self) -> None:
        with patch(FETCH, RecordedPages({INDEX_URL: INDEX_HTML})):
            result = fetch_filmaffinity_topics_index()
        self.assertEqual(
            result["topics"],
            [
                {"topic_id": "928351", "name": "11-S", "count": 144},
                {"topic_id": "791958", "name": "Acoso escolar / Bullying", "count": 389},
                {"topic_id": "746104", "name": "Adolescencia", "count": 4794},
                {"topic_id": "149274", "name": "Ajedrez", "count": 136},
                {"topic_id": "644424", "name": "África", "count": 1158},
            ],
        )

    def test_an_index_without_topics_is_a_changed_format(self) -> None:
        for body in (BROKEN_FORMAT_HTML, '<div class="all-topics"></div>'):
            with (
                self.subTest(body=body[:30]),
                patch(FETCH, RecordedPages({INDEX_URL: body})),
                self.assertRaises(FilmAffinityTopicError) as raised,
            ):
                fetch_filmaffinity_topics_index()
            self.assertEqual(raised.exception.code, "format_changed")

    def test_a_challenge_instead_of_the_index_is_named(self) -> None:
        with (
            patch(FETCH, RecordedPages({INDEX_URL: CHALLENGE_HTML})),
            self.assertRaises(FilmAffinityTopicError) as raised,
        ):
            fetch_filmaffinity_topics_index()
        self.assertEqual(raised.exception.code, "challenge")


class GuardedPageTests(unittest.TestCase):
    """Cache of 15 minutes, and FilmAffinity's cooldown shared with the search."""

    def setUp(self) -> None:
        self.service = ExternalSourceService([FilmAffinityAdapter()])
        self.calls = 0

    def loader(self, outcome: Any) -> Any:
        def load() -> dict[str, Any]:
            self.calls += 1
            if isinstance(outcome, Exception):
                raise outcome
            return dict(outcome)

        return load

    def test_a_page_is_asked_for_once_and_then_served_from_the_cache(self) -> None:
        load = self.loader({"rows": [1]})
        first = self.service.guarded_page("filmaffinity", "topic:1:1", load)
        second = self.service.guarded_page("filmaffinity", "topic:1:1", load)
        self.assertEqual((first[1], second[1]), (False, True))
        self.assertEqual(self.calls, 1)

    def test_a_429_opens_the_cooldown_for_the_page_and_for_the_search(self) -> None:
        limited = FilmAffinityTopicError("rate_limited", "FilmAffinity pide esperar 30 s.", 30)
        with self.assertRaises(FilmAffinityTopicError):
            self.service.guarded_page("filmaffinity", "topic:1:1", self.loader(limited))
        with self.assertRaises(SourceCoolingDown) as cooling:
            self.service.guarded_page("filmaffinity", "topic:1:2", self.loader({"rows": []}))
        self.assertGreater(cooling.exception.seconds, 25)
        self.assertEqual(self.calls, 1, "nothing is asked while cooling down")
        health = self.service.snapshot()["sources"]["filmaffinity"]
        self.assertEqual((health["status"], health["error_code"]), ("cooldown", "rate_limited"))
        with patch.object(FilmAffinityAdapter, "search") as search:
            self.service.search("El séptimo sello")
        search.assert_not_called()

    def test_a_challenge_also_cools_the_source_down(self) -> None:
        challenge = FilmAffinityTopicError("challenge", "verificación")
        with self.assertRaises(FilmAffinityTopicError):
            self.service.guarded_page("filmaffinity", "topic:1:1", self.loader(challenge))
        self.assertEqual(self.service.snapshot()["sources"]["filmaffinity"]["status"], "cooldown")

    def test_a_changed_format_is_neither_cached_nor_a_cooldown(self) -> None:
        broken = FilmAffinityTopicError("format_changed", "cambió")
        for _ in range(2):
            with self.assertRaises(FilmAffinityTopicError):
                self.service.guarded_page("filmaffinity", "topic:1:1", self.loader(broken))
        self.assertEqual(self.calls, 2)
        self.assertEqual(self.service.snapshot()["sources"]["filmaffinity"]["status"], "ready")


if __name__ == "__main__":
    unittest.main()
