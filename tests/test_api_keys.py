"""[X13]: external API keys loaded from the admin panel.

Three halves, each checked where it would actually break:

- the file store: mode 0600 from creation, atomic replacement, never inside
  `instance.db` and never in a `movie-inbox backup` archive;
- the endpoints: owner only, refused over plain HTTP from another machine,
  never handing the value back, and never replacing a key the server manages;
- the hot reload: the source clients pick the new key up without a restart.
"""

from __future__ import annotations

import io
import json
import logging
import os
import stat
import tarfile
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from unittest.mock import patch

from fastapi.testclient import TestClient
from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware

from movie_inbox.application.api_key_service import (
    ApiKeyError,
    ApiKeyService,
    ApiKeyStoreError,
)
from movie_inbox.application.auth_service import AuthService
from movie_inbox.cli.backup import create_backup, verify_backup
from movie_inbox.domain.catalog import normalize_item
from movie_inbox.infrastructure import external_catalog as gateway
from movie_inbox.infrastructure.api_key_store import (
    API_KEYS_FILENAME,
    FileApiKeyStore,
    api_keys_path,
    is_api_key_file,
)
from movie_inbox.infrastructure.external_catalog import configure_external_catalog
from movie_inbox.infrastructure.identity_repository import SqliteIdentityRepository
from movie_inbox.infrastructure.json_repository import JsonCatalogRepository
from movie_inbox.web.app import create_app
from movie_inbox.web.config import ExternalSourceCredentials, ViewerConfig
from movie_inbox.web.security import is_private_channel

TOKEN = "eyJhbGciOiJIUzI1NiJ9.panel-token-value.abcdXYZa1b2"
OTHER_TOKEN = "eyJhbGciOiJIUzI1NiJ9.another-token-value.zz9q"
SERVER_TOKEN = "eyJhbGciOiJIUzI1NiJ9.server-token-value.srv7"
POSIX = os.name == "posix"


class FileApiKeyStoreTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.path = self.root / API_KEYS_FILENAME
        self.store = FileApiKeyStore(self.path)

    def test_missing_file_reads_as_no_keys(self) -> None:
        self.assertEqual(self.store.read(), {})

    def test_round_trip_keeps_the_value(self) -> None:
        self.store.write({"tmdb": TOKEN})
        self.assertEqual(self.store.read(), {"tmdb": TOKEN})

    @unittest.skipUnless(POSIX, "file modes are POSIX")
    def test_file_is_0600_from_creation_even_under_a_permissive_umask(self) -> None:
        created_modes: list[int] = []
        real_open = os.open

        def recording_open(path: Any, flags: int, mode: int = 0o777, *args: Any) -> int:
            if flags & os.O_CREAT:
                created_modes.append(mode)
            return real_open(path, flags, mode, *args)

        previous = os.umask(0)
        try:
            with (
                patch("movie_inbox.infrastructure.api_key_store.os.open", recording_open),
                patch("movie_inbox.infrastructure.api_key_store.os.chmod") as chmod,
            ):
                self.store.write({"tmdb": TOKEN})
        finally:
            os.umask(previous)
        # Created with 0600 by the open itself: no window with wider permissions
        # and no chmod afterwards.
        self.assertEqual(created_modes, [0o600])
        chmod.assert_not_called()
        self.assertEqual(stat.S_IMODE(self.path.stat().st_mode), 0o600)

    @unittest.skipUnless(POSIX, "file modes are POSIX")
    def test_replacing_keeps_0600(self) -> None:
        self.store.write({"tmdb": TOKEN})
        self.store.write({"tmdb": OTHER_TOKEN})
        self.assertEqual(stat.S_IMODE(self.path.stat().st_mode), 0o600)
        self.assertEqual(self.store.read(), {"tmdb": OTHER_TOKEN})

    def test_a_failed_write_leaves_the_previous_file_and_no_temporary(self) -> None:
        self.store.write({"tmdb": TOKEN})
        with (
            patch(
                "movie_inbox.infrastructure.api_key_store.os.replace",
                side_effect=OSError("disk full"),
            ),
            self.assertRaises(ApiKeyStoreError),
        ):
            self.store.write({"tmdb": OTHER_TOKEN})
        self.assertEqual(self.store.read(), {"tmdb": TOKEN})
        self.assertEqual([path.name for path in self.root.iterdir()], [API_KEYS_FILENAME])

    def test_writes_go_through_a_temporary_file_and_a_rename(self) -> None:
        replaced: list[tuple[str, str]] = []
        real_replace = os.replace

        def recording_replace(source: Any, target: Any) -> None:
            replaced.append((Path(source).name, Path(target).name))
            real_replace(source, target)

        with patch("movie_inbox.infrastructure.api_key_store.os.replace", recording_replace):
            self.store.write({"tmdb": TOKEN})
        self.assertEqual(len(replaced), 1)
        temporary, target = replaced[0]
        self.assertEqual(target, API_KEYS_FILENAME)
        self.assertTrue(is_api_key_file(temporary))
        self.assertNotEqual(temporary, API_KEYS_FILENAME)

    def test_removing_the_last_key_removes_the_file(self) -> None:
        self.store.write({"tmdb": TOKEN})
        self.store.write({})
        self.assertFalse(self.path.exists())

    def test_a_corrupt_file_is_an_error_without_its_content(self) -> None:
        self.path.write_text('{"keys": {"tmdb": "' + TOKEN, encoding="utf-8")
        with self.assertRaises(ApiKeyStoreError) as caught:
            self.store.read()
        self.assertNotIn(TOKEN, str(caught.exception))
        self.assertIsNone(caught.exception.__cause__)

    def test_the_file_lives_next_to_instance_db(self) -> None:
        self.assertEqual(
            api_keys_path(self.root / "instance.db"), (self.root / API_KEYS_FILENAME).resolve()
        )


class ApiKeyServiceTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.store = FileApiKeyStore(Path(self.temporary.name) / API_KEYS_FILENAME)

    def test_status_shows_only_the_last_four_characters(self) -> None:
        service = ApiKeyService(self.store)
        status = service.set("tmdb", f"  {TOKEN}\n")
        self.assertEqual(status["hint"], "…a1b2")
        self.assertEqual(status["origin"], "stored")
        self.assertNotIn(TOKEN, json.dumps(service.status()))
        # Surrounding whitespace from a paste is dropped before storing.
        self.assertEqual(self.store.read(), {"tmdb": TOKEN})

    def test_invalid_values_are_refused(self) -> None:
        service = ApiKeyService(self.store)
        for value in ("", "short", "with inner space 0123456789", None, 123, "ñ" * 20):
            with self.subTest(value=value), self.assertRaises(ApiKeyError) as caught:
                service.set("tmdb", value)
            self.assertEqual(caught.exception.reason, "api_key_invalid")
        self.assertEqual(self.store.read(), {})

    def test_server_keys_win_and_cannot_be_replaced_or_deleted(self) -> None:
        self.store.write({"tmdb": TOKEN})
        service = ApiKeyService(self.store, server_keys={"tmdb": SERVER_TOKEN})
        self.assertEqual(service.effective("tmdb"), SERVER_TOKEN)
        self.assertTrue(service.key_status("tmdb")["managed_by_server"])
        for action in (lambda: service.set("tmdb", OTHER_TOKEN), lambda: service.delete("tmdb")):
            with self.assertRaises(ApiKeyError) as caught:
                action()
            self.assertEqual(caught.exception.reason, "api_key_managed_by_server")
        self.assertEqual(self.store.read(), {"tmdb": TOKEN})

    def test_unknown_key_names_are_refused(self) -> None:
        with self.assertRaises(ApiKeyError) as caught:
            ApiKeyService(self.store).set("openai", TOKEN)
        self.assertEqual(caught.exception.reason, "api_key_unknown")

    def test_listeners_receive_the_effective_value_on_every_change(self) -> None:
        service = ApiKeyService(self.store)
        seen: list[tuple[str, str]] = []
        service.subscribe(lambda name, value: seen.append((name, value)))
        service.set("tmdb", TOKEN)
        service.delete("tmdb")
        service.delete("tmdb")  # nothing stored: no change, no notification
        self.assertEqual(seen, [("tmdb", TOKEN), ("tmdb", "")])

    def test_an_unreadable_file_does_not_stop_the_instance(self) -> None:
        self.store.path.write_text("not json", encoding="utf-8")
        service = ApiKeyService(self.store)
        self.assertTrue(service.load_failed)
        self.assertFalse(service.key_status("tmdb")["configured"])


class PrivateChannelTests(unittest.TestCase):
    def test_rules(self) -> None:
        cases = [
            ("https", "192.168.1.20", [], True),
            ("http", "127.0.0.1", [], True),
            ("http", "::1", [], True),
            ("http", "192.168.1.20", [], False),
            ("http", "testclient", [], False),
            ("http", "", [], False),
            # A loopback peer relaying someone else is a proxy, trusted or not.
            ("http", "127.0.0.1", ["X-Forwarded-For"], False),
            ("http", "127.0.0.1", ["forwarded"], False),
            ("http", "127.0.0.1", ["X-Real-IP"], False),
        ]
        for scheme, host, headers, expected in cases:
            with self.subTest(scheme=scheme, host=host, headers=headers):
                self.assertEqual(is_private_channel(scheme, host, headers), expected)


class BackupExclusionTests(unittest.TestCase):
    def test_backup_never_carries_the_key_file(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            source = root / "data"
            source.mkdir()
            (source / "instance.db").write_bytes(b"instance-state")
            (source / "movie-inbox.db").write_bytes(b"catalog-state")
            FileApiKeyStore(api_keys_path(source / "instance.db")).write({"tmdb": TOKEN})
            # A leftover temporary from an interrupted write is skipped too.
            (source / f".{API_KEYS_FILENAME}.deadbeef.tmp").write_text(TOKEN, encoding="utf-8")

            result = create_backup(
                source, root / "backups", now=datetime(2026, 12, 10, 3, 0, tzinfo=UTC)
            )

            verify_backup(result.archive)
            with tarfile.open(result.archive, "r:gz") as bundle:
                names = bundle.getnames()
                contents = b"".join(
                    stream.read()
                    for member in bundle
                    if member.isfile() and (stream := bundle.extractfile(member)) is not None
                )
            self.assertFalse(any(API_KEYS_FILENAME in name for name in names), names)
            self.assertNotIn(TOKEN.encode(), contents)
            self.assertNotIn(TOKEN.encode(), result.archive.read_bytes())


class _CapturedLogs(logging.Handler):
    def __init__(self) -> None:
        super().__init__(level=logging.DEBUG)
        self.lines: list[str] = []

    def emit(self, record: logging.LogRecord) -> None:
        self.lines.append(self.format(record))


class ApiKeyEndpointTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.addCleanup(configure_external_catalog, "")
        self.root = Path(self.temporary.name)
        self.catalog_path = self.root / "catalog.json"
        JsonCatalogRepository(self.catalog_path, normalize_item).write(
            [normalize_item({"id": "heat", "title": "Heat", "year": "1995", "kind": "pelicula"})]
        )
        self.instance_path = self.root / "instance.db"
        self.password = "a-long-local-password"
        AuthService(SqliteIdentityRepository(self.instance_path)).bootstrap_owner(
            "lucas",
            self.password,
            catalog_name="Catalogo de Lucas",
            source_paths=[str(self.catalog_path)],
            write_path=str(self.catalog_path),
        )
        self.key_file = self.root / API_KEYS_FILENAME

    def _config(self, **overrides: object) -> ViewerConfig:
        values: dict[str, object] = {
            "patterns": [str(self.catalog_path)],
            "title": "Movie Inbox Test",
            "write_json": str(self.catalog_path),
            "image_cache": False,
            "image_cache_dir": str(self.root / "images"),
            "image_cache_max_bytes": 1024,
            "port": 8765,
            "api_token": "test-token",
            "instance_db": str(self.instance_path),
            "member_catalog_dir": str(self.root / "member-catalogs"),
            "library_scheduler_poll_seconds": 3600,
        }
        values.update(overrides)
        return ViewerConfig(**values)  # type: ignore[arg-type]

    def _client(
        self,
        app: Any,
        *,
        peer: str = "127.0.0.1",
        base_url: str = "http://127.0.0.1:8765",
        username: str = "lucas",
        password: str | None = None,
    ) -> TestClient:
        context = TestClient(app, base_url=base_url, client=(peer, 50000))
        client = context.__enter__()
        self.addCleanup(context.__exit__, None, None, None)
        login = client.post(
            "/auth/login",
            content=json.dumps({"username": username, "password": password or self.password}),
            headers=self._headers(),
        )
        self.assertEqual(login.status_code, 200, login.content)
        return client

    @staticmethod
    def _headers(**extra: str) -> dict[str, str]:
        return {
            "X-Movie-Inbox-Token": "test-token",
            "Origin": "http://127.0.0.1:8765",
            "Content-Type": "application/json",
            **extra,
        }

    def _put(self, client: TestClient, value: object = TOKEN, name: str = "tmdb", **headers: str):
        return client.put(
            f"/api/admin/api-keys/{name}",
            content=json.dumps({"value": value}),
            headers=self._headers(**headers),
        )

    def _delete(self, client: TestClient, name: str = "tmdb"):
        return client.delete(f"/api/admin/api-keys/{name}", headers=self._headers())

    def _status(self, client: TestClient):
        return client.get("/api/admin/api-keys", headers={"X-Movie-Inbox-Token": "test-token"})

    # --- happy path, no value in any answer, file or log ----------------------

    def test_owner_on_loopback_saves_reads_and_deletes_without_ever_seeing_the_value(self) -> None:
        app = create_app(self._config())
        client = self._client(app)
        captured = _CapturedLogs()
        root_logger = logging.getLogger()
        previous_level = root_logger.level
        root_logger.addHandler(captured)
        root_logger.setLevel(logging.DEBUG)
        self.addCleanup(root_logger.removeHandler, captured)
        self.addCleanup(root_logger.setLevel, previous_level)
        stdout, stderr = io.StringIO(), io.StringIO()

        with redirect_stdout(stdout), redirect_stderr(stderr):
            before = self._status(client)
            saved = self._put(client)
            after = self._status(client)

        self.assertEqual(before.status_code, 200, before.content)
        self.assertEqual(
            before.json(),
            {
                "keys": [
                    {
                        "name": "tmdb",
                        "label": "TMDb",
                        "configured": False,
                        "origin": "none",
                        "managed_by_server": False,
                        "hint": "",
                    }
                ],
                "secure_channel": True,
            },
        )
        self.assertEqual(saved.status_code, 200, saved.content)
        self.assertEqual(saved.json()["reason"], "api_key_saved")
        self.assertEqual(
            saved.json()["key"],
            {
                "name": "tmdb",
                "label": "TMDb",
                "configured": True,
                "origin": "stored",
                "managed_by_server": False,
                "hint": "…a1b2",
            },
        )
        self.assertEqual(after.json()["keys"][0]["hint"], "…a1b2")
        for response in (before, saved, after):
            self.assertNotIn(TOKEN, response.text)
        self.assertFalse(any(TOKEN in line for line in captured.lines))
        self.assertNotIn(TOKEN, stdout.getvalue() + stderr.getvalue())

        # Stored in its own file, and nowhere in the instance database.
        self.assertEqual(FileApiKeyStore(self.key_file).read(), {"tmdb": TOKEN})
        if POSIX:
            self.assertEqual(stat.S_IMODE(self.key_file.stat().st_mode), 0o600)
        for database in self.root.glob("instance.db*"):
            self.assertNotIn(TOKEN.encode(), database.read_bytes(), database.name)

        deleted = self._delete(client)
        self.assertEqual(deleted.status_code, 200, deleted.content)
        self.assertEqual(deleted.json()["reason"], "api_key_deleted")
        self.assertFalse(deleted.json()["key"]["configured"])
        self.assertFalse(self.key_file.exists())

    def test_a_saved_key_survives_a_restart(self) -> None:
        self._put(self._client(create_app(self._config())))
        restarted = self._client(create_app(self._config()))
        status = self._status(restarted).json()["keys"][0]
        self.assertEqual((status["origin"], status["hint"]), ("stored", "…a1b2"))

    # --- who and from where ---------------------------------------------------

    def test_members_cannot_read_save_or_delete(self) -> None:
        owner = self._client(create_app(self._config()))
        created = owner.post(
            "/api/members",
            content=json.dumps({"username": "maria", "temporary_password": "a-temporary-password"}),
            headers=self._headers(),
        )
        self.assertEqual(created.status_code, 201, created.content)
        member = self._client(
            create_app(self._config()), username="maria", password="a-temporary-password"
        )
        changed = member.post(
            "/auth/change-password",
            content=json.dumps(
                {
                    "current_password": "a-temporary-password",
                    "new_password": "a-permanent-password",
                    "confirm_password": "a-permanent-password",
                }
            ),
            headers=self._headers(),
        )
        self.assertEqual(changed.status_code, 200, changed.content)

        for response in (self._status(member), self._put(member), self._delete(member)):
            self.assertEqual(response.status_code, 403, response.content)
            self.assertEqual(response.json()["reason"], "owner_required")
        self.assertFalse(self.key_file.exists())

    def test_anonymous_requests_are_refused(self) -> None:
        context = TestClient(create_app(self._config()), base_url="http://127.0.0.1:8765")
        client = context.__enter__()
        self.addCleanup(context.__exit__, None, None, None)
        self.assertEqual(self._status(client).status_code, 401)
        self.assertEqual(self._put(client).status_code, 401)
        self.assertEqual(self._delete(client).status_code, 401)

    def test_csrf_token_and_origin_are_required_to_change_a_key(self) -> None:
        client = self._client(create_app(self._config()))
        no_token = client.put(
            "/api/admin/api-keys/tmdb",
            content=json.dumps({"value": TOKEN}),
            headers={"Origin": "http://127.0.0.1:8765", "Content-Type": "application/json"},
        )
        bad_origin = self._put(client, Origin="https://evil.example")
        self.assertEqual(no_token.status_code, 403)
        self.assertEqual(bad_origin.status_code, 403)
        self.assertEqual(bad_origin.json()["reason"], "invalid_origin")
        self._put(client)
        delete_bad_origin = client.delete(
            "/api/admin/api-keys/tmdb",
            headers={"X-Movie-Inbox-Token": "test-token", "Origin": "https://evil.example"},
        )
        self.assertEqual(delete_bad_origin.status_code, 403)
        self.assertTrue(self.key_file.exists())

    def test_saving_over_plain_http_from_another_machine_is_refused(self) -> None:
        client = self._client(create_app(self._config()), peer="192.168.1.20")
        status = self._status(client)
        self.assertEqual(status.status_code, 200)
        self.assertFalse(status.json()["secure_channel"])
        refused = self._put(client)
        self.assertEqual(refused.status_code, 403, refused.content)
        self.assertEqual(refused.json()["reason"], "api_key_requires_secure_channel")
        self.assertNotIn(TOKEN, refused.text)
        self.assertFalse(self.key_file.exists())

    def test_a_loopback_peer_relaying_a_request_is_not_the_same_machine(self) -> None:
        client = self._client(create_app(self._config()))
        refused = self._put(client, **{"X-Forwarded-For": "192.168.1.20"})
        self.assertEqual(refused.status_code, 403, refused.content)
        self.assertEqual(refused.json()["reason"], "api_key_requires_secure_channel")

    def test_https_is_accepted_from_another_machine(self) -> None:
        origin = "https://movies.example.com"
        app = create_app(self._config(public_origin=origin))
        context = TestClient(app, base_url=origin, client=("192.168.1.20", 50000))
        client = context.__enter__()
        self.addCleanup(context.__exit__, None, None, None)
        headers = {**self._headers(), "Origin": origin}
        login = client.post(
            "/auth/login",
            content=json.dumps({"username": "lucas", "password": self.password}),
            headers=headers,
        )
        self.assertEqual(login.status_code, 200, login.content)
        saved = client.put(
            "/api/admin/api-keys/tmdb", content=json.dumps({"value": TOKEN}), headers=headers
        )
        self.assertEqual(saved.status_code, 200, saved.content)

    def test_forwarded_headers_count_only_from_the_trusted_proxy(self) -> None:
        # The same middleware `serve` runs under (Uvicorn, --forwarded-allow-ips).
        app = ProxyHeadersMiddleware(
            create_app(self._config()),  # type: ignore[arg-type]
            trusted_hosts="127.0.0.1",
        )
        proxied = {"X-Forwarded-Proto": "https", "X-Forwarded-For": "192.168.1.20"}

        trusted = self._client(app, peer="127.0.0.1")
        self.assertEqual(self._put(trusted, **proxied).status_code, 200)

        # A request from elsewhere that merely claims HTTPS is still plain HTTP.
        untrusted = self._client(app, peer="192.168.1.30")
        spoofed = self._put(untrusted, OTHER_TOKEN, **proxied)
        self.assertEqual(spoofed.status_code, 403, spoofed.content)
        self.assertEqual(spoofed.json()["reason"], "api_key_requires_secure_channel")

        # The trusted proxy relaying a plain HTTP request is not private either.
        relayed_http = {"X-Forwarded-Proto": "http", "X-Forwarded-For": "192.168.1.20"}
        plain = self._put(trusted, OTHER_TOKEN, **relayed_http)
        self.assertEqual(plain.status_code, 403, plain.content)
        self.assertEqual(FileApiKeyStore(self.key_file).read(), {"tmdb": TOKEN})

    # --- server-managed keys and validation ----------------------------------

    def test_a_server_managed_key_is_reported_and_cannot_be_replaced_or_deleted(self) -> None:
        config = self._config(
            external_credentials=ExternalSourceCredentials(tmdb_read_access_token=SERVER_TOKEN)
        )
        client = self._client(create_app(config))
        status = self._status(client)
        self.assertEqual(
            status.json()["keys"][0],
            {
                "name": "tmdb",
                "label": "TMDb",
                "configured": True,
                "origin": "server",
                "managed_by_server": True,
                "hint": "…srv7",
            },
        )
        self.assertNotIn(SERVER_TOKEN, status.text)
        for response in (self._put(client), self._delete(client)):
            self.assertEqual(response.status_code, 409, response.content)
            self.assertEqual(response.json()["reason"], "api_key_managed_by_server")
        self.assertFalse(self.key_file.exists())

    def test_invalid_and_unknown_keys(self) -> None:
        client = self._client(create_app(self._config()))
        invalid = self._put(client, "not a token")
        self.assertEqual(invalid.status_code, 400)
        self.assertEqual(invalid.json()["reason"], "api_key_invalid")
        self.assertNotIn("not a token", invalid.text)
        missing = client.put(
            "/api/admin/api-keys/tmdb", content=json.dumps({}), headers=self._headers()
        )
        self.assertEqual(missing.json()["reason"], "api_key_invalid")
        unknown = self._put(client, name="openai")
        self.assertEqual(unknown.status_code, 404)
        self.assertEqual(unknown.json()["reason"], "api_key_unknown")
        self.assertEqual(self._delete(client, "openai").status_code, 404)

    def test_a_store_failure_is_a_503_without_the_value(self) -> None:
        client = self._client(create_app(self._config()))
        with patch(
            "movie_inbox.infrastructure.api_key_store.os.replace",
            side_effect=OSError(f"cannot write {TOKEN}"),
        ):
            failed = self._put(client)
        self.assertEqual(failed.status_code, 503)
        self.assertEqual(failed.json()["reason"], "api_keys_unavailable")
        self.assertNotIn(TOKEN, failed.text)
        self.assertFalse(self._status(client).json()["keys"][0]["configured"])

    # --- hot reload -----------------------------------------------------------

    def test_the_new_key_applies_without_a_restart(self) -> None:
        app = create_app(self._config())
        client = self._client(app)

        def token_of(adapter: object) -> str | None:
            return getattr(adapter, "_read_access_token", None)

        def tmdb_token_in_use() -> dict[str, str | None]:
            region_loader = app.state.streaming_service.region_loader
            ratings_loader = app.state.public_ratings_service.tmdb_loader
            return {
                "search": token_of(gateway.EXTERNAL_SOURCES.adapters.get("tmdb")),
                "streaming": token_of(getattr(region_loader, "__self__", None)),
                "ratings": token_of(getattr(ratings_loader, "__self__", None)),
                "images": token_of(getattr(app.state.image_service.source, "adapter", None)),
            }

        nothing = {"search": None, "streaming": None, "ratings": None, "images": None}
        self.assertEqual(tmdb_token_in_use(), nothing)
        self.assertFalse(app.state.image_service.configured)
        ratings_before = client.get("/api/ratings", headers={"X-Movie-Inbox-Token": "test-token"})
        self.assertEqual(ratings_before.json()["attribution"], {})

        self.assertEqual(self._put(client).status_code, 200)
        in_use = tmdb_token_in_use()
        self.assertEqual(in_use["search"], TOKEN)
        self.assertEqual(in_use["streaming"], TOKEN)
        self.assertEqual(in_use["ratings"], TOKEN)
        self.assertEqual(in_use["images"], TOKEN)
        self.assertTrue(app.state.image_service.configured)
        self.assertTrue(app.state.streaming_service.upstream_configured)

        self.assertEqual(self._put(client, OTHER_TOKEN).status_code, 200)
        self.assertEqual(set(tmdb_token_in_use().values()), {OTHER_TOKEN})

        self.assertEqual(self._delete(client).status_code, 200)
        self.assertEqual(tmdb_token_in_use(), nothing)
        self.assertFalse(app.state.image_service.configured)
        self.assertFalse(app.state.streaming_service.upstream_configured)


if __name__ == "__main__":
    unittest.main()
