"""[IP6] Unfollowing and retiring person collections, the device API, Charades.

Cierre: dejar de seguir no toca el catálogo, `en_catalogo` ni las copias
(casos a–d del §5 del análisis); `kind`/`person` en el OpenAPI y en
`/api/v1/collections`; Charadas y `/api/v1` excluyen personas salvo que el owner
las incluya (ver test_collection_devices_and_charades); el backup incluye `people`.
"""

from __future__ import annotations

import json
import sqlite3
import tarfile
import tempfile
import unittest
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from movie_inbox.cli.backup import create_backup
from movie_inbox.domain.catalog import normalize_item
from movie_inbox.domain.collections import CollectionItem, CuratedCollection
from movie_inbox.infrastructure.collection_repository import SqliteCollectionRepository
from movie_inbox.infrastructure.json_repository import JsonCatalogRepository
from movie_inbox.infrastructure.starter_collections import akira_kurosawa_collection
from tests.people_api_base import MEMBER_PASSWORD, PeopleApiCase
from tests.test_person_filmography import wikidata_work


class PersonCollectionRemovalTests(PeopleApiCase):
    def setUp(self) -> None:
        super().setUp()
        self.wikidata.add("Q8006", "Akira Kurosawa")
        self.wikidata.filmographies[("Q8006", "director")] = [
            wikidata_work("Q1", "Ran", "1985"),
            wikidata_work("Q2", "Kagemusha", "1980"),
            wikidata_work("Q3", "Dodes'ka-den", "1970"),
        ]
        created = self.post(
            self.owner,
            "/api/people/collections",
            {"person_ref": "wikidata:Q8006", "role": "director", "follow": True},
        )
        self.assertEqual(created.status_code, 201, created.content)
        self.collection_id = created.json()["collection"]["id"]

    def _catalog(self) -> JsonCatalogRepository:
        return JsonCatalogRepository(self.catalog_path, normalize_item)

    def _another_followed_collection_sharing(self, qid: str) -> str:
        """A curated list that also holds one of the person's works (case b/c)."""

        repository = SqliteCollectionRepository(self.instance_path)
        collection = CuratedCollection(
            id="otra",
            slug="otra",
            title="Otra lista",
            description="",
            owner_user_id=self.owner_id,
            source_kind="import",
            items=(
                CollectionItem(
                    id="otra-0",
                    position=0,
                    item={"id": "otra-0", "title": "Ran", "year": "1985", "wikidata_id": qid},
                ),
            ),
        )
        repository.create_private(collection)
        repository.set_following(self.owner_id, collection.id, True)
        return collection.id

    def test_unfollowing_leaves_the_catalogue_its_copies_and_other_lists_alone(self) -> None:
        added = self.post(
            self.owner,
            f"/api/collections/{self.collection_id}/add",
            {"item_ids": ["wikidata:Q1", "wikidata:Q2"]},
        ).json()
        self.assertEqual(added["summary"]["added"], 2)
        # (a) One copy is on disk and has personal state.
        items = [item.to_dict() for item in self._catalog().read()]
        for item in items:
            if item["title"] == "Ran":
                item.update(en_catalogo=True, status="watched", rating=9, watched_at="2026-01-01")
        self._catalog().write([normalize_item(item) for item in items])
        other_id = self._another_followed_collection_sharing("Q1")
        before = self.catalog_path.read_bytes()

        response = self.post(
            self.owner, f"/api/collections/{self.collection_id}/follow", {"following": False}
        )

        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()["reason"], "unfollowed")
        self.assertEqual(response.json()["kept_copies"], 2)
        # (a)(d) Not one byte of the catalogue changed: copies, provenance,
        # en_catalogo and personal state stay.
        self.assertEqual(self.catalog_path.read_bytes(), before)
        ran = next(item for item in self._catalog().read() if item.title == "Ran")
        self.assertTrue(ran.en_catalogo)
        self.assertEqual((ran.status, ran.rating), ("watched", 9))
        self.assertEqual(ran.extra["collection_sources"][0]["collection_id"], self.collection_id)
        # (b)(c) The other list that shares a work is still followed and still
        # lists it.
        other = self.get(self.owner, f"/api/collections/{other_id}").json()
        self.assertTrue(other["followed"])
        self.assertEqual([row["title"] for row in other["items"]], ["Ran"])
        # (d) The person list itself is still readable and still knows what
        # you copied from it.
        detail = self.get(self.owner, f"/api/collections/{self.collection_id}").json()
        self.assertFalse(detail["followed"])
        self.assertEqual(detail["counts"]["present"], 2)

    def test_the_device_api_says_whose_list_it_is_and_drops_it_on_unfollow(self) -> None:
        self.post(self.member, f"/api/collections/{self.collection_id}/follow", {"following": True})
        session = self.member.post(
            "/api/v1/auth/login",
            content=json.dumps(
                {"username": "ana", "password": MEMBER_PASSWORD, "device_name": "Pixel"}
            ),
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(session.status_code, 201, session.content)
        bearer = {"Authorization": f"Bearer {session.json()['access_token']}"}
        # Off by default (owner's decision of 2026-12-10, question 5).
        listed = self.member.get("/api/v1/collections", headers=bearer).json()["collections"]
        self.assertEqual(listed, [])
        switched = self.post(
            self.owner,
            f"/api/collections/{self.collection_id}/devices-and-charades",
            {"enabled": True},
        )
        self.assertEqual(switched.status_code, 200, switched.content)

        (summary,) = self.member.get("/api/v1/collections", headers=bearer).json()["collections"]

        self.assertEqual(summary["kind"], "person")
        self.assertEqual(
            summary["person"],
            {
                "name": "Akira Kurosawa",
                "role": "director",
                "wikidata_id": "Q8006",
                "tmdb_person_id": None,
            },
        )
        self.assertNotIn("owner", summary)
        items_path = f"/api/v1/collections/{summary['id']}/items"
        self.assertEqual(self.member.get(items_path, headers=bearer).status_code, 200)
        self.post(
            self.member, f"/api/collections/{self.collection_id}/follow", {"following": False}
        )
        self.assertEqual(self.member.get(items_path, headers=bearer).status_code, 404)

    def test_charades_ignores_person_collections_by_default(self) -> None:
        self.post(
            self.member, f"/api/collections/{self.collection_id}/follow", {"following": False}
        )
        before = self.get(self.member, "/api/charades/status").json()

        self.post(self.member, f"/api/collections/{self.collection_id}/follow", {"following": True})
        with_person = self.get(self.member, "/api/charades/status").json()
        seed_id = akira_kurosawa_collection(self.owner_id).id
        self.post(self.member, f"/api/collections/{seed_id}/follow", {"following": True})
        with_seed = self.get(self.member, "/api/charades/status").json()

        self.assertEqual(
            (with_person["eligible"], with_person["fingerprint"]),
            (before["eligible"], before["fingerprint"]),
        )
        # The same path does feed a curated list: the exclusion is the person kind.
        self.assertGreater(with_seed["eligible"], before["eligible"])

    def test_retiring_deletes_an_unfollowed_list_and_hides_a_followed_one(self) -> None:
        path = f"/api/people/collections/{self.collection_id}"
        self.assertEqual(self.delete(self.member, path).status_code, 403)
        self.post(self.member, f"/api/collections/{self.collection_id}/follow", {"following": True})
        copied = self.post(
            self.owner, f"/api/collections/{self.collection_id}/add", {"item_ids": ["wikidata:Q1"]}
        ).json()
        self.assertEqual(copied["summary"]["added"], 1)
        before = self.catalog_path.read_bytes()

        retired = self.delete(self.owner, path)

        self.assertEqual(retired.json()["outcome"], "unpublished")
        self.assertEqual(
            self.get(self.member, f"/api/collections/{self.collection_id}").status_code, 404
        )
        self.assertEqual(self.catalog_path.read_bytes(), before)
        # Asking for the same person brings the same list back, follows intact.
        again = self.post(
            self.member,
            "/api/people/collections",
            {"person_ref": "wikidata:Q8006", "role": "director"},
        ).json()
        self.assertEqual(again["collection"]["id"], self.collection_id)
        self.assertTrue(again["collection"]["followed"])
        # Nobody following: gone for good, copies still in the catalogue.
        for client in (self.owner, self.member):
            self.post(client, f"/api/collections/{self.collection_id}/follow", {"following": False})
        self.assertEqual(self.delete(self.owner, path).json()["outcome"], "deleted")
        self.assertEqual(self.delete(self.owner, path).status_code, 404)
        self.assertEqual(self.catalog_path.read_bytes(), before)


class PeopleBackupTests(unittest.TestCase):
    def test_the_instance_backup_carries_people_and_their_aliases(self) -> None:
        from movie_inbox.application.auth_service import AuthService
        from movie_inbox.domain.people import Person
        from movie_inbox.infrastructure.identity_repository import SqliteIdentityRepository
        from movie_inbox.infrastructure.people_repository import SqlitePeopleRepository

        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "data"
            source.mkdir()
            catalog = source / "owner.json"
            JsonCatalogRepository(catalog, normalize_item).write([])
            AuthService(SqliteIdentityRepository(source / "instance.db")).bootstrap_owner(
                "owner",
                "a-long-owner-password",
                catalog_name="Owner",
                source_paths=[str(catalog)],
                write_path=str(catalog),
            )
            (source / "movie-inbox.db").write_bytes(b"catalog-state")
            people = SqlitePeopleRepository(source / "instance.db")
            person = people.save_person(
                Person(id="tmdb-person:777", name="Someone", tmdb_person_id="777")
            )
            people.change_wikidata_id(
                person.id, "Q777000", reason="tmdb_adopted_wikidata", alias=person.id
            )

            result = create_backup(source, root / "backups", now=datetime(2026, 12, 10, tzinfo=UTC))

            restored = root / "restored.db"
            with tarfile.open(result.archive, "r:gz") as bundle:
                member = bundle.extractfile("movie-inbox/instance.db")
                assert member is not None
                restored.write_bytes(member.read())
            with closing(sqlite3.connect(restored)) as connection:
                rows: list[Any] = connection.execute(
                    "SELECT id, tmdb_person_id FROM people"
                ).fetchall()
                aliases = connection.execute(
                    "SELECT alias, person_id FROM person_aliases"
                ).fetchall()
            self.assertEqual(rows, [("wikidata:Q777000", "777")])
            self.assertEqual(aliases, [("tmdb-person:777", "wikidata:Q777000")])


if __name__ == "__main__":
    unittest.main()
