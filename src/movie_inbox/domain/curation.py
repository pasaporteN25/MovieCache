"""Persistent curation decisions shared by catalog workflows."""

from __future__ import annotations

from collections.abc import Mapping, MutableMapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

LINK_CURATION_STATUSES = {"pending", "deferred", "not_required", "resolved"}
DUPLICATE_DECISION_STATUSES = {"deferred", "not_duplicate", "related"}
# [X12 C5] "related": two distinct works that belong together. Never a merge:
# each keeps its own entry, its own `en_catalogo` and its own status. The
# relation says how they belong together.
WORK_RELATIONS = ("parts", "seasons", "cuts")
WORK_RELATION_LABELS = {
    "parts": "Partes",
    "seasons": "Temporadas",
    "cuts": "Cortes o versiones",
}


def work_relation_label(relation: str) -> str:
    return WORK_RELATION_LABELS.get(str(relation or ""), "")


def curation_timestamp() -> str:
    return datetime.now(UTC).isoformat()


def normalize_link_curation_status(value: Any, *, linked: bool = False) -> str:
    if linked:
        return "resolved"
    status = str(value or "").strip().casefold()
    if status in {"deferred", "not_required"}:
        return status
    return "pending"


def normalize_duplicate_decisions(value: Any) -> dict[str, dict[str, str]]:
    if not isinstance(value, Mapping):
        return {}
    decisions: dict[str, dict[str, str]] = {}
    for raw_reference, raw_decision in value.items():
        reference = str(raw_reference or "").strip()
        if not reference:
            continue
        relation = ""
        if isinstance(raw_decision, Mapping):
            status = str(raw_decision.get("status") or "").strip().casefold()
            updated_at = str(raw_decision.get("updated_at") or "").strip()
            relation = str(raw_decision.get("relation") or "").strip().casefold()
        else:
            status = str(raw_decision or "").strip().casefold()
            updated_at = ""
        if status not in DUPLICATE_DECISION_STATUSES:
            continue
        if status == "related":
            if relation not in WORK_RELATIONS:
                # A relation nobody can read is not kept as a guess.
                continue
            decisions[reference] = {
                "status": status,
                "relation": relation,
                "updated_at": updated_at,
            }
            continue
        decisions[reference] = {"status": status, "updated_at": updated_at}
    return decisions


def apply_link_curation_decision(
    item: MutableMapping[str, Any],
    status: str,
    *,
    linked: bool = False,
) -> None:
    requested = str(status or "").strip().casefold()
    if requested not in {"pending", "deferred", "not_required"}:
        raise ValueError("Invalid link curation status")
    item["link_curation_status"] = normalize_link_curation_status(requested, linked=linked)
    item["curation_updated_at"] = curation_timestamp()


def normalize_work_relation(status: str, relation: Any) -> str:
    """The relation a decision carries: required for "related", empty otherwise."""

    requested = str(relation or "").strip().casefold()
    if str(status or "").strip().casefold() != "related":
        if requested:
            raise ValueError("Only a related decision carries a relation")
        return ""
    if requested not in WORK_RELATIONS:
        raise ValueError("Invalid work relation")
    return requested


def apply_duplicate_curation_decision(
    item: MutableMapping[str, Any],
    other_reference: str,
    status: str,
    relation: str = "",
) -> None:
    reference = str(other_reference or "").strip()
    if not reference:
        raise ValueError("Missing duplicate reference")
    requested = str(status or "").strip().casefold()
    if requested not in {*DUPLICATE_DECISION_STATUSES, "pending"}:
        raise ValueError("Invalid duplicate curation status")
    work_relation = normalize_work_relation(requested, relation)
    decisions = normalize_duplicate_decisions(item.get("duplicate_decisions"))
    if requested == "pending":
        decisions.pop(reference, None)
        decisions.pop(reference.split("::", 1)[0], None)
    elif work_relation:
        decisions[reference] = {
            "status": requested,
            "relation": work_relation,
            "updated_at": curation_timestamp(),
        }
    else:
        decisions[reference] = {
            "status": requested,
            "updated_at": curation_timestamp(),
        }
    item["duplicate_decisions"] = decisions
    item["curation_updated_at"] = curation_timestamp()


def curation_item_reference(item: Mapping[str, Any]) -> str:
    item_id = str(item.get("id") or "").strip()
    source_file = str(item.get("_source_file") or "").strip()
    if not source_file:
        return item_id
    return f"{item_id}::{Path(source_file).name.casefold()}"


def duplicate_decision_status(left: Mapping[str, Any], right: Mapping[str, Any]) -> str:
    left_decisions = normalize_duplicate_decisions(left.get("duplicate_decisions"))
    right_decisions = normalize_duplicate_decisions(right.get("duplicate_decisions"))
    statuses = {
        _decision_status(left_decisions, right),
        _decision_status(right_decisions, left),
    }
    # Both "related" and "not_duplicate" settle that these are two works; the
    # relation is the more specific of the two answers.
    if "related" in statuses:
        return "related"
    if "not_duplicate" in statuses:
        return "not_duplicate"
    if "deferred" in statuses:
        return "deferred"
    return "pending"


def work_relation(left: Mapping[str, Any], right: Mapping[str, Any]) -> str:
    """The relation either side recorded for the pair, or ""."""

    for decisions, other in (
        (normalize_duplicate_decisions(left.get("duplicate_decisions")), right),
        (normalize_duplicate_decisions(right.get("duplicate_decisions")), left),
    ):
        row = _decision_row(decisions, other)
        if row.get("status") == "related":
            return str(row.get("relation") or "")
    return ""


def _decision_status(decisions: Mapping[str, Mapping[str, str]], other: Mapping[str, Any]) -> str:
    return str(_decision_row(decisions, other).get("status") or "")


def _decision_row(
    decisions: Mapping[str, Mapping[str, str]], other: Mapping[str, Any]
) -> Mapping[str, str]:
    reference = curation_item_reference(other)
    item_id = str(other.get("id") or "").strip()
    return decisions.get(reference) or decisions.get(item_id) or {}
