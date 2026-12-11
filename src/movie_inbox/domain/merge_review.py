"""Field-by-field catalog merge review rules."""

from __future__ import annotations

import hashlib
import json
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from movie_inbox.domain.catalog import (
    ensure_metadata_sources,
    has_external_link,
    merge_lists,
    metadata_source_record,
    normalize_item,
)
from movie_inbox.domain.curation import curation_timestamp, normalize_duplicate_decisions
from movie_inbox.domain.metadata import (
    local_file_key,
    merge_local_files,
    normalize_local_files,
    normalize_locked_fields,
)
from movie_inbox.domain.releases import merge_release_dates, normalize_release_dates
from movie_inbox.domain.titles import detect_media_part


@dataclass(frozen=True)
class MergeField:
    key: str
    label: str
    group: str
    strategy: str = "scalar"
    protected: bool = False


MERGE_FIELDS = (
    MergeField("title", "Titulo principal", "identity"),
    MergeField("original_title", "Titulo original", "identity"),
    MergeField("spanish_title", "Titulo en espanol", "identity"),
    MergeField("english_title", "Titulo en ingles", "identity"),
    MergeField("alternative_titles", "Titulos alternativos", "identity", "list"),
    MergeField("kind", "Tipo de obra", "identity"),
    MergeField("year", "Ano", "identity"),
    MergeField("release_dates", "Fechas de estreno", "metadata", "release_dates"),
    MergeField("description", "Descripcion", "metadata"),
    MergeField("wikipedia_extract", "Extracto de Wikipedia", "metadata"),
    MergeField("duration_minutes", "Duracion (minutos)", "metadata"),
    MergeField("countries", "Paises", "metadata", "list"),
    MergeField("original_languages", "Idiomas originales", "metadata", "list"),
    MergeField("producers", "Produccion", "metadata", "list"),
    MergeField("composers", "Musica", "metadata", "list"),
    MergeField("genres", "Generos", "metadata", "list"),
    MergeField("directors", "Direccion", "metadata", "list"),
    MergeField("writers", "Guion", "metadata", "list"),
    MergeField("cast", "Reparto", "metadata", "list"),
    MergeField("page_image", "Portada", "metadata"),
    MergeField("backdrop_image", "Imagen panoramica", "metadata"),
    MergeField("source", "Fuente principal", "sources"),
    MergeField("url", "URL principal", "sources"),
    MergeField("wikipedia_url", "Wikipedia", "sources"),
    MergeField("imdb_url", "IMDb", "sources"),
    MergeField("filmaffinity_url", "FilmAffinity", "sources"),
    MergeField("myanimelist_url", "MyAnimeList", "sources"),
    MergeField("tmdb_url", "TMDb", "sources"),
    MergeField("wikipedia_title", "Titulo de Wikipedia", "sources"),
    MergeField("wikidata_id", "Wikidata", "sources"),
    MergeField("tmdb_id", "TMDB", "sources"),
    MergeField("mal_id", "MyAnimeList ID", "sources"),
    MergeField("status", "Estado personal", "personal", protected=True),
    MergeField("watched_at", "Fecha de vista", "personal", protected=True),
    MergeField("rating", "Puntaje", "personal", protected=True),
    MergeField("review", "Review", "personal", protected=True),
    MergeField("notes", "Notas", "personal", protected=True),
    MergeField("tags", "Etiquetas", "personal", "list"),
    MergeField("en_catalogo", "En catalogo", "availability", "boolean_or", protected=True),
    MergeField("local_files", "Archivos locales", "availability", "local_files", protected=True),
)

MERGE_GROUPS = (
    ("identity", "Identidad"),
    ("metadata", "Ficha tecnica"),
    ("sources", "Fuentes externas"),
    ("personal", "Registro personal"),
    ("availability", "Disponibilidad"),
)

FORCED_COMBINE_STRATEGIES = {"boolean_or", "local_files"}


class MergeReviewError(ValueError):
    """Raised when a reviewed merge contains incomplete or invalid decisions."""


def build_merge_review(
    left: Mapping[str, Any],
    right: Mapping[str, Any],
    survivor_side: str = "left",
    *,
    external_side: str = "",
) -> dict[str, Any]:
    if survivor_side not in {"left", "right"}:
        raise MergeReviewError("Invalid survivor side")
    if external_side not in {"", "left", "right"}:
        raise MergeReviewError("Invalid external side")
    left_item = normalize_item(left).to_dict()
    right_item = normalize_item(right).to_dict()
    left_locked = set(normalize_locked_fields(left_item.get("locked_fields")))
    right_locked = set(normalize_locked_fields(right_item.get("locked_fields")))
    locked = left_locked | right_locked
    fields: list[dict[str, Any]] = []
    unresolved = 0
    for definition in MERGE_FIELDS:
        left_value = _plain_value(left_item.get(definition.key))
        right_value = _plain_value(right_item.get(definition.key))
        different = not _equivalent(definition, left_value, right_value)
        protected = definition.protected or definition.key in locked
        allowed = _allowed_choices(definition)
        default_choice = _default_choice(
            definition,
            left_value,
            right_value,
            survivor_side,
            protected=protected,
            external_side=external_side,
            locked_sides=(definition.key in left_locked, definition.key in right_locked),
        )
        required = different and protected and not default_choice
        if required:
            unresolved += 1
        fields.append(
            {
                "key": definition.key,
                "label": definition.label,
                "group": definition.group,
                "strategy": definition.strategy,
                "protected": protected,
                "locked": definition.key in locked,
                "different": different,
                "allowed": allowed,
                "default_choice": default_choice,
                "required": required,
                "left": left_value,
                "right": right_value,
            }
        )
    return {
        "review_id": merge_review_id(left_item, right_item),
        "survivor_side": survivor_side,
        "left": _item_summary(left_item),
        "right": _item_summary(right_item),
        "groups": [{"key": key, "label": label} for key, label in MERGE_GROUPS],
        "fields": fields,
        "different_count": sum(1 for field in fields if field["different"]),
        "unresolved_count": unresolved,
    }


def build_group_merge_review(
    members: Sequence[tuple[str, Mapping[str, Any]]],
    survivor_ref: str,
) -> dict[str, Any]:
    """Build one N-way review whose choices reference stable catalog members."""
    normalized_members = _normalized_group_members(members)
    member_refs = [reference for reference, _ in normalized_members]
    if survivor_ref not in member_refs:
        raise MergeReviewError("Invalid group survivor")

    locked_by_member = {
        reference: set(normalize_locked_fields(item.get("locked_fields")))
        for reference, item in normalized_members
    }
    fields: list[dict[str, Any]] = []
    unresolved = 0
    for definition in MERGE_FIELDS:
        values = [
            (reference, _plain_value(item.get(definition.key)))
            for reference, item in normalized_members
        ]
        different = not _group_equivalent(definition, [value for _, value in values])
        locked_refs = [
            reference
            for reference, _ in normalized_members
            if definition.key in locked_by_member[reference]
        ]
        protected = definition.protected or bool(locked_refs)
        allowed = _group_allowed_choices(definition, member_refs)
        default_choice = _group_default_choice(
            definition,
            values,
            survivor_ref,
            protected=protected,
            locked_refs=locked_refs,
        )
        required = different and protected and not default_choice
        if required:
            unresolved += 1
        fields.append(
            {
                "key": definition.key,
                "label": definition.label,
                "group": definition.group,
                "strategy": definition.strategy,
                "protected": protected,
                "locked": bool(locked_refs),
                "different": different,
                "allowed": allowed,
                "default_choice": default_choice,
                "required": required,
                "values": [
                    {"member_ref": reference, "value": value} for reference, value in values
                ],
            }
        )
    return {
        "review_id": group_merge_review_id(normalized_members),
        "survivor_ref": survivor_ref,
        "members": [
            {**_item_summary(item), "ref": reference} for reference, item in normalized_members
        ],
        "groups": [{"key": key, "label": label} for key, label in MERGE_GROUPS],
        "fields": fields,
        "different_count": sum(1 for field in fields if field["different"]),
        "unresolved_count": unresolved,
        "can_select_survivor": True,
        "group": True,
    }


def group_merge_review_id(members: Sequence[tuple[str, Mapping[str, Any]]]) -> str:
    normalized_members = _normalized_group_members(members)
    payload = json.dumps(
        [
            {"ref": reference, "item": _snapshot_payload(item)}
            for reference, item in normalized_members
        ],
        ensure_ascii=True,
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def apply_group_reviewed_merge(
    members: Sequence[tuple[str, Mapping[str, Any]]],
    survivor_ref: str,
    choices: Mapping[str, Any],
    *,
    removed_references: tuple[str, ...] = (),
) -> dict[str, Any]:
    """Collapse a reviewed duplicate group without intermediate writes."""
    normalized_members = _normalized_group_members(members)
    review = build_group_merge_review(normalized_members, survivor_ref)
    member_items = dict(normalized_members)
    survivor = member_items[survivor_ref]
    result = dict(survivor)
    sources_by_member = {
        reference: ensure_metadata_sources(item) for reference, item in normalized_members
    }
    result_sources = ensure_metadata_sources(survivor)

    for row in review["fields"]:
        key = str(row["key"])
        choice = str(choices.get(key) or row["default_choice"] or "")
        if not row["different"]:
            continue
        if choice not in row["allowed"]:
            if row["required"]:
                raise MergeReviewError(f"Missing decision for protected field: {key}")
            raise MergeReviewError(f"Invalid decision for field: {key}")
        value_by_member = {str(value["member_ref"]): value.get("value") for value in row["values"]}
        result[key] = _selected_group_value(row["strategy"], choice, value_by_member)
        if choice == "combine":
            if any(key in source for source in sources_by_member.values()):
                result_sources[key] = metadata_source_record("manual_merge", "", False)
        elif key in sources_by_member[choice]:
            result_sources[key] = sources_by_member[choice][key]

    result["id"] = str(survivor.get("id") or "")
    result["metadata_sources"] = result_sources
    result["locked_fields"] = normalize_locked_fields(
        [
            field
            for _, item in normalized_members
            for field in normalize_locked_fields(item.get("locked_fields"))
        ]
    )
    result["duplicate_decisions"] = _merged_group_duplicate_decisions(
        [item for _, item in normalized_members], removed_references
    )
    result["curation_updated_at"] = curation_timestamp()
    result["added_at"] = str(survivor.get("added_at") or _oldest_group_date(normalized_members))

    local_files = normalize_local_files(result.get("local_files"))
    if local_files:
        result["local_name"] = str(result.get("local_name") or local_files[0].get("name") or "")
        result["local_path"] = str(result.get("local_path") or local_files[0].get("path") or "")
    if has_external_link(result):
        result["link_curation_status"] = "resolved"
    return normalize_item(result).to_dict()


def merge_review_id(left: Mapping[str, Any], right: Mapping[str, Any]) -> str:
    payload = json.dumps(
        [_snapshot_payload(left), _snapshot_payload(right)],
        ensure_ascii=True,
        sort_keys=True,
        separators=(",", ":"),
    )
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def apply_reviewed_merge(
    left: Mapping[str, Any],
    right: Mapping[str, Any],
    survivor_side: str,
    choices: Mapping[str, Any],
    *,
    removed_references: tuple[str, ...] = (),
    external_side: str = "",
) -> dict[str, Any]:
    review = build_merge_review(
        left,
        right,
        survivor_side,
        external_side=external_side,
    )
    left_item = normalize_item(left).to_dict()
    right_item = normalize_item(right).to_dict()
    survivor = left_item if survivor_side == "left" else right_item
    result = dict(survivor)
    left_sources = ensure_metadata_sources(left_item)
    right_sources = ensure_metadata_sources(right_item)
    result_sources = ensure_metadata_sources(survivor)

    for row in review["fields"]:
        key = str(row["key"])
        choice = str(choices.get(key) or row["default_choice"] or "")
        if not row["different"]:
            continue
        if choice not in row["allowed"]:
            if row["required"]:
                raise MergeReviewError(f"Missing decision for protected field: {key}")
            raise MergeReviewError(f"Invalid decision for field: {key}")
        value = _selected_value(
            row["strategy"],
            choice,
            left_item.get(key),
            right_item.get(key),
        )
        result[key] = value
        if key in left_sources or key in right_sources:
            if choice == "left" and key in left_sources:
                result_sources[key] = left_sources[key]
            elif choice == "right" and key in right_sources:
                result_sources[key] = right_sources[key]
            elif choice == "combine":
                result_sources[key] = metadata_source_record("manual_merge", "", False)

    result["id"] = str(survivor.get("id") or "")
    result["metadata_sources"] = result_sources
    result["locked_fields"] = normalize_locked_fields(
        [
            *normalize_locked_fields(left_item.get("locked_fields")),
            *normalize_locked_fields(right_item.get("locked_fields")),
        ]
    )
    result["duplicate_decisions"] = _merged_duplicate_decisions(
        left_item,
        right_item,
        removed_references,
    )
    result["curation_updated_at"] = curation_timestamp()
    result["added_at"] = str(survivor.get("added_at") or _oldest_date(left_item, right_item))

    local_files = normalize_local_files(result.get("local_files"))
    if local_files:
        result["local_name"] = str(result.get("local_name") or local_files[0].get("name") or "")
        result["local_path"] = str(result.get("local_path") or local_files[0].get("path") or "")
    if has_external_link(result):
        result["link_curation_status"] = "resolved"

    return normalize_item(result).to_dict()


def file_join_plan(members: Sequence[tuple[str, Mapping[str, Any]]]) -> dict[str, Any]:
    """[X12 C5-bis / C4-A] Which file-keeping merges fit these entries.

    `copies`: every entry brings at least one file of its own (no file shared),
    so the merge keeps them all as copies of one work. Nothing new is stored.

    Joining "as parts" means the entries are CD1, CD2... of one copy of one
    work. That only reads clearly when every entry brings exactly one file of
    its own: then the merge keeps them all and each gets `part` = its position.
    The proposed order is the one the file names say (`CD1`, `part 2`...) when
    they all say one and none repeats; otherwise the order of the members.
    """
    references = [reference for reference, _ in members]
    files: list[dict[str, Any]] = []
    keys: list[str] = []
    single = len(members) >= 2
    every_has_files = len(members) >= 2
    for reference, item in members:
        rows = _member_local_files(item)
        single = single and len(rows) == 1
        every_has_files = every_has_files and bool(rows)
        for row in rows:
            keys.append(local_file_key(row))
            files.append(
                {
                    "ref": reference,
                    "name": str(row.get("name") or ""),
                    "part": str(row.get("part") or ""),
                    "detected_part": detect_media_part(str(row.get("name") or "")),
                }
            )
    separate = len(set(keys)) == len(keys)
    parts = single and separate
    order = list(references)
    if parts:
        detected = {row["ref"]: row["detected_part"] for row in files}
        numbers = [detected[reference] for reference in references]
        if all(numbers) and len({int(number) for number in numbers}) == len(numbers):
            order = sorted(references, key=lambda reference: int(detected[reference]))
    return {
        "parts": parts,
        "copies": every_has_files and separate,
        "file_count": len(set(keys)),
        "order": order if parts else [],
        "files": files,
    }


def apply_part_order(
    item: Mapping[str, Any],
    members: Sequence[tuple[str, Mapping[str, Any]]],
    order: Sequence[str],
) -> dict[str, Any]:
    """Write `local_files[].part` = 1, 2... on a merged item, in the chosen order.

    `members` are the entries as they were before the merge; `order` lists
    every one of their references once. Nothing but `part` changes.
    """
    if not file_join_plan(members)["parts"]:
        raise MergeReviewError("Joining as parts needs one separate file per entry")
    references = [reference for reference, _ in members]
    chosen = [str(reference) for reference in order]
    if len(chosen) != len(references) or set(chosen) != set(references):
        raise MergeReviewError("The part order must list every entry once")
    member_items = dict(members)
    part_by_key = {
        local_file_key(_member_local_files(member_items[reference])[0]): str(index)
        for index, reference in enumerate(chosen, start=1)
    }
    files = normalize_local_files(item.get("local_files"))
    found = 0
    for row in files:
        part = part_by_key.get(local_file_key(row))
        if part:
            row["part"] = part
            found += 1
    if found != len(part_by_key):
        raise MergeReviewError("A part file is missing from the merged entry")
    result = dict(item)
    result["local_files"] = files
    return normalize_item(result).to_dict()


def _member_local_files(item: Mapping[str, Any]) -> list[dict[str, Any]]:
    return normalize_local_files(
        item.get("local_files"),
        str(item.get("local_name") or ""),
        str(item.get("local_path") or ""),
    )


def _allowed_choices(definition: MergeField) -> list[str]:
    if definition.strategy in FORCED_COMBINE_STRATEGIES:
        return ["combine"]
    if definition.strategy in {"list", "release_dates"}:
        return ["left", "combine", "right"]
    return ["left", "right"]


def _group_allowed_choices(definition: MergeField, member_refs: list[str]) -> list[str]:
    if definition.strategy in FORCED_COMBINE_STRATEGIES:
        return ["combine"]
    if definition.strategy in {"list", "release_dates"}:
        return [*member_refs, "combine"]
    return list(member_refs)


def _default_choice(
    definition: MergeField,
    left: Any,
    right: Any,
    survivor_side: str,
    *,
    protected: bool,
    external_side: str,
    locked_sides: tuple[bool, bool] = (False, False),
) -> str:
    if _equivalent(definition, left, right):
        return ""
    if definition.strategy in FORCED_COMBINE_STRATEGIES:
        return "combine"
    left_locked, right_locked = locked_sides
    if left_locked or right_locked:
        if left_locked and right_locked:
            return ""
        return "left" if left_locked else "right"
    if definition.group == "personal" and external_side:
        return "right" if external_side == "left" else "left"
    left_has_value = _meaningful(definition.key, left)
    right_has_value = _meaningful(definition.key, right)
    if left_has_value and not right_has_value:
        return "left"
    if right_has_value and not left_has_value:
        return "right"
    if (
        definition.key == "kind"
        and str(left or "") == "pelicula"
        and str(right or "") in {"serie", "anime", "documental"}
    ):
        return "right"
    if protected:
        return ""
    if definition.strategy in {"list", "release_dates"}:
        return "combine"
    return survivor_side


def _group_default_choice(
    definition: MergeField,
    values: list[tuple[str, Any]],
    survivor_ref: str,
    *,
    protected: bool,
    locked_refs: list[str],
) -> str:
    plain_values = [value for _, value in values]
    if _group_equivalent(definition, plain_values):
        return ""
    if definition.strategy in FORCED_COMBINE_STRATEGIES:
        return "combine"
    if locked_refs:
        locked_values = [value for reference, value in values if reference in locked_refs]
        if _group_equivalent(definition, locked_values):
            return locked_refs[0]
        return ""
    if definition.strategy in {"list", "release_dates"}:
        return "combine"

    meaningful = [
        (reference, value) for reference, value in values if _meaningful(definition.key, value)
    ]
    meaningful_groups: list[list[tuple[str, Any]]] = []
    for candidate in meaningful:
        for group in meaningful_groups:
            if _equivalent(definition, group[0][1], candidate[1]):
                group.append(candidate)
                break
        else:
            meaningful_groups.append([candidate])
    if len(meaningful_groups) == 1:
        return meaningful_groups[0][0][0]
    if definition.key == "kind":
        specific = [
            reference
            for reference, value in values
            if str(value or "") in {"serie", "anime", "documental"}
        ]
        if len(specific) == 1:
            return specific[0]
    if protected:
        return ""
    return survivor_ref


def _selected_value(strategy: str, choice: str, left: Any, right: Any) -> Any:
    if choice == "left":
        return _plain_value(left)
    if choice == "right":
        return _plain_value(right)
    if choice != "combine":
        raise MergeReviewError("Invalid merge choice")
    if strategy == "list":
        return merge_lists(_string_list(left), _string_list(right))
    if strategy == "local_files":
        return merge_local_files(normalize_local_files(left), normalize_local_files(right))
    if strategy == "release_dates":
        return merge_release_dates(left, right)
    if strategy == "boolean_or":
        return bool(left or right)
    raise MergeReviewError("Field cannot be combined")


def _selected_group_value(
    strategy: str,
    choice: str,
    values: Mapping[str, Any],
) -> Any:
    if choice != "combine":
        if choice not in values:
            raise MergeReviewError("Invalid group merge choice")
        return _plain_value(values[choice])
    if strategy == "list":
        merged: list[str] = []
        for value in values.values():
            merged = merge_lists(merged, _string_list(value))
        return merged
    if strategy == "local_files":
        merged_files: list[dict[str, Any]] = []
        for value in values.values():
            merged_files = merge_local_files(merged_files, normalize_local_files(value))
        return merged_files
    if strategy == "release_dates":
        merged_dates: list[dict[str, Any]] = []
        for value in values.values():
            merged_dates = merge_release_dates(merged_dates, value)
        return merged_dates
    if strategy == "boolean_or":
        return any(bool(value) for value in values.values())
    raise MergeReviewError("Field cannot be combined")


def _equivalent(definition: MergeField, left: Any, right: Any) -> bool:
    if definition.strategy == "list":
        return {value.casefold() for value in _string_list(left)} == {
            value.casefold() for value in _string_list(right)
        }
    if definition.strategy == "local_files":
        return _local_file_keys(left) == _local_file_keys(right)
    if definition.strategy == "release_dates":
        return normalize_release_dates(left) == normalize_release_dates(right)
    return bool(left == right)


def _group_equivalent(definition: MergeField, values: Sequence[Any]) -> bool:
    if len(values) < 2:
        return True
    first = values[0]
    return all(_equivalent(definition, first, value) for value in values[1:])


def _meaningful(key: str, value: Any) -> bool:
    if key == "status":
        return bool(str(value or ""))
    if key == "rating":
        try:
            return int(value or 0) > 0
        except (TypeError, ValueError):
            return False
    if isinstance(value, (list, dict, tuple, set)):
        return bool(value)
    if isinstance(value, bool):
        return value
    return bool(str(value or "").strip())


def _string_list(value: Any) -> list[str]:
    rows = value if isinstance(value, list) else []
    return [str(row).strip() for row in rows if str(row).strip()]


def _local_file_keys(value: Any) -> set[tuple[str, str, str]]:
    return {
        (
            str(row.get("library_id") or "").casefold(),
            str(row.get("relative_path") or "").replace("\\", "/").casefold(),
            str(row.get("path") or "").replace("\\", "/").casefold(),
        )
        for row in normalize_local_files(value)
    }


def _merged_duplicate_decisions(
    left: Mapping[str, Any],
    right: Mapping[str, Any],
    removed_references: tuple[str, ...],
) -> dict[str, dict[str, str]]:
    decisions = {
        **normalize_duplicate_decisions(left.get("duplicate_decisions")),
        **normalize_duplicate_decisions(right.get("duplicate_decisions")),
    }
    for reference in removed_references:
        decisions.pop(reference, None)
        decisions.pop(reference.split("::", 1)[0], None)
    return decisions


def _merged_group_duplicate_decisions(
    members: Sequence[Mapping[str, Any]],
    removed_references: tuple[str, ...],
) -> dict[str, dict[str, str]]:
    decisions: dict[str, dict[str, str]] = {}
    for member in members:
        decisions.update(normalize_duplicate_decisions(member.get("duplicate_decisions")))
    for reference in removed_references:
        decisions.pop(reference, None)
        decisions.pop(reference.split("::", 1)[0], None)
    return decisions


def _oldest_date(left: Mapping[str, Any], right: Mapping[str, Any]) -> str:
    dates = sorted(
        value
        for value in (str(left.get("added_at") or ""), str(right.get("added_at") or ""))
        if value
    )
    return dates[0] if dates else ""


def _oldest_group_date(members: Sequence[tuple[str, Mapping[str, Any]]]) -> str:
    dates = sorted(str(item.get("added_at") or "") for _, item in members if item.get("added_at"))
    return dates[0] if dates else ""


def _normalized_group_members(
    members: Sequence[tuple[str, Mapping[str, Any]]],
) -> list[tuple[str, dict[str, Any]]]:
    if len(members) < 2:
        raise MergeReviewError("A duplicate group needs at least two members")
    normalized: list[tuple[str, dict[str, Any]]] = []
    seen: set[str] = set()
    for raw_reference, raw_item in members:
        reference = str(raw_reference or "").strip()
        if not reference or reference in seen:
            raise MergeReviewError("Duplicate group contains an invalid member")
        seen.add(reference)
        normalized.append((reference, normalize_item(raw_item).to_dict()))
    return sorted(normalized, key=lambda row: row[0])


def _snapshot_payload(item: Mapping[str, Any]) -> dict[str, Any]:
    normalized = normalize_item(item).to_dict()
    keys = {"id", "locked_fields", *(field.key for field in MERGE_FIELDS)}
    return {key: _plain_value(normalized.get(key)) for key in sorted(keys)}


def _plain_value(value: Any) -> Any:
    if hasattr(value, "to_dict"):
        return value.to_dict()
    if isinstance(value, Mapping):
        return {str(key): _plain_value(row) for key, row in value.items()}
    if isinstance(value, (list, tuple)):
        return [_plain_value(row) for row in value]
    return value


def _item_summary(item: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "id": str(item.get("id") or ""),
        "title": str(item.get("title") or item.get("local_name") or "Sin titulo"),
        "year": str(item.get("year") or ""),
        "kind": str(item.get("kind") or "pelicula"),
        "source": str(item.get("source") or ""),
        "page_image": str(item.get("page_image") or ""),
        "en_catalogo": bool(item.get("en_catalogo")),
        "status": str(item.get("status") or "to_watch"),
        "local_files_count": len(normalize_local_files(item.get("local_files"))),
        "has_external_link": has_external_link(item),
        "added_at": str(item.get("added_at") or ""),
    }
