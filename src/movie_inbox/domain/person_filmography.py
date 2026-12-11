"""A person's filmography as a Club collection, kept stable across refreshes [IP4].

Two promises live here:

* **Item ids do not move.** A work keeps the id it was first stored under for
  as long as the collection exists, even when the source that lists it
  changes (a TMDb-only person adopting a QID) -- a later answer is recognised
  as the same work only through an id both sides declare (Wikidata QID, TMDb
  id with its media type, IMDb id), never through a title.
* **Nothing is taken away silently.** A work the source stops listing stays,
  marked `upstream_missing_since`, until the owner removes it.

Membership in someone's catalogue is not decided here at all: that is
`catalog_membership`, which compares works and never people.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from movie_inbox.domain.collections import (
    COLLECTION_DISPLAY_TITLE_FIELDS,
    CollectionItem,
    normalize_collection_item,
)
from movie_inbox.domain.normalization import normalize_search_text
from movie_inbox.domain.people import PERSON_FILMOGRAPHY_LIMIT
from movie_inbox.domain.work_identity import external_ids, tmdb_media_type


def declared_work_keys(item: Mapping[str, Any]) -> frozenset[str]:
    """Every id a source declared for this work, as comparable keys."""

    keys: set[str] = set()
    item_id = str(item.get("id") or "").strip()
    if item_id:
        keys.add(item_id)
    ids = external_ids(item)
    if ids.get("wikidata"):
        keys.add(f"wikidata:{ids['wikidata']}")
    media_type = tmdb_media_type(item)
    if ids.get("tmdb") and media_type:
        keys.add(f"tmdb:{media_type}:{ids['tmdb']}")
    if ids.get("imdb"):
        keys.add(f"imdb:{ids['imdb']}")
    return frozenset(keys)


def combine_filmographies(
    primary: Sequence[Mapping[str, Any]], secondary: Sequence[Mapping[str, Any]] = ()
) -> list[dict[str, Any]]:
    """Wikidata's list, completed by TMDb's, joined only on declared ids.

    A TMDb work that Wikidata's item declares (P4947/P4983) is the same row,
    and only fills fields the Wikidata row lacks (a poster, a synopsis). Any
    other TMDb work is a row of its own -- even with an identical title and
    year, which may well be a remake.
    """

    rows: list[dict[str, Any]] = []
    index: dict[str, int] = {}
    for source in (primary, secondary):
        for value in source:
            item = dict(value)
            keys = declared_work_keys(item)
            matches = sorted({index[key] for key in keys if key in index})
            if matches:
                target = rows[matches[0]]
                for field_name, field_value in item.items():
                    if field_name == "id":
                        continue
                    if field_value and not target.get(field_name):
                        target[field_name] = field_value
                for key in keys:
                    index.setdefault(key, matches[0])
                continue
            rows.append(item)
            for key in keys:
                index.setdefault(key, len(rows) - 1)
    return rows


@dataclass(frozen=True)
class FilmographyMerge:
    items: tuple[CollectionItem, ...]
    added: int
    updated: int
    missing: int
    restored: int
    truncated: bool
    changed: bool

    def summary(self) -> dict[str, Any]:
        return {
            "total": len(self.items),
            "added": self.added,
            "updated": self.updated,
            "upstream_missing": self.missing,
            "restored": self.restored,
            "truncated": self.truncated,
            "changed": self.changed,
        }


def merge_refreshed_filmography(
    existing: Sequence[CollectionItem],
    fresh: Sequence[Mapping[str, Any]],
    *,
    now: str,
    limit: int = PERSON_FILMOGRAPHY_LIMIT,
) -> FilmographyMerge:
    """The next state of a person collection after asking its sources again."""

    by_key: dict[str, str] = {}
    ambiguous: set[str] = set()
    for entry in existing:
        for key in declared_work_keys({**entry.item, "id": entry.id}):
            if key in by_key and by_key[key] != entry.id:
                ambiguous.add(key)
            by_key.setdefault(key, entry.id)
    for key in ambiguous:
        by_key.pop(key, None)
    existing_by_id = {entry.id: entry for entry in existing}
    used: set[str] = set()
    kept: dict[str, CollectionItem] = {}
    new_items: list[CollectionItem] = []
    updated = restored = 0
    for value in fresh:
        try:
            payload = normalize_collection_item(value)
        except ValueError:
            continue
        candidates = sorted(
            {by_key[key] for key in declared_work_keys(payload) if key in by_key} - used,
            key=lambda item_id: existing_by_id[item_id].position,
        )
        if candidates:
            item_id = candidates[0]
            used.add(item_id)
            previous = existing_by_id[item_id]
            item = normalize_collection_item({**payload, "id": item_id})
            if _comparable(item) == _comparable(previous.item):
                # Normalising stamps fresh provenance times on every pass; the
                # same answer must not read as a change.
                item = previous.item
            else:
                updated += 1
            if previous.upstream_missing_since:
                restored += 1
            kept[item_id] = CollectionItem(id=item_id, position=previous.position, item=item)
            continue
        item_id = str(payload["id"])
        if item_id in existing_by_id or any(entry.id == item_id for entry in new_items):
            continue
        new_items.append(CollectionItem(id=item_id, position=0, item=payload))
    missing = 0
    for entry in existing:
        if entry.id in kept:
            continue
        missing += 1
        kept[entry.id] = CollectionItem(
            id=entry.id,
            position=entry.position,
            item=entry.item,
            upstream_missing_since=entry.upstream_missing_since or now,
        )
    room = max(0, limit - len(kept))
    truncated = len(new_items) > room
    ordered = filmography_order([*kept.values(), *new_items[:room]])
    changed = _state(ordered) != _state(filmography_order(existing))
    return FilmographyMerge(
        items=ordered,
        added=min(len(new_items), room),
        updated=updated,
        missing=missing,
        restored=restored,
        truncated=truncated,
        changed=changed,
    )


def absorb_items(
    keep: Sequence[CollectionItem], extra: Sequence[CollectionItem]
) -> tuple[CollectionItem, ...]:
    """[IP3 merge] Fold another collection's works into this one, ids intact.

    A work both lists declare the same id for stays once, under the kept id.
    """

    known: set[str] = set()
    for entry in keep:
        known |= declared_work_keys({**entry.item, "id": entry.id})
    rows = list(keep)
    for entry in extra:
        keys = declared_work_keys({**entry.item, "id": entry.id})
        if keys & known:
            continue
        known |= keys
        rows.append(entry)
    return filmography_order(rows)


def filmography_order(items: Iterable[CollectionItem]) -> tuple[CollectionItem, ...]:
    """Chronological, then as a person reads a shelf; positions from zero."""

    ordered = sorted(items, key=_order_key)
    return tuple(
        CollectionItem(
            id=entry.id,
            position=position,
            item=entry.item,
            upstream_missing_since=entry.upstream_missing_since,
        )
        for position, entry in enumerate(ordered)
    )


def _order_key(entry: CollectionItem) -> tuple[int, str, str, str]:
    year_text = str(entry.item.get("year") or "")
    year = int(year_text) if year_text.isdigit() else 99999
    title = next(
        (
            str(entry.item.get(field) or "").strip()
            for field in COLLECTION_DISPLAY_TITLE_FIELDS
            if str(entry.item.get(field) or "").strip()
        ),
        "",
    )
    return year, normalize_search_text(title), year_text, entry.id


def _comparable(item: Mapping[str, Any]) -> str:
    return repr(sorted((key, value) for key, value in item.items() if key != "metadata_sources"))


def _state(items: Sequence[CollectionItem]) -> list[tuple[str, int, str, str]]:
    return [
        (entry.id, entry.position, _comparable(entry.item), entry.upstream_missing_since)
        for entry in items
    ]
