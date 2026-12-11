"""SQLite repository for instance-local curated collections."""

from __future__ import annotations

import json
import re
import sqlite3
import threading
import unicodedata
import uuid
from contextlib import closing
from datetime import UTC, datetime
from pathlib import Path

from movie_inbox.application.collection_repository import CollectionRepositoryError
from movie_inbox.domain.collections import (
    CollectionItem,
    CuratedCollection,
    normalize_collection_item,
)
from movie_inbox.domain.people import Person


class SqliteCollectionRepository:
    def __init__(self, path: Path, busy_timeout: float = 10.0) -> None:
        self.path = Path(path)
        self.busy_timeout = max(0.1, busy_timeout)
        self._thread_lock = threading.RLock()

    def install_once(self, seed_key: str, collection: CuratedCollection) -> bool:
        with self._thread_lock:
            try:
                with closing(self._connect()) as connection:
                    connection.execute("BEGIN IMMEDIATE")
                    if connection.execute(
                        "SELECT 1 FROM collection_seed_records WHERE seed_key = ?",
                        (seed_key,),
                    ).fetchone():
                        connection.rollback()
                        return False
                    if (
                        connection.execute(
                            "SELECT 1 FROM users WHERE id = ? AND active = 1",
                            (collection.owner_user_id,),
                        ).fetchone()
                        is None
                    ):
                        connection.rollback()
                        raise CollectionRepositoryError("Collection seed owner is unavailable")
                    self._insert_collection(connection, collection)
                    connection.execute(
                        "INSERT INTO collection_seed_records(seed_key, installed_at) VALUES (?, ?)",
                        (seed_key, collection.created_at),
                    )
                    connection.commit()
                    return True
            except CollectionRepositoryError:
                raise
            except sqlite3.Error as error:
                raise CollectionRepositoryError(
                    f"Cannot install collection seed in: {self.path}"
                ) from error

    def create_private(self, collection: CuratedCollection) -> bool:
        if (
            collection.visibility != "private"
            or collection.built_in
            or collection.source_kind != "import"
        ):
            raise ValueError("Imported collections must be private, non-built-in collections")
        with self._thread_lock:
            try:
                with closing(self._connect()) as connection:
                    connection.execute("BEGIN IMMEDIATE")
                    existing = connection.execute(
                        "SELECT owner_user_id, source_kind FROM curated_collections WHERE id = ?",
                        (collection.id,),
                    ).fetchone()
                    if existing:
                        connection.rollback()
                        if (
                            str(existing["owner_user_id"] or "") == collection.owner_user_id
                            and str(existing["source_kind"]) == "import"
                        ):
                            return False
                        raise CollectionRepositoryError("Collection id is already in use")
                    active = connection.execute(
                        "SELECT 1 FROM users WHERE id = ? AND active = 1",
                        (collection.owner_user_id,),
                    ).fetchone()
                    if active is None:
                        connection.rollback()
                        raise CollectionRepositoryError("Collection owner is unavailable")
                    self._insert_collection(connection, collection)
                    connection.commit()
                    return True
            except CollectionRepositoryError:
                raise
            except sqlite3.Error as error:
                raise CollectionRepositoryError(
                    f"Cannot create collection in: {self.path}"
                ) from error

    def list_accessible(self, user_id: str) -> list[CuratedCollection]:
        with self._thread_lock:
            try:
                with closing(self._connect()) as connection:
                    rows = connection.execute(
                        """SELECT c.*, u.username AS owner_username,
                            EXISTS(
                                SELECT 1 FROM collection_follows f
                                WHERE f.collection_id = c.id AND f.user_id = ?
                            ) AS followed
                        FROM curated_collections c
                        LEFT JOIN users u ON u.id = c.owner_user_id
                        WHERE c.visibility = 'published' OR c.owner_user_id = ?
                        ORDER BY followed DESC, c.built_in DESC, c.title COLLATE NOCASE""",
                        (user_id, user_id),
                    ).fetchall()
                    return [self._collection(connection, row) for row in rows]
            except sqlite3.Error as error:
                raise CollectionRepositoryError(
                    f"Cannot list collections from: {self.path}"
                ) from error

    def get_accessible(self, user_id: str, collection_id: str) -> CuratedCollection | None:
        with self._thread_lock:
            try:
                with closing(self._connect()) as connection:
                    row = connection.execute(
                        """SELECT c.*, u.username AS owner_username,
                            EXISTS(
                                SELECT 1 FROM collection_follows f
                                WHERE f.collection_id = c.id AND f.user_id = ?
                            ) AS followed
                        FROM curated_collections c
                        LEFT JOIN users u ON u.id = c.owner_user_id
                        WHERE c.id = ? AND (c.visibility = 'published' OR c.owner_user_id = ?)""",
                        (user_id, collection_id, user_id),
                    ).fetchone()
                    return self._collection(connection, row) if row else None
            except sqlite3.Error as error:
                raise CollectionRepositoryError(
                    f"Cannot read collection from: {self.path}"
                ) from error

    def set_following(self, user_id: str, collection_id: str, following: bool) -> bool:
        with self._thread_lock:
            try:
                with closing(self._connect()) as connection:
                    connection.execute("BEGIN IMMEDIATE")
                    available = connection.execute(
                        """SELECT 1 FROM curated_collections
                        WHERE id = ? AND (visibility = 'published' OR owner_user_id = ?)""",
                        (collection_id, user_id),
                    ).fetchone()
                    if available is None:
                        connection.rollback()
                        return False
                    if following:
                        cursor = connection.execute(
                            """INSERT OR IGNORE INTO collection_follows
                            (collection_id, user_id, followed_at)
                            VALUES (?, ?, CURRENT_TIMESTAMP)""",
                            (collection_id, user_id),
                        )
                    else:
                        cursor = connection.execute(
                            "DELETE FROM collection_follows "
                            "WHERE collection_id = ? AND user_id = ?",
                            (collection_id, user_id),
                        )
                    connection.commit()
                    return cursor.rowcount > 0
            except sqlite3.Error as error:
                raise CollectionRepositoryError(
                    f"Cannot update collection follow in: {self.path}"
                ) from error

    def set_owned_visibility(self, owner_user_id: str, collection_id: str, visibility: str) -> bool:
        """[IP8] Publish or withdraw one of the owner's own, non-built-in collections.

        Library-derived collections ([P2]) keep their own switch and are never
        touched here.
        """

        if visibility not in {"private", "published"}:
            raise ValueError(f"Invalid collection visibility: {visibility}")
        with self._thread_lock:
            try:
                with closing(self._connect()) as connection:
                    connection.execute("BEGIN IMMEDIATE")
                    cursor = connection.execute(
                        """UPDATE curated_collections SET visibility = ?, updated_at = ?
                        WHERE id = ? AND owner_user_id = ? AND built_in = 0
                            AND derived_library_id IS NULL""",
                        (visibility, _utc_now(), collection_id, owner_user_id),
                    )
                    connection.commit()
                    return cursor.rowcount > 0
            except sqlite3.Error as error:
                raise CollectionRepositoryError(
                    f"Cannot change collection visibility in: {self.path}"
                ) from error

    def set_devices_and_charades(self, collection_id: str, enabled: bool) -> bool:
        """[IP6/IP8] Let a person or topic collection into Charades and the device API.

        The service decides who may and for which kinds; this only stores it.
        `updated_at` is left alone: the collection's content did not change.
        """

        with self._thread_lock:
            try:
                with closing(self._connect()) as connection:
                    connection.execute("BEGIN IMMEDIATE")
                    cursor = connection.execute(
                        """UPDATE curated_collections SET feeds_devices_and_charades = ?
                        WHERE id = ? AND feeds_devices_and_charades != ?""",
                        (int(enabled), collection_id, int(enabled)),
                    )
                    connection.commit()
                    return cursor.rowcount > 0
            except sqlite3.Error as error:
                raise CollectionRepositoryError(
                    f"Cannot change collection devices and charades in: {self.path}"
                ) from error

    def get_by_derived_library_id(self, library_id: str) -> CuratedCollection | None:
        with self._thread_lock:
            try:
                with closing(self._connect()) as connection:
                    row = connection.execute(
                        """SELECT c.*, u.username AS owner_username, 0 AS followed
                        FROM curated_collections c
                        LEFT JOIN users u ON u.id = c.owner_user_id
                        WHERE c.derived_library_id = ?""",
                        (library_id,),
                    ).fetchone()
                    return self._collection(connection, row) if row else None
            except sqlite3.Error as error:
                raise CollectionRepositoryError(
                    f"Cannot read derived collection from: {self.path}"
                ) from error

    def upsert_derived_collection(
        self,
        *,
        library_id: str,
        owner_user_id: str,
        default_title: str,
        items: list[CollectionItem],
    ) -> CuratedCollection:
        with self._thread_lock:
            try:
                with closing(self._connect()) as connection:
                    connection.execute("BEGIN IMMEDIATE")
                    existing = connection.execute(
                        "SELECT id FROM curated_collections WHERE derived_library_id = ?",
                        (library_id,),
                    ).fetchone()
                    now = _utc_now()
                    if existing is None:
                        collection = CuratedCollection(
                            id=f"library-{uuid.uuid4().hex}",
                            slug=f"{_slug(default_title)}-{library_id[:8]}",
                            title=default_title,
                            description="",
                            owner_user_id=owner_user_id,
                            visibility="published",
                            source_kind="user",
                            built_in=False,
                            version=1,
                            created_at=now,
                            updated_at=now,
                            derived_library_id=library_id,
                        )
                        self._insert_collection(connection, collection)
                        collection_id = collection.id
                    else:
                        collection_id = str(existing["id"])
                        connection.execute(
                            "UPDATE curated_collections SET updated_at = ?, "
                            "version = version + 1 WHERE id = ?",
                            (now, collection_id),
                        )
                    connection.execute(
                        "DELETE FROM curated_collection_items WHERE collection_id = ?",
                        (collection_id,),
                    )
                    for entry in items:
                        insert_collection_item(connection, collection_id, entry)
                    row = connection.execute(
                        """SELECT c.*, u.username AS owner_username, 0 AS followed
                        FROM curated_collections c
                        LEFT JOIN users u ON u.id = c.owner_user_id
                        WHERE c.id = ?""",
                        (collection_id,),
                    ).fetchone()
                    collection = self._collection(connection, row)
                    connection.commit()
                    return collection
            except sqlite3.Error as error:
                raise CollectionRepositoryError(
                    f"Cannot sync derived collection in: {self.path}"
                ) from error

    def set_derived_collection_details(
        self,
        library_id: str,
        *,
        title: str,
        description: str,
    ) -> None:
        with self._thread_lock:
            try:
                with closing(self._connect()) as connection:
                    connection.execute("BEGIN IMMEDIATE")
                    connection.execute(
                        """UPDATE curated_collections SET title = ?, description = ?,
                        updated_at = ? WHERE derived_library_id = ?""",
                        (title, description, _utc_now(), library_id),
                    )
                    connection.commit()
            except sqlite3.Error as error:
                raise CollectionRepositoryError(
                    f"Cannot update derived collection details in: {self.path}"
                ) from error

    def unpublish_derived_collection(self, library_id: str) -> None:
        with self._thread_lock:
            try:
                with closing(self._connect()) as connection:
                    connection.execute("BEGIN IMMEDIATE")
                    connection.execute(
                        """UPDATE curated_collections SET visibility = 'private',
                        updated_at = ? WHERE derived_library_id = ?""",
                        (_utc_now(), library_id),
                    )
                    connection.commit()
            except sqlite3.Error as error:
                raise CollectionRepositoryError(
                    f"Cannot unpublish derived collection in: {self.path}"
                ) from error

    def _connect(self) -> sqlite3.Connection:
        connection = sqlite3.connect(self.path, timeout=self.busy_timeout, isolation_level=None)
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute(f"PRAGMA busy_timeout = {int(self.busy_timeout * 1000)}")
        return connection

    @staticmethod
    def _insert_collection(connection: sqlite3.Connection, collection: CuratedCollection) -> None:
        insert_collection(connection, collection)

    @staticmethod
    def _collection(connection: sqlite3.Connection, row: sqlite3.Row) -> CuratedCollection:
        return collection_from_row(connection, row)


def insert_collection(connection: sqlite3.Connection, collection: CuratedCollection) -> None:
    # "" (the CuratedCollection.derived_library_id default) is a real value
    # a nullable FK column checks against media_libraries.id, not the same
    # as NULL -- verified directly: SQLite rejects '' with an IntegrityError
    # while NULL correctly skips FK enforcement. Every existing caller
    # (builtin seed, imports) uses the "" default, so this conversion is
    # required for them to keep working once the column exists. The same
    # holds for owner_user_id, empty for an instance-owned [IP3] person
    # collection, and for the person columns.
    connection.execute(
        """INSERT INTO curated_collections(
            id, slug, title, description, owner_user_id, visibility,
            source_kind, source_url, source_label, built_in, version,
            created_at, updated_at, derived_library_id,
            derived_person_id, derived_person_role
        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
        (
            collection.id,
            collection.slug,
            collection.title,
            collection.description,
            collection.owner_user_id or None,
            collection.visibility,
            collection.source_kind,
            collection.source_url,
            collection.source_label,
            int(collection.built_in),
            collection.version,
            collection.created_at,
            collection.updated_at,
            collection.derived_library_id or None,
            collection.derived_person_id or None,
            collection.derived_person_role or None,
        ),
    )
    for entry in collection.items:
        insert_collection_item(connection, collection.id, entry)


def insert_collection_item(
    connection: sqlite3.Connection, collection_id: str, entry: CollectionItem
) -> None:
    connection.execute(
        """INSERT INTO curated_collection_items(
            collection_id, item_id, position, payload_json, upstream_missing_since
        ) VALUES (?, ?, ?, ?, ?)""",
        (
            collection_id,
            entry.id,
            entry.position,
            _json_dump(normalize_collection_item(entry.item)),
            entry.upstream_missing_since,
        ),
    )


def collection_from_row(connection: sqlite3.Connection, row: sqlite3.Row) -> CuratedCollection:
    item_rows = connection.execute(
        """SELECT item_id, position, payload_json, upstream_missing_since
        FROM curated_collection_items
        WHERE collection_id = ? ORDER BY position, item_id""",
        (row["id"],),
    ).fetchall()
    items = tuple(
        CollectionItem(
            id=str(item["item_id"]),
            position=int(item["position"]),
            item=normalize_collection_item(_json_object(item["payload_json"])),
            upstream_missing_since=str(item["upstream_missing_since"] or ""),
        )
        for item in item_rows
    )
    person_id = str(row["derived_person_id"] or "")
    person = person_from_id(connection, person_id) if person_id else None
    return CuratedCollection(
        id=str(row["id"]),
        slug=str(row["slug"]),
        title=str(row["title"]),
        description=str(row["description"]),
        owner_user_id=str(row["owner_user_id"] or ""),
        visibility=str(row["visibility"]),
        source_kind=str(row["source_kind"]),
        source_url=str(row["source_url"]),
        source_label=str(row["source_label"]),
        built_in=bool(row["built_in"]),
        version=int(row["version"]),
        created_at=str(row["created_at"]),
        updated_at=str(row["updated_at"]),
        # An instance-owned person collection has no owner, and therefore no
        # owner name to read either: the join finds nothing by construction.
        owner_username=str(row["owner_username"] or ""),
        followed=bool(row["followed"]),
        items=items,
        derived_library_id=str(row["derived_library_id"] or ""),
        derived_person_id=person_id,
        derived_person_role=str(row["derived_person_role"] or "") if person_id else "",
        person=person,
        devices_and_charades_enabled=bool(row["feeds_devices_and_charades"]),
    )


def person_from_id(connection: sqlite3.Connection, person_id: str) -> Person | None:
    row = connection.execute("SELECT * FROM people WHERE id = ?", (person_id,)).fetchone()
    if row is None:
        return None
    aliases = tuple(
        str(alias["alias"])
        for alias in connection.execute(
            "SELECT alias FROM person_aliases WHERE person_id = ? ORDER BY created_at, alias",
            (person_id,),
        )
    )
    return Person(
        id=str(row["id"]),
        name=str(row["name"]),
        wikidata_id=str(row["wikidata_id"] or ""),
        tmdb_person_id=str(row["tmdb_person_id"] or ""),
        description=str(row["description"]),
        birth_year=str(row["birth_year"]),
        death_year=str(row["death_year"]),
        image_url=str(row["image_url"]),
        refreshed_at=str(row["refreshed_at"]),
        created_at=str(row["created_at"]),
        updated_at=str(row["updated_at"]),
        aliases=aliases,
    )


def _slug(value: str) -> str:
    text = unicodedata.normalize("NFKD", value.casefold())
    text = "".join(character for character in text if not unicodedata.combining(character))
    return re.sub(r"[^a-z0-9]+", "-", text).strip("-")[:72] or "coleccion"


def _utc_now() -> str:
    return datetime.now(UTC).isoformat()


def _json_dump(value: object) -> str:
    return json.dumps(value, ensure_ascii=True, separators=(",", ":"), sort_keys=True)


def _json_object(value: object) -> dict[str, object]:
    try:
        decoded = json.loads(str(value or "{}"))
    except json.JSONDecodeError as error:
        raise CollectionRepositoryError("Stored collection item is invalid JSON") from error
    if not isinstance(decoded, dict):
        raise CollectionRepositoryError("Stored collection item must be an object")
    return decoded
