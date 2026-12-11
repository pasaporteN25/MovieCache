"""[IP8] Importing a FilmAffinity topic as a private collection.

No network: the application is given a loader, and the web tests replace the
page fetch (`fetch_text_and_final_url`) under a fresh source service, as the
IP7 preview tests do. The pause between pages is replaced too.
"""

from __future__ import annotations

import tempfile
import unittest
from collections.abc import Mapping
from dataclasses import replace
from pathlib import Path
from typing import Any
from unittest.mock import patch

from movie_inbox.application.auth_service import AuthService
from movie_inbox.application.collection_service import (
    CollectionNotPublishable,
    CollectionService,
    OriginAcknowledgementRequired,
)
from movie_inbox.application.import_service import (
    ImportPermissionError,
    ImportService,
    TopicImportEmpty,
)
from movie_inbox.application.topic_import_service import TopicImportRead, read_topic_for_import
from movie_inbox.application.topic_preview_service import TopicPreviewError
from movie_inbox.domain.catalog import normalize_item
from movie_inbox.domain.collections import CuratedCollection
from movie_inbox.domain.filmaffinity_topics import (
    TOPIC_IMPORT_DEFAULT_ROWS,
    TOPIC_IMPORT_MAX_ROWS,
    TOPIC_ITEM_FIELDS,
    filmaffinity_topic_link,
    topic_import_item,
    topic_import_limit,
)
from movie_inbox.domain.imports import TOPIC_ORIGIN
from movie_inbox.external.filmaffinity import FilmAffinityTopicError
from movie_inbox.infrastructure.collection_repository import SqliteCollectionRepository
from movie_inbox.infrastructure.identity_repository import SqliteIdentityRepository
from movie_inbox.infrastructure.import_parsers import parse_import_content
from movie_inbox.infrastructure.import_repository import SqliteImportDraftRepository
from movie_inbox.infrastructure.json_repository import JsonCatalogRepository
from tests import test_filmaffinity_topic_preview as preview_tests
from tests.filmaffinity_topic_fixtures import (
    LAST_PAGE_HTML,
    PAGE_1_HTML,
    PAGE_1_URL,
    PAGE_2_HTML,
    PAGE_2_URL,
    PAGE_3_URL,
)
from tests.test_external_filmaffinity_topics import RecordedPages

TOPIC_URL = "https://www.filmaffinity.com/es/movietopic.php?topic=149274&nodoc"
CANONICAL_TOPIC_URL = "https://www.filmaffinity.com/es/movietopic.php?topic=149274"
SEVENTH_SEAL_URL = "https://www.filmaffinity.com/es/film723978.html"
# What FilmAffinity shows next to a film and an imported item must never keep.
FORBIDDEN_ITEM_FIELDS = {
    "en_catalogo",
    "_availability",
    "page_image",
    "backdrop_image",
    "description",
    "wikipedia_extract",
    "rating",
    "review",
    "notes",
    "directors",
    "cast",
    "genres",
    "local_files",
    "local_path",
}


def topic_link() -> Any:
    link = filmaffinity_topic_link(TOPIC_URL)
    assert link is not None
    return link


def fa_row(film_id: str, title: str, year: str = "", **extra: Any) -> dict[str, Any]:
    return {
        "film_id": film_id,
        "title": title,
        "year": year,
        "filmaffinity_url": f"https://www.filmaffinity.com/es/film{film_id}.html",
        "directors": ["Somebody"],
        "types": [],
        **extra,
    }


def pages_loader(
    pages: dict[int, list[dict[str, Any]]],
    *,
    last_page: int = 3,
    failures: dict[int, TopicPreviewError] | None = None,
    cached: set[int] | None = None,
) -> tuple[Any, list[int]]:
    asked: list[int] = []

    def load(topic_id: str, page: int) -> tuple[dict[str, Any], bool]:
        assert topic_id == "149274"
        asked.append(page)
        if failures and page in failures:
            raise failures[page]
        return {
            "name": "Ajedrez",
            "page": page,
            "last_page": last_page,
            "listable_count": 63,
            "rows": pages[page],
        }, page in (cached or set())

    return load, asked


def full_page(page: int) -> list[dict[str, Any]]:
    start = (page - 1) * 30
    return [fa_row(str(1000 + start + n), f"Film {start + n}", "2000") for n in range(30)]


class TopicImportDomainTests(unittest.TestCase):
    def test_the_cap_is_90_by_default_and_150_at_most(self) -> None:
        self.assertEqual(topic_import_limit(None), TOPIC_IMPORT_DEFAULT_ROWS)
        self.assertEqual(TOPIC_IMPORT_DEFAULT_ROWS, 90)
        self.assertEqual(topic_import_limit(150), TOPIC_IMPORT_MAX_ROWS)
        for wrong in (0, 151, 500, True, "90", 12.5):
            with self.subTest(wrong=wrong), self.assertRaises(ValueError):
                topic_import_limit(wrong)

    def test_an_item_keeps_title_year_kind_and_film_address_only(self) -> None:
        item = topic_import_item(
            fa_row(
                "634805",
                "Gambito de dama",
                "2020",
                types=["Miniserie"],
                directors=["Scott Frank"],
                rating="8,1",
                poster="https://pics.filmaffinity.com/x.jpg",
                synopsis="Una huérfana...",
            )
        )
        self.assertEqual(
            item,
            {
                "id": "filmaffinity:film634805",
                "title": "Gambito de dama",
                "year": "2020",
                "kind": "serie",
                "filmaffinity_url": "https://www.filmaffinity.com/es/film634805.html",
            },
        )
        assert item is not None
        self.assertEqual(tuple(item), TOPIC_ITEM_FIELDS)
        self.assertIsNone(topic_import_item(fa_row("", "Sin id", "2000")))
        self.assertIsNone(topic_import_item(fa_row("12", "", "2000")))


class ReadTopicForImportTests(unittest.TestCase):
    def test_three_pages_make_the_default_cap(self) -> None:
        load, asked = pages_loader({page: full_page(page) for page in (1, 2, 3)}, last_page=5)
        pauses: list[int] = []
        read = read_topic_for_import(topic_link(), 90, load, pause=lambda: pauses.append(1))
        self.assertEqual(asked, [1, 2, 3])
        self.assertEqual(len(read.items), 90)
        self.assertEqual(read.name, "Ajedrez")
        self.assertEqual(read.url, CANONICAL_TOPIC_URL)
        self.assertFalse(read.partial)
        # One pause before each page after the first, never before the first.
        self.assertEqual(len(pauses), 2)

    def test_the_cap_cuts_inside_a_page_and_no_further_page_is_asked(self) -> None:
        load, asked = pages_loader({1: full_page(1), 2: full_page(2)}, last_page=5)
        read = read_topic_for_import(topic_link(), 40, load)
        self.assertEqual(asked, [1, 2])
        self.assertEqual(len(read.items), 40)

    def test_reading_stops_at_the_last_page_of_the_topic(self) -> None:
        load, asked = pages_loader({1: full_page(1)[:4]}, last_page=1)
        read = read_topic_for_import(topic_link(), 150, load)
        self.assertEqual(asked, [1])
        self.assertEqual(len(read.items), 4)

    def test_a_cached_page_does_not_make_the_next_one_wait(self) -> None:
        load, _ = pages_loader({1: full_page(1), 2: full_page(2)}, last_page=2, cached={1})
        pauses: list[int] = []
        read_topic_for_import(topic_link(), 90, load, pause=lambda: pauses.append(1))
        self.assertEqual(pauses, [])

    def test_a_429_half_way_keeps_what_was_read_marked_partial(self) -> None:
        load, asked = pages_loader(
            {1: full_page(1)},
            failures={2: TopicPreviewError("rate_limited", "FilmAffinity pide esperar 30 s.", 30)},
        )
        read = read_topic_for_import(topic_link(), 90, load)
        self.assertEqual(asked, [1, 2])
        self.assertTrue(read.partial)
        self.assertEqual(read.partial_reason, "rate_limited")
        self.assertEqual(len(read.items), 30)

    def test_a_429_on_the_first_page_leaves_nothing_to_keep(self) -> None:
        load, _ = pages_loader(
            {}, failures={1: TopicPreviewError("rate_limited", "FilmAffinity pide esperar.", 5)}
        )
        with self.assertRaises(TopicPreviewError):
            read_topic_for_import(topic_link(), 90, load)


class TopicImportServiceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.catalog_path = self.root / "owner.json"
        self.catalog_repository = JsonCatalogRepository(self.catalog_path, normalize_item)
        self.catalog_repository.write(
            [
                normalize_item(
                    {
                        "id": "sello",
                        "title": "Det sjunde inseglet",
                        "year": "1957",
                        "filmaffinity_url": SEVENTH_SEAL_URL,
                    }
                ),
                # Same director as "Los jugadores de ajedrez", another film.
                normalize_item(
                    {
                        "id": "charulata",
                        "title": "Charulata",
                        "year": "1964",
                        "directors": ["Satyajit Ray"],
                    }
                ),
            ]
        )
        instance = self.root / "instance.db"
        self.identity_repository = SqliteIdentityRepository(instance)
        self.owner, _ = AuthService(self.identity_repository).bootstrap_owner(
            "owner",
            "a-long-owner-password",
            catalog_name="Owner catalog",
            source_paths=[str(self.catalog_path)],
            write_path=str(self.catalog_path),
        )
        self.collection_repository = SqliteCollectionRepository(instance)
        self.draft_ids = iter(f"draft-{n:03}" for n in range(1, 50))
        self.service = ImportService(
            SqliteImportDraftRepository(instance),
            self.collection_repository,
            parser=parse_import_content,
            clock=lambda: 1_800_000_000,
            id_factory=lambda: next(self.draft_ids),
        )

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def catalog_items(self) -> list[Mapping[str, Any]]:
        return [item.to_dict() for item in self.catalog_repository.read()]

    def read(self, **extra: Any) -> TopicImportRead:
        rows = [
            fa_row("852138", "Los jugadores de ajedrez", "1977", directors=["Satyajit Ray"]),
            fa_row("723978", "El séptimo sello", "1957"),
            fa_row("634805", "Gambito de dama", "2020", types=["Miniserie"]),
            fa_row("100001", "Ficha sin año", ""),
        ]
        items = tuple(item for item in map(topic_import_item, rows) if item)
        values: dict[str, Any] = {
            "topic_id": "149274",
            "name": "Ajedrez",
            "url": CANONICAL_TOPIC_URL,
            "limit": 90,
            "items": items,
            "listable_count": 63,
            "pages_read": 1,
            **extra,
        }
        return TopicImportRead(**values)

    def create(self, read: TopicImportRead | None = None) -> dict[str, Any]:
        return self.service.create_topic_draft(
            self.owner.id, read or self.read(), self.catalog_items(), can_import_topic=True
        )

    def test_the_draft_holds_exactly_the_topic_films_classified(self) -> None:
        draft = self.create()
        self.assertEqual(draft["origin"], TOPIC_ORIGIN)
        self.assertEqual(draft["source"]["name"], "Tema FilmAffinity: Ajedrez")
        states = {entry["id"]: entry["state"] for entry in draft["items"]}
        self.assertEqual(
            states,
            {
                # Same director, another title: missing, so "new".
                "filmaffinity:film852138": "new",
                # Shares the FilmAffinity address with a catalogue work.
                "filmaffinity:film723978": "present",
                "filmaffinity:film634805": "new",
                # No year: never "you do not have it".
                "filmaffinity:film100001": "review",
            },
        )
        for entry in draft["items"]:
            item = entry["item"]
            self.assertTrue(entry["collection_eligible"])
            self.assertEqual(item["id"], entry["id"])
            self.assertFalse(FORBIDDEN_ITEM_FIELDS & {k for k, v in item.items() if v}, item)
        self.assertEqual(draft["provenance"]["topic_id"], "149274")
        self.assertFalse(draft["provenance"]["partial"])
        self.assertEqual(draft["previous_imports"], [])

    def test_the_states_hold_when_the_draft_is_read_again(self) -> None:
        self.create()
        detail = self.service.draft_detail(self.owner.id, "draft-001", self.catalog_items())
        self.assertEqual(
            {entry["id"]: entry["state"] for entry in detail["items"]}["filmaffinity:film100001"],
            "review",
        )

    def test_only_the_owner_imports_a_topic(self) -> None:
        with self.assertRaises(ImportPermissionError):
            self.service.create_topic_draft(
                self.owner.id, self.read(), self.catalog_items(), can_import_topic=False
            )

    def test_a_topic_with_nothing_to_import_makes_no_draft(self) -> None:
        with self.assertRaises(TopicImportEmpty):
            self.create(self.read(items=()))
        self.assertEqual(self.service.list_drafts(self.owner.id), [])

    def test_a_partial_read_says_so_in_the_draft_and_the_collection(self) -> None:
        draft = self.create(self.read(partial=True, partial_reason="rate_limited"))
        self.assertEqual(draft["source"]["name"], "Tema FilmAffinity: Ajedrez (parcial)")
        self.assertTrue(draft["provenance"]["partial"])
        self.assertEqual(draft["provenance"]["partial_reason"], "rate_limited")
        result = self.apply_collection(draft)
        collection = self.collection(result)
        self.assertIn("Importación parcial", collection.description)

    def apply_collection(self, draft: dict[str, Any], description: str = "") -> dict[str, Any]:
        return self.service.apply_draft(
            self.owner.id,
            draft["id"],
            "collection",
            [entry["id"] for entry in draft["items"]],
            catalog=None,  # type: ignore[arg-type]
            catalog_items=self.catalog_items(),
            collection_title="Ajedrez",
            collection_description=description,
            can_create_collection=True,
        )

    def collection(self, result: dict[str, Any]) -> CuratedCollection:
        collection = self.collection_repository.get_accessible(
            self.owner.id, result["collection"]["id"]
        )
        assert collection is not None
        return collection

    def test_the_collection_is_private_declares_its_origin_and_reads_by_year(self) -> None:
        draft = self.create()
        result = self.apply_collection(draft, description="Para el club de ajedrez.")
        collection = self.collection(result)
        self.assertEqual(collection.visibility, "private")
        self.assertEqual(collection.source_kind, "import")
        self.assertEqual(collection.source_url, CANONICAL_TOPIC_URL)
        self.assertEqual(collection.source_label, "FilmAffinity: Ajedrez")
        self.assertIn("«Ajedrez» de FilmAffinity", collection.description)
        self.assertIn(CANONICAL_TOPIC_URL, collection.description)
        self.assertIn("sin nota media", collection.description)
        self.assertTrue(collection.description.endswith("Para el club de ajedrez."))
        self.assertEqual(
            [entry.item["year"] for entry in collection.items], ["1957", "1977", "2020", ""]
        )
        for entry in collection.items:
            self.assertFalse(
                FORBIDDEN_ITEM_FIELDS & {k for k, v in entry.item.items() if v}, entry.item
            )
            self.assertNotIn("en_catalogo", entry.item)
            self.assertNotIn("_availability", entry.item)
        # The provenance survives the apply, for the next import of the topic.
        applied = self.service.draft_detail(self.owner.id, draft["id"], self.catalog_items())
        self.assertEqual(applied["provenance"]["topic_id"], "149274")

    def test_importing_the_same_topic_again_warns_and_does_not_merge(self) -> None:
        first = self.create()
        self.apply_collection(first)
        second = self.create()
        self.assertNotEqual(second["id"], first["id"])
        self.assertEqual(
            sorted((entry["kind"], entry["id"]) for entry in second["previous_imports"]),
            [("collection", "import-draft-001"), ("draft", "draft-001")],
        )
        # The Bandeja shows the same warning; a draft never warns about itself.
        detail = self.service.draft_detail(self.owner.id, second["id"], self.catalog_items())
        self.assertEqual(len(detail["previous_imports"]), 2)
        own = self.service.draft_detail(self.owner.id, first["id"], self.catalog_items())
        self.assertEqual(
            [(entry["kind"], entry["id"]) for entry in own["previous_imports"]],
            [("draft", second["id"])],
        )
        # The earlier collection is left as it was.
        collections = [
            c for c in self.collection_repository.list_accessible(self.owner.id) if not c.built_in
        ]
        self.assertEqual([c.id for c in collections], ["import-draft-001"])
        self.assertEqual(len(collections[0].items), 4)

    def test_publishing_needs_the_owner_and_an_acknowledged_origin(self) -> None:
        result = self.apply_collection(self.create())
        collection_id = result["collection"]["id"]
        collections = CollectionService(self.collection_repository)
        detail = collections.collection_detail(self.owner.id, collection_id, [])
        self.assertTrue(detail["publishable"])
        with self.assertRaises(OriginAcknowledgementRequired) as raised:
            collections.set_visibility(
                self.owner.id,
                collection_id,
                "published",
                is_owner=True,
                acknowledge_origin=False,
            )
        self.assertIn("FilmAffinity", raised.exception.notice)
        self.assertEqual(self.collection(result).visibility, "private")
        with self.assertRaises(CollectionNotPublishable):
            collections.set_visibility(
                self.owner.id, collection_id, "published", is_owner=False, acknowledge_origin=True
            )
        published = collections.set_visibility(
            self.owner.id, collection_id, "published", is_owner=True, acknowledge_origin=True
        )
        self.assertEqual(published["collection"]["visibility"], "published")
        withdrawn = collections.set_visibility(
            self.owner.id, collection_id, "private", is_owner=True, acknowledge_origin=False
        )
        self.assertEqual(withdrawn["collection"]["visibility"], "private")

    def test_a_file_import_collection_is_not_publishable_from_here(self) -> None:
        draft = self.service.create_draft(
            self.owner.id, "movies.txt", "txt", "Ikiru 1952\n", None, self.catalog_items()
        )
        result = self.service.apply_draft(
            self.owner.id,
            draft["id"],
            "collection",
            [entry["id"] for entry in draft["items"]],
            catalog=None,  # type: ignore[arg-type]
            catalog_items=self.catalog_items(),
            collection_title="Lista",
            can_create_collection=True,
        )
        collections = CollectionService(self.collection_repository)
        collection_id = result["collection"]["id"]
        detail = collections.collection_detail(self.owner.id, collection_id, [])
        self.assertFalse(detail["publishable"])
        with self.assertRaises(CollectionNotPublishable):
            collections.set_visibility(
                self.owner.id, collection_id, "published", is_owner=True, acknowledge_origin=True
            )


class TopicImportApiTests(unittest.TestCase):
    # Borrow the IP7 API fixtures without inheriting (and re-running) its tests.
    _preview: Any = preview_tests.TopicPreviewApiTests
    client: Any
    config: Any
    catalog_path: Path
    pause_calls: int
    setUp = _preview.setUp
    tearDown = _preview.tearDown
    get = _preview.get

    def post(self, path: str, body: dict[str, Any]) -> Any:
        return self.client.post(
            path,
            json=body,
            headers={
                "X-Movie-Inbox-Token": self.config.api_token,
                "Origin": "http://127.0.0.1:8765",
            },
        )

    def import_topic(self, pages: dict[str, str], **body: Any) -> tuple[Any, RecordedPages]:
        recorded = RecordedPages(pages)
        with (
            patch("movie_inbox.external.filmaffinity.fetch_text_and_final_url", recorded),
            patch("movie_inbox.web.routers.imports.pause_between_topic_pages") as pause,
        ):
            response = self.post("/api/imports/filmaffinity-topic", {"url": TOPIC_URL, **body})
        self.pause_calls = pause.call_count
        return response, recorded

    def test_the_owner_imports_a_topic_into_a_draft(self) -> None:
        before = self.catalog_path.read_bytes()
        response, recorded = self.import_topic(
            {PAGE_1_URL: PAGE_1_HTML, PAGE_2_URL: PAGE_2_HTML, PAGE_3_URL: LAST_PAGE_HTML}
        )
        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(recorded.requested, [PAGE_1_URL, PAGE_2_URL, PAGE_3_URL])
        self.assertEqual(self.pause_calls, 2)
        draft = response.json()
        self.assertEqual(draft["origin"], "filmaffinity_topic")
        self.assertEqual(
            [entry["id"] for entry in draft["items"]],
            [
                "filmaffinity:film723978",
                "filmaffinity:film634805",
                "filmaffinity:film391607",
                "filmaffinity:film100001",
                "filmaffinity:film885153",
                "filmaffinity:film852138",
                "filmaffinity:film358755",
            ],
        )
        states = {entry["id"]: entry["state"] for entry in draft["items"]}
        self.assertEqual(states["filmaffinity:film723978"], "present")
        # "Ajedrez" (2001, Satyajit Ray) is in the catalogue: neither the topic's
        # name nor the director makes "Los jugadores de ajedrez" the same film.
        self.assertEqual(states["filmaffinity:film852138"], "new")
        self.assertEqual(draft["previous_imports"], [])
        self.assertEqual(self.catalog_path.read_bytes(), before)
        listed = self.get("/api/imports").json()["drafts"]
        self.assertEqual([entry["id"] for entry in listed], [draft["id"]])

    def test_the_preview_pages_already_read_are_not_asked_again(self) -> None:
        recorded = RecordedPages({PAGE_1_URL: PAGE_1_HTML})
        with patch("movie_inbox.external.filmaffinity.fetch_text_and_final_url", recorded):
            self.get("/api/external/filmaffinity-topic", url=TOPIC_URL)
        response, again = self.import_topic({}, limit=30)
        self.assertEqual(response.status_code, 201, response.content)
        self.assertEqual(again.requested, [])

    def test_a_429_half_way_leaves_a_partial_draft(self) -> None:
        calls: list[str] = []

        def fetch(url: str, timeout: float) -> Any:
            calls.append(url)
            if url == PAGE_1_URL:
                return PAGE_1_HTML, url
            raise FilmAffinityTopicError("rate_limited", "FilmAffinity pide esperar 30 s.", 30)

        with (
            patch("movie_inbox.external.filmaffinity._fetch_topic_html", fetch),
            patch("movie_inbox.web.routers.imports.pause_between_topic_pages"),
        ):
            response = self.post("/api/imports/filmaffinity-topic", {"url": TOPIC_URL})
        self.assertEqual(response.status_code, 201, response.content)
        draft = response.json()
        self.assertEqual(calls, [PAGE_1_URL, PAGE_2_URL])
        self.assertEqual(len(draft["items"]), 4)
        self.assertTrue(draft["provenance"]["partial"])
        self.assertEqual(draft["provenance"]["partial_reason"], "rate_limited")
        self.assertTrue(draft["source"]["name"].endswith("(parcial)"))

    def test_a_429_on_the_first_page_makes_no_draft(self) -> None:
        def limited(url: str, timeout: float) -> Any:
            raise FilmAffinityTopicError("rate_limited", "FilmAffinity pide esperar 30 s.", 30)

        with patch("movie_inbox.external.filmaffinity._fetch_topic_html", limited):
            response = self.post("/api/imports/filmaffinity-topic", {"url": TOPIC_URL})
        self.assertEqual(response.status_code, 429)
        self.assertEqual(response.headers["Retry-After"], "30")
        self.assertEqual(response.json()["reason"], "rate_limited")
        self.assertEqual(self.get("/api/imports").json()["drafts"], [])

    def test_bad_requests_ask_nothing_of_filmaffinity(self) -> None:
        for body, reason in (
            ({"limit": 151}, "topic_import_limit_invalid"),
            ({"limit": 0}, "topic_import_limit_invalid"),
            ({"url": "https://www.filmaffinity.com/es/film1.html"}, "not_a_topic"),
            ({"url": "https://www.filmaffinity.com/es/topics.php"}, "not_a_topic"),
        ):
            with self.subTest(body=body):
                response, recorded = self.import_topic({}, **body)
                self.assertEqual(response.status_code, 400)
                self.assertEqual(response.json()["reason"], reason)
                self.assertEqual(recorded.requested, [])

    def test_a_member_cannot_import_a_topic(self) -> None:
        from movie_inbox.web.dependencies import require_ready_identity

        def as_member(request: Any) -> Any:
            identity = require_ready_identity(request)
            return replace(identity, user=replace(identity.user, role="member"))

        with patch("movie_inbox.web.routers.imports.require_ready_identity", as_member):
            response, recorded = self.import_topic({})
        self.assertEqual(response.status_code, 403)
        self.assertEqual(response.json()["reason"], "owner_required_for_topic_import")
        self.assertEqual(recorded.requested, [])

    def test_publishing_answers_409_until_the_origin_is_acknowledged(self) -> None:
        response, _ = self.import_topic({PAGE_1_URL: PAGE_1_HTML}, limit=30)
        draft = response.json()
        applied = self.post(
            f"/api/imports/{draft['id']}/apply",
            {
                "destination": "collection",
                "item_ids": [entry["id"] for entry in draft["items"]],
                "collection_title": "Ajedrez",
            },
        ).json()
        collection_id = applied["collection"]["id"]
        self.assertEqual(applied["collection"]["visibility"], "private")
        path = f"/api/collections/{collection_id}/visibility"
        refused = self.post(path, {"visibility": "published"})
        self.assertEqual(refused.status_code, 409)
        self.assertEqual(refused.json()["reason"], "origin_acknowledgement_required")
        self.assertIn("FilmAffinity", refused.json()["notice"])
        done = self.post(path, {"visibility": "published", "acknowledge_origin": True})
        self.assertEqual(done.status_code, 200, done.content)
        self.assertEqual(done.json()["collection"]["visibility"], "published")
        detail = self.get(f"/api/collections/{collection_id}").json()
        self.assertEqual(detail["visibility"], "published")
        self.assertEqual(detail["source_url"], CANONICAL_TOPIC_URL)
        for item in detail["items"]:
            self.assertNotIn("en_catalogo", item)
            self.assertNotIn("_availability", item)


if __name__ == "__main__":
    unittest.main()
