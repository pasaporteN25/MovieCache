"""Wikidata people: search, one person by QID, and the P4985 bridge [IP3].

Every function here raises on a network failure instead of answering empty:
"Wikidata did not answer" and "Wikidata knows nobody by that name" lead to
different decisions upstream (rule 3 must never read an outage as "no QID").
"""

from __future__ import annotations

import hashlib
import re
from dataclasses import replace
from typing import Any
from urllib.parse import quote, urlencode

from movie_inbox.domain.people import (
    PERSON_ROLES,
    PersonCandidate,
    normalize_tmdb_person_id,
    normalize_wikidata_id,
)
from movie_inbox.external.common import fetch_json, object_dict, object_list
from movie_inbox.external.wikidata import (
    _ordered_statements,
    wikidata_claim_entity_ids,
    wikidata_claim_year,
    wikidata_label_value,
)

WIKIDATA_API_URL = "https://www.wikidata.org/w/api.php"
WIKIDATA_SPARQL_URL = "https://query.wikidata.org/sparql"
WIKIDATA_HUMAN = "Q5"
WIKIDATA_TMDB_PERSON_PROPERTY = "P4985"
WIKIDATA_ROLE_PROPERTIES = {"director": "P57", "cast": "P161"}
_SEARCH_LANGUAGES = ("es", "en")
_QID_URI = re.compile(r"/entity/(Q[1-9]\d*)$")


def search_wikidata_people(query: str, *, limit: int) -> list[PersonCandidate]:
    """Humans Wikidata finds for the text, in Wikidata's order.

    A non-human item (a film named after a person, a family name) is dropped
    here; nothing else is. Role counts and a few known works come from one
    SPARQL query, and when it fails the counts are simply unknown.
    """

    text = " ".join(str(query or "").split())
    if len(text) < 2:
        return []
    ids: list[str] = []
    errors: list[Exception] = []
    for language in _SEARCH_LANGUAGES:
        try:
            raw = fetch_json(
                f"{WIKIDATA_API_URL}?"
                + urlencode(
                    {
                        "action": "wbsearchentities",
                        "format": "json",
                        "type": "item",
                        "language": language,
                        "uselang": language,
                        "limit": max(1, min(limit, 50)),
                        "search": text,
                    }
                ),
                timeout=6,
            )
        except (OSError, ValueError) as error:
            errors.append(error)
            continue
        for row in object_list(raw.get("search")):
            qid = normalize_wikidata_id(object_dict(row).get("id"))
            if qid and qid not in ids:
                ids.append(qid)
    if errors and len(errors) == len(_SEARCH_LANGUAGES):
        raise errors[-1]
    ids = ids[: max(1, limit) * 2]
    if not ids:
        return []
    entities = fetch_wikidata_entities(ids)
    people = [
        candidate
        for candidate in (
            wikidata_person_candidate(entities[qid]) for qid in ids if qid in entities
        )
        if candidate.is_human
    ][: max(1, limit)]
    try:
        hints = fetch_wikidata_role_hints([person.wikidata_id for person in people])
    except (OSError, ValueError):
        hints = {}
    return [
        _with_hints(person, hints[person.wikidata_id]) if person.wikidata_id in hints else person
        for person in people
    ]


def fetch_wikidata_person(wikidata_id: str) -> PersonCandidate | None:
    """One item by QID, following a Wikidata redirect. None if it is gone."""

    qid = normalize_wikidata_id(wikidata_id)
    if not qid:
        return None
    entities = fetch_wikidata_entities([qid], redirects=True)
    entity = entities.get(qid)
    if entity is None:
        # A redirect may be keyed by its target; take the one entity returned.
        entity = next(iter(entities.values()), None)
    if entity is None:
        return None
    candidate = wikidata_person_candidate(entity)
    if not candidate.wikidata_id:
        return None
    if candidate.wikidata_id != qid:
        return replace(candidate, redirected_from=qid)
    return candidate


def fetch_wikidata_ids_for_tmdb_person(tmdb_person_id: str) -> list[str]:
    """Items whose own P4985 statement equals this TMDb person id."""

    tmdb_id = normalize_tmdb_person_id(tmdb_person_id)
    if not tmdb_id:
        return []
    raw = fetch_json(
        f"{WIKIDATA_API_URL}?"
        + urlencode(
            {
                "action": "query",
                "format": "json",
                "list": "search",
                "srnamespace": 0,
                "srlimit": 5,
                "srsearch": f"haswbstatement:{WIKIDATA_TMDB_PERSON_PROPERTY}={tmdb_id}",
            }
        ),
        timeout=6,
    )
    rows = object_list(object_dict(raw.get("query")).get("search"))
    return [
        qid
        for qid in dict.fromkeys(
            normalize_wikidata_id(object_dict(row).get("title")) for row in rows
        )
        if qid
    ]


def fetch_wikidata_entities(ids: list[str], *, redirects: bool = False) -> dict[str, Any]:
    params = {
        "action": "wbgetentities",
        "format": "json",
        "props": "claims|labels|descriptions",
        "languages": "es|en",
        "ids": "|".join(ids[:50]),
    }
    if redirects:
        params["redirects"] = "yes"
    raw = fetch_json(f"{WIKIDATA_API_URL}?" + urlencode(params), timeout=8)
    entities: dict[str, Any] = {}
    for key, value in object_dict(raw.get("entities")).items():
        entity = object_dict(value)
        if "missing" in entity or not entity.get("id"):
            continue
        entities[str(key)] = entity
    return entities


def fetch_wikidata_role_hints(wikidata_ids: list[str]) -> dict[str, dict[str, Any]]:
    """Per person: how many works per role, and three widely linked ones."""

    qids = [qid for qid in (normalize_wikidata_id(value) for value in wikidata_ids) if qid]
    if not qids:
        return {}
    values = " ".join(f"wd:{qid}" for qid in qids)
    properties = " ".join(f"wdt:{prop}" for prop in WIKIDATA_ROLE_PROPERTIES.values())
    query = f"""SELECT ?person ?prop ?work ?workLabel ?links WHERE {{
  VALUES ?person {{ {values} }}
  VALUES ?prop {{ {properties} }}
  ?work ?prop ?person .
  OPTIONAL {{ ?work wikibase:sitelinks ?links . }}
  SERVICE wikibase:label {{ bd:serviceParam wikibase:language "es,en". }}
}} LIMIT 6000"""
    raw = fetch_json(
        f"{WIKIDATA_SPARQL_URL}?format=json&query=" + quote(query),
        timeout=12,
    )
    return wikidata_role_hints(raw)


def wikidata_role_hints(raw: dict[str, Any]) -> dict[str, dict[str, Any]]:
    role_by_property = {
        f"http://www.wikidata.org/prop/direct/{prop}": role
        for role, prop in WIKIDATA_ROLE_PROPERTIES.items()
    }
    works: dict[str, dict[str, set[str]]] = {}
    notable: dict[str, dict[str, tuple[int, str]]] = {}
    for binding in object_list(object_dict(raw.get("results")).get("bindings")):
        row = object_dict(binding)
        person = _qid_from_uri(_binding_value(row, "person"))
        work = _qid_from_uri(_binding_value(row, "work"))
        role = role_by_property.get(_binding_value(row, "prop"), "")
        if not person or not work or not role:
            continue
        works.setdefault(person, {name: set() for name in PERSON_ROLES})[role].add(work)
        label = _binding_value(row, "workLabel")
        if label and not normalize_wikidata_id(label):
            try:
                links = int(_binding_value(row, "links") or 0)
            except ValueError:
                links = 0
            current = notable.setdefault(person, {}).get(work)
            if current is None or links > current[0]:
                notable[person][work] = (links, label)
    hints: dict[str, dict[str, Any]] = {}
    for person, roles in works.items():
        ranked = sorted(notable.get(person, {}).values(), key=lambda pair: (-pair[0], pair[1]))
        hints[person] = {
            "work_counts": {role: len(roles[role]) for role in PERSON_ROLES},
            "known_for": tuple(label for _links, label in ranked[:3]),
        }
    return hints


def wikidata_person_candidate(entity: dict[str, Any]) -> PersonCandidate:
    labels = object_dict(entity.get("labels"))
    descriptions = object_dict(entity.get("descriptions"))
    claims = object_dict(entity.get("claims"))
    name = (
        wikidata_label_value(labels, "es")
        or wikidata_label_value(labels, "en")
        or next(
            (
                str(object_dict(value).get("value") or "")
                for value in labels.values()
                if object_dict(value).get("value")
            ),
            "",
        )
    )
    description = wikidata_label_value(descriptions, "es") or wikidata_label_value(
        descriptions, "en"
    )
    return PersonCandidate(
        wikidata_id=normalize_wikidata_id(entity.get("id")),
        name=name.strip(),
        description=description.strip(),
        birth_year=_year(claims, "P569"),
        death_year=_year(claims, "P570"),
        image_url=commons_thumbnail_url(_claim_text(claims, "P18")),
        declared_tmdb_person_ids=tuple(
            value
            for value in dict.fromkeys(
                normalize_tmdb_person_id(text)
                for text in _claim_texts(claims, WIKIDATA_TMDB_PERSON_PROPERTY)
            )
            if value
        ),
        is_human=WIKIDATA_HUMAN in wikidata_claim_entity_ids(claims, "P31", 20),
        sources=("wikidata",),
    )


def commons_thumbnail_url(filename: str, width: int = 320) -> str:
    """The upload.wikimedia.org thumbnail of a Commons file (P18).

    Built rather than fetched: Commons files live at a path derived from the
    MD5 of their underscored name, and that host is already allowed by the
    image proxy.
    """

    name = str(filename or "").strip().replace(" ", "_")
    if not name or "/" in name:
        return ""
    digest = hashlib.md5(name.encode("utf-8"), usedforsecurity=False).hexdigest()
    encoded = quote(name)
    base = f"https://upload.wikimedia.org/wikipedia/commons/thumb/{digest[0]}/{digest[:2]}"
    suffix = ".png" if name.casefold().endswith((".svg", ".tif", ".tiff")) else ""
    return f"{base}/{encoded}/{width}px-{encoded}{suffix}"


def _with_hints(person: PersonCandidate, hint: dict[str, Any]) -> PersonCandidate:
    return replace(
        person,
        work_counts=dict(hint.get("work_counts") or {}),
        known_for=tuple(hint.get("known_for") or ()),
    )


def _year(claims: dict[str, Any], prop: str) -> str:
    year = wikidata_claim_year(claims, prop)
    return year if re.fullmatch(r"-?\d{1,4}", year) else ""


def _claim_texts(claims: dict[str, Any], prop: str) -> list[str]:
    texts: list[str] = []
    for statement in _ordered_statements(claims, prop):
        mainsnak = object_dict(statement.get("mainsnak"))
        value = object_dict(mainsnak.get("datavalue")).get("value")
        if isinstance(value, str) and value.strip():
            texts.append(value.strip())
    return texts


def _claim_text(claims: dict[str, Any], prop: str) -> str:
    texts = _claim_texts(claims, prop)
    return texts[0] if texts else ""


def _binding_value(row: dict[str, Any], name: str) -> str:
    return str(object_dict(row.get(name)).get("value") or "")


def _qid_from_uri(value: str) -> str:
    match = _QID_URI.search(value)
    return match.group(1) if match else ""
