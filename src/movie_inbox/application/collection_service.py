"""Use cases for browsing, following and copying curated collections."""

from __future__ import annotations

from collections.abc import Mapping
from datetime import UTC, datetime
from typing import Any

from movie_inbox.application.catalog_service import CatalogService
from movie_inbox.application.collection_repository import CollectionRepository
from movie_inbox.domain.collections import (
    CuratedCollection,
    catalog_item_from_collection,
)
from movie_inbox.domain.work_identity import (
    CatalogComparisonIndex,
    catalog_membership,
    possible_duplicate_candidates,
)


class CollectionNotFound(ValueError):
    """Raised when a collection is unavailable to the current user."""


class CollectionItemNotFound(ValueError):
    """Raised when a requested collection item does not exist."""


class CollectionNotPublishable(ValueError):
    """Raised when a collection cannot be published or withdrawn by this user."""


class DevicesAndCharadesForbidden(ValueError):
    """Only the instance owner decides what feeds Charades and the device API."""


class DevicesAndCharadesNotToggleable(ValueError):
    """Only person and FilmAffinity topic collections have that switch."""


class OriginAcknowledgementRequired(ValueError):
    """[IP8] Publishing a topic collection needs the owner to accept its origin."""

    def __init__(self, notice: str) -> None:
        super().__init__("Publishing this collection requires acknowledging its origin")
        self.notice = notice


TOPIC_PUBLISH_NOTICE = (
    "Esta colección es una selección de un tema de FilmAffinity. Al publicarla, "
    "los miembros del Club verán el título, el año y el enlace a FilmAffinity de "
    "cada obra, y la descripción con su origen. No se publican rutas, archivos, "
    "notas ni disponibilidad."
)


class CollectionService:
    def __init__(self, repository: CollectionRepository) -> None:
        self.repository = repository

    def list_collections(self, user_id: str) -> list[dict[str, Any]]:
        return [
            self._summary(collection) for collection in self.repository.list_accessible(user_id)
        ]

    def followed_collections(self, user_id: str) -> list[CuratedCollection]:
        return [
            collection
            for collection in self.repository.list_accessible(user_id)
            if collection.followed
        ]

    def device_collections(self, user_id: str) -> list[CuratedCollection]:
        """The followed collections Charades and the device API may read.

        [IP6/IP8] Person and topic collections only once the owner lets them
        in (`feeds_devices_and_charades`); every other followed collection
        always. A collection left out is absent, not empty: the phone stops
        seeing it and its id answers 404.
        """

        return [
            collection
            for collection in self.followed_collections(user_id)
            if collection.feeds_devices_and_charades
        ]

    def set_devices_and_charades(
        self, user_id: str, collection_id: str, enabled: bool, *, is_owner: bool
    ) -> dict[str, Any]:
        """[IP6/IP8] The owner lets a person or topic collection into Charades
        and the device API, or takes it out again (owner's decision of
        2026-12-10, question 5)."""

        collection = self._require_collection(user_id, collection_id)
        if not is_owner:
            raise DevicesAndCharadesForbidden("Only the owner decides this")
        if not collection.toggles_devices_and_charades:
            raise DevicesAndCharadesNotToggleable(
                "Only person and topic collections can be switched"
            )
        changed = self.repository.set_devices_and_charades(collection.id, enabled)
        updated = self._require_collection(user_id, collection_id)
        return {
            "ok": True,
            "reason": "included" if enabled else "excluded",
            "changed": changed,
            "collection": {
                **self._summary(updated),
                "publishable": self._publishable(updated, user_id),
            },
        }

    def collection_detail(
        self,
        user_id: str,
        collection_id: str,
        catalog_items: list[Mapping[str, Any]],
    ) -> dict[str, Any]:
        collection = self._require_collection(user_id, collection_id)
        rows = []
        counts = {"total": len(collection.items), "missing": 0, "present": 0, "review": 0}
        # Measured before this line existed: a 200-item collection against a
        # 5000-item catalogue spent 24.9s of its 28s re-normalising the same
        # catalogue once per entry.
        prepared = CatalogComparisonIndex(catalog_items)
        for entry in collection.items:
            membership = catalog_membership(entry.item, prepared)
            counts[membership["state"]] += 1
            row = {**entry.item, "collection_item_id": entry.id, "catalog": membership}
            if collection.kind == "person":
                # [IP4] Still listed, so nobody loses a film they were reading
                # about; flagged, so the owner can decide.
                row["upstream_missing_since"] = entry.upstream_missing_since or None
            rows.append(row)
        summary = self._summary(collection)
        return {
            **summary,
            "publishable": self._publishable(collection, user_id),
            "counts": {**counts, "upstream_missing": summary["counts"]["upstream_missing"]},
            "items": rows,
        }

    def set_visibility(
        self,
        user_id: str,
        collection_id: str,
        visibility: str,
        *,
        is_owner: bool,
        acknowledge_origin: bool,
    ) -> dict[str, Any]:
        """[IP8] Publish a FilmAffinity topic collection in the Club, or withdraw it.

        Imported topic collections start private. Publishing one is an explicit
        act of the instance owner, who first reads where it came from
        (`TOPIC_PUBLISH_NOTICE`) and says so (`acknowledge_origin`). Withdrawing
        it needs no such step. Nothing else is publishable from here.
        """

        if visibility not in {"private", "published"}:
            raise ValueError("Visibility must be private or published")
        collection = self._require_collection(user_id, collection_id)
        if not is_owner or not self._publishable(collection, user_id):
            raise CollectionNotPublishable("This collection cannot be published from here")
        if visibility == "published" and not acknowledge_origin:
            raise OriginAcknowledgementRequired(TOPIC_PUBLISH_NOTICE)
        changed = collection.visibility != visibility and self.repository.set_owned_visibility(
            user_id, collection.id, visibility
        )
        updated = self._require_collection(user_id, collection_id)
        return {
            "ok": True,
            "reason": "published" if visibility == "published" else "withdrawn",
            "changed": changed,
            "collection": {**self._summary(updated), "publishable": True},
        }

    @staticmethod
    def _publishable(collection: CuratedCollection, user_id: str) -> bool:
        return collection.owner_user_id == user_id and collection.is_filmaffinity_topic

    def set_following(
        self,
        user_id: str,
        collection_id: str,
        following: bool,
        catalog_items: list[Mapping[str, Any]] | None = None,
    ) -> dict[str, Any]:
        """Follow or unfollow: one row in `collection_follows`, nothing else.

        [IP6] Unfollowing never touches the catalogue, its copies, their
        `collection_sources`, `en_catalogo` or personal state. `kept_copies`
        says how many works copied from this collection stay in the viewer's
        catalogue, so the client can say so after the fact.
        """

        self._require_collection(user_id, collection_id)
        changed = self.repository.set_following(user_id, collection_id, following)
        collection = self._require_collection(user_id, collection_id)
        result: dict[str, Any] = {
            "ok": True,
            "reason": "followed" if following else "unfollowed",
            "changed": changed,
            "collection": self._summary(collection),
        }
        if not following and catalog_items is not None:
            result["kept_copies"] = sum(
                1
                for item in catalog_items
                if any(
                    isinstance(source, Mapping)
                    and str(source.get("collection_id") or "") == collection_id
                    for source in item.get("collection_sources") or []
                )
            )
        return result

    def add_to_catalog(
        self,
        user_id: str,
        collection_id: str,
        item_ids: list[str],
        catalog: CatalogService,
        catalog_items: list[Mapping[str, Any]],
    ) -> dict[str, Any]:
        collection = self._require_collection(user_id, collection_id)
        requested = list(
            dict.fromkeys(
                str(value or "").strip() for value in item_ids if str(value or "").strip()
            )
        )
        if not requested:
            raise ValueError("Select at least one collection item")
        if len(requested) > 500:
            raise ValueError("A collection copy is limited to 500 items")
        entries = {entry.id: entry for entry in collection.items}
        missing = [item_id for item_id in requested if item_id not in entries]
        if missing:
            raise CollectionItemNotFound(f"Collection item was not found: {missing[0]}")

        results: list[dict[str, Any]] = []
        summary = {"requested": len(requested), "added": 0, "present": 0, "review": 0}
        known_items = list(catalog_items)
        # The catalogue grows as the copy runs, so the index grows with it
        # rather than being rebuilt for each of up to 500 requested items.
        known = CatalogComparisonIndex(known_items)
        for item_id in requested:
            entry = entries[item_id]
            item = catalog_item_from_collection(entry, collection, added_at=_utc_now())
            membership = catalog_membership(item, known)
            if membership["state"] == "present":
                added, reason, extra = False, "duplicate", {}
            elif membership["state"] == "review":
                added, reason, extra = (
                    False,
                    "possible_duplicate",
                    {"candidates": possible_duplicate_candidates(known, item)[:5]},
                )
            else:
                added, reason, extra = catalog.append_item(item, action="check")
            outcome = "added" if added else "present" if reason == "duplicate" else "review"
            if added:
                known_items.append(item)
                known.add(item)
            summary[outcome] += 1
            results.append(
                {
                    "collection_item_id": item_id,
                    "item_id": str(item.get("id") or ""),
                    "title": str(item.get("title") or ""),
                    "outcome": outcome,
                    "reason": reason,
                    "candidates": extra.get("candidates", []) if outcome == "review" else [],
                }
            )
        return {
            "ok": True,
            "reason": "collection_items_processed",
            "summary": summary,
            "results": results,
        }

    def _require_collection(self, user_id: str, collection_id: str) -> CuratedCollection:
        collection = self.repository.get_accessible(user_id, str(collection_id or ""))
        if collection is None:
            raise CollectionNotFound("Collection was not found")
        return collection

    @staticmethod
    def _summary(collection: CuratedCollection) -> dict[str, Any]:
        return collection_summary(collection)


def collection_summary(collection: CuratedCollection) -> dict[str, Any]:
    """What any reader of a collection may see about it.

    [IP4] A person collection belongs to the instance: it has no owner, and
    who added it is not recorded, so `owner` is null rather than a name. No
    summary ever says who follows a collection or how many do.
    """

    person = collection.person
    return {
        "id": collection.id,
        "slug": collection.slug,
        "title": collection.title,
        "description": collection.description,
        "kind": collection.kind,
        "visibility": collection.visibility,
        "source_kind": collection.source_kind,
        "source_url": collection.source_url,
        "source_label": collection.source_label,
        "built_in": collection.built_in,
        "version": collection.version,
        "created_at": collection.created_at,
        "updated_at": collection.updated_at,
        "followed": collection.followed,
        # [IP6/IP8] False for a person or topic collection until the owner
        # lets it into Charades and the device API; always true otherwise.
        "feeds_devices_and_charades": collection.feeds_devices_and_charades,
        "owner": None
        if collection.kind == "person"
        else {
            "id": collection.owner_user_id,
            "username": collection.owner_username,
        },
        "person": {**person.to_dict(), "role": collection.derived_person_role}
        if person is not None
        else None,
        "counts": {
            "total": len(collection.items),
            "upstream_missing": sum(
                1 for entry in collection.items if entry.upstream_missing_since
            ),
        },
        "preview": [entry.item for entry in collection.items[:4]],
    }


def _utc_now() -> str:
    return datetime.now(UTC).isoformat()
