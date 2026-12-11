"""SQLite store for people, their former ids and identity cases [IP3]."""

from __future__ import annotations

import sqlite3
import threading
import uuid
from collections.abc import Iterator, Mapping, Sequence
from contextlib import closing, contextmanager
from datetime import UTC, datetime
from pathlib import Path

from movie_inbox.application.people_repository import PeopleRepositoryError, PersonIdConflict
from movie_inbox.domain.collections import CollectionItem, CuratedCollection
from movie_inbox.domain.people import (
    PERSON_CASE_STATES,
    Person,
    PersonIdentityCase,
    normalize_tmdb_person_id,
    normalize_wikidata_id,
    person_case_key,
)
from movie_inbox.infrastructure.collection_repository import (
    collection_from_row,
    insert_collection,
    insert_collection_item,
    person_from_id,
)

_ALIAS_REASONS = {"tmdb_adopted_wikidata", "wikidata_redirect", "owner_merge"}


class SqlitePeopleRepository:
    def __init__(self, path: Path, busy_timeout: float = 10.0) -> None:
        self.path = Path(path)
        self.busy_timeout = max(0.1, busy_timeout)
        self._thread_lock = threading.RLock()

    def find_person(self, *, wikidata_id: str = "", tmdb_person_id: str = "") -> Person | None:
        qid = normalize_wikidata_id(wikidata_id)
        tmdb_id = normalize_tmdb_person_id(tmdb_person_id)
        with self._read("Cannot read people") as connection:
            if qid:
                row = connection.execute(
                    "SELECT id FROM people WHERE wikidata_id = ?", (qid,)
                ).fetchone()
                found = _by_alias_or_row(connection, row, f"wikidata:{qid}")
                if found is not None:
                    return found
            if tmdb_id:
                row = connection.execute(
                    "SELECT id FROM people WHERE tmdb_person_id = ?", (tmdb_id,)
                ).fetchone()
                return _by_alias_or_row(connection, row, f"tmdb-person:{tmdb_id}")
            return None

    def get_person(self, person_id: str) -> Person | None:
        with self._read("Cannot read people") as connection:
            return _resolve(connection, str(person_id or ""))

    def save_person(self, person: Person) -> Person:
        now = _utc_now()
        with self._write("Cannot save person") as connection:
            existing = connection.execute(
                "SELECT id FROM people WHERE id = ?", (person.id,)
            ).fetchone()
            try:
                if existing is None:
                    connection.execute(
                        """INSERT INTO people(
                            id, wikidata_id, tmdb_person_id, name, description,
                            birth_year, death_year, image_url, refreshed_at,
                            created_at, updated_at
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                        (
                            person.id,
                            person.wikidata_id or None,
                            person.tmdb_person_id or None,
                            person.name,
                            person.description,
                            person.birth_year,
                            person.death_year,
                            person.image_url,
                            person.refreshed_at,
                            person.created_at or now,
                            now,
                        ),
                    )
                else:
                    # Display fields only. An id changes through the two
                    # methods below and nowhere else.
                    connection.execute(
                        """UPDATE people SET name = ?, description = ?, birth_year = ?,
                        death_year = ?, image_url = ?, updated_at = ? WHERE id = ?""",
                        (
                            person.name,
                            person.description,
                            person.birth_year,
                            person.death_year,
                            person.image_url,
                            now,
                            person.id,
                        ),
                    )
            except sqlite3.IntegrityError as error:
                raise PersonIdConflict("A declared id is already held by another person") from error
            saved = person_from_id(connection, person.id)
            assert saved is not None
            return saved

    def link_tmdb_person_id(self, person_id: str, tmdb_person_id: str) -> Person:
        tmdb_id = normalize_tmdb_person_id(tmdb_person_id)
        if not tmdb_id:
            raise ValueError("Invalid TMDb person id")
        with self._write("Cannot link TMDb person id") as connection:
            try:
                connection.execute(
                    """UPDATE people SET tmdb_person_id = ?, updated_at = ?
                    WHERE id = ? AND tmdb_person_id IS NULL""",
                    (tmdb_id, _utc_now(), person_id),
                )
            except sqlite3.IntegrityError as error:
                raise PersonIdConflict("That TMDb id belongs to another person") from error
            linked = person_from_id(connection, person_id)
            if linked is None:
                raise PeopleRepositoryError("Person disappeared while linking")
            return linked

    def change_wikidata_id(
        self, person_id: str, wikidata_id: str, *, reason: str, alias: str
    ) -> Person:
        """Give a row a (new) QID, which renames it to ``wikidata:Q…``.

        The rename cascades to its collections and aliases, so the collection
        ids people follow -- and the item ids inside -- do not move.
        """

        qid = normalize_wikidata_id(wikidata_id)
        if not qid or reason not in _ALIAS_REASONS:
            raise ValueError("A QID and a known reason are required")
        new_id = f"wikidata:{qid}"
        now = _utc_now()
        with self._write("Cannot change person id") as connection:
            try:
                connection.execute(
                    "UPDATE people SET wikidata_id = ?, id = ?, updated_at = ? WHERE id = ?",
                    (qid, new_id, now, person_id),
                )
            except sqlite3.IntegrityError as error:
                raise PersonIdConflict("That QID belongs to another person") from error
            if alias and alias != new_id:
                connection.execute(
                    """INSERT OR IGNORE INTO person_aliases(alias, person_id, reason, created_at)
                    VALUES (?, ?, ?, ?)""",
                    (alias, new_id, reason, now),
                )
            changed = person_from_id(connection, new_id)
            if changed is None:
                raise PeopleRepositoryError("Person disappeared while changing its id")
            return changed

    def mark_refreshed(self, person_id: str, refreshed_at: str) -> None:
        with self._write("Cannot mark person refreshed") as connection:
            connection.execute(
                "UPDATE people SET refreshed_at = ? WHERE id = ?", (refreshed_at, person_id)
            )

    def record_case(
        self, kind: str, person_id: str, other_person_id: str, evidence: str
    ) -> PersonIdentityCase | None:
        case = PersonIdentityCase(
            id=f"person-case-{uuid.uuid4().hex}",
            kind=kind,
            person_id=person_id,
            other_person_id=other_person_id,
            evidence=evidence,
            created_at=_utc_now(),
        )
        with self._write("Cannot record identity case") as connection:
            cursor = connection.execute(
                """INSERT OR IGNORE INTO person_identity_cases(
                    id, case_key, kind, person_id, other_person_id, evidence, state, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, 'open', ?)""",
                (
                    case.id,
                    person_case_key(kind, person_id, other_person_id, evidence),
                    case.kind,
                    case.person_id,
                    case.other_person_id,
                    case.evidence,
                    case.created_at,
                ),
            )
            return case if cursor.rowcount > 0 else None

    def list_cases(self, state: str = "open") -> list[PersonIdentityCase]:
        if state not in PERSON_CASE_STATES:
            raise ValueError(f"Invalid case state: {state}")
        with self._read("Cannot list identity cases") as connection:
            rows = connection.execute(
                "SELECT * FROM person_identity_cases WHERE state = ? ORDER BY created_at, id",
                (state,),
            ).fetchall()
            return [_case(row) for row in rows]

    def get_case(self, case_id: str) -> PersonIdentityCase | None:
        with self._read("Cannot read identity case") as connection:
            row = connection.execute(
                "SELECT * FROM person_identity_cases WHERE id = ?", (case_id,)
            ).fetchone()
            return _case(row) if row else None

    def close_case(self, case_id: str, state: str) -> PersonIdentityCase | None:
        if state not in {"merged", "kept_separate"}:
            raise ValueError(f"A case closes as merged or kept_separate, not {state}")
        with self._write("Cannot close identity case") as connection:
            cursor = connection.execute(
                """UPDATE person_identity_cases SET state = ?, resolved_at = ?
                WHERE id = ? AND state = 'open'""",
                (state, _utc_now(), case_id),
            )
            if cursor.rowcount == 0:
                return None
            row = connection.execute(
                "SELECT * FROM person_identity_cases WHERE id = ?", (case_id,)
            ).fetchone()
            return _case(row)

    def person_collections(self, person_id: str, user_id: str = "") -> list[CuratedCollection]:
        with self._read("Cannot read person collections") as connection:
            person = _resolve(connection, person_id)
            if person is None:
                return []
            rows = connection.execute(
                """SELECT c.*, u.username AS owner_username,
                    EXISTS(
                        SELECT 1 FROM collection_follows f
                        WHERE f.collection_id = c.id AND f.user_id = ?
                    ) AS followed
                FROM curated_collections c
                LEFT JOIN users u ON u.id = c.owner_user_id
                WHERE c.derived_person_id = ?
                ORDER BY c.derived_person_role""",
                (user_id, person.id),
            ).fetchall()
            return [collection_from_row(connection, row) for row in rows]

    def get_person_collection(
        self, collection_id: str, user_id: str = ""
    ) -> CuratedCollection | None:
        with self._read("Cannot read person collection") as connection:
            row = _collection_row(connection, "c.id = ?", (collection_id,), user_id)
            if row is None or not row["derived_person_id"]:
                return None
            return collection_from_row(connection, row)

    def create_person_collection(
        self, collection: CuratedCollection
    ) -> tuple[CuratedCollection, bool]:
        """Insert, or return the one (person, role) already has.

        The UNIQUE index is what settles two members adding the same person at
        once; whoever comes second gets the first one's collection.
        """

        if not collection.derived_person_id or collection.owner_user_id:
            raise ValueError("A person collection belongs to the instance, not to a member")
        with self._write("Cannot create person collection") as connection:
            existing = _collection_row(
                connection,
                "c.derived_person_id = ? AND c.derived_person_role = ?",
                (collection.derived_person_id, collection.derived_person_role),
            )
            if existing is not None:
                return collection_from_row(connection, existing), False
            insert_collection(connection, collection)
            row = _collection_row(connection, "c.id = ?", (collection.id,))
            assert row is not None
            return collection_from_row(connection, row), True

    def save_person_collection(
        self,
        collection_id: str,
        *,
        title: str,
        description: str,
        source_url: str,
        source_label: str,
        items: Sequence[CollectionItem],
        changed: bool,
    ) -> CuratedCollection:
        """Replace the items, bumping version and updated_at only on a real change.

        A device replica re-reads a collection when its `updated_at` moves, so a
        refresh that found nothing new must not move it.
        """

        with self._write("Cannot save person collection") as connection:
            current = connection.execute(
                "SELECT title, description, source_url, source_label FROM curated_collections"
                " WHERE id = ? AND derived_person_id IS NOT NULL",
                (collection_id,),
            ).fetchone()
            if current is None:
                raise PeopleRepositoryError("Person collection disappeared")
            details_changed = tuple(current) != (title, description, source_url, source_label)
            if changed or details_changed:
                connection.execute(
                    """UPDATE curated_collections SET title = ?, description = ?,
                    source_url = ?, source_label = ?, version = version + 1, updated_at = ?
                    WHERE id = ?""",
                    (title, description, source_url, source_label, _utc_now(), collection_id),
                )
            if changed:
                _replace_items(connection, collection_id, items)
            row = _collection_row(connection, "c.id = ?", (collection_id,))
            assert row is not None
            return collection_from_row(connection, row)

    def republish_person_collection(self, collection_id: str) -> None:
        with self._write("Cannot republish person collection") as connection:
            connection.execute(
                """UPDATE curated_collections SET visibility = 'published', updated_at = ?
                WHERE id = ? AND derived_person_id IS NOT NULL AND visibility = 'private'""",
                (_utc_now(), collection_id),
            )

    def merge_people(
        self, keep_id: str, drop_id: str, merged_items: Mapping[str, Sequence[CollectionItem]]
    ) -> None:
        """[IP3 case] Fold one person row into another, on the owner's word.

        Followers of the folded collection now follow the kept one; a role the
        kept person had no collection for simply changes hands, with its id.
        """

        now = _utc_now()
        with self._write("Cannot merge people") as connection:
            keep = person_from_id(connection, keep_id)
            drop = person_from_id(connection, drop_id)
            if keep is None or drop is None or keep.id == drop.id:
                raise PeopleRepositoryError("Both people must exist to merge them")
            kept_roles = {
                str(row["derived_person_role"]): str(row["id"])
                for row in connection.execute(
                    "SELECT id, derived_person_role FROM curated_collections"
                    " WHERE derived_person_id = ?",
                    (keep.id,),
                )
            }
            for row in connection.execute(
                "SELECT id, derived_person_role FROM curated_collections"
                " WHERE derived_person_id = ?",
                (drop.id,),
            ).fetchall():
                role, dropped = str(row["derived_person_role"]), str(row["id"])
                target = kept_roles.get(role)
                if target is None:
                    connection.execute(
                        "UPDATE curated_collections SET derived_person_id = ?, updated_at = ?"
                        " WHERE id = ?",
                        (keep.id, now, dropped),
                    )
                    continue
                connection.execute(
                    """INSERT OR IGNORE INTO collection_follows(collection_id, user_id, followed_at)
                    SELECT ?, user_id, followed_at FROM collection_follows
                    WHERE collection_id = ?""",
                    (target, dropped),
                )
                if role in merged_items:
                    _replace_items(connection, target, merged_items[role])
                    connection.execute(
                        "UPDATE curated_collections SET version = version + 1, updated_at = ?"
                        " WHERE id = ?",
                        (now, target),
                    )
                connection.execute("DELETE FROM curated_collections WHERE id = ?", (dropped,))
            connection.execute(
                "UPDATE person_aliases SET person_id = ? WHERE person_id = ?", (keep.id, drop.id)
            )
            connection.execute("DELETE FROM people WHERE id = ?", (drop.id,))
            aliases = [drop.id]
            if drop.tmdb_person_id and keep.tmdb_person_id != drop.tmdb_person_id:
                if keep.tmdb_person_id:
                    aliases.append(f"tmdb-person:{drop.tmdb_person_id}")
                else:
                    connection.execute(
                        "UPDATE people SET tmdb_person_id = ? WHERE id = ?",
                        (drop.tmdb_person_id, keep.id),
                    )
            for alias in aliases:
                if alias != keep.id:
                    connection.execute(
                        """INSERT OR REPLACE INTO person_aliases(alias, person_id, reason,
                        created_at) VALUES (?, ?, 'owner_merge', ?)""",
                        (alias, keep.id, now),
                    )

    def retire_person_collection(self, collection_id: str) -> str:
        """[IP6] Delete with no followers; otherwise only unpublish.

        Unpublished, nobody reads it (it has no owner to see it either) and the
        follow rows wait, so asking for the same person again brings it back
        with them. Neither path touches any catalogue.
        """

        with self._write("Cannot retire person collection") as connection:
            exists = connection.execute(
                "SELECT 1 FROM curated_collections WHERE id = ? AND derived_person_id IS NOT NULL",
                (collection_id,),
            ).fetchone()
            if exists is None:
                return "not_found"
            (followers,) = connection.execute(
                "SELECT COUNT(*) FROM collection_follows WHERE collection_id = ?",
                (collection_id,),
            ).fetchone()
            if int(followers) == 0:
                connection.execute("DELETE FROM curated_collections WHERE id = ?", (collection_id,))
                return "deleted"
            connection.execute(
                """UPDATE curated_collections SET visibility = 'private', updated_at = ?
                WHERE id = ?""",
                (_utc_now(), collection_id),
            )
            return "unpublished"

    @contextmanager
    def _read(self, message: str) -> Iterator[sqlite3.Connection]:
        with self._thread_lock:
            try:
                with closing(self._connect()) as connection:
                    yield connection
            except sqlite3.Error as error:
                raise PeopleRepositoryError(f"{message}: {self.path}") from error

    @contextmanager
    def _write(self, message: str) -> Iterator[sqlite3.Connection]:
        with self._thread_lock:
            try:
                with closing(self._connect()) as connection:
                    connection.execute("BEGIN IMMEDIATE")
                    try:
                        yield connection
                    except BaseException:
                        connection.rollback()
                        raise
                    connection.commit()
            except PeopleRepositoryError:
                raise
            except sqlite3.Error as error:
                raise PeopleRepositoryError(f"{message}: {self.path}") from error

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path, timeout=self.busy_timeout, isolation_level=None)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute(f"PRAGMA busy_timeout = {int(self.busy_timeout * 1000)}")
        return connection


def _collection_row(
    connection: sqlite3.Connection,
    where: str,
    parameters: tuple[str, ...],
    user_id: str = "",
) -> sqlite3.Row | None:
    row: sqlite3.Row | None = connection.execute(
        f"""SELECT c.*, u.username AS owner_username,
            EXISTS(
                SELECT 1 FROM collection_follows f
                WHERE f.collection_id = c.id AND f.user_id = ?
            ) AS followed
        FROM curated_collections c
        LEFT JOIN users u ON u.id = c.owner_user_id
        WHERE {where}""",
        (user_id, *parameters),
    ).fetchone()
    return row


def _replace_items(
    connection: sqlite3.Connection, collection_id: str, items: Sequence[CollectionItem]
) -> None:
    connection.execute(
        "DELETE FROM curated_collection_items WHERE collection_id = ?", (collection_id,)
    )
    for entry in items:
        insert_collection_item(connection, collection_id, entry)


def _resolve(connection: sqlite3.Connection, person_id: str) -> Person | None:
    """A person by its id or by any id it used to have."""

    if not person_id:
        return None
    found = person_from_id(connection, person_id)
    if found is not None:
        return found
    alias = connection.execute(
        "SELECT person_id FROM person_aliases WHERE alias = ?", (person_id,)
    ).fetchone()
    return person_from_id(connection, str(alias["person_id"])) if alias else None


def _by_alias_or_row(
    connection: sqlite3.Connection, row: sqlite3.Row | None, alias: str
) -> Person | None:
    if row is not None:
        return person_from_id(connection, str(row["id"]))
    return _resolve(connection, alias)


def _case(row: sqlite3.Row) -> PersonIdentityCase:
    return PersonIdentityCase(
        id=str(row["id"]),
        kind=str(row["kind"]),
        person_id=str(row["person_id"]),
        other_person_id=str(row["other_person_id"]),
        evidence=str(row["evidence"]),
        state=str(row["state"]),
        created_at=str(row["created_at"]),
        resolved_at=str(row["resolved_at"]),
    )


def _utc_now() -> str:
    return datetime.now(UTC).isoformat()
