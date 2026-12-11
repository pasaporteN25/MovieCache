"""[X12 C5-bis] "Unir como partes": CD1/CD2 of one copy become one entry."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from movie_inbox.application.auth_service import AuthService
from movie_inbox.application.curation_service import build_curation_payload
from movie_inbox.application.curation_workflow import CatalogPointer, CurationWorkflowService
from movie_inbox.domain.catalog import normalize_item
from movie_inbox.domain.merge_review import (
    MergeReviewError,
    apply_part_order,
    file_join_plan,
)
from movie_inbox.infrastructure.curation_history import (
    JsonCurationHistoryRepository,
    MemoryCurationHistoryRepository,
)
from movie_inbox.infrastructure.identity_repository import SqliteIdentityRepository
from movie_inbox.infrastructure.json_repository import JsonCatalogRepository
from movie_inbox.web.app import create_app
from movie_inbox.web.config import ViewerConfig


def _disc_rows() -> list[dict[str, Any]]:
    """One copy split in two files, each scanned into an entry of its own.

    The first entry holds the second disc, so the order the names give (CD1,
    CD2) is not the order of the entries.
    """

    return [
        {
            "id": "lawrence-a",
            "title": "Lawrence of Arabia",
            "year": "1962",
            "status": "watched",
            "rating": 10,
            "description": "Corrected by hand",
            "locked_fields": ["description"],
            "en_catalogo": True,
            "local_files": [{"path": "/media/Lawrence CD2.avi", "name": "Lawrence CD2.avi"}],
        },
        {
            "id": "lawrence-b",
            "title": "Lawrence of Arabia",
            "year": "1962",
            "status": "to_watch",
            "description": "Scraped text",
            "en_catalogo": False,
            "local_files": [{"path": "/media/Lawrence CD1.avi", "name": "Lawrence CD1.avi"}],
        },
    ]


def _discs() -> list[Any]:
    return [normalize_item(row) for row in _disc_rows()]


def _rows(repository: JsonCatalogRepository, path: Path) -> list[dict[str, Any]]:
    rows = [item.to_dict() for item in repository.read()]
    for row in rows:
        row["_source_file"] = str(path)
    return rows


def _members(rows: list[dict[str, Any]]) -> list[tuple[str, dict[str, Any]]]:
    return [(str(row["id"]), normalize_item(row).to_dict()) for row in rows]


class DomainTests(unittest.TestCase):
    def test_the_names_propose_the_order(self) -> None:
        plan = file_join_plan(_members(_disc_rows()))
        self.assertTrue(plan["parts"])
        self.assertEqual(plan["order"], ["lawrence-b", "lawrence-a"])
        self.assertEqual(
            [(row["ref"], row["detected_part"]) for row in plan["files"]],
            [("lawrence-a", "2"), ("lawrence-b", "1")],
        )

    def test_without_a_number_in_every_name_the_order_is_the_case_order(self) -> None:
        items = _disc_rows()
        items[1]["local_files"] = [{"path": "/media/Lawrence.avi", "name": "Lawrence.avi"}]
        plan = file_join_plan(_members(items))
        self.assertTrue(plan["parts"])
        self.assertEqual(plan["order"], ["lawrence-a", "lawrence-b"])

    def test_only_one_separate_file_per_entry_can_be_joined_as_parts(self) -> None:
        two_files = _disc_rows()
        two_files[0]["local_files"].append(
            {"path": "/media/Lawrence ES.avi", "name": "Lawrence ES.avi"}
        )
        no_file = _disc_rows()
        no_file[1]["local_files"] = []
        shared = _disc_rows()
        shared[1]["local_files"] = list(shared[0]["local_files"])
        for items in (two_files, no_file, shared):
            plan = file_join_plan(_members(items))
            self.assertFalse(plan["parts"])
            self.assertEqual(plan["order"], [])
            with self.assertRaises(MergeReviewError):
                apply_part_order({"id": "x"}, _members(items), ["lawrence-a", "lawrence-b"])

    def test_copies_need_files_of_their_own_but_not_a_single_one(self) -> None:
        # [X12 C4-A] Two files in one entry are still copies, not parts.
        two_files = _disc_rows()
        two_files[0]["local_files"].append(
            {"path": "/media/Lawrence ES.avi", "name": "Lawrence ES.avi"}
        )
        plan = file_join_plan(_members(two_files))
        self.assertEqual((plan["copies"], plan["parts"], plan["file_count"]), (True, False, 3))
        no_file = _disc_rows()
        no_file[1]["local_files"] = []
        shared = _disc_rows()
        shared[1]["local_files"] = list(shared[0]["local_files"])
        for rows in (no_file, shared):
            self.assertFalse(file_join_plan(_members(rows))["copies"])

    def test_the_order_has_to_name_every_entry_once(self) -> None:
        members = _members(_disc_rows())
        for order in (["lawrence-a"], ["lawrence-a", "lawrence-a"], ["lawrence-a", "other"]):
            with self.assertRaises(MergeReviewError):
                apply_part_order(members[0][1], members, order)


class WorkflowTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.path = Path(self.temporary.name) / "catalog.json"
        self.repository = JsonCatalogRepository(self.path, normalize_item)
        self.repository.write(_discs())
        self.workflow = CurationWorkflowService(
            lambda path: JsonCatalogRepository(Path(path), normalize_item),
            JsonCurationHistoryRepository(self.path.with_name(".history.json")),
            MemoryCurationHistoryRepository(),
        )
        self.members = [
            CatalogPointer(self.path, "lawrence-a"),
            CatalogPointer(self.path, "lawrence-b"),
        ]

    def _references(self) -> list[str]:
        review = self.workflow.compare_group(self.members)
        return [str(member["ref"]) for member in review["members"]]

    def test_the_case_and_the_comparison_offer_joining_as_parts(self) -> None:
        (case,) = [
            case
            for case in build_curation_payload(_rows(self.repository, self.path))["cases"]
            if case["type"] == "duplicate"
        ]
        self.assertEqual(case["file_join"]["parts"], True)
        review = self.workflow.compare_group(self.members)
        reference_a, reference_b = self._references()
        self.assertEqual(review["file_join"]["order"], [reference_b, reference_a])

    def test_joining_as_parts_numbers_the_files_in_the_chosen_order(self) -> None:
        reference_a, reference_b = self._references()
        result = self.workflow.merge_group(
            self.members,
            choices={"status": reference_a, "rating": reference_a},
            part_order=[reference_a, reference_b],
            history_mode="persistent",
            session_id="s",
        )

        (item,) = self.repository.read()
        parts = {row["name"]: row["part"] for row in item.local_files}
        # The person chose this entry's file first, against what the names say.
        self.assertEqual(parts, {"Lawrence CD2.avi": "1", "Lawrence CD1.avi": "2"})
        self.assertTrue(item.en_catalogo)
        self.assertEqual(item.status, "watched")
        # The locked description survives and stays locked.
        self.assertEqual(item.description, "Corrected by hand")
        self.assertIn("description", item.locked_fields)
        operation = result["operation"]
        self.assertEqual(operation["action"], "merge_parts")
        self.assertEqual(operation["summary"]["part_count"], 2)

    def test_a_different_personal_status_still_has_to_be_chosen(self) -> None:
        reference_a, reference_b = self._references()
        with self.assertRaises(MergeReviewError):
            self.workflow.merge_group(
                self.members,
                part_order=[reference_b, reference_a],
                history_mode="persistent",
                session_id="s",
            )
        self.assertEqual(len(self.repository.read()), 2)

    def test_undo_brings_both_entries_back_without_parts(self) -> None:
        before = {item.id: item.to_dict() for item in self.repository.read()}
        reference_a, reference_b = self._references()
        result = self.workflow.merge_group(
            self.members,
            choices={"status": reference_b, "rating": reference_b},
            part_order=[reference_b, reference_a],
            history_mode="persistent",
            session_id="s",
        )
        self.workflow.undo(result["operation"]["id"], history_mode="persistent", session_id="s")

        after = {item.id: item.to_dict() for item in self.repository.read()}
        self.assertEqual(after, before)

    def test_a_pair_merge_takes_the_order_by_side(self) -> None:
        self.workflow.merge(
            self.members[0],
            right=self.members[1],
            choices={"status": "left", "rating": "left"},
            part_order=["right", "left"],
            history_mode="session",
            session_id="s",
        )
        (item,) = self.repository.read()
        self.assertEqual(
            {row["name"]: row["part"] for row in item.local_files},
            {"Lawrence CD1.avi": "1", "Lawrence CD2.avi": "2"},
        )

    def test_merging_copies_keeps_every_file_and_ors_availability(self) -> None:
        # [X12 C4-A] "Son copias" is the plain merge: nothing new is stored.
        (case,) = [
            case
            for case in build_curation_payload(_rows(self.repository, self.path))["cases"]
            if case["type"] == "duplicate"
        ]
        self.assertEqual(case["file_join"], {"parts": True, "copies": True, "file_count": 2})
        reference_a, reference_b = self._references()
        with self.assertRaises(MergeReviewError):
            # Watched or to watch is chosen once, for the work.
            self.workflow.merge_group(self.members, history_mode="session", session_id="s")
        self.workflow.merge_group(
            self.members,
            choices={"status": reference_b, "rating": reference_a},
            history_mode="session",
            session_id="s",
        )
        (item,) = self.repository.read()
        self.assertEqual(len(item.local_files), 2)
        self.assertTrue(item.en_catalogo)
        self.assertEqual(item.status, "to_watch")

    def test_a_plain_merge_leaves_the_parts_alone(self) -> None:
        reference_a, _ = self._references()
        result = self.workflow.merge_group(
            self.members,
            choices={"status": reference_a, "rating": reference_a},
            history_mode="persistent",
            session_id="s",
        )
        (item,) = self.repository.read()
        self.assertEqual({row["part"] for row in item.local_files}, {""})
        self.assertEqual(result["operation"]["action"], "merge_group")


class HttpTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        root = Path(self.temporary.name)
        self.catalog = root / "catalog.json"
        JsonCatalogRepository(self.catalog, normalize_item).write(_discs())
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

    def _post(self, path: str, body: dict[str, Any]) -> Any:
        return self.client.post(path, content=json.dumps(body), headers=self._headers())

    def _case(self) -> dict[str, Any]:
        curation = self.client.get("/api/curation", headers=self._headers()).json()
        (case,) = [case for case in curation["cases"] if case["type"] == "duplicate"]
        return dict(case)

    def test_compare_merge_and_undo_as_parts(self) -> None:
        case = self._case()
        self.assertTrue(case["file_join"]["parts"])
        members = [
            {"ref": member["ref"], "id": member["id"], "source_file": member["source_file"]}
            for member in case["members"]
        ]
        review = self._post("/api/curation/compare", {"members": members}).json()
        order = review["file_join"]["order"]
        self.assertEqual(
            [reference.split("::")[0] for reference in order], ["lawrence-b", "lawrence-a"]
        )
        self.assertNotIn(str(self.catalog), json.dumps(review["file_join"]))

        merged = self._post(
            "/api/curation/merge",
            {
                "members": members,
                "choices": {"status": order[0], "rating": order[1]},
                "review_id": review["review_id"],
                "parts": order,
            },
        )
        self.assertEqual(merged.status_code, 200, merged.content)
        operation = merged.json()["operation"]
        self.assertEqual(operation["action"], "merge_parts")
        (item,) = JsonCatalogRepository(self.catalog, normalize_item).read()
        self.assertEqual(
            {row["name"]: row["part"] for row in item.local_files},
            {"Lawrence CD1.avi": "1", "Lawrence CD2.avi": "2"},
        )

        undone = self._post("/api/curation/undo", {"operation_id": operation["id"]})
        self.assertEqual(undone.status_code, 200, undone.content)
        self.assertEqual(len(JsonCatalogRepository(self.catalog, normalize_item).read()), 2)

    def test_a_bad_part_order_is_refused_and_writes_nothing(self) -> None:
        case = self._case()
        members = [
            {"ref": member["ref"], "id": member["id"], "source_file": member["source_file"]}
            for member in case["members"]
        ]
        references = [member["ref"] for member in members]
        choices = {"status": references[0], "rating": references[0]}
        for parts in ("1,2", [references[0]], [references[0], references[0]], [1, 2]):
            response = self._post(
                "/api/curation/merge", {"members": members, "choices": choices, "parts": parts}
            )
            self.assertEqual(response.status_code, 400, parts)
        self.assertEqual(len(JsonCatalogRepository(self.catalog, normalize_item).read()), 2)


if __name__ == "__main__":
    unittest.main()
