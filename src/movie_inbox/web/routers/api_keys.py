"""[X13] Owner-only endpoints to load, replace and delete external API keys.

No response, error or log line carries a key's value: the status only shows
its last four characters. Saving one requires a private channel (HTTPS, or a
direct connection from the same machine) so the value never crosses a network
in clear; reading the status and deleting carry no secret and do not.
"""

from __future__ import annotations

from typing import Any

from fastapi import APIRouter, Depends, Request
from fastapi.responses import JSONResponse

from movie_inbox.application.api_key_service import ApiKeyError, ApiKeyStoreError
from movie_inbox.web.dependencies import (
    authorized_json,
    require_origin,
    require_owner,
    require_token,
)
from movie_inbox.web.responses import error_response
from movie_inbox.web.security import is_private_channel

router = APIRouter()

_ERROR_STATUS = {
    "api_key_unknown": 404,
    "api_key_managed_by_server": 409,
    "api_key_invalid": 400,
}


def _private_channel(request: Request) -> bool:
    return is_private_channel(
        request.url.scheme,
        request.client.host if request.client else "",
        request.headers.keys(),
    )


def _status_payload(request: Request) -> dict[str, Any]:
    return {
        "keys": request.app.state.api_key_service.status(),
        # Lets the panel explain, before the owner types anything, why saving
        # will be refused from this connection.
        "secure_channel": _private_channel(request),
    }


@router.get("/api/admin/api-keys", dependencies=[Depends(require_token)])
def api_keys_status(request: Request) -> JSONResponse:
    require_owner(request)
    return JSONResponse(_status_payload(request))


@router.put("/api/admin/api-keys/{name}")
def save_api_key(
    name: str,
    request: Request,
    body: dict[str, Any] = Depends(authorized_json),
) -> JSONResponse:
    require_owner(request)
    service = request.app.state.api_key_service
    try:
        # Unknown names first, so the secure-channel answer is not an oracle
        # for which keys exist; then the channel, before anything is stored.
        service.key_status(name)
        if not _private_channel(request):
            return error_response("api_key_requires_secure_channel", 403)
        status = service.set(name, body.get("value"))
    except ApiKeyError as error:
        return error_response(error.reason, _ERROR_STATUS.get(error.reason, 400))
    except ApiKeyStoreError:
        return error_response("api_keys_unavailable", 503)
    return JSONResponse({"ok": True, "reason": "api_key_saved", "key": status})


@router.delete("/api/admin/api-keys/{name}", dependencies=[Depends(require_token)])
def delete_api_key(name: str, request: Request) -> JSONResponse:
    require_origin(request)
    require_owner(request)
    try:
        status = request.app.state.api_key_service.delete(name)
    except ApiKeyError as error:
        return error_response(error.reason, _ERROR_STATUS.get(error.reason, 400))
    except ApiKeyStoreError:
        return error_response("api_keys_unavailable", 503)
    return JSONResponse({"ok": True, "reason": "api_key_deleted", "key": status})
