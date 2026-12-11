"""[IP6/IP8] Person and topic collections feed Charades and the phone only on request.

Owner's decision of 2026-12-10 (question 5): a followed person or FilmAffinity
topic collection stays out of Charades and `/api/v1` until the owner lets it
in, collection by collection. Every other collection always feeds both.
"""

from __future__ import annotations

import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from typing import Any
from unittest.mock import patch

from movie_inbox.domain.collections import CollectionItem, CuratedCollection
from movie_inbox.infrastructure.collection_repository import SqliteCollectionRepository
from movie_inbox.infrastructure.identity_repository import (
    INSTANCE_SCHEMA_VERSION,
    SqliteIdentityRepository,
)
from movie_inbox.infrastructure.starter_collections import akira_kurosawa_collection
from tests.people_api_base import MEMBER_PASSWORD, PeopleApiCase
from tests.test_person_filmography import wikidata_work

TOPIC_URL = "https://www.filmaffinity.com/es/movietopic.php?topic=149274"
SWITCH = "/api/collections/{}/devices-and-charades"


def _items(prefix: str, rows: list[tuple[str, str, str]]) -> tuple[CollectionItem, ...]:
    return tuple(
        CollectionItem(
            id=f"{prefix}{position}",
            position=position,
            item={"id": f"{prefix}{position}", "title": title, "year": year, "wikidata_id": qid},
        )
        for position, (title, year, qid) in enumerate(rows)
    )


class DevicesAndCharadesTests(PeopleApiCase):
    def setUp(self) -> None:
        super().setUp()
        self.wikidata.add("Q8006", "Akira Kurosawa")
        self.wikidata.filmographies[("Q8006", "director")] = [
            wikidata_work("Q1", "Ran", "1985"),
            wikidata_work("Q2", "Kagemusha", "1980"),
        ]
        created = self.post(
            self.owner,
            "/api/people/collections",
            {"person_ref": "wikidata:Q8006", "role": "director", "follow": True},
        )
        self.assertEqual(created.status_code, 201, created.content)
        self.person_id = created.json()["collection"]["id"]
        repository = SqliteCollectionRepository(self.instance_path)
        topic = CuratedCollection(
            id="topic-heist",
            slug="topic-heist",
            title="Robos",
            description="Selección de un tema de FilmAffinity.",
            owner_user_id=self.owner_id,
            source_kind="import",
            source_url=TOPIC_URL,
            source_label="FilmAffinity",
            items=_items(
                "filmaffinity:film",
                [("Rififi", "1955", "Q1050617"), ("Heat", "1995", "Q470560")],
            ),
        )
        repository.create_private(topic)
        repository.set_owned_visibility(self.owner_id, topic.id, "published")
        self.topic_id = topic.id
        self.curated_id = "lista-del-owner"
        repository.create_private(
            CuratedCollection(
                id=self.curated_id,
                slug=self.curated_id,
                title="Lista del owner",
                description="",
                owner_user_id=self.owner_id,
                source_kind="import",
                items=_items("curated-", [("Alien", "1979", "Q103569")]),
            )
        )
        repository.set_owned_visibility(self.owner_id, self.curated_id, "published")
        for collection_id in (self.person_id, self.topic_id, self.curated_id):
            response = self.post(
                self.member, f"/api/collections/{collection_id}/follow", {"following": True}
            )
            self.assertEqual(response.status_code, 200, response.content)
        session = self.member.post(
            "/api/v1/auth/login",
            content=json.dumps(
                {"username": "ana", "password": MEMBER_PASSWORD, "device_name": "Pixel"}
            ),
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(session.status_code, 201, session.content)
        self.bearer = {"Authorization": f"Bearer {session.json()['access_token']}"}

    def _switch(self, client: Any, collection_id: str, enabled: Any) -> Any:
        return self.post(client, SWITCH.format(collection_id), {"enabled": enabled})

    def _device_titles(self) -> dict[str, str]:
        response = self.member.get("/api/v1/collections", headers=self.bearer)
        self.assertEqual(response.status_code, 200, response.content)
        return {row["title"]: row["id"] for row in response.json()["collections"]}

    def _charades(self) -> dict[str, Any]:
        return dict(self.get(self.member, "/api/charades/status").json())

    def _summary(self, collection_id: str) -> dict[str, Any]:
        listed = self.get(self.member, "/api/collections").json()
        rows = listed["collections"] if isinstance(listed, dict) else listed
        return dict(next(row for row in rows if row["id"] == collection_id))

    def test_person_and_topic_start_off_and_everything_else_is_always_on(self) -> None:
        self.assertFalse(self._summary(self.person_id)["feeds_devices_and_charades"])
        self.assertFalse(self._summary(self.topic_id)["feeds_devices_and_charades"])
        self.assertTrue(self._summary(self.curated_id)["feeds_devices_and_charades"])
        seed = akira_kurosawa_collection(self.owner_id).id
        self.assertTrue(self._summary(seed)["feeds_devices_and_charades"])
        detail = self.get(self.owner, f"/api/collections/{self.topic_id}").json()
        self.assertFalse(detail["feeds_devices_and_charades"])
        self.assertTrue(detail["publishable"])

    def test_off_collections_are_absent_from_the_device_api_and_answer_404(self) -> None:
        titles = self._device_titles()
        self.assertEqual(set(titles), {"Lista del owner"})

        on = self._switch(self.owner, self.person_id, True)
        self.assertEqual(on.status_code, 200, on.content)
        self.assertTrue(on.json()["collection"]["feeds_devices_and_charades"])
        self.assertTrue(self._switch(self.owner, self.topic_id, True).json()["ok"])
        titles = self._device_titles()
        self.assertEqual(len(titles), 3)
        person_title = next(title for title in titles if title not in {"Lista del owner", "Robos"})
        for opaque in titles.values():
            path = f"/api/v1/collections/{opaque}/items"
            self.assertEqual(self.member.get(path, headers=self.bearer).status_code, 200)

        # Turning it off again: the phone stops seeing it, by list and by id.
        off = self._switch(self.owner, self.topic_id, False)
        self.assertEqual(off.json()["reason"], "excluded")
        self.assertFalse(off.json()["collection"]["feeds_devices_and_charades"])
        self.assertEqual(set(self._device_titles()), {"Lista del owner", person_title})
        topic_items = f"/api/v1/collections/{titles['Robos']}/items"
        self.assertEqual(self.member.get(topic_items, headers=self.bearer).status_code, 404)

    def test_charades_reads_a_person_or_topic_only_once_the_owner_lets_it_in(self) -> None:
        off = self._charades()
        self.assertTrue(self._switch(self.owner, self.topic_id, True).json()["changed"])
        topic_on = self._charades()
        self.assertGreater(topic_on["eligible"], off["eligible"])
        self.assertNotEqual(topic_on["fingerprint"], off["fingerprint"])
        self._switch(self.owner, self.person_id, True)
        both_on = self._charades()
        self.assertGreater(both_on["eligible"], topic_on["eligible"])

        self._switch(self.owner, self.topic_id, False)
        self._switch(self.owner, self.person_id, False)
        again = self._charades()
        self.assertEqual(
            (again["eligible"], again["fingerprint"]), (off["eligible"], off["fingerprint"])
        )

    def test_only_the_owner_and_only_for_person_or_topic(self) -> None:
        refused = self._switch(self.member, self.person_id, True)
        self.assertEqual(refused.status_code, 403, refused.content)
        self.assertEqual(self._switch(self.member, self.topic_id, True).status_code, 403)
        self.assertFalse(self._summary(self.person_id)["feeds_devices_and_charades"])

        other = self._switch(self.owner, self.curated_id, False)
        self.assertEqual(other.status_code, 400, other.content)
        self.assertEqual(other.json()["reason"], "not_toggleable")
        self.assertTrue(self._summary(self.curated_id)["feeds_devices_and_charades"])

        self.assertEqual(self._switch(self.owner, self.person_id, "yes").status_code, 400)
        self.assertEqual(self._switch(self.owner, "nope", True).status_code, 404)
        unchanged = self._switch(self.owner, self.person_id, False)
        self.assertEqual(unchanged.status_code, 200)
        self.assertFalse(unchanged.json()["changed"])

    def test_the_switch_needs_the_same_token_and_origin_as_any_post(self) -> None:
        path = SWITCH.format(self.person_id)
        body = json.dumps({"enabled": True})
        no_token = self.owner.post(
            path,
            content=body,
            headers={k: v for k, v in self.post_headers().items() if k != "X-Movie-Inbox-Token"},
        )
        self.assertEqual(no_token.status_code, 403, no_token.content)
        foreign = self.owner.post(
            path, content=body, headers={**self.post_headers(), "Origin": "https://evil.example"}
        )
        self.assertEqual(foreign.status_code, 403, foreign.content)
        self.assertFalse(self._summary(self.person_id)["feeds_devices_and_charades"])


class DevicesAndCharadesSchemaTests(unittest.TestCase):
    def test_v27_instance_gains_the_column_with_existing_rows_off(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            instance = Path(directory) / "instance.db"
            with patch(
                "movie_inbox.infrastructure.identity_repository.INSTANCE_SCHEMA_VERSION", 27
            ):
                SqliteIdentityRepository(instance).initialize()
            with closing(sqlite3.connect(instance)) as connection:
                columns = {
                    row[1] for row in connection.execute("PRAGMA table_info(curated_collections)")
                }
                self.assertNotIn("feeds_devices_and_charades", columns)
                connection.execute(
                    """INSERT INTO curated_collections(id, slug, title, visibility,
                    source_kind, source_url, created_at, updated_at)
                    VALUES ('t', 't', 'Robos', 'private', 'import', ?, 'then', 'then')""",
                    (TOPIC_URL,),
                )
                connection.commit()

            SqliteIdentityRepository(instance).initialize()

            with closing(sqlite3.connect(instance)) as connection:
                (version,) = connection.execute(
                    "SELECT MAX(version) FROM instance_migrations"
                ).fetchone()
                (value,) = connection.execute(
                    "SELECT feeds_devices_and_charades FROM curated_collections WHERE id = 't'"
                ).fetchone()
                with self.assertRaises(sqlite3.IntegrityError):
                    connection.execute(
                        "UPDATE curated_collections SET feeds_devices_and_charades = 2"
                    )
            self.assertEqual((version, INSTANCE_SCHEMA_VERSION), (28, 28))
            self.assertEqual(value, 0)
            repository = SqliteCollectionRepository(instance)
            with closing(sqlite3.connect(instance)) as connection:
                connection.row_factory = sqlite3.Row
                row = connection.execute(
                    "SELECT c.*, '' AS owner_username, 0 AS followed"
                    " FROM curated_collections c WHERE id = 't'"
                ).fetchone()
                collection = repository._collection(connection, row)
            self.assertTrue(collection.toggles_devices_and_charades)
            self.assertFalse(collection.feeds_devices_and_charades)
            self.assertTrue(repository.set_devices_and_charades("t", True))
            self.assertFalse(repository.set_devices_and_charades("t", True))


if __name__ == "__main__":
    unittest.main()
