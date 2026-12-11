"""Derived curation queues built from canonical catalog data."""

from __future__ import annotations

import hashlib
from collections.abc import Mapping
from typing import Any

from movie_inbox.domain.catalog import external_link_coverage, has_external_link
from movie_inbox.domain.curation import (
    curation_item_reference,
    normalize_duplicate_decisions,
    work_relation_label,
)
from movie_inbox.domain.merge_review import file_join_plan
from movie_inbox.domain.metadata import normalize_local_files
from movie_inbox.domain.work_identity import (
    annotate_duplicate_items,
    duplicate_verdict,
    work_profile,
)


def build_curation_payload(items: list[dict[str, Any]]) -> dict[str, Any]:
    annotate_duplicate_items(items)
    cases = [*_duplicate_cases(items), *_missing_link_cases(items)]
    cases.sort(key=_case_sort_key)
    pending = [case for case in cases if case["status"] == "pending"]
    relations = _related_groups(items)
    return {
        "counts": {
            "pending": len(pending),
            "duplicates": sum(1 for case in pending if case["type"] == "duplicate"),
            "missing_link": sum(1 for case in pending if case["type"] == "missing_link"),
            "partial_link": sum(1 for item in items if external_link_coverage(item) in (1, 2)),
            "deferred": sum(1 for case in cases if case["status"] == "deferred"),
            "related": len(relations),
        },
        "cases": cases,
        # [X12 C5] Entries a person said are distinct works that belong
        # together. Not cases: nothing is pending about them.
        "relations": relations,
    }


def curation_counts(items: list[dict[str, Any]]) -> dict[str, int]:
    return dict(build_curation_payload(items)["counts"])


def _duplicate_cases(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    by_reference = {curation_item_reference(item): item for item in items}
    edges: dict[tuple[str, str], str] = {}
    cases: list[dict[str, Any]] = []
    for item in items:
        left_reference = curation_item_reference(item)
        candidates = [
            *[(reference, "pending") for reference in item.get("_duplicate_refs", [])],
            *[(reference, "deferred") for reference in item.get("_duplicate_deferred_refs", [])],
        ]
        for right_reference, status in candidates:
            right_key = str(right_reference)
            pair = (
                (left_reference, right_key)
                if left_reference <= right_key
                else (right_key, left_reference)
            )
            if len(set(pair)) < 2:
                continue
            if pair[0] in by_reference and pair[1] in by_reference:
                previous = edges.get(pair)
                edges[pair] = "pending" if "pending" in {previous, status} else "deferred"

    adjacency: dict[str, set[str]] = {reference: set() for reference in by_reference}
    for left_reference, right_reference in edges:
        adjacency[left_reference].add(right_reference)
        adjacency[right_reference].add(left_reference)

    unseen = {reference for reference, neighbors in adjacency.items() if neighbors}
    while unseen:
        seed = min(unseen)
        component: set[str] = set()
        pending = [seed]
        while pending:
            reference = pending.pop()
            if reference in component:
                continue
            component.add(reference)
            pending.extend(adjacency[reference] - component)
        unseen -= component
        member_references = sorted(component)
        component_edges = [
            (pair, status)
            for pair, status in edges.items()
            if pair[0] in component and pair[1] in component
        ]
        evidence: list[str] = []
        certain = False
        by_external_id = False
        for (left_reference, right_reference), _ in component_edges:
            verdict = duplicate_verdict(
                work_profile(by_reference[left_reference]),
                work_profile(by_reference[right_reference]),
            )
            certain = certain or verdict.level == "same"
            by_external_id = by_external_id or (
                verdict.level == "same" and verdict.reason != "exact_title_year"
            )
            for row in verdict.evidence or ("La similitud del catálogo requiere revisión manual",):
                if row not in evidence:
                    evidence.append(row)
        cases.append(
            {
                "id": f"duplicate:{_case_digest(*member_references)}",
                "type": "duplicate",
                "status": (
                    "pending"
                    if any(status == "pending" for _, status in component_edges)
                    else "deferred"
                ),
                # [X12]: how sure the case is, so the queue can lead with the
                # ones an external id already settles.
                "level": "same" if certain else "possible",
                # What settled it: a shared external id, or title and year.
                "basis": ("external_id" if by_external_id else "title_year" if certain else ""),
                "reason": "Misma obra" if certain else "Posible obra repetida",
                "evidence": evidence,
                "members": [
                    _item_summary(by_reference[reference]) for reference in member_references
                ],
                "file_join": _file_join_hint(
                    [(reference, by_reference[reference]) for reference in member_references]
                ),
            }
        )
    return cases


def _file_join_hint(members: list[tuple[str, Mapping[str, Any]]]) -> dict[str, Any]:
    """[X12 C5-bis / C4-A] Which file-keeping merges the case can offer."""
    plan = file_join_plan(members)
    return {key: plan[key] for key in ("parts", "copies", "file_count")}


def _related_groups(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Connected groups of entries joined by the same recorded relation."""

    by_reference = {curation_item_reference(item): item for item in items}
    by_id: dict[str, list[str]] = {}
    for reference, item in by_reference.items():
        by_id.setdefault(str(item.get("id") or ""), []).append(reference)
    adjacency: dict[tuple[str, str], set[str]] = {}
    for reference, item in by_reference.items():
        for other, decision in normalize_duplicate_decisions(
            item.get("duplicate_decisions")
        ).items():
            if decision.get("status") != "related":
                continue
            relation = str(decision.get("relation") or "")
            # Decisions name the other entry by reference, or by bare id when
            # written before references carried the source file.
            targets = [other] if other in by_reference else by_id.get(other, [])
            for target in targets:
                if target == reference:
                    continue
                adjacency.setdefault((relation, reference), set()).add(target)
                adjacency.setdefault((relation, target), set()).add(reference)

    groups: list[dict[str, Any]] = []
    seen: set[tuple[str, str]] = set()
    for relation, seed in sorted(adjacency):
        if (relation, seed) in seen:
            continue
        component: set[str] = set()
        pending = [seed]
        while pending:
            reference = pending.pop()
            if reference in component:
                continue
            component.add(reference)
            pending.extend(adjacency.get((relation, reference), set()) - component)
        seen.update((relation, reference) for reference in component)
        member_references = sorted(component)
        groups.append(
            {
                "id": f"related:{_case_digest(relation, *member_references)}",
                "relation": relation,
                "label": work_relation_label(relation),
                "members": [
                    _item_summary(by_reference[reference]) for reference in member_references
                ],
            }
        )
    groups.sort(
        key=lambda group: min(
            (str(member["title"]).casefold() for member in group["members"]), default=""
        )
    )
    return groups


def _missing_link_cases(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    cases: list[dict[str, Any]] = []
    for item in items:
        if has_external_link(item):
            continue
        status = str(item.get("link_curation_status") or "pending")
        if status in {"not_required", "resolved"}:
            continue
        cases.append(
            {
                "id": f"link:{_case_digest(curation_item_reference(item))}",
                "type": "missing_link",
                "status": "deferred" if status == "deferred" else "pending",
                "reason": "Sin referencia externa",
                "evidence": ["No tiene enlaces de Wikipedia, IMDb ni FilmAffinity"],
                "primary": _item_summary(item),
                "secondary": None,
            }
        )
    return cases


def _item_summary(item: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "ref": curation_item_reference(item),
        "id": str(item.get("id") or ""),
        "source_file": str(item.get("_source_file") or ""),
        "title": str(item.get("title") or item.get("local_name") or "Sin título"),
        "original_title": str(item.get("original_title") or ""),
        "spanish_title": str(item.get("spanish_title") or ""),
        "english_title": str(item.get("english_title") or ""),
        "year": str(item.get("year") or ""),
        "kind": str(item.get("kind") or "pelicula"),
        "source": str(item.get("source") or ""),
        "url": str(item.get("url") or ""),
        "page_image": str(item.get("page_image") or ""),
        "description": str(item.get("wikipedia_extract") or item.get("description") or ""),
        "en_catalogo": bool(item.get("en_catalogo")),
        "status": str(item.get("status") or "to_watch"),
        "_availability": item.get("_availability"),
        "added_at": str(item.get("added_at") or ""),
        "local_files": normalize_local_files(item.get("local_files")),
    }


def _case_digest(*values: str) -> str:
    return hashlib.sha1("\0".join(values).encode("utf-8")).hexdigest()[:16]


def _case_sort_key(case: Mapping[str, Any]) -> tuple[int, int, int, str]:
    members = case.get("members")
    if isinstance(members, list):
        titles = [
            str(member.get("title") or "").casefold()
            for member in members
            if isinstance(member, Mapping)
        ]
        title = min(titles, default="")
    else:
        title = str(case.get("primary", {}).get("title") or "").casefold()
    return (
        1 if case.get("status") == "deferred" else 0,
        0 if case.get("type") == "duplicate" else 1,
        # Settled by an external id first: those take one look to confirm. Then
        # title and year, then the open questions.
        {"external_id": 0, "title_year": 1}.get(str(case.get("basis") or ""), 2),
        title,
    )
