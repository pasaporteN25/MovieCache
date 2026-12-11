"""[X12 C3] Look up an external reference without leaving a curation case.

A duplicate case asks whether two or more entries are one work; a missing-link
case asks which work an entry is. Both used to send the person away to the
catalogue search. This searches the external sources for the case and says,
for every result, what the one identity rule (`domain/work_identity.py`) makes
of it against each member of the case.

It only ever reads. Nothing here writes to a catalogue, records a decision or
joins anything: a result that names the same work as every member is still
just evidence for the person looking at the case. Applying a reference goes
through the existing reviewed compare/merge (`/api/curation/compare` and
`/api/curation/merge` with `incoming`), where every field is shown first.

Invariant 3 holds because the verdicts come from `compare_profiles`, which
reads ids, articles, links, titles, year and kind -- never description, cast,
genres or tags.

[X12 C6] Anime goes straight to Jikan (MyAnimeList). Wikipedia, IMDb and
FilmAffinity know anime under English or Spanish release titles and often as a
film or a series, so asking all of them first buries the one source whose id
is the anime's identity. A case where every member is anime asks Jikan alone
and only falls back to every source when Jikan has nothing; a case that mixes
anime with a film or series asks Jikan first and then the rest.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from movie_inbox.domain.curation import curation_item_reference
from movie_inbox.domain.work_identity import (
    IdentityVerdict,
    compare_profiles,
    explicit_kind,
    external_ids,
    work_profile,
)

# (query, source) -> search results, the same rows `/api/search` returns. A
# source that fails returns what it has; the gateway's snapshot says why.
ReferenceSearch = Callable[[str, str], Sequence[Mapping[str, Any]]]

REFERENCE_SOURCES = ("all", "wikipedia", "imdb", "filmaffinity", "jikan", "tmdb")
MAX_REFERENCE_MEMBERS = 50
MAX_QUERY_LENGTH = 200

# How strongly a result speaks to a member, for ordering only.
_LEVEL_RANK = {"same": 0, "possible": 1, "conflict": 2, "none": 3}


class CurationReferenceError(ValueError):
    """The request cannot be answered as asked (bad source, no query)."""


@dataclass(frozen=True)
class ReferencePlan:
    """Which sources to ask, in order, and why."""

    query: str
    sources: tuple[str, ...]
    strategy: str
    # Stop at the first source that answers; the later ones are a fallback.
    first_answer_wins: bool = False


class CurationReferenceService:
    def __init__(self, search: ReferenceSearch) -> None:
        self.search = search

    def plan(
        self, members: Sequence[Mapping[str, Any]], *, query: str = "", source: str = ""
    ) -> ReferencePlan:
        if not 1 <= len(members) <= MAX_REFERENCE_MEMBERS:
            raise CurationReferenceError(
                f"A reference search needs between 1 and {MAX_REFERENCE_MEMBERS} members"
            )
        requested = str(source or "").strip().casefold()
        if requested and requested not in REFERENCE_SOURCES:
            raise CurationReferenceError("Unknown reference source")
        text = " ".join(str(query or "").split())[:MAX_QUERY_LENGTH] or reference_query(members)
        if len(text) < 2:
            raise CurationReferenceError("Missing reference query")
        if requested:
            return ReferencePlan(text, (requested,), "explicit")
        anime = [is_anime(member) for member in members]
        if any(anime):
            return ReferencePlan(text, ("jikan", "all"), "anime_jikan_first", all(anime))
        return ReferencePlan(text, ("all",), "all")

    def search_case(
        self,
        members: Sequence[Mapping[str, Any]],
        *,
        query: str = "",
        source: str = "",
    ) -> dict[str, Any]:
        plan = self.plan(members, query=query, source=source)
        consulted: list[str] = []
        results: list[dict[str, Any]] = []
        seen: set[str] = set()
        for name in plan.sources:
            consulted.append(name)
            for row in self.search(plan.query, name):
                result = dict(row)
                key = str(result.get("url") or "").strip()
                if key and key in seen:
                    continue
                if key:
                    seen.add(key)
                results.append(result)
            if results and plan.first_answer_wins:
                break
        profiles = [(curation_item_reference(member), work_profile(member)) for member in members]
        annotated = [
            {**result, "reference": reference_assessment(profiles, result)} for result in results
        ]
        # Stable: within one strength, the sources' own ranking is kept.
        annotated.sort(key=lambda result: _strength(result["reference"]))
        return {
            "query": plan.query,
            "strategy": plan.strategy,
            "consulted": consulted,
            "members": [
                {
                    "ref": reference,
                    "title": str(member.get("title") or member.get("local_name") or ""),
                    "year": str(member.get("year") or ""),
                    "kind": str(member.get("kind") or ""),
                }
                for (reference, _), member in zip(profiles, members, strict=True)
            ],
            "results": annotated,
            "count": len(annotated),
            # Said in the payload so no client has to assume it.
            "applies_automatically": False,
        }


def is_anime(member: Mapping[str, Any]) -> bool:
    """Anime by its own kind, or by already carrying a MyAnimeList id."""

    return explicit_kind(member) == "anime" or "mal" in external_ids(member)


def reference_query(members: Sequence[Mapping[str, Any]]) -> str:
    """Title and year of the first member that has a title.

    Members of one case can carry different titles (the English and Spanish
    article of one film); the person can always type another query.
    """

    for member in members:
        title = str(member.get("title") or member.get("local_name") or "").strip()
        if title:
            year = str(member.get("year") or "").strip()
            return " ".join(part for part in (title, year) if part)[:MAX_QUERY_LENGTH]
    return ""


def reference_assessment(
    profiles: Sequence[tuple[str, Any]], result: Mapping[str, Any]
) -> dict[str, Any]:
    """What one external result says about each member of a case.

    ``signal`` summarises it for the screen:

    * ``same_work_for_all``: the same work as every member. For a duplicate
      case that supports joining them; for a missing-link case it is the
      candidate reference. Still only evidence.
    * ``splits_members``: the same work as some members and a different one for
      others (their ids contradict it) -- the case is probably two works.
    * ``partial``: the same or possibly the same as some members, silent on the
      rest.
    * ``contradicts``: its ids contradict members and match none.
    * ``unrelated``: nothing either way.
    """

    result_profile = work_profile(result)
    verdicts = []
    for reference, profile in profiles:
        verdict = compare_profiles(profile, result_profile)
        verdicts.append(_verdict_payload(reference, verdict))
    levels = [row["level"] for row in verdicts]
    same = levels.count("same")
    conflicts = levels.count("conflict")
    possible = levels.count("possible")
    if same == len(levels):
        signal = "same_work_for_all"
    elif same and conflicts:
        signal = "splits_members"
    elif same or possible:
        signal = "partial"
    elif conflicts:
        signal = "contradicts"
    else:
        signal = "unrelated"
    return {
        "signal": signal,
        "level": min(levels, key=lambda level: _LEVEL_RANK[level]),
        "verdicts": verdicts,
    }


def _strength(assessment: Mapping[str, Any]) -> tuple[int, int]:
    """Strongest first: an id beats a title and year, `same` beats `possible`."""

    by_external_id = any(row["basis"] == "external_id" for row in assessment["verdicts"])
    return (_LEVEL_RANK[str(assessment["level"])], 0 if by_external_id else 1)


def _verdict_payload(reference: str, verdict: IdentityVerdict) -> dict[str, Any]:
    if verdict.level == "same":
        basis = "title_year" if verdict.reason == "exact_title_year" else "external_id"
    else:
        basis = ""
    return {
        "ref": reference,
        "level": verdict.level,
        "reason": verdict.reason,
        "basis": basis,
        "evidence": list(verdict.evidence),
    }
