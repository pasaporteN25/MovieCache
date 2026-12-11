"""[S1] The browser half of the device-to-web session handoff.

A phone that already holds a device session asks `POST /api/v1/auth/web-handoff`
for a one-time code, then makes its WebView navigate here with a form POST
carrying that code. What comes back is the ordinary web cookie, with the same
attributes as a password login, registered as a child of the device session:
revoking the phone ends both, signing out of the web ends only the cookie.

Rules this route keeps, and why:

* The code is read **only from the form body**. A code in the query string is
  ignored, so it never becomes a URL that access logs, history or a Referer
  could carry. Nothing here logs the code or its hash.
* Every refusal -- unknown, spent, expired, a revoked phone, a malformed body,
  too many attempts -- ends the same way: a redirect to the login page, with no
  cookie. The shell falls back to the manual login it already had, and the
  answer says nothing about whether a code ever existed.
* It cannot carry the page token (`X-Movie-Inbox-Token`) the JSON forms use: a
  WebView `postUrl` cannot set headers, and the page is not loaded yet. The
  cross-site defence is therefore Fetch Metadata plus Origin: a request another
  site triggers says so in `Sec-Fetch-Site`, or names its origin. That stops a
  page elsewhere from signing a visitor into the attacker's own account with a
  code of the attacker's phone (login CSRF).
"""

from __future__ import annotations

from urllib.parse import parse_qs

from fastapi import APIRouter, Request
from fastapi.responses import RedirectResponse, Response

from movie_inbox.application.identity_repository import IdentityRepositoryError
from movie_inbox.web.dependencies import AUTH_SESSION_COOKIE, set_auth_cookie
from movie_inbox.web.responses import error_response
from movie_inbox.web.security import viewer_allowed_origins

router = APIRouter()

# A code is 43 characters; the cap only has to bound what is read.
MAX_HANDOFF_BODY_BYTES = 2048
FORM_CONTENT_TYPE = "application/x-www-form-urlencoded"


@router.post("/auth/device-handoff")
async def redeem_device_handoff(request: Request) -> Response:
    if not _same_origin_navigation(request):
        return error_response("invalid_origin", 403)

    client_host = request.client.host if request.client else "unknown"
    limiter = request.app.state.device_login_limiter
    limiter_key = f"handoff:{client_host}"
    if limiter.retry_after(limiter_key):
        return _back_to_login()

    code = await _form_code(request)
    auth_service = request.app.state.auth_service
    try:
        redeemed = auth_service.redeem_web_handoff(code) if code else None
    except IdentityRepositoryError:
        return error_response("identity_store_unavailable", 503)
    if redeemed is None:
        limiter.record_failure(limiter_key)
        return _back_to_login()
    limiter.clear(limiter_key)
    token, _identity = redeemed

    # The WebView may still hold a cookie from a manual login. It is replaced,
    # so end that session too instead of leaving it alive and unreachable.
    previous = str(request.cookies.get(AUTH_SESSION_COOKIE) or "")
    if previous:
        try:
            auth_service.logout(previous)
        except IdentityRepositoryError:
            pass

    response = RedirectResponse("/", status_code=303)
    set_auth_cookie(response, token, request.app.state.viewer_config)
    return response


def _same_origin_navigation(request: Request) -> bool:
    """Refuse a POST another site triggered; accept the shell's own navigation.

    `Sec-Fetch-Site: none` is what a navigation the app itself starts
    (`WebView.postUrl`) carries, and browsers may label it `Origin: null`. A
    sandboxed frame elsewhere also says `Origin: null`, but it cannot claim
    `Sec-Fetch-Site: none`, which scripts cannot set.
    """

    site = str(request.headers.get("Sec-Fetch-Site") or "").strip().casefold()
    if site and site not in {"none", "same-origin"}:
        return False
    origin = str(request.headers.get("Origin") or "").strip().casefold()
    if origin == "null":
        return site == "none"
    if origin:
        config = request.app.state.viewer_config
        return origin in viewer_allowed_origins(config.port, config.public_origin)
    return True


async def _form_code(request: Request) -> str:
    content_type = (
        str(request.headers.get("Content-Type") or "").split(";", 1)[0].strip().casefold()
    )
    if content_type != FORM_CONTENT_TYPE:
        return ""
    chunks: list[bytes] = []
    total = 0
    async for chunk in request.stream():
        total += len(chunk)
        if total > MAX_HANDOFF_BODY_BYTES:
            return ""
        chunks.append(chunk)
    try:
        fields = parse_qs(b"".join(chunks).decode("ascii"), max_num_fields=4)
    except (UnicodeDecodeError, ValueError):
        return ""
    values = fields.get("code") or []
    if len(values) != 1:
        return ""
    return values[0].strip()


def _back_to_login() -> RedirectResponse:
    return RedirectResponse("/login", status_code=303)
