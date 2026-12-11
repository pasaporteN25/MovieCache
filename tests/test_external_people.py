"""[IP3] Wikidata and TMDb people clients against recorded-shape responses.

No network: `fetch_json` is replaced by a router over payloads with the shape
the real APIs return (trimmed by hand to the fields these parsers read).
"""

from __future__ import annotations

import unittest
from typing import Any
from unittest.mock import patch
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlparse

from movie_inbox.application.people_repository import PeopleSourceError
from movie_inbox.external.tmdb import TmdbAdapter
from movie_inbox.external.tmdb_people import TmdbPeopleClient
from movie_inbox.external.wikidata_people import (
    commons_thumbnail_url,
    fetch_wikidata_ids_for_tmdb_person,
    fetch_wikidata_person,
    search_wikidata_people,
)
from movie_inbox.infrastructure.people_sources import TmdbPeopleGateway, WikidataPeopleGateway


def _snak(value: Any) -> dict[str, Any]:
    return {"mainsnak": {"datavalue": {"value": value}}, "rank": "normal"}


def _entity(
    qid: str,
    label: str,
    description: str,
    *,
    human: bool = True,
    birth: str = "",
    death: str = "",
    image: str = "",
    tmdb: tuple[str, ...] = (),
) -> dict[str, Any]:
    claims: dict[str, Any] = {"P31": [_snak({"id": "Q5" if human else "Q11424"})]}
    if birth:
        claims["P569"] = [_snak({"time": f"+{birth}-03-23T00:00:00Z", "precision": 11})]
    if death:
        claims["P570"] = [_snak({"time": f"+{death}-09-06T00:00:00Z", "precision": 11})]
    if image:
        claims["P18"] = [_snak(image)]
    if tmdb:
        claims["P4985"] = [_snak(value) for value in tmdb]
    return {
        "type": "item",
        "id": qid,
        "labels": {"es": {"language": "es", "value": label}},
        "descriptions": {"es": {"language": "es", "value": description}},
        "claims": claims,
    }


KUROSAWA = _entity(
    "Q8006",
    "Akira Kurosawa",
    "director de cine japonés",
    birth="1910",
    death="1998",
    image="Akira Kurosawa 1943.jpg",
    tmdb=("5026",),
)
KIYOSHI = _entity("Q336186", "Kiyoshi Kurosawa", "director de cine japonés", birth="1955")
FILM = _entity("Q200299", "Kurosawa", "película documental", human=False)
SPARQL_HINTS = {
    "results": {
        "bindings": [
            {
                "person": {"value": "http://www.wikidata.org/entity/Q8006"},
                "prop": {"value": "http://www.wikidata.org/prop/direct/P57"},
                "work": {"value": "http://www.wikidata.org/entity/Q185467"},
                "workLabel": {"value": "Rashomon"},
                "links": {"value": "80"},
            },
            {
                "person": {"value": "http://www.wikidata.org/entity/Q8006"},
                "prop": {"value": "http://www.wikidata.org/prop/direct/P57"},
                "work": {"value": "http://www.wikidata.org/entity/Q189540"},
                "workLabel": {"value": "Los siete samuráis"},
                "links": {"value": "95"},
            },
            {
                "person": {"value": "http://www.wikidata.org/entity/Q8006"},
                "prop": {"value": "http://www.wikidata.org/prop/direct/P161"},
                "work": {"value": "http://www.wikidata.org/entity/Q999"},
                # An unlabeled item: counted, never shown as a title.
                "workLabel": {"value": "Q999"},
            },
        ]
    }
}


class WikidataRouter:
    def __init__(self) -> None:
        self.entities: dict[str, dict[str, Any]] = {
            "Q8006": KUROSAWA,
            "Q336186": KIYOSHI,
            "Q200299": FILM,
        }
        self.redirects: dict[str, str] = {}
        self.sparql_fails = False
        self.urls: list[str] = []

    def __call__(self, url: str, timeout: float = 8, headers: Any = None) -> dict[str, Any]:
        self.urls.append(url)
        parsed = urlparse(url)
        query = {key: values[0] for key, values in parse_qs(parsed.query).items()}
        if parsed.netloc == "query.wikidata.org":
            if self.sparql_fails:
                raise URLError("timed out")
            return SPARQL_HINTS
        if query.get("action") == "wbsearchentities":
            hits = ["Q200299", "Q8006", "Q336186"] if "Kurosawa" in query["search"] else []
            return {"search": [{"id": qid} for qid in hits]}
        if query.get("action") == "wbgetentities":
            entities: dict[str, Any] = {}
            for qid in query["ids"].split("|"):
                target = self.redirects.get(qid, qid)
                entities[qid] = self.entities.get(target, {"id": qid, "missing": ""})
            return {"entities": entities}
        if query.get("action") == "query":
            statement = query["srsearch"]
            hits = ["Q8006"] if statement == "haswbstatement:P4985=5026" else []
            return {"query": {"search": [{"title": qid} for qid in hits]}}
        raise AssertionError(f"unexpected URL {url}")


class WikidataPeopleTests(unittest.TestCase):
    def setUp(self) -> None:
        self.router = WikidataRouter()
        patcher = patch("movie_inbox.external.wikidata_people.fetch_json", self.router)
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_search_keeps_every_human_and_drops_the_film(self) -> None:
        people = search_wikidata_people("Kurosawa", limit=12)

        self.assertEqual([person.wikidata_id for person in people], ["Q8006", "Q336186"])
        akira = people[0]
        self.assertEqual(akira.name, "Akira Kurosawa")
        self.assertEqual((akira.birth_year, akira.death_year), ("1910", "1998"))
        self.assertEqual(akira.declared_tmdb_person_ids, ("5026",))
        self.assertEqual(dict(akira.work_counts), {"director": 2, "cast": 1})
        self.assertEqual(akira.known_for, ("Los siete samuráis", "Rashomon"))
        self.assertTrue(akira.image_url.startswith("https://upload.wikimedia.org/"))
        # No hint for Kiyoshi in the recorded answer: unknown, not zero.
        self.assertEqual(dict(people[1].work_counts), {})

    def test_a_failed_count_query_leaves_the_candidates(self) -> None:
        self.router.sparql_fails = True

        people = search_wikidata_people("Kurosawa", limit=12)

        self.assertEqual(len(people), 2)
        self.assertEqual(dict(people[0].work_counts), {})

    def test_a_redirect_is_followed_and_reported(self) -> None:
        self.router.redirects["Q1"] = "Q8006"

        person = fetch_wikidata_person("Q1")

        assert person is not None
        self.assertEqual((person.wikidata_id, person.redirected_from), ("Q8006", "Q1"))
        self.assertIsNone(fetch_wikidata_person("Q404"))

    def test_the_p4985_bridge_is_read_from_wikidata_statements(self) -> None:
        self.assertEqual(fetch_wikidata_ids_for_tmdb_person("5026"), ["Q8006"])
        self.assertEqual(fetch_wikidata_ids_for_tmdb_person("1"), [])
        self.assertEqual(fetch_wikidata_ids_for_tmdb_person("not-an-id"), [])

    def test_an_outage_is_an_error_through_the_gateway_not_an_empty_answer(self) -> None:
        def offline(url: str, timeout: float = 8, headers: Any = None) -> dict[str, Any]:
            raise URLError("offline")

        with patch("movie_inbox.external.wikidata_people.fetch_json", offline):
            gateway = WikidataPeopleGateway()
            with self.assertRaises(PeopleSourceError):
                gateway.wikidata_ids_for_tmdb_person("5026")
            with self.assertRaises(PeopleSourceError):
                gateway.search_people("Kurosawa", limit=5)

    def test_commons_thumbnails_use_the_hashed_upload_path(self) -> None:
        self.assertEqual(
            commons_thumbnail_url("Akira Kurosawa 1943.jpg", 320),
            "https://upload.wikimedia.org/wikipedia/commons/thumb/"
            + "2/2b/Akira_Kurosawa_1943.jpg/320px-Akira_Kurosawa_1943.jpg",
        )
        self.assertEqual(commons_thumbnail_url(""), "")


class TmdbPeopleTests(unittest.TestCase):
    def setUp(self) -> None:
        self.requests: list[str] = []

        def answer(url: str, timeout: float = 8, headers: Any = None) -> dict[str, Any]:
            self.requests.append(url)
            assert headers is not None and headers["Authorization"] == "Bearer token"
            path = urlparse(url).path
            if path.endswith("/search/person"):
                return {
                    "results": [
                        {
                            "id": 5026,
                            "name": "Akira Kurosawa",
                            "known_for_department": "Directing",
                            "profile_path": "/kurosawa.jpg",
                            "known_for": [{"title": "Rashomon"}, {"name": "Una serie"}],
                        },
                        {"id": 0, "name": "Sin id"},
                    ]
                }
            if path.endswith("/person/5026"):
                return {
                    "id": 5026,
                    "name": "Akira Kurosawa",
                    "birthday": "1910-03-23",
                    "deathday": "1998-09-06",
                    "known_for_department": "Directing",
                    # Present upstream and deliberately unused as a link.
                    "external_ids": {"wikidata_id": "Q8006"},
                }
            raise HTTPError(url, 404, "Not Found", hdrs=None, fp=None)  # type: ignore[arg-type]

        patcher = patch("movie_inbox.external.tmdb.fetch_json", answer)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.client = TmdbPeopleClient(TmdbAdapter("token"))

    def test_search_returns_people_by_tmdb_id(self) -> None:
        people = self.client.search_people("Kurosawa", limit=5)

        self.assertEqual([person.tmdb_person_id for person in people], ["5026"])
        self.assertEqual(people[0].known_for, ("Rashomon", "Una serie"))
        self.assertEqual(people[0].description, "Dirección (según TMDb)")
        self.assertEqual(people[0].image_url, "https://image.tmdb.org/t/p/w185/kurosawa.jpg")

    def test_a_person_detail_never_carries_a_wikidata_link(self) -> None:
        person = self.client.person("5026")

        assert person is not None
        self.assertEqual((person.birth_year, person.death_year), ("1910", "1998"))
        self.assertEqual(person.wikidata_id, "")
        self.assertEqual(person.declared_tmdb_person_ids, ())

    def test_the_gateway_reads_a_404_as_not_found(self) -> None:
        gateway = TmdbPeopleGateway(TmdbAdapter("token"))

        self.assertIsNone(gateway.person("404404"))


if __name__ == "__main__":
    unittest.main()
