"""[IP3] People by declared ids: Wikidata QID or TMDb person id, never a name.

The owner's rules of 2026-12-10 (Q4), one test class each where possible:
a QID is canonical; a TMDb-only person is ``tmdb-person:N``; a TMDb-only person
adopts a QID Wikidata declares for it, keeping an alias and its collections;
two rows that turn out to be one person wait for the owner; nothing joins on a
name, a description or a date.
"""

from __future__ import annotations

import ast
import json
import sqlite3
import tempfile
import unittest
import uuid
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import patch

from movie_inbox.application.auth_service import AuthService
from movie_inbox.application.collection_service import CollectionService
from movie_inbox.application.people_service import (
    PeopleService,
    PeopleSourceUnavailable,
    PersonNotFound,
)
from movie_inbox.domain.catalog import normalize_item
from movie_inbox.domain.people import (
    PersonCandidate,
    PersonReferenceError,
    canonical_person_id,
    combine_person_candidates,
    parse_person_ref,
)
from movie_inbox.infrastructure.collection_repository import SqliteCollectionRepository
from movie_inbox.infrastructure.identity_repository import (
    INSTANCE_SCHEMA_VERSION,
    SqliteIdentityRepository,
)
from movie_inbox.infrastructure.json_repository import JsonCatalogRepository
from movie_inbox.infrastructure.people_repository import SqlitePeopleRepository
from movie_inbox.infrastructure.starter_collections import (
    AKIRA_KUROSAWA_SEED_KEY,
    akira_kurosawa_collection,
)
from tests.people_fakes import FakeTmdbPeople, FakeWikidataPeople

ROOT = Path(__file__).resolve().parents[1]


def _bootstrap(root: Path) -> tuple[Path, str]:
    catalog = root / "owner.json"
    JsonCatalogRepository(catalog, normalize_item).write([])
    instance = root / "instance.db"
    owner, _ = AuthService(SqliteIdentityRepository(instance)).bootstrap_owner(
        "owner",
        "a-long-owner-password",
        catalog_name="Owner catalog",
        source_paths=[str(catalog)],
        write_path=str(catalog),
    )
    return instance, owner.id


class PersonIdRuleTests(unittest.TestCase):
    def test_a_qid_is_canonical_whenever_there_is_one(self) -> None:
        self.assertEqual(canonical_person_id("Q8006", "5026"), "wikidata:Q8006")
        self.assertEqual(canonical_person_id("", "5026"), "tmdb-person:5026")
        with self.assertRaises(PersonReferenceError):
            canonical_person_id("", "")

    def test_only_declared_id_shapes_are_references(self) -> None:
        self.assertEqual(parse_person_ref("wikidata:q8006").key, "wikidata:Q8006")
        self.assertEqual(parse_person_ref("tmdb-person:0042").key, "tmdb-person:42")
        for value in ("Akira Kurosawa", "wikidata:Kurosawa", "tmdb-person:0", "Q8006", ""):
            with self.assertRaises(PersonReferenceError, msg=value):
                parse_person_ref(value)


class CandidateCombinationTests(unittest.TestCase):
    def test_homonyms_come_back_as_several_candidates_and_none_is_chosen(self) -> None:
        first = PersonCandidate(
            wikidata_id="Q1", name="Kim Ki-duk", description="director surcoreano (1960-2020)"
        )
        second = PersonCandidate(
            wikidata_id="Q2", name="Kim Ki-duk", description="director surcoreano (1934-2017)"
        )

        rows = combine_person_candidates([first, second])

        self.assertEqual([row.key for row in rows], ["wikidata:Q1", "wikidata:Q2"])

    def test_tmdb_joins_wikidata_only_through_wikidata_s_own_p4985(self) -> None:
        declared = PersonCandidate(
            wikidata_id="Q8006", name="Akira Kurosawa", declared_tmdb_person_ids=("5026",)
        )
        same_name_undeclared = PersonCandidate(
            wikidata_id="Q99", name="Akira Kurosawa", birth_year="1910"
        )
        tmdb_declared = PersonCandidate(tmdb_person_id="5026", name="Akira Kurosawa")
        # Same name, same birth year as Q99: still not joined to anything.
        tmdb_lookalike = PersonCandidate(
            tmdb_person_id="777", name="Akira Kurosawa", birth_year="1910"
        )

        rows = combine_person_candidates(
            [declared, same_name_undeclared], [tmdb_declared, tmdb_lookalike]
        )

        self.assertEqual(
            [(row.key, row.tmdb_person_id, row.sources) for row in rows],
            [
                ("wikidata:Q8006", "5026", ("wikidata", "tmdb")),
                ("wikidata:Q99", "", ("wikidata",)),
                ("tmdb-person:777", "777", ("tmdb",)),
            ],
        )

    def test_a_tmdb_id_declared_by_two_items_joins_neither(self) -> None:
        rows = combine_person_candidates(
            [
                PersonCandidate(wikidata_id="Q1", name="A", declared_tmdb_person_ids=("9",)),
                PersonCandidate(wikidata_id="Q2", name="A", declared_tmdb_person_ids=("9",)),
            ],
            [PersonCandidate(tmdb_person_id="9", name="A")],
        )

        self.assertEqual(
            [(row.key, row.tmdb_person_id) for row in rows],
            [("wikidata:Q1", ""), ("wikidata:Q2", ""), ("tmdb-person:9", "9")],
        )

    def test_non_humans_and_people_with_no_work_in_the_role_are_dropped(self) -> None:
        rows = combine_person_candidates(
            [
                PersonCandidate(wikidata_id="Q1", name="Rashomon", is_human=False),
                PersonCandidate(wikidata_id="Q2", name="A", work_counts={"director": 0}),
                PersonCandidate(wikidata_id="Q3", name="A", work_counts={"director": 4}),
                # Unknown is not zero: the count query may have failed.
                PersonCandidate(wikidata_id="Q4", name="A"),
            ],
            role="director",
        )

        self.assertEqual([row.key for row in rows], ["wikidata:Q3", "wikidata:Q4"])


class PeopleServiceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        root = Path(self.temporary.name)
        self.instance, self.owner_id = _bootstrap(root)
        self.repository = SqlitePeopleRepository(self.instance)
        self.wikidata = FakeWikidataPeople()
        self.tmdb = FakeTmdbPeople()
        self.clock = datetime(2026, 12, 10, 12, 0, tzinfo=UTC)
        self.service = PeopleService(
            self.repository, self.wikidata, self.tmdb, clock=lambda: self.clock
        )

    def _attach_collection(self, person_id: str, role: str = "director") -> str:
        """A bare person collection, to watch it survive an id change."""

        collection_id = f"person-{uuid.uuid4().hex}"
        with closing(sqlite3.connect(self.instance)) as connection:
            connection.execute("PRAGMA foreign_keys = ON")
            connection.execute(
                """INSERT INTO curated_collections(
                    id, slug, title, owner_user_id, visibility, source_kind,
                    created_at, updated_at, derived_person_id, derived_person_role
                ) VALUES (?, ?, 'Persona', NULL, 'published', 'user', 'now', 'now', ?, ?)""",
                (collection_id, collection_id, person_id, role),
            )
            connection.execute(
                """INSERT INTO curated_collection_items(
                    collection_id, item_id, position, payload_json
                ) VALUES (?, 'tmdb:movie:11', 0, '{"id":"tmdb:movie:11","title":"Ran"}')""",
                (collection_id,),
            )
            connection.commit()
        return collection_id

    def _collection_person(self, collection_id: str) -> tuple[str, list[str]]:
        with closing(sqlite3.connect(self.instance)) as connection:
            (person_id,) = connection.execute(
                "SELECT derived_person_id FROM curated_collections WHERE id = ?",
                (collection_id,),
            ).fetchone()
            items = [
                row[0]
                for row in connection.execute(
                    "SELECT item_id FROM curated_collection_items WHERE collection_id = ?",
                    (collection_id,),
                )
            ]
        return str(person_id), items

    def test_search_lists_every_homonym_and_chooses_none(self) -> None:
        self.wikidata.add("Q1", "Kim Ki-duk", description="director (1960-2020)")
        self.wikidata.add("Q2", "Kim Ki-duk", description="director (1934-2017)")
        self.wikidata.searches["Kim Ki-duk"] = ["Q1", "Q2"]

        result = self.service.search(self.owner_id, "Kim Ki-duk")

        self.assertEqual(
            [row["person_ref"] for row in result["candidates"]], ["wikidata:Q1", "wikidata:Q2"]
        )
        self.assertIsNone(result["chosen"])
        self.assertTrue(all(row["existing"] is None for row in result["candidates"]))
        # Searching writes nothing.
        self.assertIsNone(self.repository.find_person(wikidata_id="Q1"))

    def test_without_a_tmdb_token_only_wikidata_is_asked(self) -> None:
        service = PeopleService(self.repository, self.wikidata, None)
        self.tmdb.add("5026", "Akira Kurosawa")
        self.tmdb.searches["Kurosawa"] = ["5026"]

        result = service.search(self.owner_id, "Kurosawa")

        self.assertEqual(result["sources"], {"wikidata": "ok", "tmdb": "not_configured"})
        self.assertEqual(self.tmdb.calls, [])
        with self.assertRaises(PeopleSourceUnavailable) as raised:
            service.resolve_person("tmdb-person:5026")
        self.assertEqual(raised.exception.reason, "tmdb_not_configured")

    def test_an_unreachable_source_is_reported_not_read_as_empty(self) -> None:
        self.wikidata.failing = True
        self.tmdb.add("5026", "Akira Kurosawa")
        self.tmdb.searches["Kurosawa"] = ["5026"]

        result = self.service.search(self.owner_id, "Kurosawa")

        self.assertEqual(result["sources"], {"wikidata": "unavailable", "tmdb": "ok"})
        self.assertEqual([row["person_ref"] for row in result["candidates"]], ["tmdb-person:5026"])

    def test_the_same_qid_reuses_the_same_person(self) -> None:
        self.wikidata.add("Q8006", "Akira Kurosawa")

        first = self.service.resolve_person("wikidata:Q8006")
        second = self.service.resolve_person("wikidata:Q8006")

        self.assertEqual(first.id, "wikidata:Q8006")
        self.assertEqual(second.id, first.id)
        self.assertEqual(self.wikidata.calls.count(("person", "Q8006")), 1)

    def test_a_qid_that_is_not_a_person_creates_nothing(self) -> None:
        self.wikidata.add("Q123", "Rashomon", is_human=False)

        with self.assertRaises(PersonNotFound):
            self.service.resolve_person("wikidata:Q123")
        with self.assertRaises(PersonNotFound):
            self.service.resolve_person("wikidata:Q404")
        self.assertIsNone(self.repository.find_person(wikidata_id="Q123"))

    def test_a_tmdb_choice_lands_on_the_qid_when_wikidata_declares_it(self) -> None:
        self.tmdb.add("5026", "Akira Kurosawa")
        self.wikidata.add("Q8006", "Akira Kurosawa", declared_tmdb_person_ids=("5026",))

        person = self.service.resolve_person("tmdb-person:5026")

        self.assertEqual(person.id, "wikidata:Q8006")
        self.assertEqual(person.tmdb_person_id, "5026")
        self.assertEqual(self.service.resolve_person("wikidata:Q8006").id, person.id)

    def test_a_tmdb_only_person_is_its_own_row_by_tmdb_id(self) -> None:
        self.tmdb.add("777", "Someone Obscure", birth_year="1950")

        person = self.service.resolve_person("tmdb-person:777")

        self.assertEqual(person.id, "tmdb-person:777")
        self.assertEqual(person.wikidata_id, "")

    def test_two_lookalikes_by_name_and_dates_stay_two_people(self) -> None:
        self.tmdb.add("777", "Juan Pérez", birth_year="1950")
        self.tmdb.add("778", "Juan Pérez", birth_year="1950")
        self.wikidata.add("Q5", "Juan Pérez", birth_year="1950")

        people = {
            self.service.resolve_person(ref).id
            for ref in ("tmdb-person:777", "tmdb-person:778", "wikidata:Q5")
        }

        self.assertEqual(people, {"tmdb-person:777", "tmdb-person:778", "wikidata:Q5"})
        self.assertEqual(self.service.cases(), [])

    def test_a_tmdb_only_person_adopts_a_later_qid_and_keeps_its_collection(self) -> None:
        self.tmdb.add("777", "Someone Obscure")
        person = self.service.resolve_person("tmdb-person:777")
        collection_id = self._attach_collection(person.id)
        # Weeks later someone adds the item to Wikidata, with P4985.
        self.wikidata.add("Q777000", "Someone Obscure", declared_tmdb_person_ids=("777",))

        result = self.service.reconcile_identity(person.id)

        self.assertEqual(result["changes"], ["wikidata_adopted"])
        self.assertEqual(result["person"]["id"], "wikidata:Q777000")
        self.assertEqual(result["person"]["tmdb_person_id"], "777")
        # Same collection, same items, now hanging off the QID row.
        self.assertEqual(
            self._collection_person(collection_id), ("wikidata:Q777000", ["tmdb:movie:11"])
        )
        # The former id still finds the person.
        adopted = self.repository.get_person("tmdb-person:777")
        self.assertIsNotNone(adopted)
        assert adopted is not None
        self.assertEqual(adopted.id, "wikidata:Q777000")
        self.assertEqual(adopted.aliases, ("tmdb-person:777",))
        self.assertEqual(self.service.resolve_person("tmdb-person:777").id, adopted.id)

    def test_two_rows_for_one_person_wait_for_the_owner(self) -> None:
        self.tmdb.add("777", "Someone Obscure")
        tmdb_only = self.service.resolve_person("tmdb-person:777")
        tmdb_collection = self._attach_collection(tmdb_only.id)
        self.wikidata.add("Q777000", "Someone Obscure")
        qid_row = self.service.resolve_person("wikidata:Q777000")
        qid_collection = self._attach_collection(qid_row.id)
        # Now Wikidata declares the bridge: the two rows are one person.
        self.wikidata.add("Q777000", "Someone Obscure", declared_tmdb_person_ids=("777",))

        from_tmdb = self.service.reconcile_identity(tmdb_only.id)
        from_qid = self.service.reconcile_identity(qid_row.id)

        self.assertEqual(from_tmdb["changes"], ["shared_tmdb_id_case"])
        self.assertEqual(from_qid["changes"], ["shared_tmdb_id_case"])
        # One case, whichever side noticed first; nothing merged.
        cases = self.service.cases()
        self.assertEqual(len(cases), 1)
        self.assertEqual(cases[0]["kind"], "shared_tmdb_id")
        self.assertEqual(
            (cases[0]["person_id"], cases[0]["other_person_id"]),
            ("wikidata:Q777000", "tmdb-person:777"),
        )
        self.assertEqual(cases[0]["person"]["name"], "Someone Obscure")
        self.assertEqual(self._collection_person(tmdb_collection)[0], "tmdb-person:777")
        self.assertEqual(self._collection_person(qid_collection)[0], "wikidata:Q777000")
        # Kept apart by the owner, it is not reopened by the next refresh.
        self.service.keep_separate(cases[0]["id"])
        self.service.reconcile_identity(tmdb_only.id)
        self.assertEqual(self.service.cases(), [])
        self.assertEqual(len(self.service.cases("kept_separate")), 1)

    def test_a_redirected_qid_is_adopted_when_its_target_is_free(self) -> None:
        self.wikidata.add("Q1", "Akira Kurosawa")
        person = self.service.resolve_person("wikidata:Q1")
        collection_id = self._attach_collection(person.id)
        self.wikidata.add("Q8006", "Akira Kurosawa")
        self.wikidata.redirects["Q1"] = "Q8006"

        result = self.service.reconcile_identity(person.id)

        self.assertEqual(result["changes"], ["wikidata_redirect_adopted"])
        self.assertEqual(self._collection_person(collection_id)[0], "wikidata:Q8006")
        moved = self.repository.get_person("wikidata:Q1")
        assert moved is not None
        self.assertEqual(moved.id, "wikidata:Q8006")

    def test_a_redirect_into_a_qid_with_its_own_row_is_a_case(self) -> None:
        self.wikidata.add("Q1", "Akira Kurosawa")
        self.wikidata.add("Q8006", "Akira Kurosawa")
        old = self.service.resolve_person("wikidata:Q1")
        canonical = self.service.resolve_person("wikidata:Q8006")
        self.wikidata.redirects["Q1"] = "Q8006"

        result = self.service.reconcile_identity(old.id)

        self.assertEqual(result["changes"], ["wikidata_redirect_case"])
        self.assertEqual(result["cases"][0]["evidence"], "Q1>Q8006")
        # The canonical QID's row is the one a merge would keep.
        self.assertEqual(
            (result["cases"][0]["person_id"], result["cases"][0]["other_person_id"]),
            ("wikidata:Q8006", "wikidata:Q1"),
        )
        self.assertIsNotNone(self.repository.get_person(old.id))
        self.assertIsNotNone(self.repository.get_person(canonical.id))

    def test_an_unreachable_wikidata_never_downgrades_or_unlinks(self) -> None:
        self.tmdb.add("5026", "Akira Kurosawa")
        self.wikidata.add("Q8006", "Akira Kurosawa", declared_tmdb_person_ids=("5026",))
        person = self.service.resolve_person("wikidata:Q8006")
        self.wikidata.failing = True

        with self.assertRaises(PeopleSourceUnavailable):
            self.service.reconcile_identity(person.id)
        again = self.repository.get_person(person.id)
        assert again is not None
        self.assertEqual((again.id, again.tmdb_person_id), ("wikidata:Q8006", "5026"))

    def test_search_marks_a_person_that_already_exists(self) -> None:
        self.wikidata.add("Q8006", "Akira Kurosawa")
        self.wikidata.searches["Kurosawa"] = ["Q8006"]
        person = self.service.resolve_person("wikidata:Q8006")
        collection_id = self._attach_collection(person.id)

        candidate = self.service.search(self.owner_id, "Kurosawa")["candidates"][0]

        self.assertEqual(candidate["existing"]["person_id"], "wikidata:Q8006")
        self.assertEqual(
            [row["collection_id"] for row in candidate["existing"]["collections"]],
            [collection_id],
        )

    def test_refresh_is_throttled_per_person(self) -> None:
        self.wikidata.add("Q8006", "Akira Kurosawa")
        person = self.service.resolve_person("wikidata:Q8006")
        self.assertTrue(self.service.refresh_due(person))

        self.service.reconcile_identity(person.id)
        refreshed = self.repository.get_person(person.id)
        assert refreshed is not None
        self.assertFalse(self.service.refresh_due(refreshed))
        self.clock = self.clock.replace(hour=13)
        self.assertTrue(self.service.refresh_due(refreshed))


class PeopleSchemaTests(unittest.TestCase):
    def test_v26_instance_gains_people_without_losing_collections_or_follows(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            with patch(
                "movie_inbox.infrastructure.identity_repository.INSTANCE_SCHEMA_VERSION", 26
            ):
                instance, owner_id = _bootstrap(root)
            # Written the way the v26 code wrote them: today's repository knows
            # columns a v26 table does not have yet.
            seed = akira_kurosawa_collection(owner_id)
            with closing(sqlite3.connect(instance)) as connection:
                connection.execute(
                    """INSERT INTO curated_collections(id, slug, title, owner_user_id,
                    visibility, source_kind, built_in, created_at, updated_at)
                    VALUES (?, ?, ?, ?, 'published', 'builtin', 1, 'then', 'then')""",
                    (seed.id, seed.slug, seed.title, owner_id),
                )
                connection.executemany(
                    """INSERT INTO curated_collection_items(collection_id, item_id, position,
                    payload_json) VALUES (?, ?, ?, ?)""",
                    [
                        (seed.id, entry.id, entry.position, json.dumps(entry.item))
                        for entry in seed.items
                    ],
                )
                connection.execute(
                    "INSERT INTO collection_seed_records(seed_key, installed_at)"
                    " VALUES (?, 'then')",
                    (AKIRA_KUROSAWA_SEED_KEY,),
                )
                connection.execute(
                    "INSERT INTO collection_follows(collection_id, user_id, followed_at)"
                    " VALUES (?, ?, 'then')",
                    (seed.id, owner_id),
                )
                connection.commit()
            collections = SqliteCollectionRepository(instance)
            with closing(sqlite3.connect(instance)) as connection:
                tables = {
                    row[0]
                    for row in connection.execute(
                        "SELECT name FROM sqlite_master WHERE type='table'"
                    )
                }
            self.assertNotIn("people", tables)

            SqliteIdentityRepository(instance).initialize()

            with closing(sqlite3.connect(instance)) as connection:
                (version,) = connection.execute(
                    "SELECT MAX(version) FROM instance_migrations"
                ).fetchone()
                tables = {
                    row[0]
                    for row in connection.execute(
                        "SELECT name FROM sqlite_master WHERE type='table'"
                    )
                }
                columns = {
                    row[1] for row in connection.execute("PRAGMA table_info(curated_collections)")
                }
            self.assertEqual(version, INSTANCE_SCHEMA_VERSION)
            self.assertGreaterEqual(INSTANCE_SCHEMA_VERSION, 27)
            self.assertTrue({"people", "person_aliases", "person_identity_cases"} <= tables)
            self.assertTrue({"derived_person_id", "derived_person_role"} <= columns)
            service = CollectionService(collections)
            listed = service.list_collections(owner_id)
            self.assertEqual(len(listed), 1)
            self.assertTrue(listed[0]["followed"])
            self.assertEqual(listed[0]["counts"]["total"], 31)

    def test_the_database_itself_refuses_a_second_row_or_a_wrong_id(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            instance, _ = _bootstrap(Path(directory))
            with closing(sqlite3.connect(instance)) as connection:
                connection.execute("PRAGMA foreign_keys = ON")
                insert = (
                    "INSERT INTO people(id, wikidata_id, tmdb_person_id, name, created_at,"
                    " updated_at) VALUES (?, ?, ?, 'X', 'now', 'now')"
                )
                connection.execute(insert, ("wikidata:Q1", "Q1", "10"))
                for row in (
                    ("tmdb-person:10", None, "10"),  # a QID row already holds TMDb 10
                    ("wikidata:Q1", "Q1", None),  # the same QID twice
                    ("tmdb-person:11", "Q2", "11"),  # a QID row must be named by it
                    ("Akira Kurosawa", None, "12"),  # a name is never an id
                    ("x", None, None),  # no declared id at all
                ):
                    with self.assertRaises(sqlite3.IntegrityError, msg=row):
                        connection.execute(insert, row)
                collection = (
                    "INSERT INTO curated_collections(id, slug, title, created_at, updated_at,"
                    " derived_person_id, derived_person_role)"
                    " VALUES (?, ?, 'K', 'now', 'now', 'wikidata:Q1', ?)"
                )
                connection.execute(collection, ("a", "a", "director"))
                connection.execute(collection, ("b", "b", "cast"))
                with self.assertRaises(sqlite3.IntegrityError):
                    connection.execute(collection, ("c", "c", "director"))
                with self.assertRaises(sqlite3.IntegrityError):
                    connection.execute(collection, ("d", "d", "writer"))


class MatchingStaysWithoutPeopleTests(unittest.TestCase):
    """[IP3] cierre: work matching never learns about people."""

    FORBIDDEN = ("person", "people", "director", "cast", "actor", "crew", "p4985")

    def test_matching_module_names_no_people(self) -> None:
        path = ROOT / "src" / "movie_inbox" / "domain" / "matching.py"
        tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
        names: set[str] = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Name):
                names.add(node.id)
            elif isinstance(node, ast.Attribute):
                names.add(node.attr)
            elif isinstance(node, (ast.FunctionDef, ast.ClassDef)):
                names.add(node.name)
            elif isinstance(node, ast.arg):
                names.add(node.arg)
            elif isinstance(node, ast.alias):
                names.add(node.name)
            elif isinstance(node, ast.ImportFrom) and node.module:
                names.add(node.module)
            elif isinstance(node, ast.Constant) and isinstance(node.value, str):
                names.add(node.value)
        offending = sorted(
            name for name in names if any(word in name.casefold() for word in self.FORBIDDEN)
        )
        self.assertEqual(offending, [])

    def test_nothing_matching_imports_reaches_the_people_module(self) -> None:
        domain = ROOT / "src" / "movie_inbox" / "domain"
        seen: set[str] = set()
        pending = ["matching"]
        while pending:
            name = pending.pop()
            if name in seen:
                continue
            seen.add(name)
            path = domain / f"{name}.py"
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=str(path))
            for node in ast.walk(tree):
                if isinstance(node, ast.ImportFrom) and node.module:
                    if node.module.startswith("movie_inbox.domain."):
                        pending.append(node.module.removeprefix("movie_inbox.domain."))
        self.assertNotIn("people", seen)
        self.assertNotIn("collections", seen)


if __name__ == "__main__":
    unittest.main()
