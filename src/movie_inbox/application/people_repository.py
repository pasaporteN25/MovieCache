"""Persistence and source contracts for people and their filmographies [IP3]."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any, Protocol

from movie_inbox.domain.collections import CollectionItem, CuratedCollection
from movie_inbox.domain.people import Person, PersonCandidate, PersonIdentityCase


class PeopleRepositoryError(RuntimeError):
    """Raised when the people store is unavailable."""


class PersonIdConflict(PeopleRepositoryError):
    """Raised when a declared id is already held by another person row.

    Never resolved by the repository: the caller turns it into a case.
    """


class PeopleSourceError(RuntimeError):
    """Raised when an external people source cannot answer.

    Distinct from an empty answer on purpose: an unreachable Wikidata must not
    read as "Wikidata does not know this person".
    """


class PeopleRepository(Protocol):
    path: Path

    def find_person(self, *, wikidata_id: str = "", tmdb_person_id: str = "") -> Person | None:
        """By declared id, following aliases (a former id finds the person it became)."""
        ...

    def get_person(self, person_id: str) -> Person | None: ...

    def save_person(self, person: Person) -> Person:
        """Insert, or refresh the display fields of an existing row. Never its ids."""
        ...

    def link_tmdb_person_id(self, person_id: str, tmdb_person_id: str) -> Person: ...

    def change_wikidata_id(
        self, person_id: str, wikidata_id: str, *, reason: str, alias: str
    ) -> Person: ...

    def mark_refreshed(self, person_id: str, refreshed_at: str) -> None: ...

    def record_case(
        self, kind: str, person_id: str, other_person_id: str, evidence: str
    ) -> PersonIdentityCase | None:
        """Open a case once; a pair the owner already settled is not reopened."""
        ...

    def list_cases(self, state: str = "open") -> list[PersonIdentityCase]: ...

    def get_case(self, case_id: str) -> PersonIdentityCase | None: ...

    def close_case(self, case_id: str, state: str) -> PersonIdentityCase | None: ...

    def person_collections(self, person_id: str, user_id: str = "") -> list[CuratedCollection]: ...

    def get_person_collection(
        self, collection_id: str, user_id: str = ""
    ) -> CuratedCollection | None: ...

    def create_person_collection(
        self, collection: CuratedCollection
    ) -> tuple[CuratedCollection, bool]: ...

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
    ) -> CuratedCollection: ...

    def republish_person_collection(self, collection_id: str) -> None: ...

    def merge_people(
        self, keep_id: str, drop_id: str, merged_items: Mapping[str, Sequence[CollectionItem]]
    ) -> None: ...

    def retire_person_collection(self, collection_id: str) -> str:
        """`deleted`, `unpublished` or `not_found`."""
        ...


class WikidataPeopleSource(Protocol):
    def search_people(self, query: str, *, limit: int) -> list[PersonCandidate]:
        """Every human Wikidata finds for the text, in its own order."""
        ...

    def person(self, wikidata_id: str) -> PersonCandidate | None:
        """One person by QID, following a redirect; None if the item is gone."""
        ...

    def wikidata_ids_for_tmdb_person(self, tmdb_person_id: str) -> list[str]:
        """Items whose own P4985 statement names this TMDb id."""
        ...

    def filmography(self, wikidata_id: str, role: str) -> list[dict[str, Any]]:
        """Collection items for the works where the person has this role."""
        ...


class TmdbPeopleSource(Protocol):
    def search_people(self, query: str, *, limit: int) -> list[PersonCandidate]: ...

    def person(self, tmdb_person_id: str) -> PersonCandidate | None: ...

    def filmography(self, tmdb_person_id: str, role: str) -> list[dict[str, Any]]: ...
