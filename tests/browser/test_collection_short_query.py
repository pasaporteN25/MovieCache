"""[B2.1]: una consulta de una sola letra sale de la caja de búsqueda de Colección.

El servidor acepta "M" desde 57ad234 (una letra sólo coincide con un término de una
letra: "M" sí, "Moonlight" no). Esta prueba usa el servidor real para la parte local,
con un catálogo descartable propio, y simula las fuentes externas para comprobar que
una letra nunca las consulta y que dos letras siguen haciéndolo.
"""

from __future__ import annotations

import tempfile
import threading
import unittest
from pathlib import Path
from typing import Any

import uvicorn
from playwright.sync_api import sync_playwright

from movie_inbox.application.auth_service import AuthService
from movie_inbox.domain.catalog import normalize_item
from movie_inbox.infrastructure.identity_repository import SqliteIdentityRepository
from movie_inbox.infrastructure.json_repository import JsonCatalogRepository
from movie_inbox.web.app import create_app
from movie_inbox.web.config import ViewerConfig
from tests.browser.test_ui_browser import available_port, wait_for_app_ready, wait_until_healthy


class CollectionShortQueryTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.temporary = tempfile.TemporaryDirectory()
        root = Path(cls.temporary.name)
        catalog_path = root / "catalog.json"
        JsonCatalogRepository(catalog_path, normalize_item).write(
            [
                normalize_item({"id": "m", "title": "M", "year": "1931", "kind": "pelicula"}),
                normalize_item(
                    {"id": "moonlight", "title": "Moonlight", "year": "2016", "kind": "pelicula"}
                ),
                normalize_item({"id": "heat", "title": "Heat", "year": "1995", "kind": "pelicula"}),
            ]
        )
        password = "a-long-browser-test-password"
        instance_path = root / "instance.db"
        AuthService(SqliteIdentityRepository(instance_path)).bootstrap_owner(
            "lucas",
            password,
            catalog_name="Catálogo de prueba",
            source_paths=[str(catalog_path)],
            write_path=str(catalog_path),
        )
        port = available_port()
        cls.base_url = f"http://127.0.0.1:{port}"
        config = ViewerConfig(
            patterns=[str(catalog_path)],
            title="Movie Inbox Short Query Test",
            write_json=str(catalog_path),
            image_cache=False,
            image_cache_dir=str(root / "images"),
            image_cache_max_bytes=1024,
            port=port,
            api_token="browser-test-token",
            instance_db=str(instance_path),
            member_catalog_dir=str(root / "member-catalogs"),
            library_scheduler_poll_seconds=3600,
        )
        cls.server = uvicorn.Server(
            uvicorn.Config(create_app(config), host="127.0.0.1", port=port, log_level="error")
        )
        cls.server_thread = threading.Thread(target=cls.server.run, daemon=True)
        cls.server_thread.start()
        wait_until_healthy(cls.base_url)

        cls.playwright = sync_playwright().start()
        cls.browser = cls.playwright.chromium.launch()
        cls.context = cls.browser.new_context(
            viewport={"width": 1280, "height": 900}, bypass_csp=True
        )
        login = cls.context.new_page()
        login.goto(cls.base_url)
        login.get_by_label("Usuario").fill("lucas")
        login.get_by_label("Contraseña", exact=True).fill(password)
        login.get_by_role("button", name="Entrar").click()
        login.wait_for_selector("#homeView:not([hidden])")
        login.close()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.context.close()
        cls.browser.close()
        cls.playwright.stop()
        cls.server.should_exit = True
        cls.server_thread.join(timeout=10)
        cls.temporary.cleanup()

    def setUp(self) -> None:
        self.page = self.context.new_page()
        self.local_requests: list[str] = []
        self.external_requests: list[str] = []

        def handle(route: Any) -> None:
            url = route.request.url
            if "external=false" in url:
                self.local_requests.append(url)
                route.fallback()
                return
            # Nunca red real: cualquier consulta externa se registra y se responde vacía.
            self.external_requests.append(url)
            route.fulfill(json={"results": []})

        self.page.route("**/api/search?*", handle)
        self.page.goto(self.base_url)
        wait_for_app_ready(self.page)
        self.page.locator("#catalogButton").click()
        self.page.wait_for_selector("#collectionView:not([hidden])")

    def tearDown(self) -> None:
        self.page.close()

    def search(self, text: str) -> None:
        self.page.locator("#query").fill(text)
        self.page.locator("#searchButton").click()
        self.page.wait_for_function(
            "document.querySelector('#searchContext').dataset.state !== 'searching'"
            " && !document.querySelector('#searchButton').disabled"
        )

    def local_ids(self) -> list[str]:
        return [
            str(row.get_attribute("data-local-id"))
            for row in self.page.locator(".unified-result-list article[data-local-id]").all()
        ]

    def test_one_letter_reaches_the_server_and_finds_the_film_m(self) -> None:
        self.page.locator("#externalSource").check()
        self.search("M")

        self.assertEqual(len(self.local_requests), 1)
        self.assertIn("q=M&", self.local_requests[0])
        self.assertEqual(self.local_ids(), ["m"])
        self.assertIn("q=M", self.page.url)
        # Con la casilla de fuentes externas marcada, una letra no consulta ninguna.
        self.assertEqual(self.external_requests, [])
        self.assertEqual(
            self.page.locator("#manualSearchStatus").text_content(),
            "1 resultados · 1 en tu colección · por relevancia"
            " · fuentes externas desde 2 caracteres",
        )
        self.assertNotIn(
            "al menos 2 caracteres", self.page.locator("#searchContextText").text_content() or ""
        )

    def test_one_letter_restored_from_the_url_searches_locally(self) -> None:
        self.search("M")
        url = self.page.url
        self.local_requests.clear()
        self.page.goto(url)
        wait_for_app_ready(self.page)
        self.page.wait_for_selector(".unified-result-list article[data-local-id]")
        self.assertEqual(self.local_ids(), ["m"])
        self.assertEqual(len(self.local_requests), 1)
        self.assertEqual(self.external_requests, [])

    def test_two_letters_still_consult_external_sources(self) -> None:
        self.page.locator("#externalSource").check()
        self.search("He")
        self.assertEqual(len(self.local_requests), 1)
        self.assertTrue(self.external_requests)
        self.assertTrue(all("q=He" in url for url in self.external_requests))


if __name__ == "__main__":
    unittest.main()
