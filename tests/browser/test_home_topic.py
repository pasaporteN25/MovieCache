"""Vista previa de temas en Inicio, con FilmAffinity simulado sin red."""

from __future__ import annotations

import unittest
from typing import Any
from unittest.mock import patch

from movie_inbox.external.filmaffinity import FilmAffinityAdapter
from movie_inbox.external.registry import ExternalSourceService
from tests.browser import test_home_search as home
from tests.filmaffinity_topic_fixtures import (
    LAST_PAGE_HTML,
    PAGE_1_HTML,
    PAGE_1_URL,
    PAGE_2_HTML,
    PAGE_2_URL,
    PAGE_3_URL,
)
from tests.test_external_filmaffinity_topics import RecordedPages

COMBOBOX = home.COMBOBOX

TOPIC = "https://www.filmaffinity.com/es/movietopic.php?topic=space"
INDEX = "https://www.filmaffinity.com/es/topics.php"


def row(position: int, state: str) -> dict[str, Any]:
    return {
        "position": position,
        "title": f"Obra {position}",
        "year": 2000,
        "directors": ["Directora"],
        "filmaffinity_url": "https://www.filmaffinity.com/es/film123.html",
        "membership": {
            "state": state,
            "item_id": "heat" if state == "present" else None,
            "candidates": [{"id": "akira", "title": "Candidata", "year": 1988}],
        },
    }


class HomeTopicTests(unittest.TestCase):
    # Borrow the Home search fixtures without inheriting (and re-running) its tests.
    _home: Any = home.HomeSearchTests
    setUpClass: Any = classmethod(_home.setUpClass.__func__)
    tearDownClass: Any = classmethod(_home.tearDownClass.__func__)
    setUp = _home.setUp
    tearDown = _home.tearDown
    open_home = _home.open_home
    type_query = _home.type_query
    track_writes = _home.track_writes

    def mock_topic(self, *, index: bool = False, limited: bool = False) -> list[str]:
        requests: list[str] = []

        def search(route: Any) -> None:
            if "external=true" not in route.request.url:
                route.fallback()
                return
            route.fulfill(
                json={
                    "results": [],
                    "link": {
                        "kind": "filmaffinity_topics_index" if index else "filmaffinity_topic",
                        "url": INDEX if index else TOPIC,
                    },
                }
            )

        def preview(route: Any) -> None:
            url = route.request.url
            requests.append(url)
            if limited:
                route.fulfill(
                    status=429,
                    json={
                        "ok": False,
                        "reason": "rate_limited",
                        "message": "Esperá para reintentar.",
                        "retry_after_seconds": 3,
                    },
                )
            elif index and "topics.php" in url:
                route.fulfill(
                    json={
                        "ok": True,
                        "kind": "filmaffinity_topics_index",
                        "topics": [{"id": "space", "name": "Espacio", "count": 42, "url": TOPIC}],
                    }
                )
            else:
                second = "page=2" in url
                route.fulfill(
                    json={
                        "ok": True,
                        "kind": "filmaffinity_topic",
                        "topic": {"name": "Espacio", "url": TOPIC, "listable_count": 42},
                        "notice": "Lista incompleta",
                        "rows": [row(4, "missing")]
                        if second
                        else [row(1, "present"), row(2, "missing"), row(3, "review")],
                        "next_page": None if second else 2,
                    }
                )

        self.page.route("**/api/search?*", search)
        self.page.route("**/api/external/filmaffinity-topic?*", preview)
        return requests

    def test_topic_states_more_and_candidates(self) -> None:
        requests = self.mock_topic()
        self.open_home()
        writes = self.track_writes()
        self.type_query(TOPIC)
        self.page.wait_for_selector(".hs-topic-row")
        self.assertEqual(
            self.page.locator(".hs-topic-row .hs-state").all_text_contents(),
            ["Ya la tenés", "Te falta", "Revisar"],
        )
        self.assertIn("Lista incompleta", self.page.locator(".hs-topic-notice").inner_text())
        self.page.locator(".hs-topic-row").nth(2).click()
        self.assertIn("Candidata", self.page.locator(".hs-topic-candidate").inner_text())
        self.page.locator(".hs-topic-more").click()
        self.page.wait_for_function("document.querySelectorAll('.hs-topic-row').length === 4")
        self.assertEqual(len(requests), 2)
        self.assertEqual([w for w in writes if "/api/add" in w[1]], [])
        self.page.set_viewport_size({"width": 390, "height": 844})
        self.assertTrue(self.page.evaluate("document.documentElement.scrollWidth <= innerWidth"))
        self.page.locator(".hs-topic-row").first.click()
        self.page.wait_for_selector("#detailDrawer[open]")

    def test_index_opens_preview(self) -> None:
        requests = self.mock_topic(index=True)
        self.open_home()
        self.type_query(INDEX)
        self.page.wait_for_selector(".hs-topic-index")
        self.page.locator(COMBOBOX).press("ArrowDown")
        self.page.locator(COMBOBOX).press("Enter")
        self.page.wait_for_selector(".hs-topic-row")
        self.assertEqual(len(requests), 2)

    def test_rate_limit_countdown(self) -> None:
        self.mock_topic(limited=True)
        self.open_home()
        self.type_query(TOPIC)
        self.page.wait_for_selector(".hs-warning")
        self.assertIn("Esperá para reintentar.", self.page.locator(".hs-warning").inner_text())
        self.page.wait_for_function(
            "document.querySelector('.hs-warning')?.textContent.includes('(2 s)')"
        )


class HomeTopicImportTests(unittest.TestCase):
    """IP8: «Importar como colección» de punta a punta, contra el servidor real.

    FilmAffinity no se consulta: las páginas grabadas reemplazan la descarga en el
    servidor de prueba (que corre en este mismo proceso) y la pausa entre páginas
    se anula."""

    _home: Any = home.HomeSearchTests
    setUpClass: Any = classmethod(_home.setUpClass.__func__)
    tearDownClass: Any = classmethod(_home.tearDownClass.__func__)
    open_home = _home.open_home
    type_query = _home.type_query
    page: Any

    def setUp(self) -> None:
        self._home.setUp(self)
        recorded = RecordedPages(
            {PAGE_1_URL: PAGE_1_HTML, PAGE_2_URL: PAGE_2_HTML, PAGE_3_URL: LAST_PAGE_HTML}
        )
        for patcher in (
            patch(
                "movie_inbox.infrastructure.external_catalog.EXTERNAL_SOURCES",
                ExternalSourceService([FilmAffinityAdapter()]),
            ),
            patch("movie_inbox.external.filmaffinity.fetch_text_and_final_url", recorded),
            patch("movie_inbox.web.routers.imports.pause_between_topic_pages"),
        ):
            patcher.start()
            self.addCleanup(patcher.stop)

    def tearDown(self) -> None:
        self._home.tearDown(self)

    def test_owner_imports_a_topic_as_a_private_collection_and_publishes_it(self) -> None:
        self.open_home()
        self.type_query("https://www.filmaffinity.com/es/movietopic.php?topic=149274")
        self.page.wait_for_selector(".hs-topic-row")
        self.page.locator(".hs-topic-import").click()
        self.page.wait_for_selector("#importReviewPanel:not([hidden])")
        self.page.wait_for_function(
            "document.querySelector('#importReviewTitle')?.textContent"
            " === 'Tema FilmAffinity: Ajedrez'"
        )
        self.assertIn("Tema de FilmAffinity", self.page.locator("#importReviewMeta").inner_text())
        self.assertEqual(
            self.page.locator("#importCollectionDestination").get_attribute("aria-pressed"),
            "true",
        )
        self.assertEqual(self.page.locator("#importPreviewRows tr").count(), 7)
        self.page.locator("#applyImport").click()
        self.page.wait_for_selector("[data-open-import-collection]")
        self.page.locator("[data-open-import-collection]").click()
        self.page.wait_for_selector("#collectionDetailPanel:not([hidden])")
        self.page.wait_for_function(
            "document.querySelector('#collectionDetailKicker')?.textContent === 'Colección privada'"
        )
        self.assertIn(
            "de FilmAffinity", self.page.locator("#collectionDetailDescription").inner_text()
        )
        self.assertIn(
            "topic=149274",
            self.page.locator("#collectionDetailSource").get_attribute("href") or "",
        )
        dialogs: list[str] = []

        def accept(dialog: Any) -> None:
            dialogs.append(dialog.message)
            dialog.accept()

        self.page.once("dialog", accept)
        self.page.locator("#collectionPublishButton").click()
        self.page.wait_for_function(
            "document.querySelector('#collectionPublishButton')?.textContent === 'Volver a privada'"
        )
        self.assertIn("FilmAffinity", dialogs[0])
        self.assertEqual(
            self.page.locator("#collectionDetailKicker").text_content(), "Colección del Club"
        )
        # Owner's decision of 2026-12-10 (question 5): out of Charades and the
        # phone until the owner lets it in, from the same place as publishing.
        devices = self.page.locator("#collectionDevicesButton")
        self.assertTrue(devices.is_visible())
        self.assertEqual(devices.text_content(), "Incluir en Charadas y en el teléfono")
        devices.click()
        self.page.wait_for_function(
            "document.querySelector('#collectionDevicesButton')?.textContent"
            " === 'Quitar de Charadas y del teléfono'"
        )
