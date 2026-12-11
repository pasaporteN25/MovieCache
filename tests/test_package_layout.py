from __future__ import annotations

import tempfile
import tomllib
import unittest
from pathlib import Path

from movie_inbox import __version__
from movie_inbox.application.auth_service import AuthService
from movie_inbox.cli.main import COMMANDS
from movie_inbox.external.registry import ExternalSourceService
from movie_inbox.infrastructure.identity_repository import SqliteIdentityRepository
from movie_inbox.web.app import create_app
from movie_inbox.web.assets import (
    render_html,
    render_login_html,
    render_password_change_html,
    static_asset,
)
from movie_inbox.web.config import ViewerConfig


class PackageLayoutTests(unittest.TestCase):
    def test_runtime_version_matches_package_metadata(self) -> None:
        project = tomllib.loads(
            (Path(__file__).resolve().parents[1] / "pyproject.toml").read_text(encoding="utf-8")
        )
        self.assertEqual(__version__, project["project"]["version"])

    def test_installed_command_surface_is_complete(self) -> None:
        self.assertEqual(
            set(COMMANDS),
            {
                "account",
                "anime-dataset",
                "backup",
                "cache",
                "db",
                "enrich",
                "identity",
                "images",
                "imdb-dataset",
                "import",
                "match",
                "migrate",
                "pairing-pin",
                "scan",
                "search-lab",
                "serve",
                "tls",
            },
        )

    def test_packaged_search_lab_corpus_is_loadable(self) -> None:
        from movie_inbox.search_lab import load_builtin_corpus

        corpus = load_builtin_corpus()
        self.assertEqual(corpus["schema_version"], 1)
        self.assertGreaterEqual(len(corpus["cases"]), 20)

    def test_external_clients_are_registered_independently(self) -> None:
        service = ExternalSourceService()
        self.assertEqual(set(service.adapters), {"wikipedia", "imdb", "filmaffinity", "jikan"})

    def test_packaged_frontend_assets_are_loadable(self) -> None:
        # Movie Inbox v0.4.0 splits app.js/style.css/index.html into per-surface files
        # (Fase 4). This test checks that packaging still resolves every fragment and
        # that path-escaping/traversal guards hold — not the copy or internal function
        # names inside any single file, which Playwright covers instead (see
        # tests/browser/test_ui_browser.py).
        html = render_html("Catalog <Test>", "session-token")
        self.assertIn("Catalog &lt;Test&gt;", html)
        self.assertIn('content="session-token"', html)
        self.assertIn('id="importInboxPanel"', html)
        self.assertIn('id="importSourceForm"', html)
        self.assertIn('id="scannerInboxPanel"', html)
        self.assertIn('id="adminLibraries"', html)
        self.assertIn('id="libraryDialog"', html)
        login_html = render_login_html("Catalog <Test>", "session-token")
        self.assertIn("Catalog &lt;Test&gt;", login_html)
        self.assertIn('src="/static/login.js"', login_html)
        password_html = render_password_change_html("Catalog <Test>", "session-token")
        self.assertIn("Catalog &lt;Test&gt;", password_html)
        self.assertIn('src="/static/password-change.js"', password_html)
        self.assertIsNotNone(static_asset("style.css"))
        self.assertIsNotNone(static_asset("app.js"))
        self.assertIsNotNone(static_asset("css/tokens.css"))
        for retired in (
            "home.css",
            "home-console.css",
            "home-acceptance.css",
            "home-plaques.css",
            "home-furniture-continuity.css",
        ):
            with self.subTest(retired=retired):
                self.assertIsNone(static_asset(f"css/{retired}"))
        self.assertIsNotNone(static_asset("css/home-material.css"))
        self.assertIsNotNone(static_asset("css/home-inset.css"))
        for filename in (
            "home-surface-petroleum-v2.png",
            "home-aperture-bezel-v1.png",
            "home-category-plaque-inset-v1.png",
        ):
            with self.subTest(material=filename):
                asset = static_asset(f"img/{filename}")
                self.assertIsNotNone(asset)
                assert asset is not None
                self.assertEqual(asset[0][:8], b"\x89PNG\r\n\x1a\n")
                self.assertEqual(asset[1], "image/png")
        plaque = static_asset("img/home-category-plaque-v1.png")
        self.assertIsNotNone(plaque)
        assert plaque is not None
        self.assertEqual(plaque[0][:8], b"\x89PNG\r\n\x1a\n")
        self.assertEqual(plaque[1], "image/png")
        self.assertIsNotNone(static_asset("js/core/http.js"))
        self.assertIsNotNone(static_asset("login.js"))
        self.assertIsNotNone(static_asset("password-change.js"))
        self.assertIsNone(static_asset("../pyproject.toml"))
        self.assertIsNone(static_asset("../../pyproject.toml"))
        self.assertIsNone(static_asset("css/../../pyproject.toml"))

    def test_home_fonts_are_packaged_with_licenses_and_correct_mime(self) -> None:
        root = Path(__file__).resolve().parents[1]
        project = tomllib.loads((root / "pyproject.toml").read_text(encoding="utf-8"))
        patterns = project["tool"]["setuptools"]["package-data"]["movie_inbox.web"]
        self.assertIn("static/fonts/*.woff2", patterns)
        self.assertIn("static/fonts/*-OFL.txt", patterns)
        for family in ("barlow-condensed-600", "ibm-plex-mono-400", "oswald-400"):
            for subset in ("latin", "latin-ext"):
                asset = static_asset(f"fonts/{family}-{subset}.woff2")
                self.assertIsNotNone(asset)
                assert asset is not None
                content, mime = asset
                self.assertEqual(content[:4], b"wOF2")
                self.assertEqual(mime, "font/woff2")
        for family in ("barlowcondensed", "ibmplexmono", "oswald"):
            license_path = root / f"src/movie_inbox/web/static/fonts/{family}-OFL.txt"
            self.assertIn("SIL OPEN FONT LICENSE", license_path.read_text(encoding="utf-8"))
        self.assertIsNone(static_asset("fonts/../secret.woff2"))
        self.assertIsNone(static_asset("fonts/missing.woff2"))

    def test_fastapi_application_disables_public_api_documentation(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            catalog = root / "catalog.json"
            catalog.write_text('{"schema_version": 5, "items": []}\n', encoding="utf-8")
            instance = root / "instance.db"
            repository = SqliteIdentityRepository(instance)
            AuthService(repository).bootstrap_owner(
                "owner",
                "a-long-local-password",
                catalog_name="Mi catalogo",
                source_paths=[str(catalog)],
                write_path=str(catalog),
            )
            app = create_app(
                ViewerConfig(
                    patterns=[str(catalog)],
                    title="Movie Inbox",
                    write_json=str(catalog),
                    image_cache=False,
                    image_cache_dir=str(root / "images"),
                    image_cache_max_bytes=1024,
                    port=8765,
                    api_token="test-token",
                    instance_db=str(instance),
                )
            )
            paths = {
                path
                for route in app.routes
                if isinstance(path := getattr(route, "path", None), str)
            }
            self.assertNotIn("/docs", paths)
            self.assertNotIn("/openapi.json", paths)
            self.assertIn("/healthz", paths)
            self.assertIn("/login", paths)
            self.assertIn("/auth/login", paths)
            self.assertIn("/password-change", paths)
            self.assertIn("/auth/change-password", paths)
            self.assertIn("/api/members", paths)
            self.assertIn("/api/imports", paths)
            self.assertIn("/api/imports/{draft_id}/apply", paths)
            self.assertIn("/api/libraries", paths)
            self.assertIn("/api/libraries/{library_id}/runs", paths)
            self.assertIn("/api/library-runs/{run_id}", paths)
            self.assertIn("/api/scanner/queue", paths)
            self.assertIn("/api/scanner/queue/{file_id}", paths)
            self.assertIn("/api/image-cache/status", paths)
            self.assertIn("/api/home", paths)


if __name__ == "__main__":
    unittest.main()
