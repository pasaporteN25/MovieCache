"""Adapt the external people clients to the application's source contracts.

The only job here is translating failures: a network or decoding error
becomes `PeopleSourceError`, which the service tells apart from "not found",
and a TMDb 404 becomes "not found" rather than an outage.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, TypeVar
from urllib.error import HTTPError

from movie_inbox.application.people_repository import PeopleSourceError
from movie_inbox.domain.people import PersonCandidate
from movie_inbox.external.tmdb import TmdbAdapter
from movie_inbox.external.tmdb_people import TmdbPeopleClient
from movie_inbox.external.wikidata_people import (
    fetch_wikidata_filmography,
    fetch_wikidata_ids_for_tmdb_person,
    fetch_wikidata_person,
    search_wikidata_people,
)

T = TypeVar("T")


def _guarded(source: str, call: Callable[[], T]) -> T:
    try:
        return call()
    except (OSError, ValueError) as error:
        raise PeopleSourceError(f"{source} did not answer") from error


class WikidataPeopleGateway:
    def search_people(self, query: str, *, limit: int) -> list[PersonCandidate]:
        return _guarded("Wikidata", lambda: search_wikidata_people(query, limit=limit))

    def person(self, wikidata_id: str) -> PersonCandidate | None:
        return _guarded("Wikidata", lambda: fetch_wikidata_person(wikidata_id))

    def wikidata_ids_for_tmdb_person(self, tmdb_person_id: str) -> list[str]:
        return _guarded("Wikidata", lambda: fetch_wikidata_ids_for_tmdb_person(tmdb_person_id))

    def filmography(self, wikidata_id: str, role: str) -> list[dict[str, Any]]:
        return _guarded("Wikidata", lambda: fetch_wikidata_filmography(wikidata_id, role))


class TmdbPeopleGateway:
    def __init__(self, adapter: TmdbAdapter) -> None:
        self.client = TmdbPeopleClient(adapter)

    def search_people(self, query: str, *, limit: int) -> list[PersonCandidate]:
        return _guarded("TMDb", lambda: self.client.search_people(query, limit=limit))

    def person(self, tmdb_person_id: str) -> PersonCandidate | None:
        try:
            return self.client.person(tmdb_person_id)
        except HTTPError as error:
            error.close()
            if error.code == 404:
                return None
            raise PeopleSourceError("TMDb did not answer") from error
        except (OSError, ValueError) as error:
            raise PeopleSourceError("TMDb did not answer") from error

    def filmography(self, tmdb_person_id: str, role: str) -> list[dict[str, Any]]:
        return _guarded("TMDb", lambda: self.client.filmography(tmdb_person_id, role))
