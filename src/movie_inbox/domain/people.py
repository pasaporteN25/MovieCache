"""People (directors, cast) as instance-wide identities [IP3].

A person is only ever named by an id an external source declared: a Wikidata
QID, or a TMDb person id. Names, descriptions, birth years and credits help a
human choose between homonyms and nothing more -- no function in this module
joins, links or merges two people on them. That is the whole of invariant 3 as
it applies to people, and `tests/test_people_identity.py` holds it.

The canonical id follows one rule, which `instance.db` also enforces with a
CHECK: ``wikidata:Q…`` when the person has a QID, otherwise ``tmdb-person:N``.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field, replace
from typing import Any

PERSON_ROLES = ("director", "cast")
PERSON_SOURCES = ("wikidata", "tmdb")
WIKIDATA_PERSON_PREFIX = "wikidata:"
TMDB_PERSON_PREFIX = "tmdb-person:"
# Same ceiling as one collection copy (`CollectionService.add_to_catalog`): a
# prolific actor is still a list a person can read.
PERSON_FILMOGRAPHY_LIMIT = 500
# Candidates shown for one search. Enough for a common name; the list is never
# narrowed to "the best one" -- picking is a person's job.
PERSON_SEARCH_LIMIT = 12

_QID = re.compile(r"Q[1-9]\d*")
_TMDB_ID = re.compile(r"[1-9]\d*")


class PersonReferenceError(ValueError):
    """Raised when a value does not name a person by a declared id."""


def normalize_wikidata_id(value: Any) -> str:
    text = str(value or "").strip().upper()
    return text if _QID.fullmatch(text) else ""


def normalize_tmdb_person_id(value: Any) -> str:
    text = str(value or "").strip()
    if not text.isdigit():
        return ""
    text = str(int(text))
    return text if _TMDB_ID.fullmatch(text) else ""


def normalize_person_role(value: Any) -> str:
    role = str(value or "").strip().casefold()
    if role not in PERSON_ROLES:
        raise ValueError(f"Person role must be one of: {', '.join(PERSON_ROLES)}")
    return role


def canonical_person_id(wikidata_id: str = "", tmdb_person_id: str = "") -> str:
    """The id rule: a QID wins whenever there is one."""

    qid = normalize_wikidata_id(wikidata_id)
    if qid:
        return f"{WIKIDATA_PERSON_PREFIX}{qid}"
    tmdb_id = normalize_tmdb_person_id(tmdb_person_id)
    if tmdb_id:
        return f"{TMDB_PERSON_PREFIX}{tmdb_id}"
    raise PersonReferenceError("A person needs a Wikidata or TMDb id")


@dataclass(frozen=True)
class PersonRef:
    """One declared id, as a client sends it back after choosing a candidate."""

    source: str
    value: str

    @property
    def key(self) -> str:
        if self.source == "wikidata":
            return f"{WIKIDATA_PERSON_PREFIX}{self.value}"
        return f"{TMDB_PERSON_PREFIX}{self.value}"


def parse_person_ref(value: Any) -> PersonRef:
    text = str(value or "").strip()
    if text.startswith(WIKIDATA_PERSON_PREFIX):
        qid = normalize_wikidata_id(text.removeprefix(WIKIDATA_PERSON_PREFIX))
        if qid:
            return PersonRef("wikidata", qid)
    elif text.startswith(TMDB_PERSON_PREFIX):
        tmdb_id = normalize_tmdb_person_id(text.removeprefix(TMDB_PERSON_PREFIX))
        if tmdb_id:
            return PersonRef("tmdb", tmdb_id)
    raise PersonReferenceError("A person reference is wikidata:Q… or tmdb-person:N")


@dataclass(frozen=True)
class Person:
    id: str
    name: str
    wikidata_id: str = ""
    tmdb_person_id: str = ""
    description: str = ""
    birth_year: str = ""
    death_year: str = ""
    image_url: str = ""
    refreshed_at: str = ""
    created_at: str = ""
    updated_at: str = ""
    aliases: tuple[str, ...] = ()

    def __post_init__(self) -> None:
        expected = canonical_person_id(self.wikidata_id, self.tmdb_person_id)
        if self.id != expected:
            raise PersonReferenceError(f"Person id {self.id!r} should be {expected!r}")
        if not self.name.strip():
            raise ValueError("A person needs a name to be shown")

    @property
    def sources(self) -> tuple[str, ...]:
        return tuple(
            source
            for source, value in (("wikidata", self.wikidata_id), ("tmdb", self.tmdb_person_id))
            if value
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "name": self.name,
            "description": self.description,
            "birth_year": self.birth_year,
            "death_year": self.death_year,
            "image_url": self.image_url,
            "wikidata_id": self.wikidata_id,
            "tmdb_person_id": self.tmdb_person_id,
            "sources": list(self.sources),
        }


@dataclass(frozen=True)
class PersonCandidate:
    """What one source says about one person it found or was asked about.

    `declared_tmdb_person_ids` is Wikidata's own P4985 statement and the only
    bridge between the two sources. `redirected_from` is set when Wikidata
    answered for a QID that now redirects to this one.
    """

    wikidata_id: str = ""
    tmdb_person_id: str = ""
    name: str = ""
    description: str = ""
    birth_year: str = ""
    death_year: str = ""
    image_url: str = ""
    known_for: tuple[str, ...] = ()
    work_counts: Mapping[str, int] = field(default_factory=dict)
    declared_tmdb_person_ids: tuple[str, ...] = ()
    is_human: bool = True
    redirected_from: str = ""
    sources: tuple[str, ...] = ()

    @property
    def key(self) -> str:
        return canonical_person_id(self.wikidata_id, self.tmdb_person_id)

    def to_dict(self) -> dict[str, Any]:
        return {
            "person_ref": self.key,
            "wikidata_id": self.wikidata_id,
            "tmdb_person_id": self.tmdb_person_id,
            "name": self.name,
            "description": self.description,
            "birth_year": self.birth_year,
            "death_year": self.death_year,
            "image_url": self.image_url,
            "known_for": list(self.known_for),
            "work_counts": {role: int(self.work_counts[role]) for role in self.work_counts},
            "sources": list(self.sources),
        }


def declared_tmdb_link(candidate: PersonCandidate) -> str:
    """The TMDb id Wikidata declares for this person, if exactly one.

    Two P4985 values on one item is a Wikidata problem, not ours to settle, so
    it links to nothing.
    """

    declared = {
        normalize_tmdb_person_id(value)
        for value in candidate.declared_tmdb_person_ids
        if normalize_tmdb_person_id(value)
    }
    return next(iter(declared)) if len(declared) == 1 else ""


def combine_person_candidates(
    wikidata: Sequence[PersonCandidate],
    tmdb: Sequence[PersonCandidate] = (),
    *,
    role: str = "",
    limit: int = PERSON_SEARCH_LIMIT,
) -> list[PersonCandidate]:
    """One list of homonyms, joined only where Wikidata declares the TMDb id.

    A TMDb result joins a Wikidata result when, and only when, that Wikidata
    item states P4985 equal to the TMDb id. Two results with the same name, the
    same birth year and the same filmography stay two rows. A TMDb id declared
    by more than one Wikidata item joins none of them.

    Nothing is chosen: every human candidate is returned, in source order. With
    a role, a candidate a source counted zero works for is dropped -- unless the
    count is unknown, which is not the same as zero.
    """

    declared_by: dict[str, list[int]] = {}
    rows: list[PersonCandidate] = []
    for candidate in wikidata:
        if not candidate.is_human or not normalize_wikidata_id(candidate.wikidata_id):
            continue
        link = declared_tmdb_link(candidate)
        rows.append(
            replace(
                candidate,
                wikidata_id=normalize_wikidata_id(candidate.wikidata_id),
                tmdb_person_id=link,
                sources=("wikidata",),
            )
        )
        if link:
            declared_by.setdefault(link, []).append(len(rows) - 1)
    for owners in declared_by.values():
        if len(owners) > 1:
            # Declared by several items: the link is dropped from every one of
            # them, so nothing reads as settled.
            for index in owners:
                rows[index] = replace(rows[index], tmdb_person_id="")
    for tmdb_candidate in tmdb:
        tmdb_id = normalize_tmdb_person_id(tmdb_candidate.tmdb_person_id)
        if not tmdb_id:
            continue
        owners = declared_by.get(tmdb_id, [])
        if len(owners) == 1:
            index = owners[0]
            rows[index] = _joined(rows[index], tmdb_candidate)
            continue
        rows.append(
            replace(
                tmdb_candidate,
                wikidata_id="",
                tmdb_person_id=tmdb_id,
                sources=("tmdb",),
            )
        )
    if role:
        rows = [row for row in rows if row.work_counts.get(role, 1) > 0]
    seen: set[str] = set()
    unique: list[PersonCandidate] = []
    for row in rows:
        if row.key in seen:
            continue
        seen.add(row.key)
        unique.append(row)
    return unique[: max(1, limit)]


def _joined(wikidata: PersonCandidate, tmdb: PersonCandidate) -> PersonCandidate:
    counts = dict(wikidata.work_counts)
    for role, count in tmdb.work_counts.items():
        counts[role] = max(int(count), int(counts.get(role, 0)))
    return replace(
        wikidata,
        image_url=wikidata.image_url or tmdb.image_url,
        birth_year=wikidata.birth_year or tmdb.birth_year,
        death_year=wikidata.death_year or tmdb.death_year,
        known_for=_unique_titles([*wikidata.known_for, *tmdb.known_for])[:3],
        work_counts=counts,
        sources=("wikidata", "tmdb"),
    )


def _unique_titles(values: Iterable[str]) -> tuple[str, ...]:
    seen: set[str] = set()
    titles: list[str] = []
    for value in values:
        title = str(value or "").strip()
        if title and title.casefold() not in seen:
            seen.add(title.casefold())
            titles.append(title)
    return tuple(titles)


def person_collection_title(name: str, role: str) -> str:
    suffix = "dirección" if role == "director" else "reparto"
    return f"{name.strip()} · {suffix}"[:120]


def person_collection_description(name: str, role: str, sources: Sequence[str]) -> str:
    labels = {"wikidata": "Wikidata", "tmdb": "TMDb"}
    named = " y ".join(labels[source] for source in sources if source in labels) or "Wikidata"
    if role == "director":
        lead = f"Obras dirigidas por {name.strip()}"
    else:
        lead = f"Obras con {name.strip()} en el reparto"
    return f"{lead}, según {named}. Puede estar incompleta."


def person_source_label(sources: Sequence[str]) -> str:
    labels = {"wikidata": "Wikidata", "tmdb": "TMDb"}
    return " y ".join(labels[source] for source in sources if source in labels)


def person_source_url(person: Person) -> str:
    if person.wikidata_id:
        return f"https://www.wikidata.org/wiki/{person.wikidata_id}"
    return f"https://www.themoviedb.org/person/{person.tmdb_person_id}"


PERSON_CASE_KINDS = ("wikidata_redirect", "shared_tmdb_id")
PERSON_CASE_STATES = ("open", "merged", "kept_separate")


@dataclass(frozen=True)
class PersonIdentityCase:
    """Two people rows that declared ids say may be one person.

    Opened, never acted on alone: `wikidata_redirect` when Wikidata merged a
    QID into one another row already holds, `shared_tmdb_id` when a QID's own
    P4985 names the TMDb id another row was created from. The owner merges or
    keeps them apart; until then both collections stay as they are.

    `person_id` is the row a merge would keep (the one holding the canonical
    QID, or the declared link); `other_person_id` the one it would fold in.
    """

    id: str
    kind: str
    person_id: str
    other_person_id: str
    evidence: str = ""
    state: str = "open"
    created_at: str = ""
    resolved_at: str = ""

    def __post_init__(self) -> None:
        if self.kind not in PERSON_CASE_KINDS:
            raise ValueError(f"Invalid person case kind: {self.kind}")
        if self.state not in PERSON_CASE_STATES:
            raise ValueError(f"Invalid person case state: {self.state}")

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "kind": self.kind,
            "person_id": self.person_id,
            "other_person_id": self.other_person_id,
            "evidence": self.evidence,
            "state": self.state,
            "created_at": self.created_at,
            "resolved_at": self.resolved_at,
        }


def person_case_key(kind: str, person_id: str, other_person_id: str, evidence: str) -> str:
    """One case per pair and reason, whichever side noticed it first."""

    first, second = sorted((person_id, other_person_id))
    return "\x1f".join((kind, first, second, evidence))
