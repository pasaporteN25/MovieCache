"""TMDb people: search and one person by id [IP3].

Only reached when the instance has a TMDb token. TMDb's own `wikidata_id` for
a person is deliberately not used to link anything: the owner's rule is that
Wikidata declares the bridge (P4985), so the link is read from Wikidata.
"""

from __future__ import annotations

import re
from collections.abc import Mapping
from typing import Any

from movie_inbox.domain.people import PersonCandidate, normalize_tmdb_person_id
from movie_inbox.external.common import clean_text, object_dict, object_list
from movie_inbox.external.tmdb import TMDB_IMAGE_BASE_URL, TmdbAdapter

_DEPARTMENTS = {
    "Acting": "Actuación",
    "Directing": "Dirección",
    "Writing": "Guion",
    "Production": "Producción",
    "Sound": "Sonido",
    "Camera": "Fotografía",
    "Editing": "Montaje",
}


class TmdbPeopleClient:
    def __init__(self, adapter: TmdbAdapter) -> None:
        self.adapter = adapter

    def search_people(self, query: str, *, limit: int) -> list[PersonCandidate]:
        text = " ".join(str(query or "").split())
        if len(text) < 2:
            return []
        raw = self.adapter.get(
            "/search/person",
            {
                "query": text,
                "include_adult": "false",
                "language": self.adapter.language,
                "page": 1,
            },
        )
        candidates = [
            candidate
            for candidate in (
                tmdb_person_search_result(row) for row in object_list(raw.get("results"))
            )
            if candidate is not None
        ]
        return candidates[: max(1, limit)]

    def person(self, tmdb_person_id: str) -> PersonCandidate | None:
        tmdb_id = normalize_tmdb_person_id(tmdb_person_id)
        if not tmdb_id:
            return None
        raw = self.adapter.get(f"/person/{tmdb_id}", {"language": self.adapter.language})
        return tmdb_person_detail(raw)

    def filmography(self, tmdb_person_id: str, role: str) -> list[dict[str, Any]]:
        tmdb_id = normalize_tmdb_person_id(tmdb_person_id)
        if not tmdb_id:
            return []
        raw = self.adapter.get(
            f"/person/{tmdb_id}/combined_credits", {"language": self.adapter.language}
        )
        return tmdb_person_filmography(raw, role)


def tmdb_person_search_result(value: Any) -> PersonCandidate | None:
    if not isinstance(value, Mapping):
        return None
    tmdb_id = normalize_tmdb_person_id(value.get("id"))
    name = clean_text(str(value.get("name") or ""))
    if not tmdb_id or not name:
        return None
    known_for = tuple(
        title
        for title in (
            clean_text(str(object_dict(row).get("title") or object_dict(row).get("name") or ""))
            for row in object_list(value.get("known_for"))
        )
        if title
    )[:3]
    return PersonCandidate(
        tmdb_person_id=tmdb_id,
        name=name,
        description=_department(value.get("known_for_department")),
        image_url=_profile_url(value.get("profile_path")),
        known_for=known_for,
        sources=("tmdb",),
    )


def tmdb_person_detail(value: Any) -> PersonCandidate | None:
    if not isinstance(value, Mapping):
        return None
    tmdb_id = normalize_tmdb_person_id(value.get("id"))
    name = clean_text(str(value.get("name") or ""))
    if not tmdb_id or not name:
        return None
    return PersonCandidate(
        tmdb_person_id=tmdb_id,
        name=name,
        description=_department(value.get("known_for_department")),
        birth_year=_year(value.get("birthday")),
        death_year=_year(value.get("deathday")),
        image_url=_profile_url(value.get("profile_path")),
        sources=("tmdb",),
    )


def _department(value: Any) -> str:
    department = clean_text(str(value or ""))
    label = _DEPARTMENTS.get(department, department)
    return f"{label} (según TMDb)" if label else ""


def _profile_url(value: Any) -> str:
    path = str(value or "").strip()
    if not re.fullmatch(r"/[A-Za-z0-9._-]+", path):
        return ""
    return f"{TMDB_IMAGE_BASE_URL}/w185{path}"


def _year(value: Any) -> str:
    text = str(value or "").strip()
    return text[:4] if re.match(r"^\d{4}", text) else ""


# [IP4] Appearances that are not roles: a talk show, the news, reality TV.
_NOT_A_ROLE_GENRES = {10763, 10764, 10767}
_DOCUMENTARY_GENRE = 99


def tmdb_person_filmography(raw: Mapping[str, Any], role: str) -> list[dict[str, Any]]:
    """Collection items from `/person/{id}/combined_credits`, one per work."""

    if role == "director":
        rows = [
            row
            for row in object_list(raw.get("crew"))
            if isinstance(row, Mapping) and str(row.get("job") or "") == "Director"
        ]
    elif role == "cast":
        rows = [
            row
            for row in object_list(raw.get("cast"))
            if isinstance(row, Mapping)
            and not _NOT_A_ROLE_GENRES & {int(value) for value in _genre_ids(row)}
        ]
    else:
        return []
    items: dict[str, dict[str, Any]] = {}
    for row in rows:
        media_type = str(row.get("media_type") or "")
        if media_type not in {"movie", "tv"}:
            continue
        tmdb_id = normalize_tmdb_person_id(row.get("id"))
        title_field, original_field, date_field = (
            ("title", "original_title", "release_date")
            if media_type == "movie"
            else ("name", "original_name", "first_air_date")
        )
        title = clean_text(str(row.get(title_field) or ""))
        if not tmdb_id or not title:
            continue
        key = f"tmdb:{media_type}:{tmdb_id}"
        if key in items:
            continue
        url = f"https://www.themoviedb.org/{media_type}/{tmdb_id}"
        kind = "pelicula" if media_type == "movie" else "serie"
        if _DOCUMENTARY_GENRE in _genre_ids(row):
            kind = "documental"
        poster = str(row.get("poster_path") or "").strip()
        items[key] = {
            "id": key,
            "source": "tmdb",
            "url": url,
            "tmdb_url": url,
            "tmdb_id": tmdb_id,
            "title": title,
            "original_title": clean_text(str(row.get(original_field) or "")),
            "year": _year(row.get(date_field)),
            "kind": kind,
            "description": clean_text(str(row.get("overview") or "")),
            "page_image": f"{TMDB_IMAGE_BASE_URL}/w500{poster}"
            if re.fullmatch(r"/[A-Za-z0-9._-]+", poster)
            else "",
        }
    return list(items.values())


def _genre_ids(row: Mapping[str, Any]) -> list[int]:
    values: list[int] = []
    for value in object_list(row.get("genre_ids")):
        try:
            values.append(int(value))
        except (TypeError, ValueError):
            continue
    return values
