"""People as Club collections [IP3/IP4/IP6].

Any active member searches and adds people (owner decision Q3, 2026-12-10);
identity cases and removals are the owner's.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse

from movie_inbox.application.collection_repository import CollectionRepositoryError
from movie_inbox.application.people_repository import PeopleRepositoryError
from movie_inbox.application.people_service import (
    PeopleSourceUnavailable,
    PersonCaseNotFound,
    PersonCollectionNotFound,
    PersonHasNoWorks,
    PersonNotFound,
)
from movie_inbox.domain.people import PersonReferenceError
from movie_inbox.external.tmdb import TMDB_ATTRIBUTION_NOTICE
from movie_inbox.web.dependencies import (
    authorized_json,
    require_owner,
    require_ready_identity,
    require_token,
)
from movie_inbox.web.responses import error_response

router = APIRouter()


@router.get("/api/people/search", dependencies=[Depends(require_token)])
def search_people(request: Request, q: str = "", role: str = "") -> JSONResponse:
    identity = require_ready_identity(request)
    service = request.app.state.people_service
    try:
        payload: dict[str, Any] = service.search(identity.user.id, q, role)
    except (PersonReferenceError, ValueError) as error:
        return error_response(str(error), 400)
    except PeopleRepositoryError:
        return error_response("people_store_unavailable", 503)
    if any("tmdb" in candidate["sources"] for candidate in payload["candidates"]):
        payload["attribution"] = TMDB_ATTRIBUTION_NOTICE
    return JSONResponse(payload)


@router.get("/api/people/cases", dependencies=[Depends(require_token)])
def identity_cases(request: Request, state: str = "open") -> JSONResponse:
    require_owner(request)
    try:
        return JSONResponse({"cases": request.app.state.people_service.cases(state)})
    except ValueError as error:
        return error_response(str(error), 400)
    except PeopleRepositoryError:
        return error_response("people_store_unavailable", 503)


@router.post("/api/people/cases/{case_id}/keep-separate")
def keep_people_separate(
    case_id: str,
    request: Request,
    _: dict[str, Any] = Depends(authorized_json),
) -> JSONResponse:
    require_owner(request)
    try:
        case = request.app.state.people_service.keep_separate(case_id)
    except PersonCaseNotFound:
        return error_response("person_case_not_found", 404)
    except PeopleRepositoryError:
        return error_response("people_store_unavailable", 503)
    return JSONResponse({"ok": True, "reason": "kept_separate", "case": case})


@router.post("/api/people/collections")
def create_person_collection(
    request: Request,
    body: dict[str, Any] = Depends(authorized_json),
) -> JSONResponse:
    """[IP4] Any active member: the chosen candidate's filmography in one role.

    Idempotent per (person, role): a second request, by anyone, returns the
    existing collection with `created: false`. With `follow: true` the
    requesting member also follows it, nobody else.
    """

    identity = require_ready_identity(request)
    follow = body.get("follow", False)
    if not isinstance(follow, bool):
        return error_response("follow_must_be_boolean", 400)
    service = request.app.state.people_service
    try:
        result = service.create_collection(
            identity.user.id, str(body.get("person_ref") or ""), str(body.get("role") or "")
        )
        if follow:
            followed = request.app.state.collection_service.set_following(
                identity.user.id, result["collection"]["id"], True
            )
            result["collection"] = followed["collection"]
    except Exception as error:
        return _people_error(error)
    return JSONResponse({"ok": True, **result}, status_code=201 if result["created"] else 200)


@router.post("/api/people/collections/{collection_id}/refresh")
def refresh_person_collection(
    collection_id: str,
    request: Request,
    body: dict[str, Any] = Depends(authorized_json),
) -> JSONResponse:
    """[IP4] Any member may ask; once per person every 15 minutes (owner: `force`)."""

    identity = require_ready_identity(request)
    force = body.get("force", False)
    if not isinstance(force, bool):
        return error_response("force_must_be_boolean", 400)
    if force and not identity.user.is_owner:
        return error_response("owner_required", 403)
    try:
        result = request.app.state.people_service.refresh_collection(
            identity.user.id, collection_id, force=force
        )
    except Exception as error:
        return _people_error(error)
    return JSONResponse({"ok": True, **result})


@router.post("/api/people/collections/{collection_id}/drop-missing")
def drop_missing_items(
    collection_id: str,
    request: Request,
    _: dict[str, Any] = Depends(authorized_json),
) -> JSONResponse:
    require_owner(request)
    try:
        result = request.app.state.people_service.drop_missing_items(collection_id)
    except Exception as error:
        return _people_error(error)
    return JSONResponse({"ok": True, **result})


@router.delete("/api/people/collections/{collection_id}")
def retire_person_collection(
    collection_id: str,
    request: Request,
    _: dict[str, Any] = Depends(authorized_json),
) -> JSONResponse:
    """[IP6] Owner only. Deleted when nobody follows it, unpublished otherwise.

    Never touches a catalogue: works copied from it stay where they are.
    """

    require_owner(request)
    try:
        result = request.app.state.people_service.retire_collection(collection_id)
    except Exception as error:
        return _people_error(error)
    return JSONResponse({"ok": True, **result})


@router.post("/api/people/cases/{case_id}/merge")
def merge_people(
    case_id: str,
    request: Request,
    _: dict[str, Any] = Depends(authorized_json),
) -> JSONResponse:
    require_owner(request)
    try:
        result = request.app.state.people_service.merge_case(case_id)
    except Exception as error:
        return _people_error(error)
    return JSONResponse({"ok": True, "reason": "merged", **result})


def _people_error(error: Exception) -> JSONResponse:
    if isinstance(error, PeopleSourceUnavailable):
        return error_response(error.reason, 409 if error.reason == "tmdb_not_configured" else 503)
    if isinstance(error, PersonNotFound):
        return error_response("person_not_found", 404)
    if isinstance(error, PersonCollectionNotFound):
        return error_response("collection_not_found", 404)
    if isinstance(error, PersonCaseNotFound):
        return error_response("person_case_not_found", 404)
    if isinstance(error, PersonHasNoWorks):
        return error_response("person_has_no_works", 422)
    if isinstance(error, (PeopleRepositoryError, CollectionRepositoryError)):
        return error_response("people_store_unavailable", 503)
    if isinstance(error, ValueError):
        return error_response(str(error), 400)
    raise error
