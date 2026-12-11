"""[X12 C5] "Unir como partes": distinct works linked together, never merged."""

from __future__ import annotations

import json
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from movie_inbox.application.auth_service import AuthService
from movie_inbox.application.curation_service import build_curation_payload
from movie_inbox.application.curation_workflow import CatalogPointer, CurationWorkflowService
from movie_inbox.domain.catalog import normalize_item
from movie_inbox.domain.curation import (
    apply_duplicate_curation_decision,
    duplicate_decision_status,
    normalize_duplicate_decisions,
    work_relation,
)
from movie_inbox.infrastructure.curation_history import (
    JsonCurationHistoryRepository,
    MemoryCurationHistoryRepository,
)
from movie_inbox.infrastructure.identity_repository import SqliteIdentityRepository
from movie_inbox.infrastructure.json_repository import JsonCatalogRepository
from movie_inbox.infrastructure.schema import (
    CatalogSchemaError,
    extract_catalog_items,
    validate_catalog_item,
)
from movie_inbox.infrastructure.sqlite_repository import (
    MIGRATIONS,
    SCHEMA_V1,
    SqliteCatalogRepository,
)
from movie_inbox.web.app import create_app
from movie_inbox.web.config import ViewerConfig


def _volumes() -> list[Any]:
    """Two entries the duplicate rule calls the same work (title and year)."""

    return [
        normalize_item(
            {
                "id": "vol-1",
                "title": "Kill Bill",
                "year": "2003",
                "status": "watched",
                "rating": 9,
                "en_catalogo": True,
                "local_files": [{"path": "/media/Kill Bill Vol 1.mkv", "name": "Vol 1.mkv"}],
                "locked_fields": ["title"],
            }
        ),
        normalize_item(
            {
                "id": "vol-2",
                "title": "Kill Bill",
                "year": "2003",
                "status": "to_watch",
                "en_catalogo": False,
            }
        ),
    ]


def _rows(repository: JsonCatalogRepository, path: Path) -> list[dict[str, Any]]:
    rows = [item.to_dict() for item in repository.read()]
    for row in rows:
        row["_source_file"] = str(path)
    return rows


class DomainTests(unittest.TestCase):
    def test_a_related_decision_needs_a_known_relation(self) -> None:
        item: dict[str, Any] = {"id": "a"}
        with self.assertRaises(ValueError):
            apply_duplicate_curation_decision(item, "b", "related")
        with self.assertRaises(ValueError):
            apply_duplicate_curation_decision(item, "b", "related", "sequel")
        with self.assertRaises(ValueError):
            apply_duplicate_curation_decision(item, "b", "not_duplicate", "parts")
        apply_duplicate_curation_decision(item, "b", "related", "Seasons")
        self.assertEqual(item["duplicate_decisions"]["b"]["relation"], "seasons")

    def test_normalizing_drops_a_related_decision_without_a_relation(self) -> None:
        decisions = normalize_duplicate_decisions(
            {
                "x": {"status": "related", "updated_at": ""},
                "y": {"status": "related", "relation": "cuts", "updated_at": "t"},
                "z": {"status": "not_duplicate", "relation": "parts", "updated_at": "t"},
            }
        )
        self.assertEqual(
            decisions,
            {
                "y": {"status": "related", "relation": "cuts", "updated_at": "t"},
                "z": {"status": "not_duplicate", "updated_at": "t"},
            },
        )

    def test_either_side_recording_the_relation_settles_the_pair(self) -> None:
        left = {"id": "a", "duplicate_decisions": {}}
        right = {
            "id": "b",
            "duplicate_decisions": {
                "a": {"status": "related", "relation": "parts", "updated_at": ""}
            },
        }
        self.assertEqual(duplicate_decision_status(left, right), "related")
        self.assertEqual(work_relation(left, right), "parts")


class WorkflowTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.path = Path(self.temporary.name) / "catalog.json"
        self.repository = JsonCatalogRepository(self.path, normalize_item)
        self.repository.write(_volumes())
        self.workflow = CurationWorkflowService(
            lambda path: JsonCatalogRepository(Path(path), normalize_item),
            JsonCurationHistoryRepository(self.path.with_name(".history.json")),
            MemoryCurationHistoryRepository(),
        )
        self.members = [CatalogPointer(self.path, "vol-1"), CatalogPointer(self.path, "vol-2")]

    def test_relating_as_parts_keeps_both_entries_exactly_as_they_were(self) -> None:
        before = {item.id: item.to_dict() for item in self.repository.read()}
        payload = build_curation_payload(_rows(self.repository, self.path))
        self.assertEqual(payload["counts"]["duplicates"], 1)

        result = self.workflow.update_duplicate_group_decision(
            self.members,
            "related",
            relation="parts",
            history_mode="persistent",
            session_id="s",
        )

        after = {item.id: item.to_dict() for item in self.repository.read()}
        self.assertEqual(sorted(after), ["vol-1", "vol-2"])
        for item_id, row in after.items():
            unchanged = {
                key: value
                for key, value in row.items()
                if key not in {"duplicate_decisions", "curation_updated_at"}
            }
            original = {
                key: value
                for key, value in before[item_id].items()
                if key not in {"duplicate_decisions", "curation_updated_at"}
            }
            # Availability, personal status, files and locks: all untouched.
            self.assertEqual(unchanged, original)
        self.assertTrue(after["vol-1"]["en_catalogo"])
        self.assertFalse(after["vol-2"]["en_catalogo"])
        self.assertEqual(after["vol-1"]["status"], "watched")
        self.assertEqual(after["vol-2"]["status"], "to_watch")
        self.assertEqual(result["operation"]["summary"]["relation"], "parts")

        payload = build_curation_payload(_rows(self.repository, self.path))
        self.assertEqual(payload["counts"]["duplicates"], 0)
        self.assertEqual(payload["counts"]["related"], 1)
        (group,) = payload["relations"]
        self.assertEqual(group["relation"], "parts")
        self.assertEqual(group["label"], "Partes")
        self.assertEqual([member["id"] for member in group["members"]], ["vol-1", "vol-2"])

    def test_undo_brings_the_case_back(self) -> None:
        result = self.workflow.update_duplicate_group_decision(
            self.members,
            "related",
            relation="cuts",
            history_mode="persistent",
            session_id="s",
        )
        self.workflow.undo(result["operation"]["id"], history_mode="persistent", session_id="s")
        payload = build_curation_payload(_rows(self.repository, self.path))
        self.assertEqual(payload["counts"]["duplicates"], 1)
        self.assertEqual(payload["relations"], [])

    def _mergeable_pair(self) -> None:
        """Two entries "Resolver duplicados claros" merges without asking."""

        link = "https://www.imdb.com/title/tt1160419/"
        self.repository.write(
            [
                normalize_item({"id": "dune-a", "title": "Dune", "year": "2021", "imdb_url": link}),
                normalize_item({"id": "dune-b", "title": "Dune", "year": "2021", "imdb_url": link}),
            ]
        )
        self.members = [CatalogPointer(self.path, "dune-a"), CatalogPointer(self.path, "dune-b")]

    def test_resolving_clear_duplicates_never_merges_related_works(self) -> None:
        self._mergeable_pair()
        self.workflow.update_duplicate_group_decision(
            self.members,
            "related",
            relation="cuts",
            history_mode="persistent",
            session_id="s",
        )

        result = self.workflow.auto_resolve_duplicates(
            _rows(self.repository, self.path), history_mode="persistent", session_id="s"
        )

        self.assertEqual(result, {"resolved": 0, "needs_review": 0})
        self.assertEqual(len(self.repository.read()), 2)

    def test_without_a_decision_clear_duplicates_would_have_merged_them(self) -> None:
        # The control for the test above: the pair really is merged in bulk.
        self._mergeable_pair()
        result = self.workflow.auto_resolve_duplicates(
            _rows(self.repository, self.path), history_mode="persistent", session_id="s"
        )
        self.assertEqual(result["resolved"], 1)
        self.assertEqual(len(self.repository.read()), 1)


class PersistenceTests(unittest.TestCase):
    def _related_items(self) -> list[Any]:
        items = _volumes()
        apply_duplicate_curation_decision(items[0], "vol-2::catalog", "related", "parts")
        apply_duplicate_curation_decision(items[1], "vol-1::catalog", "related", "parts")
        return items

    def test_json_round_trip_keeps_the_relation(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "catalog.json"
            repository = JsonCatalogRepository(path, normalize_item)
            repository.write(self._related_items())
            document = json.loads(path.read_text(encoding="utf-8"))
            self.assertEqual(document["schema_version"], 11)
            loaded = repository.read()
            self.assertEqual(loaded[0].duplicate_decisions["vol-2::catalog"]["relation"], "parts")

    def test_a_v10_document_migrates_unchanged(self) -> None:
        row = _volumes()[0].to_dict()
        row["duplicate_decisions"] = {
            "vol-2": {"status": "not_duplicate", "updated_at": "2026-10-01"}
        }
        rows = extract_catalog_items({"schema_version": 10, "items": [row]})
        self.assertEqual(
            rows[0]["duplicate_decisions"],
            {"vol-2": {"status": "not_duplicate", "updated_at": "2026-10-01"}},
        )

    def test_v11_refuses_a_related_decision_without_its_relation(self) -> None:
        row = _volumes()[0].to_dict()
        row["duplicate_decisions"] = {"vol-2": {"status": "related", "updated_at": ""}}
        with self.assertRaises(CatalogSchemaError):
            validate_catalog_item(row)

    def test_sqlite_round_trip_keeps_the_relation(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            repository = SqliteCatalogRepository(Path(temporary) / "catalog.db", normalize_item)
            repository.write(self._related_items())
            loaded = repository.get("vol-1")
            assert loaded is not None
            self.assertEqual(
                loaded.duplicate_decisions["vol-2::catalog"],
                {
                    "status": "related",
                    "relation": "parts",
                    "updated_at": loaded.duplicate_decisions["vol-2::catalog"]["updated_at"],
                },
            )

    def test_a_v6_database_migrates_keeping_its_decisions(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary) / "catalog.db"
            with closing(sqlite3.connect(path)) as connection:
                connection.executescript(SCHEMA_V1)
                connection.execute(
                    "INSERT INTO schema_migrations(version, name, applied_at) "
                    "VALUES (1, 'initial', '2026-07-01')"
                )
                for version in range(2, 7):
                    name, statements = MIGRATIONS[version]
                    for statement in statements:
                        connection.execute(statement)
                    connection.execute(
                        "INSERT INTO schema_migrations(version, name, applied_at) "
                        "VALUES (?, ?, '2026-07-01')",
                        (version, name),
                    )
                connection.execute(
                    "INSERT INTO catalog_items(id, position, title, kind, status) "
                    "VALUES ('a', 0, 'Heat', 'pelicula', 'to_watch')"
                )
                connection.execute(
                    "INSERT INTO duplicate_decisions(item_id, other_reference, status, updated_at)"
                    " VALUES ('a', 'b', 'not_duplicate', '2026-08-01')"
                )
                connection.commit()

            repository = SqliteCatalogRepository(path, normalize_item)
            self.assertEqual(repository.database_version(), 7)
            loaded = repository.get("a")
            assert loaded is not None
            self.assertEqual(
                loaded.duplicate_decisions,
                {"b": {"status": "not_duplicate", "updated_at": "2026-08-01"}},
            )
            with closing(sqlite3.connect(path)) as connection:
                with self.assertRaises(sqlite3.IntegrityError):
                    # A relation is required for "related", and only for it.
                    connection.execute(
                        "INSERT INTO duplicate_decisions(item_id, other_reference, status) "
                        "VALUES ('a', 'c', 'related')"
                    )
                indexes = {
                    row[1] for row in connection.execute("PRAGMA index_list(duplicate_decisions)")
                }
                self.assertIn("ix_duplicate_decisions_status", indexes)


class HttpTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        root = Path(self.temporary.name)
        self.catalog = root / "catalog.json"
        JsonCatalogRepository(self.catalog, normalize_item).write(_volumes())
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

    def _members(self) -> list[dict[str, Any]]:
        curation = self.client.get("/api/curation", headers=self._headers()).json()
        (case,) = [case for case in curation["cases"] if case["type"] == "duplicate"]
        return [
            {"ref": member["ref"], "id": member["id"], "source_file": member["source_file"]}
            for member in case["members"]
        ]

    def test_relating_a_case_as_seasons_lists_it_and_keeps_both_entries(self) -> None:
        response = self.client.post(
            "/api/curation/duplicate",
            content=json.dumps(
                {"members": self._members(), "status": "related", "relation": "seasons"}
            ),
            headers=self._headers(),
        )
        self.assertEqual(response.status_code, 200, response.content)
        self.assertEqual(response.json()["operation"]["summary"]["relation"], "seasons")

        curation = self.client.get("/api/curation", headers=self._headers()).json()
        self.assertEqual(curation["counts"]["duplicates"], 0)
        self.assertEqual(curation["counts"]["related"], 1)
        self.assertEqual(curation["relations"][0]["label"], "Temporadas")
        self.assertNotIn(str(self.catalog), json.dumps(curation["relations"]))
        self.assertEqual(len(JsonCatalogRepository(self.catalog, normalize_item).read()), 2)

    def test_a_related_decision_without_a_known_relation_is_refused(self) -> None:
        for body in (
            {"status": "related"},
            {"status": "related", "relation": "sequel"},
            {"status": "not_duplicate", "relation": "parts"},
        ):
            response = self.client.post(
                "/api/curation/duplicate",
                content=json.dumps({"members": self._members(), **body}),
                headers=self._headers(),
            )
            self.assertEqual(response.status_code, 400, body)


if __name__ == "__main__":
    unittest.main()
