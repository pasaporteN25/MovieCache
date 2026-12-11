"""Find people, settle their identity by declared ids, and keep it current [IP3].

The rules, in the order the owner set them on 2026-12-10 (Q4):

1. A person with a QID is ``wikidata:Q…``.
2. A person TMDb knows and Wikidata does not is ``tmdb-person:N``, and only
   when the instance has a TMDb token.
3. When Wikidata later declares P4985 = N for such a person, the row adopts the
   QID and keeps ``tmdb-person:N`` as an alias. Its collections keep their ids
   and their items, because they hang off the row through ON UPDATE CASCADE.
4. When that QID already has its own row, nothing is merged: the owner gets a
   case. Same for a QID Wikidata redirected into one another row holds.
5. Nothing is joined by name, description or date. Homonyms come back as
   several candidates and the service never picks one.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import replace
from datetime import UTC, datetime
from typing import Any

from movie_inbox.application.people_repository import (
    PeopleRepository,
    PeopleSourceError,
    PersonIdConflict,
    TmdbPeopleSource,
    WikidataPeopleSource,
)
from movie_inbox.domain.people import (
    PERSON_SEARCH_LIMIT,
    Person,
    PersonCandidate,
    canonical_person_id,
    combine_person_candidates,
    declared_tmdb_link,
    normalize_person_role,
    normalize_tmdb_person_id,
    normalize_wikidata_id,
    parse_person_ref,
)

# Long enough that a person cannot be made to hammer an upstream by pressing a
# button; short enough that a fix made on Wikidata shows up the same day.
PERSON_REFRESH_INTERVAL_SECONDS = 15 * 60


class PersonNotFound(ValueError):
    """The declared id names nothing a source recognises as a person."""


class PeopleSourceUnavailable(RuntimeError):
    """The source the request needs is not configured or did not answer."""

    def __init__(self, reason: str) -> None:
        super().__init__(reason)
        self.reason = reason


class PersonCaseNotFound(ValueError):
    """No open identity case has that id."""


class PeopleService:
    def __init__(
        self,
        repository: PeopleRepository,
        wikidata: WikidataPeopleSource,
        tmdb: TmdbPeopleSource | None = None,
        *,
        clock: Callable[[], datetime] | None = None,
    ) -> None:
        self.repository = repository
        self.wikidata = wikidata
        self.tmdb = tmdb
        self._clock = clock or (lambda: datetime.now(UTC))

    @property
    def tmdb_configured(self) -> bool:
        return self.tmdb is not None

    def search(self, user_id: str, query: str, role: str = "") -> dict[str, Any]:
        text = " ".join(str(query or "").split())
        if not 2 <= len(text) <= 120:
            raise ValueError("A person search needs 2-120 characters")
        wanted_role = normalize_person_role(role) if role else ""
        statuses: dict[str, str] = {}
        wikidata_rows: list[PersonCandidate] = []
        tmdb_rows: list[PersonCandidate] = []
        try:
            wikidata_rows = self.wikidata.search_people(text, limit=PERSON_SEARCH_LIMIT)
            statuses["wikidata"] = "ok"
        except PeopleSourceError:
            statuses["wikidata"] = "unavailable"
        if self.tmdb is None:
            statuses["tmdb"] = "not_configured"
        else:
            try:
                tmdb_rows = self.tmdb.search_people(text, limit=PERSON_SEARCH_LIMIT)
                statuses["tmdb"] = "ok"
            except PeopleSourceError:
                statuses["tmdb"] = "unavailable"
        candidates = combine_person_candidates(wikidata_rows, tmdb_rows, role=wanted_role)
        return {
            "query": text,
            "role": wanted_role,
            "candidates": [
                {**candidate.to_dict(), "existing": self._existing(user_id, candidate)}
                for candidate in candidates
            ],
            "sources": statuses,
            # Never a choice: the client shows every row and a person picks.
            "chosen": None,
        }

    def resolve_person(self, person_ref: str) -> Person:
        """The row for a declared id, creating it from its source if needed.

        Reuses any row already holding the id, directly or as an alias, so two
        members choosing the same person land on the same row.
        """

        ref = parse_person_ref(person_ref)
        if ref.source == "wikidata":
            return self._resolve_wikidata(ref.value)
        return self._resolve_tmdb(ref.value)

    def reconcile_identity(self, person_id: str) -> dict[str, Any]:
        """Re-read a person's ids from their sources and apply rules 3 and 4.

        Display fields (name, description, years, image) are refreshed too.
        A link that a source stops declaring is never removed on its own.
        """

        person = self.repository.get_person(person_id)
        if person is None:
            raise PersonNotFound("Person was not found")
        changes: list[str] = []
        cases: list[dict[str, Any]] = []
        if person.wikidata_id:
            person = self._reconcile_wikidata(person, changes, cases)
        else:
            person = self._reconcile_tmdb_only(person, changes, cases)
        self.repository.mark_refreshed(person.id, self._now())
        return {"person": person.to_dict(), "changes": changes, "cases": cases}

    def refresh_due(self, person: Person) -> bool:
        if not person.refreshed_at:
            return True
        try:
            last = datetime.fromisoformat(person.refreshed_at)
        except ValueError:
            return True
        return (self._clock() - last).total_seconds() >= PERSON_REFRESH_INTERVAL_SECONDS

    def cases(self, state: str = "open") -> list[dict[str, Any]]:
        rows = []
        for case in self.repository.list_cases(state):
            person = self.repository.get_person(case.person_id)
            other = self.repository.get_person(case.other_person_id)
            rows.append(
                {
                    **case.to_dict(),
                    "person": person.to_dict() if person else None,
                    "other_person": other.to_dict() if other else None,
                }
            )
        return rows

    def keep_separate(self, case_id: str) -> dict[str, Any]:
        closed = self.repository.close_case(str(case_id or ""), "kept_separate")
        if closed is None:
            raise PersonCaseNotFound("Identity case was not found")
        return closed.to_dict()

    def _existing(self, user_id: str, candidate: PersonCandidate) -> dict[str, Any] | None:
        person = self._find(candidate.wikidata_id, candidate.tmdb_person_id)
        if person is None:
            return None
        return {
            "person_id": person.id,
            "collections": [
                {
                    "collection_id": collection.id,
                    "role": collection.derived_person_role,
                    "title": collection.title,
                    "followed": collection.followed,
                    "count": len(collection.items),
                }
                for collection in self.repository.person_collections(person.id, user_id)
                if collection.visibility == "published"
            ],
        }

    def _find(self, wikidata_id: str = "", tmdb_person_id: str = "") -> Person | None:
        if wikidata_id:
            found = self.repository.find_person(wikidata_id=wikidata_id)
            if found is not None:
                return found
        if tmdb_person_id:
            return self.repository.find_person(tmdb_person_id=tmdb_person_id)
        return None

    def _resolve_wikidata(self, wikidata_id: str) -> Person:
        existing = self.repository.find_person(wikidata_id=wikidata_id)
        if existing is not None:
            return existing
        record = self._wikidata_person(wikidata_id)
        if record is None or not record.is_human:
            raise PersonNotFound("Wikidata does not describe that id as a person")
        qid = normalize_wikidata_id(record.wikidata_id)
        existing = self.repository.find_person(wikidata_id=qid)
        if existing is not None:
            return existing
        link = declared_tmdb_link(record)
        conflict = ""
        if link:
            holder = self.repository.find_person(tmdb_person_id=link)
            if holder is not None and not holder.wikidata_id:
                # Rule 3 at creation time: the TMDb-only row is this person,
                # by Wikidata's own statement. It becomes the QID row.
                return self.repository.change_wikidata_id(
                    holder.id, qid, reason="tmdb_adopted_wikidata", alias=holder.id
                )
            if holder is not None:
                conflict = holder.id
                link = ""
        person = self._save(_person_from(record, wikidata_id=qid, tmdb_person_id=link))
        if conflict:
            self._case("shared_tmdb_id", conflict, person.id, f"P4985={declared_tmdb_link(record)}")
        return person

    def _resolve_tmdb(self, tmdb_person_id: str) -> Person:
        existing = self.repository.find_person(tmdb_person_id=tmdb_person_id)
        if existing is not None:
            return existing
        if self.tmdb is None:
            raise PeopleSourceUnavailable("tmdb_not_configured")
        try:
            record = self.tmdb.person(tmdb_person_id)
        except PeopleSourceError as error:
            raise PeopleSourceUnavailable("tmdb_unavailable") from error
        if record is None:
            raise PersonNotFound("TMDb does not know that person")
        declared = self._declared_wikidata(tmdb_person_id)
        if declared is not None:
            holder = self.repository.find_person(wikidata_id=declared.wikidata_id)
            if holder is not None:
                if not holder.tmdb_person_id:
                    return self.repository.link_tmdb_person_id(holder.id, tmdb_person_id)
                if holder.tmdb_person_id == tmdb_person_id:
                    return holder
                # The QID row is linked to another TMDb id: keep them apart,
                # and let the owner look.
                person = self._save(
                    _person_from(record, wikidata_id="", tmdb_person_id=tmdb_person_id)
                )
                self._case("shared_tmdb_id", holder.id, person.id, f"P4985={tmdb_person_id}")
                return person
            else:
                return self._save(
                    _person_from(
                        declared,
                        wikidata_id=declared.wikidata_id,
                        tmdb_person_id=tmdb_person_id,
                        fallback=record,
                    )
                )
        return self._save(_person_from(record, wikidata_id="", tmdb_person_id=tmdb_person_id))

    def _reconcile_wikidata(
        self, person: Person, changes: list[str], cases: list[dict[str, Any]]
    ) -> Person:
        record = self._wikidata_person(person.wikidata_id)
        if record is None:
            # A deleted item is a Wikidata event, not a reason to drop a
            # collection people follow. Left as it is, and said so.
            changes.append("wikidata_item_missing")
            return person
        qid = normalize_wikidata_id(record.wikidata_id)
        if qid and qid != person.wikidata_id:
            holder = self.repository.find_person(wikidata_id=qid)
            if holder is None or holder.id == person.id:
                person = self.repository.change_wikidata_id(
                    person.id,
                    qid,
                    reason="wikidata_redirect",
                    alias=f"wikidata:{person.wikidata_id}",
                )
                changes.append("wikidata_redirect_adopted")
            else:
                case = self._case(
                    "wikidata_redirect", holder.id, person.id, f"{person.wikidata_id}>{qid}"
                )
                if case:
                    cases.append(case)
                changes.append("wikidata_redirect_case")
                return person
        link = declared_tmdb_link(record)
        if link and not person.tmdb_person_id:
            holder = self.repository.find_person(tmdb_person_id=link)
            if holder is None:
                person = self.repository.link_tmdb_person_id(person.id, link)
                changes.append("tmdb_linked")
            elif holder.id != person.id:
                case = self._case("shared_tmdb_id", person.id, holder.id, f"P4985={link}")
                if case:
                    cases.append(case)
                changes.append("shared_tmdb_id_case")
        return self._save(_refreshed(person, record))

    def _reconcile_tmdb_only(
        self, person: Person, changes: list[str], cases: list[dict[str, Any]]
    ) -> Person:
        declared = self._declared_wikidata(person.tmdb_person_id)
        if declared is not None:
            holder = self.repository.find_person(wikidata_id=declared.wikidata_id)
            if holder is None:
                person = self.repository.change_wikidata_id(
                    person.id,
                    declared.wikidata_id,
                    reason="tmdb_adopted_wikidata",
                    alias=person.id,
                )
                changes.append("wikidata_adopted")
                return self._save(_refreshed(person, declared))
            if holder.id != person.id:
                case = self._case(
                    "shared_tmdb_id", holder.id, person.id, f"P4985={person.tmdb_person_id}"
                )
                if case:
                    cases.append(case)
                changes.append("shared_tmdb_id_case")
        if self.tmdb is not None:
            try:
                record = self.tmdb.person(person.tmdb_person_id)
            except PeopleSourceError:
                record = None
                changes.append("tmdb_unavailable")
            if record is not None:
                person = self._save(_refreshed(person, record))
        return person

    def _declared_wikidata(self, tmdb_person_id: str) -> PersonCandidate | None:
        """The one human QID whose own P4985 names this TMDb id, or None.

        Two QIDs declaring it is ambiguous and links to neither. An unreachable
        Wikidata also answers None: a TMDb-only row is still correct, and rule 3
        upgrades it on a later refresh, when Wikidata answers.
        """

        try:
            qids = [
                qid
                for qid in dict.fromkeys(
                    normalize_wikidata_id(value)
                    for value in self.wikidata.wikidata_ids_for_tmdb_person(tmdb_person_id)
                )
                if qid
            ]
        except PeopleSourceError:
            return None
        if len(qids) != 1:
            return None
        try:
            record = self.wikidata.person(qids[0])
        except PeopleSourceError:
            return None
        if record is None or not record.is_human:
            return None
        if normalize_tmdb_person_id(tmdb_person_id) not in {
            normalize_tmdb_person_id(value) for value in record.declared_tmdb_person_ids
        }:
            return None
        return record

    def _wikidata_person(self, wikidata_id: str) -> PersonCandidate | None:
        try:
            return self.wikidata.person(wikidata_id)
        except PeopleSourceError as error:
            raise PeopleSourceUnavailable("wikidata_unavailable") from error

    def _save(self, person: Person) -> Person:
        try:
            return self.repository.save_person(person)
        except PersonIdConflict:
            # Another member chose the same person a moment earlier.
            found = self._find(person.wikidata_id, person.tmdb_person_id)
            if found is None:
                raise
            return found

    def _case(
        self, kind: str, person_id: str, other_person_id: str, evidence: str
    ) -> dict[str, Any] | None:
        case = self.repository.record_case(kind, person_id, other_person_id, evidence)
        return case.to_dict() if case else None

    def _now(self) -> str:
        return self._clock().isoformat()


def _person_from(
    record: PersonCandidate,
    *,
    wikidata_id: str,
    tmdb_person_id: str,
    fallback: PersonCandidate | None = None,
) -> Person:
    other = fallback or PersonCandidate()
    name = (record.name or other.name).strip()
    return Person(
        id=canonical_person_id(wikidata_id, tmdb_person_id),
        name=name or (wikidata_id or f"TMDb {tmdb_person_id}"),
        wikidata_id=wikidata_id,
        tmdb_person_id=tmdb_person_id,
        description=record.description or other.description,
        birth_year=record.birth_year or other.birth_year,
        death_year=record.death_year or other.death_year,
        image_url=record.image_url or other.image_url,
    )


def _refreshed(person: Person, record: PersonCandidate) -> Person:
    return replace(
        person,
        name=record.name.strip() or person.name,
        description=record.description or person.description,
        birth_year=record.birth_year or person.birth_year,
        death_year=record.death_year or person.death_year,
        image_url=record.image_url or person.image_url,
    )
