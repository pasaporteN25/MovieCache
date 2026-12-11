"""[IP4] A person's filmography as a Club collection: create, follow, refresh.

Cierre: crear, seguir y refrescar sin mover ids de ítem; pertenencia por
`catalog_membership`, nunca por créditos; payload sin `en_catalogo`,
`_availability`, creador ni seguidores.
"""

from __future__ import annotations

import unittest
from datetime import timedelta
from typing import Any

from tests.people_api_base import PeopleApiCase
from tests.test_person_filmography import tmdb_work, wikidata_work

FORBIDDEN_KEYS = {"en_catalogo", "_availability", "followers", "follower_count", "created_by"}


def _walk_keys(value: Any) -> set[str]:
    if isinstance(value, dict):
        keys = set(value)
        for child in value.values():
            keys |= _walk_keys(child)
        return keys
    if isinstance(value, list):
        keys = set()
        for child in value:
            keys |= _walk_keys(child)
        return keys
    return set()


class PersonCollectionApiTests(PeopleApiCase):
    owner_items = [
        # Same director as the collection's person, different film: must stay
        # out of "present" -- credits never decide membership.
        {
            "id": "mine-1",
            "title": "Otra película",
            "year": "1970",
            "kind": "pelicula",
            "directors": ["Akira Kurosawa"],
        },
        # Same work, declared by its Wikidata id: present.
        {"id": "mine-2", "title": "Ran (mi copia)", "year": "1985", "wikidata_id": "Q1"},
        # Same title and year, no shared id: a question, not an answer.
        {"id": "mine-3", "title": "Kagemusha", "year": "1980", "kind": "pelicula"},
    ]

    def setUp(self) -> None:
        super().setUp()
        self.wikidata.add("Q8006", "Akira Kurosawa", description="director japonés")
        self.wikidata.filmographies[("Q8006", "director")] = [
            wikidata_work("Q1", "Ran", "1985", tmdb="11645"),
            wikidata_work("Q2", "Kagemusha", "1980"),
            wikidata_work("Q3", "Dodes'ka-den", "1970"),
        ]

    def _create(self, client: Any, ref: str = "wikidata:Q8006", **extra: Any) -> Any:
        return self.post(
            client, "/api/people/collections", {"person_ref": ref, "role": "director", **extra}
        )

    def _detail(self, client: Any, collection_id: str) -> dict[str, Any]:
        response = self.get(client, f"/api/collections/{collection_id}")
        self.assertEqual(response.status_code, 200, response.content)
        result: dict[str, Any] = response.json()
        return result

    def test_any_member_creates_it_and_it_names_no_creator(self) -> None:
        created = self._create(self.member)

        self.assertEqual(created.status_code, 201, created.content)
        collection = created.json()["collection"]
        self.assertEqual(collection["kind"], "person")
        self.assertIsNone(collection["owner"])
        self.assertEqual(collection["visibility"], "published")
        self.assertEqual(collection["person"]["id"], "wikidata:Q8006")
        self.assertEqual(collection["person"]["role"], "director")
        self.assertEqual(collection["counts"]["total"], 3)
        # The owner sees the same collection, and nothing about who added it.
        listed = self.get(self.owner, "/api/collections").json()["collections"]
        mine = next(row for row in listed if row["id"] == collection["id"])
        self.assertIsNone(mine["owner"])
        self.assertFalse(FORBIDDEN_KEYS & _walk_keys(listed))
        self.assertNotIn(self.member_id, str(listed))
        self.assertNotIn("ana", str(mine))

    def test_the_same_person_and_role_reuse_the_collection(self) -> None:
        first = self._create(self.member).json()["collection"]

        second = self._create(self.owner)

        self.assertEqual(second.status_code, 200)
        self.assertFalse(second.json()["created"])
        self.assertEqual(second.json()["collection"]["id"], first["id"])
        self.assertEqual(self.wikidata.calls.count(("filmography", "Q8006:director")), 1)

    def test_follow_is_only_for_whoever_asked(self) -> None:
        created = self._create(self.member, follow=True).json()["collection"]

        self.assertTrue(created["followed"])
        owner_view = self._detail(self.owner, created["id"])
        self.assertFalse(owner_view["followed"])

    def test_membership_is_work_identity_never_credits(self) -> None:
        collection = self._create(self.owner).json()["collection"]

        detail = self._detail(self.owner, collection["id"])

        states = {row["title"]: row["catalog"]["state"] for row in detail["items"]}
        self.assertEqual(
            states, {"Ran": "present", "Kagemusha": "review", "Dodes'ka-den": "missing"}
        )
        # The collection's own fields carry nothing operational. (`catalog`
        # describes the viewer's own catalogue to the viewer, as for every
        # collection, and is not collection data.)
        shared = [{k: v for k, v in row.items() if k != "catalog"} for row in detail["items"]]
        self.assertFalse(FORBIDDEN_KEYS & _walk_keys(shared))
        self.assertFalse(FORBIDDEN_KEYS & _walk_keys(detail["preview"]))

    def test_a_refresh_keeps_ids_and_flags_rather_than_removes(self) -> None:
        collection = self._create(self.member).json()["collection"]
        before = {
            row["collection_item_id"]
            for row in self._detail(self.member, collection["id"])["items"]
        }
        self.wikidata.filmographies[("Q8006", "director")] = [
            wikidata_work("Q1", "Ran", "1985", tmdb="11645"),
            wikidata_work("Q2", "Kagemusha", "1980"),
            wikidata_work("Q4", "Madadayo", "1993"),
        ]
        self.app.state.people_service._clock = lambda: _later(minutes=20)

        refreshed = self.post(self.member, f"/api/people/collections/{collection['id']}/refresh")

        self.assertEqual(refreshed.status_code, 200, refreshed.content)
        payload = refreshed.json()
        self.assertTrue(payload["refreshed"])
        self.assertEqual(payload["collection"]["id"], collection["id"])
        detail = self._detail(self.member, collection["id"])
        after = {row["collection_item_id"]: row for row in detail["items"]}
        self.assertTrue(before <= set(after))
        self.assertIsNotNone(after["wikidata:Q3"]["upstream_missing_since"])
        self.assertIsNone(after["wikidata:Q1"]["upstream_missing_since"])
        self.assertIn("wikidata:Q4", after)
        self.assertEqual(detail["counts"]["upstream_missing"], 1)
        # Within the next quarter hour it does not ask again.
        again = self.post(self.member, f"/api/people/collections/{collection['id']}/refresh")
        self.assertEqual(again.json()["reason"], "recently_refreshed")
        forced = self.post(
            self.member, f"/api/people/collections/{collection['id']}/refresh", {"force": True}
        )
        self.assertEqual(forced.status_code, 403)

    def test_a_refresh_that_finds_nothing_new_does_not_move_the_version(self) -> None:
        collection = self._create(self.member).json()["collection"]

        refreshed = self.post(
            self.owner, f"/api/people/collections/{collection['id']}/refresh", {"force": True}
        ).json()

        self.assertEqual(refreshed["collection"]["version"], collection["version"])
        self.assertEqual(refreshed["collection"]["updated_at"], collection["updated_at"])
        self.assertFalse(refreshed["collections"][0]["filmography"]["changed"])

    def test_a_tmdb_only_person_adopting_a_qid_keeps_collection_and_item_ids(self) -> None:
        self.tmdb.add("777", "Someone Obscure")
        self.tmdb.filmographies[("777", "director")] = [
            tmdb_work("11645", "Ran", "1985"),
            tmdb_work("700", "Obscura", "1990"),
        ]
        created = self._create(self.member, "tmdb-person:777").json()["collection"]
        self.assertEqual(created["person"]["id"], "tmdb-person:777")
        self.assertEqual(created["source_label"], "TMDb")
        self.wikidata.add("Q777000", "Someone Obscure", declared_tmdb_person_ids=("777",))
        self.wikidata.filmographies[("Q777000", "director")] = [
            wikidata_work("Q1", "Ran", "1985", tmdb="11645"),
        ]

        refreshed = self.post(
            self.owner, f"/api/people/collections/{created['id']}/refresh", {"force": True}
        ).json()

        self.assertEqual(refreshed["identity"]["changes"], ["wikidata_adopted"])
        self.assertEqual(refreshed["collection"]["id"], created["id"])
        self.assertEqual(refreshed["collection"]["person"]["id"], "wikidata:Q777000")
        self.assertEqual(refreshed["collection"]["source_label"], "Wikidata y TMDb")
        ids = {
            row["collection_item_id"] for row in self._detail(self.owner, created["id"])["items"]
        }
        self.assertEqual(ids, {"tmdb:movie:11645", "tmdb:movie:700"})

    def test_requests_that_cannot_be_served(self) -> None:
        self.wikidata.add("Q55", "Nadie Filmado")
        self.assertEqual(self._create(self.member, "wikidata:Q55").status_code, 422)
        self.assertEqual(self._create(self.member, "wikidata:Q404").status_code, 404)
        self.assertEqual(self._create(self.member, "Akira Kurosawa").status_code, 400)
        self.app.state.people_service.tmdb = None
        response = self._create(self.member, "tmdb-person:5026")
        self.assertEqual(
            (response.status_code, response.json()["reason"]), (409, "tmdb_not_configured")
        )
        self.wikidata.failing = True
        self.assertEqual(self._create(self.member, "wikidata:Q77").status_code, 503)

    def test_the_owner_drops_works_a_source_stopped_listing(self) -> None:
        collection = self._create(self.member).json()["collection"]
        self.wikidata.filmographies[("Q8006", "director")] = [wikidata_work("Q1", "Ran", "1985")]
        self.post(
            self.owner, f"/api/people/collections/{collection['id']}/refresh", {"force": True}
        )
        path = f"/api/people/collections/{collection['id']}/drop-missing"

        self.assertEqual(self.post(self.member, path).status_code, 403)
        dropped = self.post(self.owner, path).json()

        self.assertEqual(dropped["removed"], 2)
        self.assertEqual(dropped["collection"]["counts"], {"total": 1, "upstream_missing": 0})

    def test_the_owner_merges_two_rows_into_one_and_followers_move(self) -> None:
        self.tmdb.add("777", "Someone Obscure")
        self.tmdb.filmographies[("777", "director")] = [
            tmdb_work("11645", "Ran", "1985"),
            tmdb_work("700", "Obscura", "1990"),
        ]
        tmdb_collection = self._create(self.member, "tmdb-person:777", follow=True).json()[
            "collection"
        ]
        self.wikidata.add("Q777000", "Someone Obscure")
        self.wikidata.filmographies[("Q777000", "director")] = [
            wikidata_work("Q1", "Ran", "1985", tmdb="11645"),
        ]
        qid_collection = self._create(self.owner, "wikidata:Q777000").json()["collection"]
        self.wikidata.add("Q777000", "Someone Obscure", declared_tmdb_person_ids=("777",))
        self.post(
            self.owner, f"/api/people/collections/{qid_collection['id']}/refresh", {"force": True}
        )
        (case,) = self.get(self.owner, "/api/people/cases").json()["cases"]

        self.assertEqual(
            self.post(self.member, f"/api/people/cases/{case['id']}/merge").status_code, 403
        )
        merged = self.post(self.owner, f"/api/people/cases/{case['id']}/merge")

        self.assertEqual(merged.status_code, 200, merged.content)
        self.assertEqual(merged.json()["person"]["tmdb_person_id"], "777")
        listed = self.get(self.member, "/api/collections").json()["collections"]
        people = [row for row in listed if row["kind"] == "person"]
        self.assertEqual([row["id"] for row in people], [qid_collection["id"]])
        self.assertTrue(people[0]["followed"], "the member's follow moved with the merge")
        ids = {
            row["collection_item_id"]
            for row in self._detail(self.member, qid_collection["id"])["items"]
        }
        self.assertEqual(ids, {"wikidata:Q1", "tmdb:movie:700"})
        self.assertEqual(self.get(self.owner, "/api/people/cases").json()["cases"], [])
        # The folded row's id still finds the person.
        again = self._create(self.member, "tmdb-person:777")
        self.assertEqual(again.json()["collection"]["id"], qid_collection["id"])
        self.assertEqual(tmdb_collection["person"]["id"], "tmdb-person:777")


def _later(*, minutes: int) -> Any:
    from datetime import UTC, datetime

    return datetime.now(UTC) + timedelta(minutes=minutes)


if __name__ == "__main__":
    unittest.main()
