"""Curation queue: comparison, merge, undo and link/duplicate decisions."""

from __future__ import annotations

from functools import partial
from pathlib import Path
from typing import Any

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse

from movie_inbox.application.curation_history import CurationHistoryError
from movie_inbox.application.curation_reference_service import (
    CurationReferenceError,
    CurationReferenceService,
)
from movie_inbox.application.curation_workflow import (
    CurationItemNotFound,
    CurationWorkflowError,
    RemovalObserver,
)
from movie_inbox.application.identity_resolution_service import IdentityResolutionService
from movie_inbox.application.repository import CatalogRepositoryError
from movie_inbox.domain.curation import curation_item_reference
from movie_inbox.domain.merge_review import MergeReviewError
from movie_inbox.infrastructure.external_catalog import external_sources_snapshot
from movie_inbox.web.catalog_api import build_curation_payload, catalog_service, load_items
from movie_inbox.web.dependencies import (
    SessionCatalog,
    authorized_json,
    catalog_pointer,
    comparison_inputs,
    history_session_id,
    request_workflow,
    require_ready_identity,
    require_token,
    session_catalog,
    session_catalog_rows,
)
from movie_inbox.web.removals import forget_removed_works, record_removed_works
from movie_inbox.web.responses import curation_application_error_response, repository_error_response

router = APIRouter()


def _removal_recorder(request: Request, catalog: SessionCatalog) -> RemovalObserver:
    """[X5.4]: what a merge removed is recorded for the phones that still hold it."""

    return partial(record_removed_works, request, require_ready_identity(request), catalog)


@router.get("/api/curation", dependencies=[Depends(require_token)])
def curation(request: Request) -> JSONResponse:
    try:
        identity = require_ready_identity(request)
        _, _, rows = session_catalog_rows(request, identity)
        return JSONResponse(build_curation_payload(rows))
    except CatalogRepositoryError as error:
        return repository_error_response(error)


def _identity_service(request: Request) -> IdentityResolutionService:
    """[X12 B] Resolution limited to the signed-in account's own sources.

    The background loop covers every account; the button only ever touches the
    catalogue of whoever pressed it.
    """

    catalog = session_catalog(request)
    state = request.app.state
    return IdentityResolutionService(
        lambda: [catalog_service(Path(path)).repository for path in catalog.config.patterns],
        state.identity_article_ids,
        state.identity_release_years,
        state.identity_attempts,
    )


@router.get("/api/curation/identity", dependencies=[Depends(require_token)])
def identity_resolution_status(request: Request) -> JSONResponse:
    require_ready_identity(request)
    return JSONResponse({"pending": _identity_service(request).pending_count()})


@router.post("/api/curation/identity/resolve")
def resolve_identities(
    request: Request,
    _: dict[str, Any] = Depends(authorized_json),
) -> JSONResponse:
    """One batch of fifty. The page calls again while `pending` keeps falling."""

    return JSONResponse(_identity_service(request).resolve_batch().to_dict())


@router.post("/api/curation/reference")
def curation_reference(
    request: Request,
    body: dict[str, Any] = Depends(authorized_json),
) -> JSONResponse:
    """[X12 C3] Search an external reference for a case, without leaving it.

    Read-only: it answers what each result says about each member and never
    writes, decides or joins. Applying a result goes through compare/merge.
    """

    try:
        identity = require_ready_identity(request)
        _, _, rows = session_catalog_rows(request, identity)
        members = _reference_members(rows, body.get("members"))
        service = CurationReferenceService(request.app.state.curation_reference_search)
        payload = service.search_case(
            members,
            query=str(body.get("query") or ""),
            source=str(body.get("source") or ""),
        )
        payload["external"] = external_sources_snapshot()
        return JSONResponse(payload)
    except (CurationReferenceError, CurationWorkflowError, CatalogRepositoryError) as error:
        return curation_application_error_response(error)


def _reference_members(rows: list[dict[str, Any]], raw_members: Any) -> list[dict[str, Any]]:
    if not isinstance(raw_members, list) or not raw_members:
        raise CurationReferenceError("Missing case members")
    if len(raw_members) > 50:
        raise CurationReferenceError("A reference search needs between 1 and 50 members")
    by_reference = {curation_item_reference(row): row for row in rows}
    members: list[dict[str, Any]] = []
    for raw in raw_members:
        if not isinstance(raw, dict):
            raise CurationReferenceError("Missing catalog reference")
        reference = str(raw.get("ref") or "").strip() or curation_item_reference(
            {"id": raw.get("id"), "_source_file": raw.get("source_file")}
        )
        row = by_reference.get(reference)
        if row is None:
            raise CurationItemNotFound("Catalog entry no longer exists")
        members.append(row)
    return members


@router.get("/api/curation/history", dependencies=[Depends(require_token)])
def curation_history(request: Request, mode: str = "persistent") -> JSONResponse:
    try:
        return JSONResponse(request_workflow(request).history(mode, history_session_id(request)))
    except (ValueError, CurationHistoryError) as error:
        return curation_application_error_response(error)


@router.post("/api/curation/compare")
def compare_curation(
    request: Request,
    body: dict[str, Any] = Depends(authorized_json),
) -> JSONResponse:
    try:
        catalog = session_catalog(request)
        group = _group_inputs(catalog, body)
        if group is not None:
            members, survivor, _ = group
            review = request_workflow(request).compare_group(members, survivor=survivor)
            return JSONResponse(catalog.public_payload(review))
        left, right, incoming = comparison_inputs(catalog, body)
        review = request_workflow(request).compare(
            left,
            right=right,
            incoming=incoming,
            survivor_side=str(body.get("survivor_side") or "left"),
        )
        if incoming is not None:
            review["incoming"] = incoming
        return JSONResponse(catalog.public_payload(review))
    except (
        ValueError,
        MergeReviewError,
        CurationWorkflowError,
        CatalogRepositoryError,
    ) as error:
        return curation_application_error_response(error)


@router.post("/api/curation/merge")
def merge_curation(
    request: Request,
    body: dict[str, Any] = Depends(authorized_json),
) -> JSONResponse:
    try:
        catalog = session_catalog(request)
        group = _group_inputs(catalog, body)
        if group is not None:
            members, survivor, member_references = group
            result = request_workflow(request).merge_group(
                members,
                survivor=survivor,
                choices=body.get("choices") if isinstance(body.get("choices"), dict) else {},
                expected_review_id=str(body.get("review_id") or ""),
                reference_aliases=member_references,
                part_order=_part_order(body),
                history_mode=str(body.get("history_mode") or "persistent"),
                session_id=history_session_id(request),
                on_removed=_removal_recorder(request, catalog),
            )
            return JSONResponse({"ok": True, "reason": "merged", **result})
        left, right, incoming = comparison_inputs(catalog, body)
        result = request_workflow(request).merge(
            left,
            right=right,
            incoming=incoming,
            survivor_side=str(body.get("survivor_side") or "left"),
            choices=body.get("choices") if isinstance(body.get("choices"), dict) else {},
            expected_review_id=str(body.get("review_id") or ""),
            part_order=_part_order(body),
            history_mode=str(body.get("history_mode") or "persistent"),
            session_id=history_session_id(request),
            on_removed=_removal_recorder(request, catalog),
        )
        return JSONResponse({"ok": True, "reason": "merged", **result})
    except (
        ValueError,
        MergeReviewError,
        CurationWorkflowError,
        CurationHistoryError,
        CatalogRepositoryError,
    ) as error:
        return curation_application_error_response(error)


@router.post("/api/curation/auto-resolve")
def auto_resolve_curation_duplicates(
    request: Request,
    body: dict[str, Any] = Depends(authorized_json),
) -> JSONResponse:
    try:
        catalog = session_catalog(request)
        items = load_items(catalog.config.patterns)
        result = request_workflow(request).auto_resolve_duplicates(
            items,
            history_mode=str(body.get("history_mode") or "persistent"),
            session_id=history_session_id(request),
            on_removed=_removal_recorder(request, catalog),
        )
        return JSONResponse({"ok": True, "reason": "auto_resolved", **result})
    except (
        ValueError,
        MergeReviewError,
        CurationWorkflowError,
        CurationHistoryError,
        CatalogRepositoryError,
    ) as error:
        return curation_application_error_response(error)


@router.post("/api/curation/undo")
def undo_curation(
    request: Request,
    body: dict[str, Any] = Depends(authorized_json),
) -> JSONResponse:
    try:
        catalog = session_catalog(request)
        operation = request_workflow(request).undo(
            str(body.get("operation_id") or ""),
            history_mode=str(body.get("history_mode") or "persistent"),
            session_id=history_session_id(request),
            # [X5.4]: the works an undone merge brings back are not removed any more.
            on_restored=partial(
                forget_removed_works, request, require_ready_identity(request), catalog
            ),
        )
        return JSONResponse({"ok": True, "reason": "undone", "operation": operation})
    except (
        ValueError,
        CurationWorkflowError,
        CurationHistoryError,
        CatalogRepositoryError,
    ) as error:
        return curation_application_error_response(error)


@router.post("/api/curation/history/clear")
def clear_curation_history(
    request: Request,
    body: dict[str, Any] = Depends(authorized_json),
) -> JSONResponse:
    try:
        count = request_workflow(request).clear_history(
            str(body.get("history_mode") or "persistent"),
            history_session_id(request),
            confirmed=body.get("confirmed") is True,
        )
        return JSONResponse({"ok": True, "reason": "cleared", "cleared": count})
    except (ValueError, CurationHistoryError) as error:
        return curation_application_error_response(error)


@router.post("/api/curation/link")
def curate_link(
    request: Request,
    body: dict[str, Any] = Depends(authorized_json),
) -> JSONResponse:
    try:
        catalog = session_catalog(request)
        result = request_workflow(request).update_link_decision(
            catalog_pointer(catalog, body),
            str(body.get("status") or ""),
            history_mode=str(body.get("history_mode") or "persistent"),
            session_id=history_session_id(request),
        )
        return JSONResponse({"ok": True, "reason": "updated", **result})
    except (
        ValueError,
        CurationWorkflowError,
        CurationHistoryError,
        CatalogRepositoryError,
    ) as error:
        return curation_application_error_response(error)


@router.post("/api/curation/duplicate")
def curate_duplicate(
    request: Request,
    body: dict[str, Any] = Depends(authorized_json),
) -> JSONResponse:
    try:
        catalog = session_catalog(request)
        group = _group_inputs(catalog, body)
        if group is not None:
            members, _, member_references = group
            result = request_workflow(request).update_duplicate_group_decision(
                members,
                str(body.get("status") or ""),
                relation=str(body.get("relation") or ""),
                member_references=member_references,
                history_mode=str(body.get("history_mode") or "persistent"),
                session_id=history_session_id(request),
            )
        else:
            result = request_workflow(request).update_duplicate_decision(
                catalog_pointer(catalog, body),
                str(body.get("other_reference") or ""),
                str(body.get("status") or ""),
                relation=str(body.get("relation") or ""),
                history_mode=str(body.get("history_mode") or "persistent"),
                session_id=history_session_id(request),
            )
        return JSONResponse({"ok": True, "reason": "updated", **result})
    except (
        ValueError,
        CurationWorkflowError,
        CurationHistoryError,
        CatalogRepositoryError,
    ) as error:
        return curation_application_error_response(error)


def _part_order(body: dict[str, Any]) -> list[str] | None:
    """[X12 C5-bis] `parts`: the member references (or sides) in part order."""
    raw = body.get("parts")
    if raw is None:
        return None
    if not isinstance(raw, list) or not all(isinstance(value, str) for value in raw):
        raise ValueError("parts must be a list of member references")
    return [str(value) for value in raw]


def _group_inputs(catalog: Any, body: dict[str, Any]) -> tuple[list[Any], Any, list[str]] | None:
    raw_members = body.get("members")
    if not isinstance(raw_members, list):
        return None
    if not 2 <= len(raw_members) <= 50:
        raise ValueError("A duplicate group needs between 2 and 50 members")
    members = [catalog_pointer(catalog, member) for member in raw_members]
    member_references = [
        str(member.get("ref") or "") if isinstance(member, dict) else "" for member in raw_members
    ]
    if not all(member_references):
        member_references = []
    raw_survivor = body.get("survivor")
    survivor = (
        catalog_pointer(catalog, raw_survivor) if isinstance(raw_survivor, dict) else members[0]
    )
    return members, survivor, member_references
