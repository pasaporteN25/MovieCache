"""Offline stand-ins for the Wikidata and TMDb people sources [IP3/IP4].

They answer from dictionaries, the way the recorded fixtures do in the
external tests, so the identity rules are exercised without a network.
"""

from __future__ import annotations

from dataclasses import replace
from typing import Any

from movie_inbox.application.people_repository import PeopleSourceError
from movie_inbox.domain.people import PersonCandidate


class FakeWikidataPeople:
    def __init__(self) -> None:
        self.people: dict[str, PersonCandidate] = {}
        self.redirects: dict[str, str] = {}
        self.searches: dict[str, list[str]] = {}
        self.filmographies: dict[tuple[str, str], list[dict[str, Any]]] = {}
        self.failing = False
        self.calls: list[tuple[str, str]] = []

    def add(self, qid: str, name: str, **fields: Any) -> PersonCandidate:
        person = PersonCandidate(wikidata_id=qid, name=name, sources=("wikidata",), **fields)
        self.people[qid] = person
        return person

    def search_people(self, query: str, *, limit: int) -> list[PersonCandidate]:
        self._call("search", query)
        return [self.people[qid] for qid in self.searches.get(query, [])][:limit]

    def person(self, wikidata_id: str) -> PersonCandidate | None:
        self._call("person", wikidata_id)
        target = self.redirects.get(wikidata_id, wikidata_id)
        found = self.people.get(target)
        if found is None:
            return None
        if target != wikidata_id:
            return replace(found, redirected_from=wikidata_id)
        return found

    def wikidata_ids_for_tmdb_person(self, tmdb_person_id: str) -> list[str]:
        self._call("p4985", tmdb_person_id)
        return [
            qid
            for qid, person in self.people.items()
            if tmdb_person_id in person.declared_tmdb_person_ids and qid not in self.redirects
        ]

    def filmography(self, wikidata_id: str, role: str) -> list[dict[str, Any]]:
        self._call("filmography", f"{wikidata_id}:{role}")
        return [dict(row) for row in self.filmographies.get((wikidata_id, role), [])]

    def _call(self, kind: str, value: str) -> None:
        self.calls.append((kind, value))
        if self.failing:
            raise PeopleSourceError("Wikidata did not answer")


class FakeTmdbPeople:
    def __init__(self) -> None:
        self.people: dict[str, PersonCandidate] = {}
        self.searches: dict[str, list[str]] = {}
        self.filmographies: dict[tuple[str, str], list[dict[str, Any]]] = {}
        self.failing = False
        self.calls: list[tuple[str, str]] = []

    def add(self, tmdb_id: str, name: str, **fields: Any) -> PersonCandidate:
        person = PersonCandidate(tmdb_person_id=tmdb_id, name=name, sources=("tmdb",), **fields)
        self.people[tmdb_id] = person
        return person

    def search_people(self, query: str, *, limit: int) -> list[PersonCandidate]:
        self._call("search", query)
        return [self.people[tmdb_id] for tmdb_id in self.searches.get(query, [])][:limit]

    def person(self, tmdb_person_id: str) -> PersonCandidate | None:
        self._call("person", tmdb_person_id)
        return self.people.get(tmdb_person_id)

    def filmography(self, tmdb_person_id: str, role: str) -> list[dict[str, Any]]:
        self._call("filmography", f"{tmdb_person_id}:{role}")
        return [dict(row) for row in self.filmographies.get((tmdb_person_id, role), [])]

    def _call(self, kind: str, value: str) -> None:
        self.calls.append((kind, value))
        if self.failing:
            raise PeopleSourceError("TMDb did not answer")
