"""People as Club collections [IP3/IP4/IP6].

Any active member searches and adds people (owner decision Q3, 2026-12-10);
identity cases and removals are the owner's.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse

from movie_inbox.application.people_repository import PeopleRepositoryError
from movie_inbox.application.people_service import PersonCaseNotFound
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
