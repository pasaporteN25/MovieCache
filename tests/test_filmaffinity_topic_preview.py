"""[IP7] Topic preview: rows against the catalogue, and its HTTP contract.

No network: the application is given a loader, and the web tests replace the
page fetch (`fetch_text_and_final_url`) under a fresh source service.
"""

from __future__ import annotations

import copy
import json
import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest.mock import patch

from fastapi.testclient import TestClient

from movie_inbox.application import topic_preview_service
from movie_inbox.application.auth_service import AuthService
from movie_inbox.application.topic_preview_service import (
    INCOMPLETE_NOTICE,
    TopicPreviewError,
    preview_filmaffinity_topic,
)
from movie_inbox.domain.catalog import normalize_item
from movie_inbox.domain.filmaffinity_topics import (
    TOPIC_ROW_IDENTITY_FIELDS,
    FilmAffinityTopicLink,
    filmaffinity_topic_link,
)
from movie_inbox.domain.work_identity import catalog_membership
from movie_inbox.external.filmaffinity import FilmAffinityAdapter
from movie_inbox.external.registry import ExternalSourceService
from movie_inbox.infrastructure.identity_repository import SqliteIdentityRepository
from movie_inbox.infrastructure.json_repository import JsonCatalogRepository
from movie_inbox.web.app import create_app
from movie_inbox.web.config import ViewerConfig
from tests.filmaffinity_topic_fixtures import (
    CHALLENGE_HTML,
    INDEX_HTML,
    INDEX_URL,
    PAGE_1_HTML,
    PAGE_1_URL,
    PAGE_2_HTML,
    PAGE_2_URL,
)
from tests.test_external_filmaffinity_topics import RecordedPages

TOPIC_URL = "https://www.filmaffinity.com/es/movietopic.php?topic=149274&nodoc"
SEVENTH_SEAL_URL = "https://www.filmaffinity.com/es/film723978.html"


def row(title: str, year: str = "", **extra: Any) -> dict[str, Any]:
    return {"title": title, "year": year, **extra}


def loaded_page(rows: list[dict[str, Any]], page: int = 1, last_page: int = 1) -> Any:
    def load(topic_id: str, requested: int) -> tuple[dict[str, Any], bool]:
        assert (topic_id, requested) == ("149274", page)
        return {
            "name": "Ajedrez",
            "page": page,
            "last_page": last_page,
            "listable_count": 63,
            "topic_count": 136,
            "rows": rows,
        }, False

    return load


def topic_link() -> FilmAffinityTopicLink:
    link = filmaffinity_topic_link(TOPIC_URL)
    assert link is not None
    return link


CATALOG = [
    normalize_item(
        {
            "id": "sello",
            "title": "Det sjunde inseglet",
            "year": "1957",
            "kind": "pelicula",
            "filmaffinity_url": SEVENTH_SEAL_URL,
        }
    ),
    normalize_item({"id": "fresh", "title": "Fresh", "year": "1994", "kind": "pelicula"}),
    normalize_item(
        {
            "id": "ajedrez",
            "title": "Ajedrez",
            "year": "2001",
            "kind": "pelicula",
            "directors": ["Satyajit Ray"],
        }
    ),
]


class TopicPreviewServiceTests(unittest.TestCase):
    def preview(self, rows: list[dict[str, Any]], **kwargs: Any) -> dict[str, Any]:
        page = kwargs.pop("page", 1)
        return preview_filmaffinity_topic(
            topic_link(), page, loaded_page(rows, page=page, **kwargs), CATALOG
        )

    def test_each_row_says_whether_you_have_it(self) -> None:
        result = self.preview(
            [
                row(
                    "El séptimo sello", "1957", filmaffinity_url=SEVENTH_SEAL_URL, film_id="723978"
                ),
                row(
                    "Fresh",
                    "1994",
                    filmaffinity_url="https://www.filmaffinity.com/es/film358755.html",
                ),
                row(
                    "Los jugadores de ajedrez",
                    "1977",
                    directors=["Satyajit Ray"],
                    filmaffinity_url="https://www.filmaffinity.com/es/film852138.html",
                ),
            ]
        )
        memberships = [entry["membership"] for entry in result["rows"]]
        self.assertEqual(
            [(m["state"], m["label"], m["item_id"]) for m in memberships],
            [
                ("present", "Ya la tenés", "sello"),
                ("review", "Revisar", None),
                ("missing", "Te falta", None),
            ],
        )
        self.assertEqual(
            memberships[1]["candidates"], [{"id": "fresh", "title": "Fresh", "year": "1994"}]
        )
        self.assertEqual(result["counts"], {"present": 1, "missing": 1, "review": 1})
        self.assertEqual(result["rows"][0]["filmaffinity_id"], "film723978")

    def test_a_row_without_a_year_is_never_missing(self) -> None:
        result = self.preview([row("Una ficha sin año que nadie tiene")])
        self.assertEqual(result["rows"][0]["membership"]["state"], "review")

    def test_only_title_year_and_film_address_reach_the_membership_rule(self) -> None:
        seen: list[dict[str, Any]] = []

        def spy(item: dict[str, Any], items: Any) -> dict[str, Any]:
            seen.append(dict(item))
            return catalog_membership(item, items)

        with patch.object(topic_preview_service, "catalog_membership", spy):
            self.preview(
                [
                    row(
                        "Ajedrez",
                        "2001",
                        directors=["Satyajit Ray"],
                        types=["Miniserie"],
                        film_id="1",
                        topic="Ajedrez",
                        filmaffinity_url="https://www.filmaffinity.com/es/film1.html",
                    )
                ]
            )
        self.assertEqual([tuple(item) for item in seen], [TOPIC_ROW_IDENTITY_FIELDS])

    def test_the_topic_name_does_not_make_a_film_yours(self) -> None:
        # The catalogue holds a work called "Ajedrez"; the topic is called the same.
        result = self.preview([row("La defensa Luzhin", "2000")])
        self.assertEqual(result["topic"]["name"], "Ajedrez")
        self.assertEqual(result["rows"][0]["membership"]["state"], "missing")

    def test_the_same_director_with_another_title_is_still_missing(self) -> None:
        result = self.preview([row("Los jugadores de ajedrez", "1977", directors=["Satyajit Ray"])])
        self.assertEqual(result["rows"][0]["membership"]["state"], "missing")

    def test_the_header_carries_counts_notice_and_paging(self) -> None:
        result = self.preview([row("Fresh", "1994")], last_page=3)
        self.assertEqual(
            result["topic"],
            {
                "id": "149274",
                "name": "Ajedrez",
                "url": "https://www.filmaffinity.com/es/movietopic.php?topic=149274",
                "listable_count": 63,
                "topic_count": 136,
            },
        )
        self.assertEqual(result["notice"], INCOMPLETE_NOTICE)
        self.assertEqual((result["page"], result["page_size"], result["max_rows"]), (1, 30, 90))
        self.assertEqual((result["next_page"], result["limit_reached"]), (2, False))

    def test_the_third_page_is_the_last_one_shown(self) -> None:
        result = self.preview([row("Fresh", "1994")], page=3, last_page=5)
        self.assertEqual((result["next_page"], result["limit_reached"]), (None, True))
        single = self.preview([row("Fresh", "1994")], last_page=1)
        self.assertEqual((single["next_page"], single["limit_reached"]), (None, False))

    def test_pages_past_the_cap_are_refused_without_a_request(self) -> None:
        def never(topic_id: str, page: int) -> Any:
            raise AssertionError("must not fetch")

        for page in (0, 4):
            with self.subTest(page=page), self.assertRaises(TopicPreviewError) as raised:
                preview_filmaffinity_topic(topic_link(), page, never, CATALOG)
            self.assertEqual(raised.exception.code, "page_out_of_range")

    def test_the_catalogue_is_only_read(self) -> None:
        before = copy.deepcopy(CATALOG)
        self.preview([row("El séptimo sello", "1957", filmaffinity_url=SEVENTH_SEAL_URL)])
        self.assertEqual(CATALOG, before)


class TopicPreviewApiTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        root = Path(self.temporary.name)
        self.catalog_path = root / "catalog.json"
        JsonCatalogRepository(self.catalog_path, normalize_item).write(list(CATALOG))
        instance_path = root / "instance.db"
        media_path = root / "media"
        media_path.mkdir()
        password = "a-long-local-password"
        AuthService(SqliteIdentityRepository(instance_path)).bootstrap_owner(
            "lucas",
            password,
            catalog_name="Catalogo de Lucas",
            source_paths=[str(self.catalog_path)],
            write_path=str(self.catalog_path),
        )
        self.config = ViewerConfig(
            patterns=[str(self.catalog_path)],
            title="Movie Inbox Test",
            write_json=str(self.catalog_path),
            image_cache=False,
            image_cache_dir=str(root / "images"),
            image_cache_max_bytes=1024,
            port=8765,
            api_token="test-token",
            instance_db=str(instance_path),
            member_catalog_dir=str(root / "member-catalogs"),
            library_allowed_roots=(str(media_path),),
            library_scheduler_poll_seconds=3600,
        )
        # A fresh source service: its cache and cooldowns must not leak across tests.
        self.sources = ExternalSourceService([FilmAffinityAdapter()])
        sources_patch = patch(
            "movie_inbox.infrastructure.external_catalog.EXTERNAL_SOURCES", self.sources
        )
        sources_patch.start()
        self.addCleanup(sources_patch.stop)
        context = TestClient(create_app(self.config), base_url="http://127.0.0.1:8765")
        self.client_context = context
        self.client = context.__enter__()
        login = self.client.post(
            "/auth/login",
            content=json.dumps({"username": "lucas", "password": password}),
            headers={
                "X-Movie-Inbox-Token": self.config.api_token,
                "Origin": "http://127.0.0.1:8765",
                "Content-Type": "application/json",
            },
        )
        self.assertEqual(login.status_code, 200, login.content)

    def tearDown(self) -> None:
        self.client_context.__exit__(None, None, None)
        self.temporary.cleanup()

    def get(self, path: str, **params: Any) -> Any:
        return self.client.get(
            path, params=params, headers={"X-Movie-Inbox-Token": self.config.api_token}
        )

    def preview(self, pages: dict[str, str], **params: Any) -> tuple[Any, RecordedPages]:
        recorded = RecordedPages(pages)
        with patch("movie_inbox.external.filmaffinity.fetch_text_and_final_url", recorded):
            response = self.get("/api/external/filmaffinity-topic", **params)
        return response, recorded

    def test_a_pasted_topic_is_announced_and_not_searched_as_a_work(self) -> None:
        with patch("movie_inbox.web.routers.search.search_sources") as search_sources:
            response = self.get("/api/search", q=TOPIC_URL, catalog="false")
        search_sources.assert_not_called()
        payload = response.json()
        self.assertEqual(payload["results"], [])
        self.assertEqual(
            payload["link"],
            {
                "kind": "filmaffinity_topic",
                "topic_id": "149274",
                "url": "https://www.filmaffinity.com/es/movietopic.php?topic=149274",
                "preview_path": "/api/external/filmaffinity-topic",
            },
        )

    def test_the_topic_index_is_announced_too_and_a_title_is_not(self) -> None:
        with patch("movie_inbox.web.routers.search.search_sources", return_value=[]):
            index = self.get("/api/search", q=INDEX_URL, catalog="false").json()
            title = self.get("/api/search", q="Fresh", catalog="false").json()
        self.assertEqual(index["link"]["kind"], "filmaffinity_topics_index")
        self.assertIsNone(title["link"])

    def test_page_one_is_read_once_and_then_cached(self) -> None:
        response, recorded = self.preview({PAGE_1_URL: PAGE_1_HTML}, url=TOPIC_URL)
        self.assertEqual(response.status_code, 200, response.content)
        payload = response.json()
        self.assertEqual(payload["kind"], "filmaffinity_topic")
        self.assertEqual(payload["topic"]["name"], "Ajedrez")
        self.assertEqual(len(payload["rows"]), 4)
        first = payload["rows"][0]
        self.assertEqual(
            first,
            {
                "position": 1,
                "title": "El séptimo sello",
                "year": "1957",
                "directors": ["Ingmar Bergman"],
                "types": [],
                "filmaffinity_id": "film723978",
                "filmaffinity_url": SEVENTH_SEAL_URL,
                "membership": {
                    "state": "present",
                    "label": "Ya la tenés",
                    "item_id": "sello",
                    "candidates": [],
                },
            },
        )
        self.assertEqual(payload["next_page"], 2)
        self.assertFalse(payload["cache_hit"])
        self.assertEqual(payload["link"]["topic_id"], "149274")
        again, second = self.preview({}, url=TOPIC_URL)
        self.assertTrue(again.json()["cache_hit"])
        self.assertEqual(second.requested, [])
        self.assertEqual(recorded.requested, [PAGE_1_URL])

    def test_see_more_asks_for_the_next_page(self) -> None:
        response, recorded = self.preview({PAGE_2_URL: PAGE_2_HTML}, url=TOPIC_URL, page=2)
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual([r["position"] for r in response.json()["rows"]], [31, 32])
        self.assertEqual(recorded.requested, [PAGE_2_URL])

    def test_the_catalogue_file_is_not_touched(self) -> None:
        before = self.catalog_path.read_bytes()
        self.preview({PAGE_1_URL: PAGE_1_HTML}, url=TOPIC_URL)
        self.assertEqual(self.catalog_path.read_bytes(), before)

    def test_the_index_lists_topics(self) -> None:
        response, _ = self.preview({INDEX_URL: INDEX_HTML}, url=INDEX_URL)
        payload = response.json()
        self.assertEqual(payload["kind"], "filmaffinity_topics_index")
        self.assertEqual(
            payload["topics"][2],
            {
                "id": "746104",
                "name": "Adolescencia",
                "count": 4794,
                "url": "https://www.filmaffinity.com/es/movietopic.php?topic=746104",
            },
        )

    def test_errors_carry_a_reason_a_message_and_a_status(self) -> None:
        response, recorded = self.preview({}, url="https://www.filmaffinity.com/es/film1.html")
        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.json()["reason"], "not_a_topic")
        self.assertEqual(recorded.requested, [])

        response, recorded = self.preview({}, url=TOPIC_URL, page=4)
        self.assertEqual(
            (response.status_code, response.json()["reason"]), (400, "page_out_of_range")
        )
        self.assertEqual(recorded.requested, [])

        response, _ = self.preview({PAGE_1_URL: CHALLENGE_HTML}, url=TOPIC_URL)
        self.assertEqual(response.status_code, 503)
        body = response.json()
        self.assertEqual((body["ok"], body["reason"]), (False, "challenge"))
        self.assertTrue(body["message"])

    def test_a_429_answers_429_with_retry_after_and_cools_filmaffinity_down(self) -> None:
        from movie_inbox.external.filmaffinity import FilmAffinityTopicError

        def limited(url: str, timeout: float) -> Any:
            raise FilmAffinityTopicError("rate_limited", "FilmAffinity pide esperar 30 s.", 30)

        with patch("movie_inbox.external.filmaffinity._fetch_topic_html", limited):
            response = self.get("/api/external/filmaffinity-topic", url=TOPIC_URL)
        self.assertEqual(response.status_code, 429)
        self.assertEqual(response.headers["Retry-After"], "30")
        self.assertEqual(response.json()["retry_after_seconds"], 30)
        # The next page is not even asked for while the cooldown lasts.
        follow_up, recorded = self.preview({PAGE_2_URL: PAGE_2_HTML}, url=TOPIC_URL, page=2)
        self.assertEqual(follow_up.status_code, 429)
        self.assertEqual(follow_up.json()["reason"], "rate_limited")
        self.assertEqual(recorded.requested, [])

    def test_the_token_is_required(self) -> None:
        response = self.client.get("/api/external/filmaffinity-topic", params={"url": TOPIC_URL})
        self.assertEqual(response.status_code, 403)


if __name__ == "__main__":
    unittest.main()
