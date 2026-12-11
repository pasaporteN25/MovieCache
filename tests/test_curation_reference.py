"""[X12 C3] Reference search inside a curation case: evidence, never a decision."""

from __future__ import annotations

import json
import tempfile
import unittest
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from movie_inbox.application.auth_service import AuthService
from movie_inbox.application.curation_reference_service import (
    CurationReferenceError,
    CurationReferenceService,
    reference_query,
)
from movie_inbox.domain.catalog import normalize_item
from movie_inbox.infrastructure.identity_repository import SqliteIdentityRepository
from movie_inbox.infrastructure.json_repository import JsonCatalogRepository
from movie_inbox.web.app import create_app
from movie_inbox.web.config import ViewerConfig

IMDB_A = "https://www.imdb.com/title/tt0320661/"
IMDB_B = "https://www.imdb.com/title/tt9999999/"


def _member(item_id: str, **fields: Any) -> dict[str, Any]:
    row = normalize_item({"id": item_id, **fields}).to_dict()
    row["_source_file"] = "source-1"
    return row


class RecordingSearch:
    def __init__(self, results: Mapping[str, Sequence[Mapping[str, Any]]]) -> None:
        self.results = results
        self.calls: list[tuple[str, str]] = []

    def __call__(self, query: str, source: str) -> list[dict[str, Any]]:
        self.calls.append((query, source))
        return [dict(row) for row in self.results.get(source, [])]


class ServiceTests(unittest.TestCase):
    def test_a_result_sharing_an_id_with_every_member_is_the_same_work_for_all(self) -> None:
        members = [
            _member("en", title="Kingdom of Heaven", year="2005", imdb_url=IMDB_A),
            _member("es", title="El reino de los cielos", year="2005", imdb_url=IMDB_A),
        ]
        search = RecordingSearch(
            {"all": [{"source": "imdb", "url": IMDB_A, "title": "Kingdom of Heaven"}]}
        )

        payload = CurationReferenceService(search).search_case(members)

        self.assertEqual(search.calls, [("Kingdom of Heaven 2005", "all")])
        self.assertFalse(payload["applies_automatically"])
        reference = payload["results"][0]["reference"]
        self.assertEqual(reference["signal"], "same_work_for_all")
        self.assertEqual(
            [(row["ref"], row["level"], row["basis"]) for row in reference["verdicts"]],
            [("en::source-1", "same", "external_id"), ("es::source-1", "same", "external_id")],
        )

    def test_a_result_that_matches_one_member_and_contradicts_the_other_splits_them(
        self,
    ) -> None:
        members = [
            _member("a", title="Heat", year="1995", imdb_url=IMDB_A),
            _member("b", title="Heat", year="1995", imdb_url=IMDB_B),
        ]
        search = RecordingSearch({"all": [{"source": "imdb", "url": IMDB_A, "title": "Heat"}]})

        reference = CurationReferenceService(search).search_case(members)["results"][0]["reference"]

        self.assertEqual(reference["signal"], "splits_members")
        self.assertEqual([row["level"] for row in reference["verdicts"]], ["same", "conflict"])

    def test_description_cast_genres_and_tags_never_decide_identity(self) -> None:
        shared = {
            "description": "A blacksmith defends Jerusalem.",
            "cast": ["Orlando Bloom"],
            "genres": ["Drama"],
            "tags": ["épica"],
        }
        members = [_member("a", title="Kingdom of Heaven", year="2005", **shared)]
        search = RecordingSearch(
            {
                "all": [
                    {
                        "source": "wikipedia",
                        "url": "https://en.wikipedia.org/wiki/Other_film",
                        "title": "Another Film",
                        "year": "2005",
                        **shared,
                    }
                ]
            }
        )

        reference = CurationReferenceService(search).search_case(members)["results"][0]["reference"]

        self.assertEqual(reference["signal"], "unrelated")
        self.assertEqual(reference["verdicts"][0]["level"], "none")

    def test_strongest_evidence_comes_first_and_sources_keep_their_order_otherwise(self) -> None:
        members = [_member("a", title="Heat", year="1995", imdb_url=IMDB_A)]
        rows = [
            {"source": "wikipedia", "url": "https://en.wikipedia.org/wiki/X", "title": "X"},
            {
                "source": "wikipedia",
                "url": "https://en.wikipedia.org/wiki/Heat",
                "title": "Heat",
                "year": "1995",
            },
            {"source": "imdb", "url": IMDB_A, "title": "Heat"},
            {"source": "imdb", "url": IMDB_B, "title": "Heat 2"},
        ]

        payload = CurationReferenceService(RecordingSearch({"all": rows})).search_case(members)

        self.assertEqual(
            [result["url"] for result in payload["results"]],
            [
                IMDB_A,
                "https://en.wikipedia.org/wiki/Heat",
                IMDB_B,
                "https://en.wikipedia.org/wiki/X",
            ],
        )
        self.assertEqual(
            [result["reference"]["signal"] for result in payload["results"]],
            ["same_work_for_all", "same_work_for_all", "contradicts", "unrelated"],
        )

    def test_a_typed_query_and_source_are_used_as_given(self) -> None:
        members = [_member("a", title="Heat", year="1995")]
        search = RecordingSearch({"filmaffinity": []})

        payload = CurationReferenceService(search).search_case(
            members, query="  Heat   Michael Mann ", source="FilmAffinity"
        )

        self.assertEqual(search.calls, [("Heat Michael Mann", "filmaffinity")])
        self.assertEqual(payload["strategy"], "explicit")
        self.assertEqual(payload["count"], 0)

    def test_bad_requests_are_refused_before_any_search(self) -> None:
        search = RecordingSearch({})
        service = CurationReferenceService(search)
        with self.assertRaises(CurationReferenceError):
            service.search_case([])
        with self.assertRaises(CurationReferenceError):
            service.search_case([_member("a", title="Heat")], source="google")
        with self.assertRaises(CurationReferenceError):
            service.search_case([_member("a", title="", local_name="")])
        self.assertEqual(search.calls, [])

    def test_the_default_query_is_the_first_titled_member(self) -> None:
        self.assertEqual(
            reference_query([{"title": ""}, {"title": "Akira", "year": "1988"}]), "Akira 1988"
        )


MAL_AKIRA = "https://myanimelist.net/anime/47"
JIKAN_AKIRA = {"source": "jikan", "url": MAL_AKIRA, "title": "Akira", "mal_id": "47"}


class AnimeGoesToJikanTests(unittest.TestCase):
    """[X12 C6]"""

    def test_an_anime_case_asks_jikan_alone_when_it_answers(self) -> None:
        members = [_member("a", title="Akira", year="1988", kind="anime")]
        search = RecordingSearch({"jikan": [JIKAN_AKIRA], "all": [{"url": "x", "title": "x"}]})

        payload = CurationReferenceService(search).search_case(members)

        self.assertEqual(search.calls, [("Akira 1988", "jikan")])
        self.assertEqual(payload["strategy"], "anime_jikan_first")
        self.assertEqual(payload["consulted"], ["jikan"])
        self.assertEqual([row["url"] for row in payload["results"]], [MAL_AKIRA])

    def test_every_source_is_the_fallback_when_jikan_has_nothing(self) -> None:
        members = [_member("a", title="Akira", year="1988", kind="anime")]
        wikipedia = {
            "source": "wikipedia",
            "url": "https://en.wikipedia.org/wiki/Akira_(1988_film)",
            "title": "Akira",
        }
        search = RecordingSearch({"jikan": [], "all": [wikipedia]})

        payload = CurationReferenceService(search).search_case(members)

        self.assertEqual(search.calls, [("Akira 1988", "jikan"), ("Akira 1988", "all")])
        self.assertEqual(payload["consulted"], ["jikan", "all"])
        self.assertEqual(payload["count"], 1)

    def test_a_myanimelist_id_makes_an_entry_anime_whatever_its_kind(self) -> None:
        members = [_member("a", title="Akira", year="1988", kind="pelicula", mal_id="47")]
        search = RecordingSearch({"jikan": [JIKAN_AKIRA]})

        payload = CurationReferenceService(search).search_case(members)

        self.assertEqual(payload["consulted"], ["jikan"])
        reference = payload["results"][0]["reference"]
        self.assertEqual(reference["signal"], "same_work_for_all")
        self.assertEqual(reference["verdicts"][0]["reason"], "shared_mal_id")

    def test_a_case_mixing_anime_and_film_asks_jikan_first_then_the_rest(self) -> None:
        members = [
            _member("anime", title="Akira", year="1988", kind="anime"),
            _member("film", title="Akira", year="1988", kind="pelicula"),
        ]
        search = RecordingSearch(
            {"jikan": [JIKAN_AKIRA], "all": [JIKAN_AKIRA, {"url": "https://w/x", "title": "x"}]}
        )

        payload = CurationReferenceService(search).search_case(members)

        self.assertEqual(search.calls, [("Akira 1988", "jikan"), ("Akira 1988", "all")])
        # The Jikan row seen twice is listed once.
        self.assertEqual([row["url"] for row in payload["results"]], [MAL_AKIRA, "https://w/x"])

    def test_films_and_series_still_ask_every_source_and_a_chosen_source_wins(self) -> None:
        film = [_member("a", title="Heat", year="1995", kind="pelicula")]
        search = RecordingSearch({})
        CurationReferenceService(search).search_case(film)
        anime = [_member("b", title="Akira", year="1988", kind="anime")]
        CurationReferenceService(search).search_case(anime, source="wikipedia")
        self.assertEqual(search.calls, [("Heat 1995", "all"), ("Akira 1988", "wikipedia")])


class HttpTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        root = Path(self.temporary.name)
        self.catalog = root / "catalog.json"
        JsonCatalogRepository(self.catalog, normalize_item).write(
            [
                normalize_item(
                    {"id": "en", "title": "Kingdom of Heaven", "year": "2005", "imdb_url": IMDB_A}
                ),
                normalize_item(
                    {
                        "id": "es",
                        "title": "El reino de los cielos",
                        "year": "2005",
                        "imdb_url": IMDB_A,
                    }
                ),
            ]
        )
        instance = root / "instance.db"
        password = "a-long-local-password"
        AuthService(SqliteIdentityRepository(instance)).bootstrap_owner(
            "lucas",
            password,
            catalog_name="Catalogo",
            source_paths=[str(self.catalog)],
            write_path=str(self.catalog),
        )
        (root / "media").mkdir()
        self.config = ViewerConfig(
            patterns=[str(self.catalog)],
            title="Movie Inbox Test",
            write_json=str(self.catalog),
            image_cache=False,
            image_cache_dir=str(root / "images"),
            image_cache_max_bytes=1024,
            port=8765,
            api_token="test-token",
            instance_db=str(instance),
            member_catalog_dir=str(root / "member-catalogs"),
            library_allowed_roots=(str(root / "media"),),
            library_scheduler_poll_seconds=3600,
        )
        context = TestClient(create_app(self.config), base_url="http://127.0.0.1:8765")
        self.client = context.__enter__()
        self.addCleanup(context.__exit__, None, None, None)
        self.search = RecordingSearch(
            {"all": [{"source": "imdb", "url": IMDB_A, "title": "Kingdom of Heaven"}]}
        )
        self.client.app.state.curation_reference_search = self.search  # type: ignore[attr-defined]
        login = self.client.post(
            "/auth/login",
            content=json.dumps({"username": "lucas", "password": password}),
            headers=self._headers(),
        )
        self.assertEqual(login.status_code, 200, login.content)

    def _headers(self) -> dict[str, str]:
        return {
            "X-Movie-Inbox-Token": self.config.api_token,
            "Origin": "http://127.0.0.1:8765",
            "Content-Type": "application/json",
        }

    def _case_members(self) -> list[dict[str, Any]]:
        curation = self.client.get("/api/curation", headers=self._headers()).json()
        (case,) = [case for case in curation["cases"] if case["type"] == "duplicate"]
        return [
            {"ref": member["ref"], "id": member["id"], "source_file": member["source_file"]}
            for member in case["members"]
        ]

    def test_the_case_gets_evidence_and_nothing_is_joined_or_recorded(self) -> None:
        members = self._case_members()
        before = self.catalog.read_bytes()

        response = self.client.post(
            "/api/curation/reference",
            content=json.dumps({"members": members}),
            headers=self._headers(),
        )

        self.assertEqual(response.status_code, 200, response.content)
        payload = response.json()
        self.assertFalse(payload["applies_automatically"])
        self.assertEqual(payload["results"][0]["reference"]["signal"], "same_work_for_all")
        self.assertIn("external", payload)
        self.assertNotIn(str(self.catalog), response.text)
        # The strongest possible evidence still joins nothing: same bytes, the
        # case is still pending, and there is nothing to undo.
        self.assertEqual(self.catalog.read_bytes(), before)
        curation = self.client.get("/api/curation", headers=self._headers()).json()
        self.assertEqual(curation["counts"]["duplicates"], 1)
        history = self.client.get("/api/curation/history", headers=self._headers()).json()
        self.assertEqual(history.get("operations", []), [])

    def test_members_can_be_named_by_id_and_source(self) -> None:
        members = [
            {"id": member["id"], "source_file": member["source_file"]}
            for member in self._case_members()
        ]
        response = self.client.post(
            "/api/curation/reference",
            content=json.dumps({"members": members, "query": "Kingdom"}),
            headers=self._headers(),
        )
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(self.search.calls[-1], ("Kingdom", "all"))

    def test_an_entry_that_is_gone_is_a_404_and_a_bad_source_a_400(self) -> None:
        gone = self.client.post(
            "/api/curation/reference",
            content=json.dumps({"members": [{"id": "missing", "source_file": "source-1"}]}),
            headers=self._headers(),
        )
        self.assertEqual(gone.status_code, 404)
        bad = self.client.post(
            "/api/curation/reference",
            content=json.dumps({"members": self._case_members(), "source": "google"}),
            headers=self._headers(),
        )
        self.assertEqual(bad.status_code, 400)
        self.assertEqual(self.search.calls, [])

    def test_the_page_token_is_required(self) -> None:
        response = self.client.post(
            "/api/curation/reference",
            content=json.dumps({"members": [{"id": "en"}]}),
            headers={"Origin": "http://127.0.0.1:8765", "Content-Type": "application/json"},
        )
        self.assertEqual(response.status_code, 403)


if __name__ == "__main__":
    unittest.main()
