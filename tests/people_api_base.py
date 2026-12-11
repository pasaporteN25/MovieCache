"""A running app with an owner, a member and offline people sources [IP3-IP6]."""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient

from movie_inbox.application.auth_service import AuthService
from movie_inbox.domain.catalog import normalize_item
from movie_inbox.infrastructure.identity_repository import SqliteIdentityRepository
from movie_inbox.infrastructure.json_repository import JsonCatalogRepository
from movie_inbox.web.app import create_app
from movie_inbox.web.config import ViewerConfig
from tests.people_fakes import FakeTmdbPeople, FakeWikidataPeople

ORIGIN = "http://127.0.0.1:8765"
OWNER_PASSWORD = "a-long-local-password"
MEMBER_PASSWORD = "another-long-password"


class PeopleApiCase(unittest.TestCase):
    owner_items: list[dict[str, Any]] = []

    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.catalog_path = self.root / "catalog.json"
        JsonCatalogRepository(self.catalog_path, normalize_item).write(
            [normalize_item(item) for item in self.owner_items]
        )
        self.instance_path = self.root / "instance.db"
        self.identity = SqliteIdentityRepository(self.instance_path)
        self.auth = AuthService(self.identity)
        self.auth.bootstrap_owner(
            "lucas",
            OWNER_PASSWORD,
            catalog_name="Catalogo de Lucas",
            source_paths=[str(self.catalog_path)],
            write_path=str(self.catalog_path),
        )
        owner = self.identity.owner()
        assert owner is not None
        self.owner_id = owner.id
        self.member_catalog = self.root / "ana.json"
        JsonCatalogRepository(self.member_catalog, normalize_item).write([])
        member, _ = self.identity.create_member(
            "ana",
            self.auth.hasher.hash(MEMBER_PASSWORD),
            "Catalogo de Ana",
            [str(self.member_catalog)],
            str(self.member_catalog),
        )
        self.identity.replace_password(
            member.id, self.auth.hasher.hash(MEMBER_PASSWORD), must_change_password=False
        )
        self.member_id = member.id
        media = self.root / "media"
        media.mkdir()
        self.config = ViewerConfig(
            patterns=[str(self.catalog_path)],
            title="Movie Inbox Test",
            write_json=str(self.catalog_path),
            image_cache=False,
            image_cache_dir=str(self.root / "images"),
            image_cache_max_bytes=1024,
            port=8765,
            api_token="test-token",
            instance_db=str(self.instance_path),
            member_catalog_dir=str(self.root / "member-catalogs"),
            library_allowed_roots=(str(media),),
            library_scheduler_poll_seconds=3600,
        )
        self.app = create_app(self.config)
        self.wikidata = FakeWikidataPeople()
        self.tmdb = FakeTmdbPeople()
        self.app.state.people_service.wikidata = self.wikidata
        self.app.state.people_service.tmdb = self.tmdb
        self.owner = self._client("lucas", OWNER_PASSWORD)
        self.member = self._client("ana", MEMBER_PASSWORD)

    def _client(self, username: str, password: str) -> TestClient:
        context = TestClient(self.app, base_url=ORIGIN)
        client = context.__enter__()
        self.addCleanup(context.__exit__, None, None, None)
        response = client.post(
            "/auth/login",
            content=json.dumps({"username": username, "password": password}),
            headers=self.post_headers(),
        )
        self.assertEqual(response.status_code, 200, response.content)
        return client

    def post_headers(self) -> dict[str, str]:
        return {
            "X-Movie-Inbox-Token": self.config.api_token,
            "Origin": ORIGIN,
            "Content-Type": "application/json",
        }

    def get(self, client: TestClient, path: str) -> Any:
        return client.get(path, headers={"X-Movie-Inbox-Token": self.config.api_token})

    def post(self, client: TestClient, path: str, body: dict[str, Any] | None = None) -> Any:
        return client.post(path, content=json.dumps(body or {}), headers=self.post_headers())

    def delete(self, client: TestClient, path: str) -> Any:
        return client.request("DELETE", path, content="{}", headers=self.post_headers())
