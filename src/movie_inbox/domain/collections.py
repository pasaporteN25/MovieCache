"""Curated collection models and catalog-copy boundaries."""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, field, replace
from typing import Any

from movie_inbox.domain.catalog import normalize_item
from movie_inbox.domain.filmaffinity_topics import KIND_TOPIC, filmaffinity_topic_link
from movie_inbox.domain.normalization import normalize_search_text
from movie_inbox.domain.people import PERSON_ROLES, Person
from movie_inbox.domain.privacy import SHARED_CATALOG_FIELDS

COLLECTION_VISIBILITIES = {"private", "published"}
COLLECTION_SOURCE_KINDS = {"builtin", "import", "user"}
# _availability is excluded even though SHARED_CATALOG_FIELDS carries it for a
# different, already-safe caller (privacy.py's shared_catalog_item(), which
# reconstructs a clean sub-dict field-by-field). normalize_collection_item()
# below only allowlists top-level keys, so a personal catalog item's full
# _availability blob -- including nested library_id/library_name -- would
# otherwise pass through untouched. Collections never legitimately need it.
COLLECTION_ITEM_FIELDS = (SHARED_CATALOG_FIELDS - {"en_catalogo", "_availability"}) | {
    "metadata_sources",
    "file_count",
}


@dataclass(frozen=True)
class CollectionItem:
    id: str
    position: int
    item: dict[str, Any]
    # [IP4] Set when a refreshed filmography no longer lists this work. The
    # item stays -- an upstream that forgets a film is not a reason to take it
    # from people reading the list -- and the owner decides.
    upstream_missing_since: str = ""


@dataclass(frozen=True)
class CuratedCollection:
    id: str
    slug: str
    title: str
    description: str
    owner_user_id: str
    visibility: str = "private"
    source_kind: str = "user"
    source_url: str = ""
    source_label: str = ""
    built_in: bool = False
    version: int = 1
    created_at: str = ""
    updated_at: str = ""
    owner_username: str = ""
    followed: bool = False
    items: tuple[CollectionItem, ...] = field(default_factory=tuple)
    # Set only for a [P2] collection auto-generated from a scanned library's
    # confirmed availability. source_kind stays "user" for these (changing the
    # curated_collections.source_kind CHECK constraint would need SQLite's
    # unsupported recreate-table migration) -- this field, not source_kind, is
    # the real discriminator for "this collection is library-derived."
    derived_library_id: str = ""
    # [IP3] Set only for a person's filmography in one role. Same reasoning as
    # derived_library_id: the discriminator lives in its own column. Such a
    # collection belongs to the instance, so owner_user_id is empty and the
    # member who added it is not recorded anywhere.
    derived_person_id: str = ""
    derived_person_role: str = ""
    person: Person | None = None
    # [IP6/IP8] What the owner chose for a person or topic collection: whether it
    # feeds Charades and the device API. Read only through
    # `feeds_devices_and_charades`; stored as 0 for every other kind and ignored.
    devices_and_charades_enabled: bool = False

    def __post_init__(self) -> None:
        if self.visibility not in COLLECTION_VISIBILITIES:
            raise ValueError(f"Invalid collection visibility: {self.visibility}")
        if self.source_kind not in COLLECTION_SOURCE_KINDS:
            raise ValueError(f"Invalid collection source: {self.source_kind}")
        if not self.id or not self.slug or not self.title.strip():
            raise ValueError("A collection requires an id, slug and title")
        if bool(self.derived_person_id) != bool(self.derived_person_role):
            raise ValueError("A person collection needs both a person and a role")
        if self.derived_person_role and self.derived_person_role not in PERSON_ROLES:
            raise ValueError(f"Invalid person role: {self.derived_person_role}")

    @property
    def kind(self) -> str:
        """`person`, `library` or `curated`: what a client may say about its origin."""

        if self.derived_person_id:
            return "person"
        if self.derived_library_id:
            return "library"
        return "curated"

    @property
    def is_filmaffinity_topic(self) -> bool:
        """[IP8] An owner's collection imported from a FilmAffinity topic."""

        if self.built_in or self.derived_library_id or self.derived_person_id:
            return False
        if self.source_kind != "import":
            return False
        link = filmaffinity_topic_link(self.source_url)
        return link is not None and link.kind == KIND_TOPIC

    @property
    def toggles_devices_and_charades(self) -> bool:
        """[IP6/IP8] Person and topic collections stay out of Charades and the
        device API unless the owner lets them in (owner's decision of
        2026-12-10, question 5). Any other collection always feeds both."""

        return self.kind == "person" or self.is_filmaffinity_topic

    @property
    def feeds_devices_and_charades(self) -> bool:
        if self.toggles_devices_and_charades:
            return self.devices_and_charades_enabled
        return True


def normalize_collection_item(value: Mapping[str, Any]) -> dict[str, Any]:
    """Keep shareable work identity and metadata, never personal state."""
    normalized = normalize_item(value).to_dict()
    item = {key: normalized[key] for key in COLLECTION_ITEM_FIELDS if key in normalized}
    if not str(item.get("id") or "") or not str(item.get("title") or "").strip():
        raise ValueError("Collection items require an id and title")
    return item


def collection_item_from_availability_record(
    record: Mapping[str, Any], position: int
) -> CollectionItem:
    """Build a [P2] collection item from one `availability_records()` row.

    Deliberately never reads `record["library_id"]`/`record["library_name"]` --
    only `identity` (already `work_identity()`-shaped: title/year/kind/external
    urls, never a path or filename) and `work_key` (a stable dedup id) feed the
    item, so the per-item leak surface does not exist by construction."""
    identity = dict(record.get("identity") or {})
    work_key = str(record.get("work_key") or "")
    if not work_key:
        raise ValueError("Availability record requires a work_key")
    item = normalize_collection_item(
        {**identity, "id": work_key, "file_count": int(record.get("file_count") or 0)}
    )
    return CollectionItem(id=work_key, position=position, item=item)


# The order the viewer's own catalogue grid already uses, so a collection does
# not read differently from the shelf beside it: the title actually displayed,
# preferring the Spanish one when there is one.
COLLECTION_DISPLAY_TITLE_FIELDS = ("spanish_title", "title", "original_title", "english_title")


def collection_items_in_reading_order(
    items: Iterable[CollectionItem],
) -> tuple[CollectionItem, ...]:
    """Number a machine-built collection the way a person reads a shelf.

    Only for collections nobody arranged. A curated collection's order *is* the
    curator's statement and is never touched; a [P2] collection derived from a
    scanned library has no such statement, and until now inherited the order
    `availability_records()` happened to return -- which is by `work_key`, an
    internal dedup id. A library published like that reads as Casablanca, Alien,
    Blade Runner, Dune: sorted by TMDb id as text, so 78 lands between 348 and
    841, and a film with no TMDb id at all sits after every film that has one.

    Worse than arbitrary, it moves. A work's key changes from `work:<hash>` to
    `tmdb:movie:<id>` the moment enrichment finds it, so a title jumps position
    in a collection other people are already reading.
    """

    ordered = sorted(items, key=_reading_order_key)
    return tuple(replace(entry, position=position) for position, entry in enumerate(ordered))


def _reading_order_key(entry: CollectionItem) -> tuple[str, str, str]:
    title = next(
        (
            str(entry.item.get(field) or "").strip()
            for field in COLLECTION_DISPLAY_TITLE_FIELDS
            if str(entry.item.get(field) or "").strip()
        ),
        "",
    )
    # The id is the last resort so two identical titles never swap places
    # between one sync and the next.
    return normalize_search_text(title), str(entry.item.get("year") or ""), entry.id


def normalize_club_collection_title(value: Any) -> str:
    title = str(value or "").strip()
    if not 2 <= len(title) <= 120:
        raise ValueError("Collection title must contain 2-120 characters")
    return title


def normalize_club_collection_description(value: Any) -> str:
    description = str(value or "").strip()
    if len(description) > 2000:
        raise ValueError("Collection description must be 2000 characters or fewer")
    return description


def catalog_item_from_collection(
    entry: CollectionItem,
    collection: CuratedCollection,
    *,
    added_at: str,
) -> dict[str, Any]:
    """Create a neutral personal-catalog item while retaining collection provenance."""
    item = dict(normalize_collection_item(entry.item))
    item.update(
        {
            "status": "to_watch",
            "watched_at": "",
            "rating": 0,
            "review": "",
            "notes": "",
            "en_catalogo": False,
            "local_files": [],
            "local_name": "",
            "local_path": "",
            "locked_fields": [],
            "duplicate_decisions": {},
            "curation_updated_at": "",
            "added_at": added_at,
            "collection_sources": [
                {
                    "collection_id": collection.id,
                    "collection_title": collection.title,
                    "collection_item_id": entry.id,
                    "added_at": added_at,
                }
            ],
        }
    )
    return normalize_item(item).to_dict()
