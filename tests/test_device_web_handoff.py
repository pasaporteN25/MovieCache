"""[S1] One login per phone: a device session hands itself off to the web.

The Android shell holds a device session (bearer token) and shows the web in a
WebView, which needs the cookie. These tests pin what makes the handoff safe:
the code is single-use, short-lived, kept only as a hash and never in a URL or
a log; the cookie it buys dies with the phone; and signing out of the web does
not sign the phone out.
"""

from __future__ import annotations

import json
import logging
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from typing import Any
from unittest.mock import patch

from fastapi.testclient import TestClient

from movie_inbox.application.auth_service import (
    WEB_HANDOFF_MAX_TTL_SECONDS,
    AuthService,
    session_token_hash,
)
from movie_inbox.domain.catalog import normalize_item
from movie_inbox.infrastructure.identity_repository import (
    INSTANCE_SCHEMA_VERSION,
    SqliteIdentityRepository,
)
from movie_inbox.infrastructure.json_repository import JsonCatalogRepository
from movie_inbox.web.app import create_app
from movie_inbox.web.config import ViewerConfig
from movie_inbox.web.dependencies import AUTH_SESSION_COOKIE

_ORIGIN = "https://peliculas.example.com"
_PASSWORD = "a-long-local-password"


class _Clock:
    def __init__(self, now: float = 1_800_000_000.0) -> None:
        self.now = now

    def __call__(self) -> float:
        return self.now


def _owner_catalog(root: Path) -> Path:
    catalog = root / "catalog.json"
    JsonCatalogRepository(catalog, normalize_item).write(
        [normalize_item({"id": "heat", "title": "Heat", "year": "1995", "kind": "pelicula"})]
    )
    return catalog


class WebHandoffServiceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        root = Path(self.temporary.name)
        catalog = _owner_catalog(root)
        self.path = root / "instance.db"
        self.repository = SqliteIdentityRepository(self.path)
        self.clock = _Clock()
        self.service = AuthService(self.repository, clock=self.clock)
        self.service.bootstrap_owner(
            "lucas",
            _PASSWORD,
            catalog_name="Catalogo de Lucas",
            source_paths=[str(catalog)],
            write_path=str(catalog),
        )
        self.device = self.service.login_device("lucas", _PASSWORD, "Pixel de Lucas")

    def _device_id(self) -> str:
        (record,) = self.service.list_device_sessions(self.device.identity)
        return record.id

    def _handed_off_token(self) -> str:
        handoff = self.service.create_web_handoff(self.device.access_token)
        assert handoff is not None
        redeemed = self.service.redeem_web_handoff(handoff.code)
        assert redeemed is not None
        return redeemed[0]

    def test_a_code_opens_a_web_session_for_the_same_account(self) -> None:
        handoff = self.service.create_web_handoff(self.device.access_token)
        assert handoff is not None
        self.assertEqual(handoff.expires_in, WEB_HANDOFF_MAX_TTL_SECONDS)
        self.assertEqual(handoff.expires_at, int(self.clock.now) + WEB_HANDOFF_MAX_TTL_SECONDS)
        self.assertGreaterEqual(len(handoff.code), 43, "256 random bits, urlsafe")

        redeemed = self.service.redeem_web_handoff(handoff.code)

        assert redeemed is not None
        token, identity = redeemed
        self.assertEqual(identity.user.username, "lucas")
        web = self.service.authenticate(token)
        assert web is not None
        self.assertEqual(web.user.id, self.device.identity.user.id)

    def test_only_hashes_reach_the_database(self) -> None:
        handoff = self.service.create_web_handoff(self.device.access_token)
        assert handoff is not None
        raw = self.path.read_bytes()
        self.assertNotIn(handoff.code.encode(), raw)
        with closing(sqlite3.connect(self.path)) as connection:
            (stored,) = connection.execute("SELECT code_hash FROM device_web_handoffs").fetchone()
        self.assertEqual(stored, session_token_hash(handoff.code))

    def test_a_code_is_spent_by_its_first_use(self) -> None:
        handoff = self.service.create_web_handoff(self.device.access_token)
        assert handoff is not None
        self.assertIsNotNone(self.service.redeem_web_handoff(handoff.code))
        self.assertIsNone(self.service.redeem_web_handoff(handoff.code))

    def test_a_code_dies_after_its_minute(self) -> None:
        handoff = self.service.create_web_handoff(self.device.access_token)
        assert handoff is not None
        self.clock.now += WEB_HANDOFF_MAX_TTL_SECONDS
        self.assertIsNone(self.service.redeem_web_handoff(handoff.code))

    def test_the_lifetime_cannot_be_configured_past_a_minute(self) -> None:
        service = AuthService(self.repository, clock=self.clock, web_handoff_ttl_seconds=3600)
        self.assertEqual(service.web_handoff_ttl_seconds, WEB_HANDOFF_MAX_TTL_SECONDS)

    def test_a_new_code_retires_the_previous_unspent_one(self) -> None:
        first = self.service.create_web_handoff(self.device.access_token)
        second = self.service.create_web_handoff(self.device.access_token)
        assert first is not None and second is not None
        self.assertIsNone(self.service.redeem_web_handoff(first.code))
        self.assertIsNotNone(self.service.redeem_web_handoff(second.code))

    def test_unknown_and_oversized_codes_are_refused_alike(self) -> None:
        for code in ("", "no-such-code", "x" * 600):
            with self.subTest(code=code[:12]):
                self.assertIsNone(self.service.redeem_web_handoff(code))

    def test_an_invalid_or_refreshed_away_access_token_cannot_mint(self) -> None:
        self.assertIsNone(self.service.create_web_handoff("not-a-token"))
        self.assertIsNone(self.service.create_web_handoff(""))
        refreshed = self.service.refresh_device_session(self.device.refresh_token)
        assert refreshed is not None
        self.assertIsNone(self.service.create_web_handoff(self.device.access_token))
        self.assertIsNotNone(self.service.create_web_handoff(refreshed.access_token))

    def test_revoking_the_phone_ends_its_web_session_and_its_unspent_code(self) -> None:
        token = self._handed_off_token()
        pending = self.service.create_web_handoff(self.device.access_token)
        assert pending is not None

        self.assertTrue(self.service.revoke_device_session(self.device.identity, self._device_id()))

        self.assertIsNone(self.service.authenticate(token))
        self.assertIsNone(self.service.redeem_web_handoff(pending.code))
        with closing(sqlite3.connect(self.path)) as connection:
            self.assertEqual(
                connection.execute("SELECT COUNT(*) FROM device_web_handoffs").fetchone(), (0,)
            )

    def test_the_phone_signing_itself_out_ends_its_web_session(self) -> None:
        token = self._handed_off_token()
        self.service.logout_device(self.device.access_token)
        self.assertIsNone(self.service.authenticate(token))

    def test_a_password_change_ends_the_handed_off_session(self) -> None:
        token = self._handed_off_token()
        web = self.service.authenticate(token)
        assert web is not None
        self.service.change_password(web, _PASSWORD, "another-long-password")
        self.assertIsNone(self.service.authenticate(token))

    def test_the_web_session_does_not_outlive_its_phone_session(self) -> None:
        token = self._handed_off_token()
        # The phone stops renewing; its refresh token expires before the 14-day
        # web session would. Nothing has swept the phone's row yet.
        self.clock.now = self.device.refresh_expires_at
        self.assertIsNone(self.service.authenticate(token))

    def test_signing_out_of_the_web_leaves_the_phone_signed_in(self) -> None:
        token = self._handed_off_token()
        self.service.logout(token)
        self.assertIsNone(self.service.authenticate(token))
        self.assertIsNotNone(self.service.authenticate_device(self.device.access_token))

    def test_other_web_sessions_of_the_account_are_not_children(self) -> None:
        manual, _ = self.service.login("lucas", _PASSWORD)
        self._handed_off_token()
        self.service.revoke_device_session(self.device.identity, self._device_id())
        self.assertIsNotNone(self.service.authenticate(manual))

    def test_an_account_told_to_change_its_password_cannot_mint(self) -> None:
        user = self.device.identity.user
        with closing(sqlite3.connect(self.path)) as connection:
            connection.execute("UPDATE users SET must_change_password = 1 WHERE id = ?", (user.id,))
            connection.commit()
        self.assertIsNone(self.service.create_web_handoff(self.device.access_token))


class WebHandoffMigrationTests(unittest.TestCase):
    def test_v25_instance_gains_the_handoff_and_keeps_its_sessions(self) -> None:
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            catalog = _owner_catalog(root)
            path = root / "instance.db"
            with patch(
                "movie_inbox.infrastructure.identity_repository.INSTANCE_SCHEMA_VERSION", 25
            ):
                old = AuthService(SqliteIdentityRepository(path))
                old.bootstrap_owner(
                    "lucas",
                    _PASSWORD,
                    catalog_name="Catalogo de Lucas",
                    source_paths=[str(catalog)],
                    write_path=str(catalog),
                )
                web_token, _ = old.login("lucas", _PASSWORD)
                device = old.login_device("lucas", _PASSWORD, "Pixel")
            with closing(sqlite3.connect(path)) as connection:
                tables = {
                    row[0]
                    for row in connection.execute(
                        "SELECT name FROM sqlite_master WHERE type='table'"
                    )
                }
            self.assertNotIn("device_web_handoffs", tables)

            service = AuthService(SqliteIdentityRepository(path))
            self.assertIsNotNone(service.authenticate(web_token))
            self.assertIsNotNone(service.authenticate_device(device.access_token))
            with closing(sqlite3.connect(path)) as connection:
                (version,) = connection.execute(
                    "SELECT MAX(version) FROM instance_migrations"
                ).fetchone()
                (parent,) = connection.execute(
                    "SELECT device_session_id FROM sessions WHERE token_hash = ?",
                    (session_token_hash(web_token),),
                ).fetchone()
                (violations,) = connection.execute(
                    "SELECT COUNT(*) FROM pragma_foreign_key_check"
                ).fetchone()
            self.assertEqual(version, INSTANCE_SCHEMA_VERSION)
            self.assertGreaterEqual(INSTANCE_SCHEMA_VERSION, 26)
            self.assertIsNone(parent, "a password login is nobody's child")
            self.assertEqual(violations, 0)

            # The migrated instance hands off, and the cascade works on it.
            handoff = service.create_web_handoff(device.access_token)
            assert handoff is not None
            redeemed = service.redeem_web_handoff(handoff.code)
            assert redeemed is not None
            service.logout_device(device.access_token)
            self.assertIsNone(service.authenticate(redeemed[0]))
            self.assertIsNotNone(service.authenticate(web_token))


class _Capture(logging.Handler):
    def __init__(self) -> None:
        super().__init__(level=logging.DEBUG)
        self.lines: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.lines.append(f"{record.name} {record.getMessage()} {record.args!r}")


class WebHandoffHttpTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        root = Path(self.temporary.name)
        catalog = _owner_catalog(root)
        self.instance_path = root / "instance.db"
        AuthService(SqliteIdentityRepository(self.instance_path)).bootstrap_owner(
            "lucas",
            _PASSWORD,
            catalog_name="Catalogo de Lucas",
            source_paths=[str(catalog)],
            write_path=str(catalog),
        )
        media = root / "media"
        media.mkdir()
        self.config = ViewerConfig(
            patterns=[str(catalog)],
            title="Movie Inbox Test",
            write_json=str(catalog),
            image_cache=False,
            image_cache_dir=str(root / "images"),
            image_cache_max_bytes=1024,
            port=8765,
            api_token="test-token",
            instance_db=str(self.instance_path),
            member_catalog_dir=str(root / "member-catalogs"),
            library_allowed_roots=(str(media),),
            library_scheduler_poll_seconds=3600,
            public_origin=_ORIGIN,
        )
        self.app = create_app(self.config)
        # Served on the HTTPS origin, so the cookie is Secure like in production.
        self.context = TestClient(self.app, base_url=_ORIGIN, follow_redirects=False)
        self.client = self.context.__enter__()
        self.addCleanup(self.context.__exit__, None, None, None)

    # -- helpers -----------------------------------------------------------

    def _web_headers(self) -> dict[str, str]:
        return {
            "X-Movie-Inbox-Token": self.config.api_token,
            "Origin": _ORIGIN,
            "Content-Type": "application/json",
        }

    def _device(self) -> dict[str, Any]:
        response = self.client.post(
            "/api/v1/auth/login",
            content=json.dumps(
                {"username": "lucas", "password": _PASSWORD, "device_name": "Pixel de Lucas"}
            ),
            headers={"Content-Type": "application/json"},
        )
        self.assertEqual(response.status_code, 201, response.content)
        session: dict[str, Any] = response.json()
        return session

    def _mint(self, device: dict[str, Any]) -> str:
        response = self.client.post(
            "/api/v1/auth/web-handoff",
            headers={"Authorization": f"Bearer {device['access_token']}"},
        )
        self.assertEqual(response.status_code, 201, response.content)
        body = response.json()
        self.assertEqual(set(body), {"code", "expires_at", "expires_in"})
        self.assertEqual(body["expires_in"], WEB_HANDOFF_MAX_TTL_SECONDS)
        self.assertTrue(body["expires_at"].endswith("Z"))
        code: str = body["code"]
        return code

    def _redeem(self, code: str, **headers: str) -> Any:
        sent = {"Content-Type": "application/x-www-form-urlencoded", "Sec-Fetch-Site": "none"}
        sent.update({name.replace("_", "-"): value for name, value in headers.items()})
        return self.client.post(
            "/auth/device-handoff", content=f"code={code}".encode(), headers=sent
        )

    def _session_status(self) -> int:
        status: int = self.client.get("/api/session", headers=self._web_headers()).status_code
        return status

    def _set_cookie(self, token: str) -> None:
        self.client.cookies.clear()
        self.client.cookies.set(AUTH_SESSION_COOKIE, token, domain="peliculas.example.com")

    # -- the happy path ----------------------------------------------------

    def test_a_phone_signs_its_webview_in_without_a_password(self) -> None:
        device = self._device()
        code = self._mint(device)

        response = self._redeem(code)

        self.assertEqual(response.status_code, 303, response.content)
        self.assertEqual(response.headers["location"], "/")
        cookie = response.headers["set-cookie"]
        self.assertTrue(cookie.startswith(f"{AUTH_SESSION_COOKIE}="))
        lowered = cookie.casefold()
        for attribute in ("httponly", "samesite=strict", "secure", "path=/", "max-age="):
            self.assertIn(attribute, lowered)
        self.assertNotIn(code, cookie)
        self.assertEqual(response.headers["cache-control"], "no-store")
        self.assertEqual(response.headers["referrer-policy"], "no-referrer")
        session = self.client.get("/api/session", headers=self._web_headers())
        self.assertEqual(session.status_code, 200, session.content)
        self.assertEqual(session.json()["user"]["username"], "lucas")
        self.assertEqual(self.client.get("/").status_code, 200)

    def test_the_webview_may_announce_itself_as_null_origin(self) -> None:
        code = self._mint(self._device())
        response = self._redeem(code, Origin="null")
        self.assertEqual(response.status_code, 303)
        self.assertEqual(response.headers["location"], "/")

    def test_a_same_origin_form_is_accepted(self) -> None:
        code = self._mint(self._device())
        response = self._redeem(code, Origin=_ORIGIN, Sec_Fetch_Site="same-origin")
        self.assertEqual(response.headers["location"], "/")

    def test_a_previous_cookie_in_the_webview_is_ended_not_orphaned(self) -> None:
        login = self.client.post(
            "/auth/login",
            content=json.dumps({"username": "lucas", "password": _PASSWORD}),
            headers=self._web_headers(),
        )
        self.assertEqual(login.status_code, 200, login.content)
        manual = str(self.client.cookies.get(AUTH_SESSION_COOKIE))
        code = self._mint(self._device())

        self.assertEqual(self._redeem(code).headers["location"], "/")

        self._set_cookie(manual)
        self.assertEqual(self._session_status(), 401)

    # -- refusals ----------------------------------------------------------

    def test_a_spent_code_sends_the_webview_to_the_login_page(self) -> None:
        code = self._mint(self._device())
        self.assertEqual(self._redeem(code).headers["location"], "/")
        self.client.cookies.clear()

        second = self._redeem(code)

        self.assertEqual(second.status_code, 303)
        self.assertEqual(second.headers["location"], "/login")
        self.assertNotIn("set-cookie", second.headers)

    def test_an_expired_code_sends_the_webview_to_the_login_page(self) -> None:
        code = self._mint(self._device())
        auth_service = self.app.state.auth_service
        real_clock = auth_service.clock
        auth_service.clock = lambda: real_clock() + WEB_HANDOFF_MAX_TTL_SECONDS + 1

        response = self._redeem(code)

        self.assertEqual(response.headers["location"], "/login")
        self.assertNotIn("set-cookie", response.headers)

    def test_a_code_of_a_revoked_phone_opens_nothing(self) -> None:
        device = self._device()
        code = self._mint(device)
        self.client.delete(
            "/api/v1/auth/session", headers={"Authorization": f"Bearer {device['access_token']}"}
        )
        self.assertEqual(self._redeem(code).headers["location"], "/login")

    def test_a_code_in_the_query_string_is_ignored(self) -> None:
        code = self._mint(self._device())
        response = self.client.post(
            f"/auth/device-handoff?code={code}",
            content=b"",
            headers={
                "Content-Type": "application/x-www-form-urlencoded",
                "Sec-Fetch-Site": "none",
            },
        )
        self.assertEqual(response.headers["location"], "/login")
        # Still unspent: only the body counts, and the proper request works.
        self.assertEqual(self._redeem(code).headers["location"], "/")

    def test_a_json_body_is_not_a_form(self) -> None:
        code = self._mint(self._device())
        response = self.client.post(
            "/auth/device-handoff",
            content=json.dumps({"code": code}),
            headers={"Content-Type": "application/json", "Sec-Fetch-Site": "none"},
        )
        self.assertEqual(response.headers["location"], "/login")

    def test_another_site_cannot_sign_a_visitor_into_its_account(self) -> None:
        code = self._mint(self._device())
        for headers in (
            {"Sec_Fetch_Site": "cross-site"},
            {"Sec_Fetch_Site": "same-site"},
            {"Sec_Fetch_Site": "", "Origin": "https://elsewhere.example"},
            # A sandboxed frame says null too, but cannot claim a navigation of
            # the app's own.
            {"Sec_Fetch_Site": "", "Origin": "null"},
            {"Sec_Fetch_Site": "cross-site", "Origin": "null"},
        ):
            with self.subTest(headers=headers):
                response = self._redeem(code, **headers)
                self.assertEqual(response.status_code, 403, response.content)
                self.assertEqual(response.json()["reason"], "invalid_origin")
                self.assertNotIn("set-cookie", response.headers)
        # None of those spent it.
        self.assertEqual(self._redeem(code).headers["location"], "/")

    def test_guessing_is_rate_limited_like_login(self) -> None:
        code = self._mint(self._device())
        for _ in range(5):
            self.assertEqual(self._redeem("guess").headers["location"], "/login")

        limited = self._redeem(code)

        self.assertEqual(limited.headers["location"], "/login")
        self.assertNotIn("set-cookie", limited.headers)

    def test_minting_needs_a_device_session(self) -> None:
        anonymous = self.client.post("/api/v1/auth/web-handoff")
        self.assertEqual(anonymous.status_code, 401)
        self.assertEqual(anonymous.json()["error"]["code"], "device_authentication_required")
        # A browser cookie is not a device session.
        login = self.client.post(
            "/auth/login",
            content=json.dumps({"username": "lucas", "password": _PASSWORD}),
            headers=self._web_headers(),
        )
        self.assertEqual(login.status_code, 200)
        self.assertEqual(self.client.post("/api/v1/auth/web-handoff").status_code, 401)
        invalid = self.client.post(
            "/api/v1/auth/web-handoff", headers={"Authorization": "Bearer nope"}
        )
        self.assertEqual(invalid.status_code, 401)
        self.assertEqual(invalid.json()["error"]["code"], "device_session_invalid")

    def test_minting_is_never_a_get(self) -> None:
        device = self._device()
        response = self.client.get(
            "/api/v1/auth/web-handoff",
            headers={"Authorization": f"Bearer {device['access_token']}"},
        )
        self.assertEqual(response.status_code, 405)

    # -- the session tree --------------------------------------------------

    def test_revoking_the_phone_from_my_devices_signs_its_webview_out(self) -> None:
        device = self._device()
        self._redeem(self._mint(device))
        handed_off = str(self.client.cookies.get(AUTH_SESSION_COOKIE))
        # The account revokes the phone from a browser on the computer.
        self.client.cookies.clear()
        login = self.client.post(
            "/auth/login",
            content=json.dumps({"username": "lucas", "password": _PASSWORD}),
            headers=self._web_headers(),
        )
        self.assertEqual(login.status_code, 200)
        (phone,) = self.client.get("/api/device-sessions", headers=self._web_headers()).json()[
            "devices"
        ]
        revoked = self.client.delete(
            f"/api/device-sessions/{phone['id']}", headers=self._web_headers()
        )
        self.assertEqual(revoked.status_code, 200, revoked.content)
        # The computer stays signed in; the phone's WebView does not.
        self.assertEqual(self._session_status(), 200)
        self._set_cookie(handed_off)
        self.assertEqual(self._session_status(), 401)
        self.assertEqual(self.client.get("/").headers["location"], "/login")
        bearer = {"Authorization": f"Bearer {device['access_token']}"}
        self.assertEqual(self.client.get("/api/v1/me", headers=bearer).status_code, 401)

    def test_signing_out_of_the_web_keeps_the_phone_signed_in(self) -> None:
        device = self._device()
        self._redeem(self._mint(device))

        logout = self.client.post("/auth/logout", content="{}", headers=self._web_headers())

        self.assertEqual(logout.status_code, 200, logout.content)
        self.assertEqual(self._session_status(), 401)
        bearer = {"Authorization": f"Bearer {device['access_token']}"}
        self.assertEqual(self.client.get("/api/v1/me", headers=bearer).status_code, 200)
        # And the phone can hand off again.
        self.assertEqual(self._redeem(self._mint(device)).headers["location"], "/")

    # -- never written down ------------------------------------------------

    def test_the_code_is_not_logged_nor_put_in_a_url(self) -> None:
        capture = _Capture()
        root = logging.getLogger()
        previous_level = root.level
        root.addHandler(capture)
        root.setLevel(logging.DEBUG)
        try:
            device = self._device()
            code = self._mint(device)
            redeemed = self._redeem(code)
            replayed = self._redeem(code)
        finally:
            root.removeHandler(capture)
            root.setLevel(previous_level)

        for line in capture.lines:
            self.assertNotIn(code, line)
            self.assertNotIn(session_token_hash(code), line)
        for response in (redeemed, replayed):
            self.assertNotIn(code, response.headers.get("location", ""))
            self.assertNotIn(code, response.text)
        self.assertNotIn(code.encode(), self.instance_path.read_bytes())


if __name__ == "__main__":
    unittest.main()
