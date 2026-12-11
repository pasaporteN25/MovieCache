from __future__ import annotations

import json
import re
import socket
import tempfile
import threading
import time
import unittest
from pathlib import Path
from typing import Any
from urllib.request import urlopen

import uvicorn
from playwright.sync_api import sync_playwright

from movie_inbox.application.auth_service import AuthService
from movie_inbox.domain.catalog import normalize_item
from movie_inbox.domain.models import CatalogItem
from movie_inbox.infrastructure.identity_repository import SqliteIdentityRepository
from movie_inbox.infrastructure.json_repository import JsonCatalogRepository
from movie_inbox.web.app import create_app
from movie_inbox.web.config import ViewerConfig


def available_port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return int(listener.getsockname()[1])


def wait_until_healthy(base_url: str) -> None:
    deadline = time.monotonic() + 10
    while time.monotonic() < deadline:
        try:
            with urlopen(f"{base_url}/healthz", timeout=0.5) as response:
                if response.status == 200:
                    return
        except OSError:
            time.sleep(0.05)
    raise RuntimeError("Server did not become healthy in time")


def run_library_scan(page, base_url: str, headers: dict[str, str], library_id: str) -> None:
    """Run a dry_run then an apply pass, polling between and after each --
    under a real uvicorn server (unlike TestClient) the scan itself runs in a
    FastAPI BackgroundTask after the response is already sent."""
    for mode in ("dry_run", "apply"):
        run_id = page.request.post(
            f"{base_url}/api/libraries/{library_id}/runs",
            data=json.dumps({"mode": mode}),
            headers=headers,
        ).json()["run"]["id"]
        deadline = time.monotonic() + 10
        while time.monotonic() < deadline:
            run = page.request.get(f"{base_url}/api/library-runs/{run_id}", headers=headers).json()[
                "run"
            ]
            if run["status"] == "completed":
                break
            if run["status"] in ("failed", "blocked"):
                raise RuntimeError(f"Library {mode} run ended as {run['status']}: {run}")
            time.sleep(0.1)
        else:
            raise RuntimeError(f"Library {mode} run did not finish in time")


def wait_for_app_ready(page) -> None:
    """Wait for the first catalog load to finish rendering.

    #homeView is aria-busy until then, and `#homeView` being visible says nothing
    about it. The router closes the system menu when it restores the route, in the
    same task that ends the busy state, so a menu opened before that is closed again
    under the click that follows. It only shows on a slow machine, where the load
    loses the race against the test."""
    page.wait_for_function(
        "document.querySelector('#homeView').getAttribute('aria-busy') === 'false'"
    )


_CONSULTED_TITLE_JS = """() => {
    const poster = document.querySelector('.home-consulted-poster');
    const button = poster?.querySelector('button[aria-label]');
    if (button) return button.getAttribute('aria-label').replace(/^Ver ficha de /, '');
    const image = poster?.querySelector('img[alt]');
    if (image) return image.alt.replace(/^Portada de /, '');
    return poster?.querySelector('.spotlight-poster-fallback span')?.firstChild?.textContent || '';
}"""


def consulted_title(page) -> str:
    """Nombre de la obra consultada, tomado del póster (IP3: ya no hay consola con título)."""
    return str(page.evaluate(_CONSULTED_TITLE_JS))


def wait_for_consulted_title(page, title: str) -> None:
    page.wait_for_function(
        "expected => (" + _CONSULTED_TITLE_JS + ")() === expected",
        arg=title,
    )


def open_desktop_menu(page) -> None:
    wait_for_app_ready(page)
    page.locator("#systemMenu > summary").click()


def click_desktop_menu_action(page, action: str) -> None:
    open_desktop_menu(page)
    page.locator(f'[data-click="menu-{action}"]').click()


class BrowserInterfaceTests(unittest.TestCase):
    """Colección, Ficha and structural-markup coverage on a shared, read-only
    catalog. No test here writes to the catalog, so they can safely share one
    server/session regardless of execution order."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.temporary = tempfile.TemporaryDirectory()
        root = Path(cls.temporary.name)
        cls.catalog_path = root / "catalog.json"
        JsonCatalogRepository(cls.catalog_path, normalize_item).write(
            [
                normalize_item(
                    {
                        "id": "heat",
                        "title": "Heat",
                        "year": "1995",
                        "kind": "pelicula",
                        "description": (
                            "Un detective y un ladrón profesional se enfrentan en Los Ángeles."
                        ),
                        "en_catalogo": True,
                    }
                ),
                normalize_item(
                    {
                        "id": "akira",
                        "title": "Akira",
                        "year": "1988",
                        "status": "watched",
                    }
                ),
            ]
        )
        cls.owner_password = "a-long-browser-test-password"
        cls.instance_path = root / "instance.db"
        cls.media_path = root / "media"
        cls.media_path.mkdir()
        AuthService(SqliteIdentityRepository(cls.instance_path)).bootstrap_owner(
            "lucas",
            cls.owner_password,
            catalog_name="Catálogo de Lucas",
            source_paths=[str(cls.catalog_path)],
            write_path=str(cls.catalog_path),
        )
        cls.port = available_port()
        cls.base_url = f"http://127.0.0.1:{cls.port}"
        cls.config = ViewerConfig(
            patterns=[str(cls.catalog_path)],
            title="Movie Inbox Browser Test",
            write_json=str(cls.catalog_path),
            image_cache=False,
            image_cache_dir=str(root / "images"),
            image_cache_max_bytes=1024,
            port=cls.port,
            api_token="browser-test-token",
            instance_db=str(cls.instance_path),
            member_catalog_dir=str(root / "member-catalogs"),
            library_allowed_roots=(str(cls.media_path),),
            library_scheduler_poll_seconds=3600,
        )
        cls.server = uvicorn.Server(
            uvicorn.Config(
                create_app(cls.config), host="127.0.0.1", port=cls.port, log_level="error"
            )
        )
        cls.server_thread = threading.Thread(target=cls.server.run, daemon=True)
        cls.server_thread.start()
        wait_until_healthy(cls.base_url)

        cls.playwright = sync_playwright().start()
        cls.browser = cls.playwright.chromium.launch()
        # bypass_csp: without it, Page.evaluate/wait_for_function on any page
        # after the first one opened in a context hits the app's strict CSP
        # ("script-src 'self'", no 'unsafe-eval') and raises EvalError -- a
        # Playwright/Chromium quirk unrelated to the app itself, only visible
        # to test automation.
        cls.context = cls.browser.new_context(
            viewport={"width": 1280, "height": 900}, bypass_csp=True
        )
        setup_page = cls.context.new_page()
        setup_page.goto(cls.base_url)
        setup_page.get_by_label("Usuario").fill("lucas")
        setup_page.get_by_label("Contraseña", exact=True).fill(cls.owner_password)
        setup_page.get_by_role("button", name="Entrar").click()
        setup_page.wait_for_selector("#homeView:not([hidden])")

        # Give "Akira" server-verified availability via a real library scan, so
        # test_ficha_availability_panel_separates_manual_from_server_provenance
        # can show manual vs. server provenance without a second server.
        headers = {
            "X-Movie-Inbox-Token": cls.config.api_token,
            "Origin": cls.base_url,
            "Content-Type": "application/json",
        }
        (cls.media_path / "Akira.1988.mkv").write_bytes(b"akira-video")
        library = setup_page.request.post(
            f"{cls.base_url}/api/libraries",
            data=json.dumps(
                {"name": "Anime", "root_path": str(cls.media_path), "schedule": "manual"}
            ),
            headers=headers,
        ).json()["library"]
        run_library_scan(setup_page, cls.base_url, headers, library["id"])
        items = setup_page.request.get(f"{cls.base_url}/api/items", headers=headers).json()["items"]
        akira = next(item for item in items if item["id"] == "akira")
        if not akira["_availability"]["server"]:
            raise RuntimeError(f"Library scan did not link Akira: {akira['_availability']}")
        setup_page.close()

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

    def tearDown(self) -> None:
        self.page.close()

    @staticmethod
    def _open_and_wait_for_catalog(page) -> None:
        """openDetail/openSearchDescription read the app's in-memory catalog,
        which is still empty right when #homeView first becomes visible."""
        page.goto(BrowserInterfaceTests.base_url)
        page.wait_for_selector("#homeView:not([hidden])")
        page.wait_for_function("document.querySelector('#stats').textContent.includes('2 obras')")

    def test_home_loading_structure_parallel_requests_and_identity_gate(self) -> None:
        page = self.page
        pending = {}

        def hold(route) -> None:
            key = "session" if route.request.url.endswith("/session") else "items"
            pending[key] = (route, route.fetch())

        page.route("**/api/session", hold)
        page.route("**/api/items?*", hold)
        page.expose_function("heldCatalogRequests", lambda: list(pending))
        with page.expect_request("**/api/session"), page.expect_request("**/api/items?*"):
            page.goto(self.base_url)
        page.wait_for_function("async () => (await window.heldCatalogRequests()).length === 2")
        self.assertEqual(
            page.locator(".home-loading-status strong").inner_text(), "Preparando tu videoteca"
        )
        self.assertEqual(set(pending), {"session", "items"})
        self.assertEqual(page.locator(".home-loading-tapes > span").count(), 18)
        self.assertEqual(page.locator(".home-loading-hero button").count(), 0)
        for width in (320, 390, 860, 1000, 1440, 1920):
            page.set_viewport_size({"width": width, "height": 900})
            self.assertLessEqual(page.evaluate("document.documentElement.scrollWidth"), width)
            self.assertTrue(page.locator(".home-loading-status").is_visible())
        page.emulate_media(reduced_motion="reduce")
        self.assertEqual(
            page.locator(".home-loading-status").evaluate(
                "element => getComputedStyle(element, '::before').animationName"
            ),
            "none",
        )
        # El catálogo puede terminar primero, pero no se muestra sin la sesión.
        route, response = pending["items"]
        with page.expect_response("**/api/items?*"):
            route.fulfill(response=response)
        self.assertEqual(page.locator("#homeView").get_attribute("aria-busy"), "true")
        self.assertTrue(page.locator(".home-loading-hero").is_visible())
        self.assertEqual(page.locator(".playlist-entry").count(), 0)
        route, response = pending["session"]
        route.fulfill(response=response)
        wait_for_app_ready(page)
        self.assertEqual(page.locator(".home-loading-hero, .home-loading-section").count(), 0)
        self.assertIn("2 obras", page.locator("#stats").inner_text().lower())

    def test_home_loading_failure_can_retry(self) -> None:
        page = self.page
        page.route(
            "**/api/items?*",
            lambda route: route.fulfill(status=503, json={"reason": "unavailable"}),
        )
        page.goto(self.base_url)
        retry = page.get_by_role("button", name="Reintentar", exact=True)
        retry.wait_for(state="visible")
        self.assertEqual(page.locator("#homeView").get_attribute("aria-busy"), "false")
        self.assertFalse(page.locator(".home-loading-hero").is_visible())
        page.unroute("**/api/items?*")
        retry.click()
        wait_for_app_ready(page)
        self.assertIn("2 obras", page.locator("#stats").inner_text().lower())
        self.assertIsNone(page.locator("#homeView").get_attribute("data-load-state"))
        self.assertEqual(page.locator(".home-loading-hero").count(), 0)
        self.assertEqual(page.evaluate("document.activeElement.id"), "spotlightTitle")

    def test_collection_navigation_and_responsive_layout(self) -> None:
        page = self.page
        self._open_and_wait_for_catalog(page)

        self.assertEqual(page.locator(".primary-nav > .nav-action").count(), 4)
        self.assertEqual(page.locator(".primary-nav #randomButton").count(), 0)
        self.assertEqual(page.locator(".header-utilities #randomButton").count(), 1)
        self.assertEqual(page.locator(".header-utilities #headerSearchButton").count(), 1)
        self.assertEqual(page.locator(".header-utilities #headerAddButton").count(), 1)
        self.assertFalse(
            page.evaluate("document.documentElement.scrollWidth > window.innerWidth + 1")
        )

        page.locator(".brand-home").focus()
        page.keyboard.press("Tab")
        self.assertEqual(page.evaluate("document.activeElement.id"), "catalogButton")

        page.locator("#catalogButton").focus()
        page.keyboard.press("Tab")
        self.assertEqual(
            page.evaluate("document.activeElement.closest('#systemMenu')?.id"), "systemMenu"
        )

        page.set_viewport_size({"width": 390, "height": 844})
        self.assertFalse(
            page.evaluate("document.documentElement.scrollWidth > window.innerWidth + 1")
        )
        self.assertEqual(page.locator(".primary-nav > .nav-action").count(), 4)
        for selector in (
            "#homeButton",
            "#catalogButton",
            "#inboxButton",
            "#clubButton",
            "#headerSearchButton",
            "#headerAddButton",
            "#randomButton",
        ):
            box = page.locator(selector).bounding_box()
            self.assertIsNotNone(box, selector)
            self.assertGreaterEqual(box["height"], 44, selector)

    def test_mobile_home_restores_header_preview_and_broken_poster_flow(self) -> None:
        page = self.page

        def add_mobile_recovery_fixture(route) -> None:
            response = route.fetch()
            payload = response.json()
            item = dict(payload["items"][0])
            item.update(
                {
                    "title": "La insoportable levedad del ser y otras historias de medianoche",
                    "year": "1988",
                    "kind": "pelicula",
                    "description": (
                        "Una historia extensa para verificar que la sinopsis conserve una "
                        "lectura cómoda, visible y ordenada en una pantalla móvil angosta."
                    ),
                    "backdrop_image": "https://example.invalid/u2-p6-broken-backdrop.jpg",
                    "page_image": "https://example.invalid/u2-r6-broken-poster.jpg",
                    "directors": ["Philip Kaufman"],
                    "writers": ["Milan Kundera", "Jean-Claude Carrière"],
                    "cast": ["Daniel Day-Lewis", "Juliette Binoche"],
                }
            )
            payload["home"]["sections"] = [
                {
                    "id": "available",
                    "title": "Disponible esta noche",
                    "action": {"kind": "catalog", "label": "Ver colección", "filters": {}},
                    "items": [
                        {
                            "key": "available-long-title",
                            "origin": {"kind": "catalog"},
                            "item": item,
                            "reason": {"label": "Lista para ver", "detail": "Disponible."},
                        }
                    ],
                }
            ]
            route.fulfill(response=response, json=payload)

        page.route("**/api/items?*", add_mobile_recovery_fixture)
        page.set_viewport_size({"width": 390, "height": 844})
        self._open_and_wait_for_catalog(page)
        # IP3: sin consola inferior. Elegir el lomo del estante consulta la obra en el póster
        # y abre el panel «Sección seleccionada» bajo el buscador.
        page.locator('[data-home-section="available"] .home-shelf-tape').first.click()
        poster = page.locator('.home-consulted-poster[data-consulted-source="shelf:available"]')
        poster.wait_for()
        self.assertEqual(poster.get_attribute("data-consulted-key"), "available-long-title")
        self.assertEqual(page.locator(".spotlight-preview").count(), 0)
        self.assertEqual(page.locator("#homeSelectionSummary, .home-console-details").count(), 0)
        panel = page.locator("#homeSectionPanel")
        page.wait_for_function("!document.querySelector('#homeSectionPanel').hidden")
        self.assertIn("Disponible esta noche", panel.text_content())
        self.assertIn("1 título", panel.text_content())
        geometry = page.evaluate(
            """() => {
                const box = selector => document.querySelector(selector).getBoundingClientRect();
                const header = box('.app-header');
                const brand = box('.brand-lockup');
                const title = box('h1');
                const panel = box('#homeSectionPanel');
                return {
                    overflow: document.documentElement.scrollWidth - innerWidth,
                    headerHeight: header.height,
                    brandWidth: brand.width,
                    titleWidth: title.width,
                    titleHeight: title.height,
                    panelWidth: panel.width,
                    panelInside: panel.left >= 0 && panel.right <= innerWidth,
                };
            }"""
        )
        self.assertLessEqual(geometry["overflow"], 1)
        self.assertLess(geometry["headerHeight"], 230)
        self.assertGreater(geometry["brandWidth"], 320)
        self.assertGreater(geometry["titleWidth"], 300)
        self.assertLess(geometry["titleHeight"], 90)
        self.assertGreater(geometry["panelWidth"], 300)
        self.assertTrue(geometry["panelInside"])
        self.assertEqual(page.locator(".home-shelf-preview, #homeShelfPreview").count(), 0)
        actions = panel.get_by_role("button")
        self.assertEqual(actions.count(), 2)
        for action in actions.all():
            action_box = action.bounding_box()
            self.assertIsNotNone(action_box)
            self.assertGreaterEqual(action_box["height"], 44)

        # The fixed bottom navigation may overlap an action until the page scrolls, but it
        # must never cover one once it is brought to the middle of the screen.
        for action in actions.all():
            action.evaluate("element => element.scrollIntoView({block: 'center'})")
            self.assertTrue(
                action.evaluate(
                    """element => {
                        const box = element.getBoundingClientRect();
                        const hit = document.elementFromPoint(
                            box.left + box.width / 2, box.top + box.height / 2
                        );
                        return element === hit || element.contains(hit);
                    }"""
                )
            )

        page.set_viewport_size({"width": 320, "height": 720})
        self.assertFalse(
            page.evaluate("document.documentElement.scrollWidth > window.innerWidth + 1")
        )

    def test_mobile_touch_accessible_names_and_reduced_motion_survive_reflow(self) -> None:
        touch_context = self.browser.new_context(
            viewport={"width": 390, "height": 844},
            bypass_csp=True,
            has_touch=True,
            is_mobile=True,
            reduced_motion="reduce",
            storage_state=self.context.storage_state(),
        )
        touch_page = touch_context.new_page()

        def add_touch_gate_fixture(route) -> None:
            response = route.fetch()
            payload = response.json()
            items = payload.get("items") or []
            home = payload.get("home") or {}
            if len(items) >= 2:
                home["featured"] = [
                    {
                        "key": f"touch-featured-{index}",
                        "origin": {"kind": "catalog"},
                        "item": {
                            **items[index],
                            "id": f"touch-featured-item-{index}",
                            "title": f"Función táctil {index + 1}",
                        },
                        "reason": {"label": "Selección táctil", "detail": "Disponible."},
                    }
                    for index in range(2)
                ]
                home["hero"] = home["featured"][0]

                def shelf_entry(section_id: str, index: int) -> dict[str, Any]:
                    item = items[index % len(items)]
                    return {
                        "key": f"{section_id}-touch-{index}",
                        "origin": {"kind": "catalog"},
                        "item": {
                            **item,
                            "id": f"{section_id}-touch-item-{index}",
                            "title": f"{section_id.title()} obra {index + 1}",
                        },
                        "reason": {
                            "label": "Selección del archivo",
                            "detail": "Disponible para el gate táctil.",
                        },
                    }

                home["sections"] = [
                    {
                        "id": section_id,
                        "title": title,
                        "items": [shelf_entry(section_id, index) for index in range(6)],
                    }
                    for section_id, title in (
                        ("available", "Disponible esta noche"),
                        ("memory", "Tu archivo pide memoria"),
                    )
                ]
            payload["home"] = home
            route.fulfill(response=response, json=payload)

        try:
            touch_page.route("**/api/items?*", add_touch_gate_fixture)
            self._open_and_wait_for_catalog(touch_page)
            self.assertTrue(
                touch_page.evaluate("window.matchMedia('(prefers-reduced-motion: reduce)').matches")
            )

            playback_before = touch_page.evaluate("window.getHomePlaybackState()")
            # IP1: Inicio ya no rota solo. Con movimiento reducido (y sin él) la
            # consulta no cambia sin que la persona elija.
            self.assertTrue(touch_page.evaluate("typeof window.tickHomeAutoplay === 'undefined'"))
            touch_page.wait_for_timeout(300)
            self.assertEqual(touch_page.evaluate("window.getHomePlaybackState()"), playback_before)

            furniture = touch_page.get_by_role("region", name="Videoteca")
            self.assertTrue(furniture.is_visible())
            memory_spine = touch_page.locator('[data-home-section="memory"] .home-shelf-tape').nth(
                2
            )
            accessible_name = memory_spine.get_attribute("aria-label") or ""
            self.assertIn("Memory obra 3", accessible_name)
            self.assertIn("Opción 3", accessible_name)

            memory_spine.tap()
            # IP3: el póster consultado nombra la obra y el panel de sección nombra el estante.
            poster = touch_page.locator(".home-consulted-poster")
            self.assertEqual(poster.get_attribute("data-consulted-source"), "shelf:memory")
            self.assertEqual(memory_spine.get_attribute("aria-pressed"), "true")
            self.assertEqual(poster.get_attribute("data-consulted-key"), "memory-touch-2")
            self.assertIn(
                "Tu archivo pide memoria", touch_page.locator("#homeSectionPanel").text_content()
            )

            view_more = poster.get_by_role("button", name="Ver ficha de Memory obra 3", exact=True)
            view_more.tap()
            touch_page.wait_for_selector("#detailDrawer[open]")
            self.assertEqual(touch_page.evaluate("document.activeElement.id"), "closeDetail")
            touch_page.locator("#closeDetail").tap()
            touch_page.wait_for_selector("#detailDrawer:not([open])", state="hidden")

            for width, height in ((390, 844), (320, 720)):
                touch_page.set_viewport_size({"width": width, "height": height})
                self.assertFalse(
                    touch_page.evaluate(
                        "document.documentElement.scrollWidth > window.innerWidth + 1"
                    ),
                    width,
                )
                self.assertTrue(
                    touch_page.get_by_role("region", name="Videoteca").is_visible(),
                    width,
                )
                target_size = touch_page.locator(
                    '[data-home-section="memory"] .home-shelf-tape[aria-pressed="true"]'
                ).bounding_box()
                self.assertIsNotNone(target_size, width)
                self.assertGreaterEqual(target_size["width"], 44, width)
                self.assertGreaterEqual(target_size["height"], 44, width)
        finally:
            touch_context.close()

    def test_home_empty_payload_exposes_recovery_without_empty_furniture(self) -> None:
        page = self.page

        def empty_home(route) -> None:
            response = route.fetch()
            payload = response.json()
            home = payload.get("home") or {}
            home["featured"] = []
            home["sections"] = []
            payload["home"] = home
            route.fulfill(response=response, json=payload)

        page.route("**/api/items?*", empty_home)
        self._open_and_wait_for_catalog(page)

        self.assertTrue(page.locator(".spotlight-stage.is-empty").is_visible())
        self.assertEqual(page.locator("#homeConsultation").inner_text().strip(), "")
        self.assertEqual(
            page.locator("#homeSearchSlot label.hs-label").inner_text(),
            "Buscá la primera película que querés recordar",
        )
        self.assertEqual(page.locator("[data-playlist-entry]").count(), 0)
        self.assertTrue(page.locator("#homeEmpty").is_visible())
        self.assertTrue(page.locator("#homeFurniture").is_hidden())
        self.assertTrue(page.locator("#homeShelfCategories").is_hidden())
        # IP2: el buscador reemplaza el llamado principal; quedan dos acciones secundarias.
        self.assertTrue(page.locator("#homeSearchSlot input[role='combobox']").is_visible())
        self.assertEqual(
            page.locator("#homeEmpty button").all_inner_texts(),
            ["Importar lista", "Explorar Club"],
        )
        self.assertEqual(page.locator('#homeEmpty [data-click="home-empty-open"]').count(), 0)

    def test_home_single_category_long_content_and_broken_posters_remain_contained(
        self,
    ) -> None:
        page = self.page
        long_title = (
            "La extraordinaria e interminable historia del archivo que volvió de medianoche"
        )
        long_genre = "Ciencia ficción especulativa y memoria cinematográfica latinoamericana"

        def extreme_home(route) -> None:
            response = route.fetch()
            payload = response.json()
            item = {
                **payload["items"][0],
                "title": long_title,
                "genres": [long_genre, "Drama psicológico de expansión internacional"],
                "page_image": "https://example.invalid/r7b-broken-poster.jpg",
            }
            entry = {
                "key": "r7b-extreme-entry",
                "origin": {"kind": "catalog"},
                "item": item,
                "reason": {"label": "Selección del archivo", "detail": "Disponible."},
            }
            payload["home"]["featured"] = [entry]
            payload["home"]["sections"] = [
                {
                    "id": "r7b-single",
                    "title": "Una sola categoría con un nombre deliberadamente extenso",
                    "items": [entry],
                }
            ]
            route.fulfill(response=response, json=payload)

        page.route("**/api/items?*", extreme_home)
        page.set_viewport_size({"width": 1280, "height": 720})
        self._open_and_wait_for_catalog(page)

        self.assertEqual(page.locator(".home-shelf-bay").count(), 1)
        self.assertEqual(page.locator("#homeSections").get_attribute("data-bay-count"), "1")
        self.assertTrue(page.locator("#homeShelfCategories").is_hidden())
        self.assertFalse(
            page.evaluate("document.documentElement.scrollWidth > window.innerWidth + 1")
        )
        brand_metrics = page.locator("h1").evaluate(
            """element => ({
                clientWidth: element.clientWidth,
                scrollWidth: element.scrollWidth,
                lockupWidth: element.closest('.brand-lockup').clientWidth,
            })"""
        )
        self.assertLessEqual(
            brand_metrics["scrollWidth"],
            brand_metrics["clientWidth"] + 1,
            brand_metrics,
        )

        # IP3: la sugerencia del día es un único póster; el título largo se lee en su nombre
        # accesible y en el nombre del lomo, sin desbordar.
        daily_poster = page.locator('.home-consulted-poster[data-consulted-source="daily"]')
        self.assertEqual(
            daily_poster.get_by_role("button").get_attribute("aria-label"),
            f"Ver ficha de {long_title}",
        )
        self.assertEqual(page.locator(".spotlight-preview").count(), 0)
        self.assertIn(
            long_title,
            page.locator("[data-home-section] .home-shelf-tape").get_attribute("aria-label"),
        )

        # Let the browser's real network failures settle before replaying load/error
        # events. Otherwise a late error from example.invalid can race the synthetic
        # load below when this case runs as part of the complete browser suite.
        page.wait_for_function(
            """() => {
                const images = [...document.querySelectorAll('img')].filter(
                    image => (image.getAttribute('src') || '').includes('r7b-broken-poster')
                );
                return images.length >= 1 && images.every(image => image.hidden === true);
            }"""
        )

        self.assertEqual(page.locator(".spotlight-selector").count(), 1)
        marquee = page.locator(".spotlight-selector")
        self.assertEqual(
            marquee.locator(".spotlight-selector-heading").text_content(), "Sugerencia"
        )
        marquee_image = marquee.locator("[data-spotlight-image]")
        marquee_fallback = marquee.locator(".spotlight-poster-trigger > .spotlight-poster-fallback")
        marquee_image.dispatch_event("load")
        self.assertTrue(marquee_fallback.is_hidden())
        marquee_image.dispatch_event("error")
        self.assertTrue(marquee_image.is_hidden())
        self.assertTrue(marquee_fallback.is_visible())
        self.assertIn("sin portada", marquee_fallback.inner_text().casefold())

        # U4.6b: elegir un lomo reemplaza la consulta en el mismo póster y la misma consola.
        page.locator(".home-shelf-tape").first.click()
        page.locator('.home-consulted-poster[data-consulted-source="shelf:r7b-single"]').wait_for()
        self.assertEqual(page.locator(".spotlight-selector").count(), 1)
        section_panel = page.locator("#homeSectionPanel")
        page.wait_for_function("!document.querySelector('#homeSectionPanel').hidden")
        self.assertIn("deliberadamente extenso", section_panel.text_content())
        self.assertTrue(
            section_panel.evaluate(
                "el => el.scrollWidth <= el.clientWidth + 1"
                " && el.getBoundingClientRect().right <= innerWidth"
            )
        )

        consulted = page.locator(".home-consulted-poster")
        self.assertEqual(
            consulted.locator(".spotlight-selector-heading").text_content(), "Tu selección"
        )
        consulted_image = consulted.locator("[data-spotlight-image]")
        consulted_fallback = consulted.locator(".spotlight-poster-fallback")
        # El póster recién pintado resuelve su carga real (rota) de forma asíncrona; se espera
        # a que termine para que no pise los eventos sintéticos de abajo.
        consulted_image.evaluate(
            """img => img.complete || new Promise(resolve => {
                img.addEventListener('load', resolve, {once: true});
                img.addEventListener('error', resolve, {once: true});
            })"""
        )
        consulted_image.dispatch_event("load")
        self.assertTrue(consulted_fallback.is_hidden())
        consulted_image.dispatch_event("error")
        self.assertTrue(consulted_image.is_hidden())
        self.assertTrue(consulted_fallback.is_visible())

        for width, height in ((1440, 900), (1920, 1080)):
            page.set_viewport_size({"width": width, "height": height})
            self.assertFalse(
                page.evaluate("document.documentElement.scrollWidth > window.innerWidth + 1"),
                (width, height),
            )
            self.assertTrue(
                page.locator("h1").evaluate(
                    "element => element.scrollWidth <= element.clientWidth + 1"
                ),
                (width, height),
            )

    def test_header_utilities_open_collection_search_and_add(self) -> None:
        page = self.page
        self._open_and_wait_for_catalog(page)

        # IP2: en Inicio «Buscar» enfoca el campo del mostrador y no cambia de vista.
        click_desktop_menu_action(page, "search")
        page.wait_for_function(
            "document.activeElement.matches('#homeSearchSlot input[role=\"combobox\"]')"
        )
        self.assertTrue(page.locator("#homeView").is_visible())
        self.assertTrue(page.locator("#collectionView").is_hidden())

        click_desktop_menu_action(page, "add")
        page.wait_for_selector("#collectionView:not([hidden])")
        page.wait_for_function("document.activeElement.id === 'query'")
        self.assertEqual(page.locator("#collectionView").get_attribute("data-search-mode"), "add")

        # Fuera de Inicio, «Buscar» sigue abriendo la búsqueda de Colección.
        page.locator(".brand-home").click()
        page.wait_for_selector("#homeView:not([hidden])")
        page.wait_for_function("document.querySelector('#stats').textContent.includes('2 obras')")
        page.locator("#catalogButton").click()
        page.wait_for_selector("#collectionView:not([hidden])")
        click_desktop_menu_action(page, "search")
        page.wait_for_function("document.activeElement.id === 'query'")
        self.assertTrue(page.locator("#collectionView").is_visible())

    def test_collection_task_modes_and_history(self) -> None:
        page = self.page
        self._open_and_wait_for_catalog(page)
        page.route(
            "**/api/search?*",
            lambda route: route.fulfill(json={"results": [], "catalog": {"results": []}}),
        )
        page.locator("#catalogButton").click()
        collection = page.locator("#collectionView")
        self.assertEqual(collection.get_attribute("data-search-mode"), "browse")
        self.assertTrue(page.locator(".search-main").is_visible())
        self.assertNotIn("mode=", page.url)

        page.locator("#openCollectionFilters").click()
        first_status = page.locator("#statusQuickFilters button").first
        first_status.click()
        selected_status = first_status.get_attribute("data-value")
        page.locator("#applyCollectionFilters").click()
        self.assertIn(f"status={selected_status}", page.url)

        page.locator("#query").focus()
        page.locator("#query").fill("Heat")
        page.evaluate("window.scrollTo(0, 180)")
        page.locator("#searchButton").click()
        page.wait_for_function("new URL(location.href).searchParams.get('q') === 'Heat'")
        page.wait_for_function("!document.querySelector('#searchButton').disabled")
        # Clicking a partly clipped Add button scrolls it into view first.
        page.locator("#collectionAddButton").scroll_into_view_if_needed()
        search_scroll = page.evaluate("window.scrollY")

        page.locator('#collectionModeTabs [data-mode="add"]').click()
        self.assertEqual(collection.get_attribute("data-search-mode"), "add")
        self.assertIn("mode=add", page.url)
        self.assertNotIn("status=", page.url)
        page.wait_for_function("document.activeElement.id === 'query'")

        page.go_back()
        page.wait_for_function(
            "document.querySelector('#collectionView').dataset.searchMode === 'search'"
        )
        self.assertEqual(page.locator("#query").input_value(), "Heat")
        self.assertIn(f"status={selected_status}", page.url)
        page.wait_for_function("document.activeElement.id === 'collectionAddButton'")
        self.assertAlmostEqual(page.evaluate("window.scrollY"), search_scroll, delta=2)

    def test_home_marquee_shows_the_available_billboard_label_and_decorative_ambience(
        self,
    ) -> None:
        page = self.page
        marquee_featured: list[dict[str, Any]] = []

        def add_marquee_items(route) -> None:
            response = route.fetch()
            payload = response.json()
            items = payload.get("items") or []
            home = payload.get("home") or {}
            if items:
                home["featured"] = [
                    {
                        "key": f"marquee-{index}",
                        "origin": {"kind": "catalog"},
                        "item": {
                            **items[index % len(items)],
                            "id": f"marquee-item-{index}",
                            "title": f"Cartelera {index + 1}",
                            "page_image": "https://example.invalid/marquee-test-poster.svg",
                        },
                    }
                    for index in range(6)
                ]
                home["limits"] = {**(home.get("limits") or {}), "featured_items": 6}
                marquee_featured[:] = home["featured"]
            payload["home"] = home
            route.fulfill(response=response, json=payload)

        def serve_marquee_date(route) -> None:
            response = route.fetch()
            payload = response.json()
            requested_date = route.request.url.split("date=", 1)[1].split("&", 1)[0]
            payload["generated_for"] = requested_date
            payload["featured"] = marquee_featured
            payload["limits"] = {**(payload.get("limits") or {}), "featured_items": 6}
            route.fulfill(response=response, json=payload)

        page.route("**/api/items?*", add_marquee_items)
        page.route("**/api/home?*", serve_marquee_date)
        page.route(
            "**/image-cache?*",
            lambda route: route.fulfill(
                status=200,
                content_type="image/svg+xml",
                body=(
                    '<svg xmlns="http://www.w3.org/2000/svg" width="600" height="900" '
                    'viewBox="0 0 600 900"><rect width="600" height="900" fill="#101727"/>'
                    '<rect x="12" y="12" width="576" height="876" fill="none" '
                    'stroke="#efb83e" stroke-width="24"/><path d="M0 0L600 900M600 0L0 900" '
                    'stroke="#20d7df" stroke-width="18"/><circle cx="300" cy="420" '
                    'r="130" fill="#ff2e95"/><text x="300" y="760" text-anchor="middle" '
                    'fill="white" font-size="54">POSTER</text></svg>'
                ),
            ),
        )
        self._open_and_wait_for_catalog(page)
        probe = Path(__file__).with_name("home_visual_metrics.js").read_text(encoding="utf-8")
        for width, height in ((1280, 1280), (1440, 1280), (1920, 1280)):
            page.set_viewport_size({"width": width, "height": height})
            metrics = page.evaluate(probe)
            # IP3: sin tabla de programación ni consola; buscador a la izquierda, un único
            # póster a la derecha (+20 %: clamp(248px, 16.3vw, 328px)) y los estantes debajo.
            self.assertEqual(metrics["retiredCount"], 0)
            self.assertLessEqual(metrics["overflow"], 1)
            self.assertEqual(metrics["posterCount"], 1)
            self.assertEqual(metrics["searchFieldCount"], 1)
            self.assertTrue(metrics["searchBesidePoster"], metrics)
            self.assertFalse(metrics["searchOverlapsPoster"], metrics)
            self.assertEqual(metrics["consoleCount"], 0, metrics)
            self.assertTrue(metrics["posterAboveShelves"], metrics)
            self.assertAlmostEqual(
                metrics["posterWidth"], min(328, max(248, width * 0.163)), delta=1, msg=metrics
            )
            self.assertAlmostEqual(
                metrics["posterHeight"] / metrics["posterWidth"], 436 / 274, delta=0.01
            )
            # En reposo (Sugerencia) el panel explica el contexto bajo el campo.
            self.assertTrue(metrics["sectionPanelVisible"], metrics)
            self.assertTrue(metrics["sectionPanelBelowField"], metrics)
            self.assertTrue(metrics["sectionPanelInsideSlot"], metrics)
            self.assertFalse(metrics["sectionPanelOverlapsPoster"], metrics)
        self.assertEqual(
            page.locator("#spotlightTitle").inner_text().strip().casefold(), "buscar y consultar"
        )
        self.assertTrue(page.locator(".spotlight-ambience").is_hidden())
        self.assertEqual(page.locator(".spotlight-preview-signal").count(), 0)
        self.assertEqual(page.locator(".spotlight-selector-options").count(), 0)
        selector = page.locator(".spotlight-selector")
        heading = selector.locator(".spotlight-selector-heading")
        bounds = selector.bounding_box()
        label = heading.bounding_box()
        self.assertAlmostEqual(
            label["x"] + label["width"] / 2, bounds["x"] + bounds["width"] / 2, delta=1
        )
        self.assertEqual(
            selector.locator(".spotlight-poster").evaluate(
                "node => getComputedStyle(node).objectFit"
            ),
            "contain",
        )
        # La sugerencia del día es la primera obra programada; elegir un lomo la reemplaza
        # en el mismo póster, y los controles Hoy/Ayer ya no existen.
        self.assertEqual(heading.text_content(), "Sugerencia")
        self.assertEqual(
            page.locator(".home-consulted-poster")
            .get_by_role("button")
            .get_attribute("aria-label"),
            "Ver ficha de Cartelera 1",
        )
        self.assertEqual(
            page.locator(
                '[data-click^="home-date-"], #homeDateStatus, .spotlight-playlist-head'
            ).count(),
            0,
        )
        page.locator(".home-shelf-tape").first.click()
        page.wait_for_function(
            "document.querySelector('.spotlight-selector-heading span')?.textContent.trim() "
            "=== 'Tu selección'"
        )
        self.assertEqual(page.locator(".spotlight-selector").count(), 1)

    def test_home_low_desktop_fits_spine_and_tall_desktop_preserves_geometry(self) -> None:
        page = self.page
        self._open_and_wait_for_catalog(page)
        probe = Path(__file__).with_name("home_visual_metrics.js").read_text(encoding="utf-8")
        for width, height in ((1280, 800), (1440, 900), (1920, 950), (1920, 1280)):
            with self.subTest(width=width, height=height):
                page.set_viewport_size({"width": width, "height": height})
                spine = page.locator(".home-shelf-tape").first.bounding_box()
                self.assertIsNotNone(spine)
                self.assertAlmostEqual(page.evaluate(probe)["contactGap"], 2, delta=1)
                if height < 1000:
                    self.assertGreaterEqual(spine["y"], 0)
                    self.assertLessEqual(spine["y"] + spine["height"], height)
                else:
                    poster_width = page.locator(".spotlight-layout").evaluate(
                        "element => parseFloat("
                        "getComputedStyle(element).gridTemplateColumns.split(' ').pop())"
                    )
                    self.assertAlmostEqual(poster_width, 1920 * 0.163, delta=1)
                    self.assertAlmostEqual(spine["height"], 348, delta=1)

    def test_home_typography_is_local_scoped_and_works_with_csp(self) -> None:
        # Fresh context: exercise the real CSP, not the shared bypass used by other tests.
        context = self.browser.new_context(storage_state=self.context.storage_state())
        try:
            page = context.new_page()
            page.goto(self.base_url)
            page.locator('#stats:has-text("2 obras")').wait_for()
            page.locator(".vhs-spine-title").first.wait_for()
            page.evaluate("document.fonts.ready")
            for name in (
                "barlow-condensed-600-latin",
                "ibm-plex-mono-400-latin",
                "oswald-400-latin",
            ):
                response = page.request.get(f"{self.base_url}/static/fonts/{name}.woff2")
                self.assertEqual(response.status, 200)
                self.assertEqual(response.headers["content-type"], "font/woff2")
            # IP3: al elegir un lomo aparece el panel «Sección seleccionada» bajo el campo.
            page.locator(".home-shelf-tape").first.click()
            page.wait_for_function("!document.querySelector('#homeSectionPanel').hidden")
            session = context.new_cdp_session(page)
            session.send("DOM.enable")
            session.send("CSS.enable")
            root = session.send("DOM.getDocument")["root"]["nodeId"]
            for selector, family, weight in (
                (".vhs-spine-title", "Barlow Condensed", "600"),
                (".home-shelf-bay-plaque > span", "Oswald", "400"),
                (".home-shelf-bay-plaque > small", "IBM Plex Mono", "400"),
                ("#homeSectionPanelTitle", "Oswald", "400"),
            ):
                element = page.locator(selector).first
                element.evaluate("el => el.textContent = 'ÁÉÍÓÚÜÑ áéíóúüñ ¿Año? 2026 Łódź'")
                page.evaluate("document.fonts.ready")
                node = session.send("DOM.querySelector", {"nodeId": root, "selector": selector})
                fonts = session.send("CSS.getPlatformFontsForNode", {"nodeId": node["nodeId"]})
                self.assertTrue(fonts["fonts"])
                self.assertTrue(all(font["isCustomFont"] for font in fonts["fonts"]), fonts)
                self.assertTrue(all(family in font["familyName"] for font in fonts["fonts"]))
                self.assertEqual(element.evaluate("el => getComputedStyle(el).fontWeight"), weight)
                self.assertEqual(element.evaluate("el => getComputedStyle(el).fontStyle"), "normal")
            self.assertNotIn(
                "Barlow", page.locator("h1").evaluate("el => getComputedStyle(el).fontFamily")
            )
            font_urls = page.evaluate(
                "performance.getEntriesByType('resource').filter(e => e.name.endsWith('.woff2'))"
                ".map(e => e.name)"
            )
            self.assertTrue(font_urls)
            self.assertTrue(
                all(url.startswith(self.base_url + "/static/fonts/") for url in font_urls)
            )
            for width in (1920, 1440, 1280, 720, 390, 320):
                page.set_viewport_size({"width": width, "height": 900})
                self.assertFalse(
                    page.evaluate("document.documentElement.scrollWidth > innerWidth + 1")
                )
        finally:
            context.close()

    def test_home_font_failure_keeps_text_and_navigation_usable(self) -> None:
        page = self.page
        page.route("**/*.woff2", lambda route: route.abort())
        self._open_and_wait_for_catalog(page)
        page.evaluate("document.fonts.ready")
        self.assertFalse(page.evaluate("document.fonts.check('600 16px \"Barlow Condensed\"')"))
        self.assertFalse(page.evaluate("document.fonts.check('400 16px \"Oswald\"')"))
        for width in (1280, 390, 320):
            page.set_viewport_size({"width": width, "height": 900})
            title = page.locator(".vhs-spine-title").first
            self.assertTrue(title.is_visible())
            self.assertTrue(title.inner_text())
            plaque = page.locator(".home-shelf-bay-plaque").first
            self.assertTrue(plaque.is_visible())
            self.assertTrue(plaque.inner_text())
            self.assertFalse(page.evaluate("document.documentElement.scrollWidth > innerWidth + 1"))
        page.locator(".home-shelf-tape").first.focus()
        page.keyboard.press("Enter")
        self.assertTrue(
            page.locator(".home-consulted-poster")
            .get_attribute("data-consulted-source")
            .startswith("shelf:")
        )
        self.assertTrue(page.locator("#homeSectionPanelTitle").is_visible())

    def test_home_material_plaques_and_inset_spines_keep_geometry_on_desktop_and_mobile(
        self,
    ) -> None:
        page = self.page
        label = 'Colección "Noches del archivo" & otras historias para volver a descubrir'

        def add_long_category(route) -> None:
            response = route.fetch()
            payload = response.json()
            payload["home"]["sections"] = [
                {
                    "id": "plaque-review",
                    "title": label,
                    "items": [
                        {
                            "key": "plaque-item",
                            "origin": {"kind": "catalog"},
                            "item": payload["items"][0],
                        }
                    ],
                }
            ]
            route.fulfill(response=response, json=payload)

        page.route("**/api/items?*", add_long_category)
        page.set_viewport_size({"width": 1440, "height": 900})
        self._open_and_wait_for_catalog(page)
        page.evaluate("document.fonts.ready")
        plaque = page.locator(".home-shelf-bay-plaque").first
        self.assertEqual(plaque.get_attribute("title"), label)
        self.assertEqual(plaque.locator("span").text_content(), label)
        self.assertIn(
            "home-category-plaque-inset-v1.png",
            plaque.evaluate("node => getComputedStyle(node, '::before').backgroundImage"),
        )
        self.assertIn(
            "Oswald", plaque.locator("span").evaluate("node => getComputedStyle(node).fontFamily")
        )
        self.assertEqual(
            plaque.locator("span").evaluate("node => getComputedStyle(node).fontWeight"), "400"
        )
        probe = Path(__file__).with_name("home_visual_metrics.js").read_text(encoding="utf-8")
        for width in (1280, 1440, 1920, 390, 320):
            page.set_viewport_size({"width": width, "height": 1280})
            metrics = page.evaluate(probe)
            self.assertLessEqual(metrics["overflow"], 1, metrics)
            # Desktop gives the space of the retired Videoteca row to the spines.
            self.assertAlmostEqual(metrics["spineHeight"], 348 if width > 860 else 308, delta=1)
            self.assertAlmostEqual(metrics["plateHeight"], 54, delta=1)
            self.assertGreaterEqual(metrics["plateGap"], 0, metrics)
            self.assertEqual(metrics["spineTransform"], "none", metrics)
            if width > 860:
                self.assertAlmostEqual(metrics["contactGap"], 2, delta=1)
            self.assertEqual(plaque.locator("span").text_content(), label)
        page.set_viewport_size({"width": 1440, "height": 900})
        page.locator(".home-shelf-tape").first.click()
        metrics = page.evaluate(probe)
        self.assertEqual(metrics["spineTransform"], "none")
        self.assertAlmostEqual(metrics["contactGap"], 2, delta=1)

    def test_home_poster_replaces_dots_and_keeps_keyboard_navigation(self) -> None:
        page = self.page

        def add_second_featured(route) -> None:
            response = route.fetch()
            payload = response.json()
            home = payload.get("home") or {}
            items = payload.get("items") or []
            if len(items) >= 2:
                home["featured"] = [
                    {
                        "key": "browser-selector-heat",
                        "item": items[0],
                        "origin": {"kind": "catalog"},
                        "reason": {
                            "label": "Función destacada",
                            "detail": "Disponible para la prueba del selector.",
                        },
                    },
                    {
                        "key": "browser-selector-alternate",
                        "item": items[1],
                        "origin": {"kind": "catalog"},
                        "reason": {
                            "label": "Otra función disponible",
                            "detail": "Alternativa para la prueba del selector.",
                        },
                    },
                ]
                home["hero"] = home["featured"][0]
            route.fulfill(response=response, json=payload)

        page.route("**/api/items?*", add_second_featured)
        self._open_and_wait_for_catalog(page)
        # IP1: ya no hay puntos ni selector de recomendaciones. El póster es uno solo, con un
        # único botón hacia la ficha, y las sugerencias se recorren con el teclado desde el
        # campo de búsqueda (combobox).
        self.assertEqual(page.locator(".spotlight-selector-option").count(), 0)
        self.assertEqual(page.locator('[data-click="spotlight-select"]').count(), 0)
        self.assertEqual(page.locator("#spotlight-navigation-help").count(), 0)
        self.assertEqual(page.locator(".spotlight-selector button").count(), 1)
        self.assertEqual(page.locator(".spotlight-signal-wave").count(), 0)
        poster = page.locator(".home-consulted-poster")
        self.assertEqual(poster.locator(".spotlight-selector-heading").text_content(), "Sugerencia")
        self.assertEqual(poster.get_attribute("data-consulted-key"), "browser-selector-heat")

        field = page.locator("#homeSearchSlot input[role='combobox']")
        field.focus()
        rows = page.locator("#homeSearchSlot [role='option']")
        self.assertEqual(field.get_attribute("aria-expanded"), "true")
        self.assertEqual(rows.count(), 2)
        selected_before = page.evaluate("window.getHomePlaybackState().selectedEntryKey")
        page.keyboard.press("ArrowDown")
        self.assertEqual(rows.nth(0).get_attribute("aria-selected"), "true")
        self.assertEqual(
            field.get_attribute("aria-activedescendant"), rows.nth(0).get_attribute("id")
        )
        self.assertEqual(poster.get_attribute("data-consulted-key"), selected_before)
        page.keyboard.press("ArrowDown")
        self.assertEqual(
            field.get_attribute("aria-activedescendant"), rows.nth(1).get_attribute("id")
        )
        self.assertEqual(poster.get_attribute("data-consulted-key"), "browser-selector-alternate")
        self.assertEqual(poster.locator(".spotlight-selector-heading").text_content(), "Resultado")
        for key, expected in (("ArrowDown", 0), ("ArrowUp", 1), ("ArrowUp", 0)):
            page.keyboard.press(key)
            self.assertEqual(
                field.get_attribute("aria-activedescendant"), rows.nth(expected).get_attribute("id")
            )
        # El foco no sale del campo mientras se recorre la lista.
        self.assertEqual(page.evaluate("document.activeElement.getAttribute('role')"), "combobox")
        page.keyboard.press("ArrowDown")
        page.keyboard.press("Escape")
        self.assertEqual(poster.get_attribute("data-consulted-key"), "browser-selector-heat")
        self.assertEqual(poster.locator(".spotlight-selector-heading").text_content(), "Sugerencia")
        self.assertEqual(page.evaluate("window.getHomePlaybackState().selectionSource"), "daily")

        # El póster sigue siendo operable por teclado y lleva a la ficha.
        page.locator(
            '.spotlight-poster-trigger[data-click="open-detail-with-case-transition"]'
        ).focus()
        page.keyboard.press("Enter")
        page.wait_for_selector("#detailDrawer[open]")
        page.keyboard.press("Escape")
        page.wait_for_selector("#detailDrawer:not([open])", state="hidden")

        page.set_viewport_size({"width": 390, "height": 844})
        self.assertEqual(page.locator(".spotlight-selector").count(), 1)
        self.assertTrue(field.is_visible())
        self.assertFalse(
            page.evaluate("document.documentElement.scrollWidth > window.innerWidth + 1")
        )

    def test_home_suggestions_cap_and_manual_selection_survive_without_autoplay(self) -> None:
        page = self.page

        def add_playlist_features(route) -> None:
            response = route.fetch()
            payload = response.json()
            items = payload.get("items") or []
            home = payload.get("home") or {}
            if len(items) >= 2:
                titles = ("Heat", "Akira", "Videodrome", "Paris, Texas", "Possession", "Cure")
                home["featured"] = [
                    {
                        "key": f"playlist-{index}",
                        "origin": {"kind": "catalog"},
                        "item": {
                            **items[index % 2],
                            "id": f"playlist-item-{index}",
                            "title": title,
                            "directors": [f"Director {index + 1}"],
                            "year": str(1981 + index),
                            "duration_minutes": 96 + index,
                        },
                    }
                    for index, title in enumerate(titles)
                ]
                home["limits"] = {**(home.get("limits") or {}), "featured_items": 6}
            payload["home"] = home
            route.fulfill(response=response, json=payload)

        page.route("**/api/items?*", add_playlist_features)
        self._open_and_wait_for_catalog(page)

        # IP1: la tabla de programación (columnas, índice, fila «en el aire») se retiró.
        # Con seis obras programadas, el campo vacío ofrece como máximo cinco sugerencias,
        # en el orden del día, con título y año legibles.
        self.assertEqual(page.locator("[data-playlist-entry], .spotlight-playlist").count(), 0)
        field = page.locator("#homeSearchSlot input[role='combobox']")
        field.focus()
        rows = page.locator("#homeSearchSlot .hs-suggestion")
        self.assertEqual(rows.count(), 5)
        self.assertEqual(
            [text.split("\n")[0].strip() for text in rows.all_inner_texts()],
            ["Heat", "Akira", "Videodrome", "Paris, Texas", "Possession"],
        )
        self.assertIn("1982", rows.nth(1).inner_text())

        # Elegir una sugerencia con el teclado la consulta en el póster y nada la cambia sola.
        page.keyboard.press("ArrowDown")
        page.keyboard.press("ArrowDown")
        poster = page.locator(".home-consulted-poster")
        self.assertEqual(poster.get_attribute("data-consulted-key"), "playlist-1")
        before = page.evaluate("window.getHomePlaybackState()")
        self.assertEqual(before["selectedEntryKey"], "playlist-1")
        self.assertEqual(before["selectionSource"], "preview")
        self.assertTrue(page.evaluate("typeof window.tickHomeAutoplay === 'undefined'"))
        page.wait_for_timeout(600)
        self.assertEqual(page.evaluate("window.getHomePlaybackState()"), before)
        self.assertEqual(poster.get_attribute("data-consulted-key"), "playlist-1")
        self.assertEqual(page.evaluate("document.activeElement.getAttribute('role')"), "combobox")

        page.keyboard.press("Enter")
        page.wait_for_selector("#detailDrawer[open]")
        self.assertEqual(page.evaluate("document.activeElement.id"), "closeDetail")
        page.locator("#closeDetail").click()
        page.wait_for_selector("#detailDrawer:not([open])", state="hidden")

        page.locator("#catalogButton").click()
        page.wait_for_selector("#collectionView:not([hidden])")
        page.wait_for_timeout(300)
        hidden_state = page.evaluate("window.getHomePlaybackState()")
        self.assertEqual(hidden_state["selectedEntryKey"], before["selectedEntryKey"])

        page.goto(BrowserInterfaceTests.base_url)
        page.wait_for_selector("#homeView:not([hidden])")
        page.set_viewport_size({"width": 1280, "height": 720})
        # U4.6b: measure Home once it is drawn. Right after it shows, the search desk and
        # the poster are still missing and the page reads shorter than it is.
        page.wait_for_selector("#homeSearchSlot input[role='combobox']")
        page.wait_for_selector(".home-consulted-poster [data-home-focus=consultation-poster]")
        home_metrics = """() => ({
            viewport: window.innerHeight,
            page: document.documentElement.scrollHeight,
            header: document.querySelector('.app-header')?.getBoundingClientRect().height || 0,
            spotlight: document.querySelector('#spotlight')?.getBoundingClientRect().height || 0,
            categories: document.querySelector(
                '#homeShelfCategories'
            )?.getBoundingClientRect().height || 0,
            sections: document.querySelector('#homeSections')?.getBoundingClientRect().height || 0
        })"""
        viewport_metrics = page.evaluate(home_metrics)
        # Decisión del owner 2026-12-10: el mostrador se compacta en escritorios bajos.
        self.assertGreater(viewport_metrics["page"], viewport_metrics["viewport"])
        blocks = sum(
            viewport_metrics[name] for name in ("header", "spotlight", "categories", "sections")
        )
        # Beyond those four blocks the page only adds the videotheque heading and the
        # spacing around them, 90 px when this was written.
        self.assertLessEqual(viewport_metrics["page"], blocks + 120, viewport_metrics)
        page.set_viewport_size({"width": 1280, "height": 1000})
        page.wait_for_timeout(150)
        taller_metrics = page.evaluate(home_metrics)
        self.assertLessEqual(
            viewport_metrics["spotlight"],
            taller_metrics["spotlight"] + 1,
            (viewport_metrics, taller_metrics),
        )

    def test_desktop_menu_duplicate_commands_close_details_and_navigate(self) -> None:
        page = self.page

        def open_menu() -> None:
            open_desktop_menu(page)
            self.assertTrue(page.locator("#systemMenu").get_attribute("open") is not None)

        self._open_and_wait_for_catalog(page)
        open_menu()
        page.locator('[data-click="menu-inbox"]').click()
        page.wait_for_selector("#inboxView:not([hidden])")
        self.assertIsNone(page.locator("#systemMenu").get_attribute("open"))

        page.goto(BrowserInterfaceTests.base_url)
        page.wait_for_selector("#homeView:not([hidden])")
        open_menu()
        page.locator('[data-click="menu-club"]').click()
        page.wait_for_selector("#clubView:not([hidden])")
        self.assertIsNone(page.locator("#systemMenu").get_attribute("open"))

        page.goto(BrowserInterfaceTests.base_url)
        page.wait_for_selector("#homeView:not([hidden])")
        open_menu()
        page.locator('[data-click="menu-search"]').click()
        # En Inicio «Buscar» enfoca el campo del mostrador (IP2) y el menú se cierra igual.
        page.wait_for_function(
            "document.activeElement.matches('#homeSearchSlot input[role=\"combobox\"]')"
        )
        self.assertIsNone(page.locator("#systemMenu").get_attribute("open"))

        page.goto(BrowserInterfaceTests.base_url)
        page.wait_for_selector("#homeView:not([hidden])")
        open_menu()
        page.locator('[data-click="menu-add"]').click()
        page.wait_for_selector("#collectionView:not([hidden])")
        self.assertIsNone(page.locator("#systemMenu").get_attribute("open"))

    def test_opening_the_menu_waits_for_a_slow_first_load(self) -> None:
        # The router closes the system menu when it restores the route after the
        # first catalog load. A menu opened before that closes under the next
        # click -- which used to fail the tests above whenever the machine was slow
        # enough for the load to lose the race. Delaying the load makes the race
        # certain, so the helpers cannot quietly stop waiting.
        page = self.page

        def slow_catalog(route) -> None:
            time.sleep(1.5)
            route.continue_()

        page.route("**/api/items*", slow_catalog)
        page.goto(BrowserInterfaceTests.base_url)
        page.wait_for_selector("#homeView:not([hidden])")

        click_desktop_menu_action(page, "club")

        page.wait_for_selector("#clubView:not([hidden])")

    def test_home_shelves_use_existing_sections_with_keyboard_preview_and_touch_scroll(
        self,
    ) -> None:
        page = self.page

        def add_home_shelves(route) -> None:
            response = route.fetch()
            payload = response.json()
            items = payload.get("items") or []
            home = payload.get("home") or {}
            if len(items) >= 2:
                home["sections"] = [
                    {
                        "id": "available",
                        "eyebrow": "Para ver ahora",
                        "title": "Disponible esta noche",
                        "description": (
                            "Pendientes que tu biblioteca física confirma como disponibles."
                        ),
                        "action": {
                            "kind": "catalog",
                            "label": "Ver colección",
                            "filters": {
                                "status": ["to_watch"],
                                "availability": ["available"],
                            },
                        },
                        "items": [
                            {
                                "key": "available-heat",
                                "origin": {"kind": "catalog"},
                                "item": items[0],
                                "reason": {
                                    "label": "Lista para ver",
                                    "detail": "El inventario confirma que está disponible.",
                                },
                            },
                            {
                                "key": "available-akira",
                                "origin": {"kind": "catalog"},
                                "item": items[1],
                                "reason": {
                                    "label": "Lista para ver",
                                    "detail": "El inventario confirma que está disponible.",
                                },
                            },
                            # Padding entries: real spines are narrow, so a couple
                            # of them may not overflow a mobile viewport on their
                            # own. More entries make the horizontal-scroll
                            # assertion below meaningful regardless of width.
                            *(
                                {
                                    "key": f"available-padding-{padding_index}",
                                    "origin": {"kind": "catalog"},
                                    "item": items[padding_index % 2],
                                    "reason": {
                                        "label": "Lista para ver",
                                        "detail": "El inventario confirma que está disponible.",
                                    },
                                }
                                for padding_index in range(6)
                            ),
                        ],
                    }
                ]
            payload["home"] = home
            route.fulfill(response=response, json=payload)

        page.route("**/api/items?*", add_home_shelves)
        self._open_and_wait_for_catalog(page)
        self.assertEqual(page.locator(".home-shelf-bay").count(), 1)
        self.assertEqual(page.locator(".home-shelf-scroll-control").count(), 0)
        shelf = page.locator('[data-home-section="available"] .home-shelf-tape')
        self.assertEqual(shelf.count(), 8)
        self.assertEqual(shelf.nth(0).get_attribute("tabindex"), "0")
        self.assertEqual(shelf.nth(1).get_attribute("tabindex"), "-1")
        self.assertEqual(shelf.nth(0).get_attribute("data-vhs-state"), "closed")
        self.assertEqual(shelf.nth(1).get_attribute("data-vhs-state"), "closed")
        # U5 selects only on deliberate input, never by initial roving tabindex.
        self.assertEqual(page.locator("[data-home-shelf-preview]").count(), 0)
        self.assertEqual(page.locator(".home-shelf-preview-frame").count(), 0)

        shelf.nth(0).focus()
        page.keyboard.press("ArrowRight")

        self.assertEqual(
            page.evaluate("document.activeElement.dataset.entryKey"), "available-akira"
        )
        self.assertEqual(shelf.nth(1).get_attribute("aria-pressed"), "true")
        self.assertEqual(shelf.nth(1).get_attribute("data-vhs-state"), "selected")
        wait_for_consulted_title(page, "Akira")
        self.assertEqual(
            page.locator(".home-consulted-poster").get_attribute("data-consulted-source"),
            "shelf:available",
        )
        state_before_tab = page.evaluate("window.getHomePlaybackState()")
        page.keyboard.press("Tab")
        self.assertEqual(page.evaluate("window.getHomePlaybackState()"), state_before_tab)

        shelf.nth(0).click()
        wait_for_consulted_title(page, "Heat")
        page.set_viewport_size({"width": 390, "height": 844})
        self.assertEqual(
            page.locator(".home-shelf-rail").evaluate(
                "element => getComputedStyle(element).overflowX"
            ),
            "auto",
        )
        self.assertTrue(
            page.locator(".home-shelf-rail").evaluate(
                "element => element.scrollWidth > element.clientWidth"
            )
        )
        self.assertFalse(
            page.evaluate("document.documentElement.scrollWidth > window.innerWidth + 1")
        )
        page.emulate_media(reduced_motion="reduce")
        self.assertEqual(
            shelf.nth(0).evaluate("element => getComputedStyle(element).transitionDuration"),
            "0s",
        )

    def test_home_spines_keep_vhs_signature_and_accessible_real_type_and_title(self) -> None:
        page = self.page
        titles = [
            "Heat",
            "Ñ" * 22,
            "Ó" * 23,
            "A" * 36,
            "B" * 37,
            'Una noche "especial" <img src=x onerror="alert(1)"> & otra historia',
        ]
        kinds = ["pelicula", "serie", "anime", "documental", "obra", "serie"]

        def add_spine_variants(route) -> None:
            response = route.fetch()
            payload = response.json()
            item = next(item for item in payload["items"] if item["id"] == "heat")
            payload["home"]["sections"] = [
                {
                    "id": "spine-variants",
                    "title": "Lomos de prueba",
                    "items": [
                        {
                            "key": f"spine-variant-{index}",
                            "origin": {"kind": "catalog"},
                            "item": {**item, "title": title, "kind": kinds[index]},
                        }
                        for index, title in enumerate(titles)
                    ],
                }
            ]
            route.fulfill(response=response, json=payload)

        page.route("**/api/items?*", add_spine_variants)
        self._open_and_wait_for_catalog(page)
        spines = page.locator('[data-home-section="spine-variants"] .home-shelf-tape')
        self.assertEqual(spines.count(), len(titles))
        self.assertEqual(
            spines.evaluate_all("elements => elements.map(node => node.dataset.titleLength)"),
            ["short", "short", "long", "long", "xlong", "xlong"],
        )
        for index, title in enumerate(titles):
            with self.subTest(title=title):
                spine = spines.nth(index)
                self.assertEqual(spine.get_attribute("title"), title)
                self.assertEqual(spine.locator(".vhs-spine-title").text_content(), title)
                self.assertIn(
                    f"{title}. 1995. Tipo: {kinds[index]}.", spine.get_attribute("aria-label")
                )
                self.assertEqual(spine.locator(".vhs-spine-year").text_content(), "1995")
                self.assertEqual(spine.locator(".vhs-spine-format").text_content(), "VHS")
                self.assertEqual(
                    spine.locator(".vhs-spine-meta").get_attribute("aria-hidden"), "true"
                )
                self.assertEqual(spine.locator("img").count(), 0)
                self.assertIsNone(spine.get_attribute("onerror"))
        spines.first.click()
        poster = page.locator(
            '.home-consulted-poster[data-consulted-source="shelf:spine-variants"]'
        )
        poster.get_by_role("button", name=re.compile("^Ver ficha de ")).click()
        page.wait_for_selector("#detailDrawer[open]")
        self.assertIn("película", page.locator("#detailDrawer").inner_text().lower())

    def test_home_shelf_furniture_has_four_bays_real_overflow_and_wheel_limits(self) -> None:
        page = self.page

        def add_four_home_sections(route) -> None:
            response = route.fetch()
            payload = response.json()
            items = payload.get("items") or []
            home = payload.get("home") or {}
            if items:
                home["sections"] = [
                    {
                        "id": f"bay-{index}",
                        "title": f"Módulo {index + 1}",
                        "description": "Una selección continua del archivo.",
                        "items": [
                            {
                                "key": f"bay-{index}-item-{item_index}",
                                "origin": {"kind": "catalog"},
                                "item": {
                                    **items[(index + item_index) % len(items)],
                                    "id": f"bay-{index}-item-{item_index}",
                                    "title": (
                                        "La insoportable levedad del ser"
                                        if index == 0 and item_index == 0
                                        else items[(index + item_index) % len(items)]["title"]
                                    ),
                                },
                                "reason": {"label": "Selección", "detail": "Disponible."},
                            }
                            for item_index in range(4)
                        ],
                    }
                    for index in range(4)
                ]
                home["featured"] = [
                    {
                        "key": f"four-bay-featured-{index}",
                        "origin": {"kind": "catalog"},
                        "item": {
                            **items[index % len(items)],
                            "id": f"four-bay-featured-item-{index}",
                            "title": f"Función {index + 1}",
                        },
                    }
                    for index in range(6)
                ]
                home["limits"] = {**(home.get("limits") or {}), "featured_items": 6}
            payload["home"] = home
            route.fulfill(response=response, json=payload)

        page.route("**/api/items?*", add_four_home_sections)
        self._open_and_wait_for_catalog(page)
        page.set_viewport_size({"width": 1280, "height": 720})

        bays = page.locator(".home-shelf-bay")
        self.assertEqual(bays.count(), 4)
        self.assertTrue(all(bays.nth(index).is_visible() for index in range(4)))
        cabinet = page.locator("#homeFurniture")
        furniture = page.locator("#homeSections")
        self.assertTrue(page.locator(".home-service-spine").is_hidden())
        self.assertEqual(
            page.locator(".home-machine-shell").evaluate(
                "element => getComputedStyle(element).display"
            ),
            "contents",
        )
        self.assertEqual(page.locator("#homeShelfPreview").count(), 0)
        self.assertTrue(furniture.evaluate("element => element.scrollWidth > element.clientWidth"))
        navigation = page.locator("#homeShelfCategories")
        controls = navigation.locator(".home-shelf-scroll-control")
        self.assertTrue(navigation.is_visible())
        self.assertTrue(controls.nth(0).is_disabled())
        self.assertFalse(controls.nth(1).is_disabled())
        # Each bay keeps a real heading; its hidden plaque is now a native button inside it.
        self.assertEqual(page.locator(".home-shelf-bay > h2.home-shelf-heading").count(), 4)
        self.assertEqual(
            page.locator(".home-shelf-bay > h2 > .home-shelf-bay-plaque.sr-only").count(), 4
        )
        self.assertEqual(
            furniture.evaluate("element => getComputedStyle(element).scrollbarWidth"), "thin"
        )
        probe = Path(__file__).with_name("home_visual_metrics.js").read_text(encoding="utf-8")
        geometry = page.evaluate(probe)
        self.assertLessEqual(geometry["overflow"], 1)
        self.assertAlmostEqual(geometry["contactGap"], 2, delta=1)
        bounds = cabinet.evaluate("""element => {
            const cabinet = element.getBoundingClientRect();
            const home = element.closest('#homeView').getBoundingClientRect();
            return {left: cabinet.left - home.left, right: home.right - cabinet.right};
        }""")
        self.assertAlmostEqual(bounds["left"], bounds["right"], delta=1)
        first_spine = page.locator('[data-home-section="bay-0"] .home-shelf-tape').nth(0)
        spine_readability = first_spine.evaluate(
            """element => {
                const spine = element.getBoundingClientRect();
                const titleNode = element.querySelector('.vhs-spine-title');
                const title = titleNode.getBoundingClientRect();
                const titleStyle = getComputedStyle(titleNode);
                const meta = element.querySelector('.vhs-spine-meta');
                const metaRect = meta.getBoundingClientRect();
                const year = element.querySelector('.vhs-spine-year').getBoundingClientRect();
                const format = element.querySelector('.vhs-spine-format').getBoundingClientRect();
                return {
                    titleHeightRatio: title.height / spine.height,
                    footerStacked: year.bottom <= format.top,
                    metaContained: metaRect.bottom <= spine.bottom,
                    titleWritingMode: titleStyle.writingMode,
                    titleTransform: titleStyle.transform,
                    titleStyle: titleStyle.fontStyle,
                    metaWritingMode: getComputedStyle(meta).writingMode,
                };
            }"""
        )
        self.assertGreaterEqual(spine_readability["titleHeightRatio"], 0.5)
        self.assertTrue(spine_readability["footerStacked"])
        self.assertTrue(spine_readability["metaContained"])
        self.assertEqual(spine_readability["titleWritingMode"], "vertical-rl")
        self.assertEqual(spine_readability["titleTransform"], "matrix(-1, 0, 0, -1, 0, 0)")
        self.assertEqual(spine_readability["titleStyle"], "normal")
        self.assertEqual(spine_readability["metaWritingMode"], "horizontal-tb")
        self.assertEqual(
            first_spine.locator(".vhs-spine-meta > span").all_text_contents(),
            ["1995", "VHS"],
        )
        self.assertIn(
            "La insoportable levedad del ser. 1995. Tipo: pelicula.",
            first_spine.get_attribute("aria-label"),
        )
        self.assertGreater(
            page.evaluate("document.documentElement.scrollHeight"),
            page.evaluate("window.innerHeight") + 1,
        )

        start = furniture.evaluate("element => element.scrollLeft")
        page.locator('[data-click="home-shelf-scroll"][data-direction="next"]').click()
        page.wait_for_timeout(350)
        moved = furniture.evaluate("element => element.scrollLeft")
        self.assertGreater(moved, start)

        page.locator('[data-click="home-shelf-scroll"][data-direction="prev"]').click()
        page.wait_for_timeout(350)
        self.assertLessEqual(furniture.evaluate("element => element.scrollLeft"), moved)

        furniture.evaluate(
            "element => element.dispatchEvent(new WheelEvent('wheel', "
            "{deltaY: 420, bubbles: true, cancelable: true}))"
        )
        page.wait_for_timeout(100)
        self.assertGreater(furniture.evaluate("element => element.scrollLeft"), start)

        furniture.evaluate("element => { element.scrollLeft = element.scrollWidth; }")
        page.wait_for_timeout(350)
        final_spine = page.locator('[data-home-section="bay-3"] .home-shelf-tape').last
        end_geometry = final_spine.evaluate(
            """element => {
                const spine = element.getBoundingClientRect();
                const shelf = element.closest('#homeSections').getBoundingClientRect();
                const home = element.closest('#homeView').getBoundingClientRect();
                return {
                    completelyVisible: spine.left >= shelf.left - 1
                        && spine.right <= shelf.right + 1
                        && spine.right <= home.right + 1,
                };
            }"""
        )
        self.assertTrue(end_geometry["completelyVisible"])

        page.emulate_media(reduced_motion="reduce")
        self.assertEqual(
            furniture.evaluate("element => getComputedStyle(element).scrollBehavior"), "auto"
        )

    def test_home_section_panel_highlights_the_shelf_and_never_steals_search_focus(self) -> None:
        """IP3: sin consola; el panel de sección vive bajo el campo sin tocar su foco."""
        page = self.page

        def add_section_fixture(route) -> None:
            response = route.fetch()
            payload = response.json()
            entries = [
                {"key": item["id"], "origin": {"kind": "catalog"}, "item": item}
                for item in payload["items"]
            ]
            payload["home"]["featured"] = entries
            payload["home"]["sections"] = [
                {
                    "id": "panel-a",
                    "title": "Panel A",
                    "action": {"kind": "catalog", "label": "Ver colección", "filters": {}},
                    "items": entries,
                },
                {"id": "panel-b", "title": "Sin acción", "items": entries[:1]},
            ]
            route.fulfill(response=response, json=payload)

        page.route("**/api/items?*", add_section_fixture)
        self._open_and_wait_for_catalog(page)
        panel = page.locator("#homeSectionPanel")
        combobox = page.locator("#homeSearchSlot input[role='combobox']")
        poster = page.locator(".home-consulted-poster")
        self.assertEqual(page.locator(".spotlight-preview").count(), 0)

        # En reposo el panel da contexto de la sugerencia del día y no ofrece acciones.
        page.wait_for_function("!document.querySelector('#homeSectionPanel').hidden")
        self.assertIn("Sugerencia del día", panel.text_content())
        self.assertEqual(panel.get_by_role("button").count(), 0)

        # El póster sigue abriendo la ficha local sin que haga falta una consola.
        poster.get_by_role("button").click()
        page.wait_for_selector("#detailDrawer[open]")
        page.keyboard.press("Escape")
        page.wait_for_selector("#detailDrawer:not([open])", state="hidden")

        # Elegir un lomo: panel con título, cantidad y «Ver colección»; estante y lomo resaltados.
        spine = page.locator('[data-home-section="panel-a"] .home-shelf-tape').first
        spine.click()
        page.wait_for_function(
            "document.querySelector('#homeSectionPanel').dataset.source === 'shelf'"
        )
        self.assertIn("Sección seleccionada", panel.text_content())
        self.assertEqual(panel.locator("#homeSectionPanelTitle").text_content().strip(), "Panel A")
        self.assertIn("2 títulos", panel.text_content())
        self.assertEqual(panel.get_by_role("button", name="Ver colección").count(), 1)
        self.assertEqual(panel.get_by_role("button", name="Volver a la sugerencia").count(), 1)
        self.assertEqual(
            poster.locator(".spotlight-selector-heading").text_content(), "Tu selección"
        )
        selected_bay = page.locator('[data-home-section="panel-a"]')
        other_bay = page.locator('[data-home-section="panel-b"]')
        self.assertEqual(selected_bay.get_attribute("data-selected"), "true")
        self.assertEqual(other_bay.get_attribute("data-selected"), "false")
        self.assertEqual(spine.get_attribute("data-vhs-state"), "selected")
        glow = "233, 128, 179"
        self.assertIn(
            glow, spine.evaluate("el => getComputedStyle(el).boxShadow"), "lomo sin resalte"
        )
        self.assertIn(
            glow,
            selected_bay.locator(".home-shelf-bay-plaque").evaluate(
                "el => getComputedStyle(el).boxShadow"
            ),
            "placa sin resalte",
        )
        self.assertNotIn(
            glow,
            other_bay.locator(".home-shelf-bay-plaque").evaluate(
                "el => getComputedStyle(el).boxShadow"
            ),
        )
        # Una sección sin acción no ofrece «Ver colección».
        other_bay.locator(".home-shelf-tape").first.click()
        page.wait_for_function(
            "document.querySelector('#homeSectionPanel').textContent.includes('Sin acción')"
        )
        self.assertIn("1 título", panel.text_content())
        self.assertEqual(panel.get_by_role("button", name="Ver colección").count(), 0)

        # Salida: vuelve a la sugerencia del día y suelta el resalte.
        panel.get_by_role("button", name="Volver a la sugerencia").click()
        page.wait_for_function(
            "document.querySelector('#homeSectionPanel').dataset.source === 'daily'"
        )
        self.assertEqual(poster.get_attribute("data-consulted-source"), "daily")
        self.assertEqual(poster.locator(".spotlight-selector-heading").text_content(), "Sugerencia")
        self.assertEqual(page.locator('[data-home-section][data-selected="true"]').count(), 0)
        self.assertEqual(page.locator('.home-shelf-tape[data-vhs-state="selected"]').count(), 0)
        self.assertEqual(
            page.evaluate("document.activeElement.dataset.homeFocus"), "consultation-poster"
        )

        # «Ver colección» sigue alcanzable desde el panel de la sección.
        spine.click()
        page.wait_for_function(
            "document.querySelector('#homeSectionPanel').dataset.source === 'shelf'"
        )
        panel.get_by_role("button", name="Ver colección").click()
        page.wait_for_selector("#collectionView:not([hidden])")
        page.goto(BrowserInterfaceTests.base_url)
        page.wait_for_selector("#homeView:not([hidden])")
        page.wait_for_selector(".home-shelf-tape")

        # Con una sección elegida, abrir el desplegable oculta el panel sin solaparlo.
        page.locator('[data-home-section="panel-a"] .home-shelf-tape').first.click()
        page.wait_for_function(
            "document.querySelector('#homeSectionPanel').dataset.source === 'shelf'"
        )
        combobox.focus()
        page.keyboard.press("ArrowDown")
        page.wait_for_selector('#homeSearchSlot .hs-root[data-open="true"]')
        self.assertTrue(panel.is_hidden())
        page.keyboard.press("Escape")
        page.wait_for_selector('#homeSearchSlot .hs-root[data-open="false"]')
        # Flechas del buscador mueven el póster; Escape lo devuelve a la sugerencia (IP2) y el
        # panel vuelve a mostrarse con el contexto de la sugerencia, sin salir del campo.
        self.assertTrue(panel.is_visible())
        self.assertEqual(panel.get_attribute("data-source"), "daily")

        # El panel se reescribe (resultado de búsqueda -> sugerencia) sin quitarle el foco al campo.
        combobox.focus()
        page.keyboard.press("ArrowDown")
        page.keyboard.press("ArrowDown")
        page.wait_for_function(
            "document.querySelector('#homeSectionPanel').dataset.source === 'preview'"
        )
        self.assertEqual(page.evaluate("document.activeElement.getAttribute('role')"), "combobox")
        page.keyboard.press("Escape")
        page.wait_for_function(
            "document.querySelector('#homeSectionPanel').dataset.source === 'daily'"
        )
        self.assertEqual(page.evaluate("document.activeElement.getAttribute('role')"), "combobox")
        self.assertEqual(page.locator("#homeSearchSlot input[role='combobox']").count(), 1)

        # Móvil: el panel cabe sin scroll lateral y con el desplegable abierto desaparece.
        for width, height in ((390, 844), (320, 740)):
            with self.subTest(viewport=(width, height)):
                page.set_viewport_size({"width": width, "height": height})
                page.locator('[data-home-section="panel-a"] .home-shelf-tape').first.click()
                page.wait_for_function(
                    "document.querySelector('#homeSectionPanel').dataset.source === 'shelf'"
                )
                box = panel.bounding_box()
                self.assertIsNotNone(box)
                self.assertGreaterEqual(box["x"], 0)
                self.assertLessEqual(box["x"] + box["width"], width)
                for button in panel.get_by_role("button").all():
                    self.assertGreaterEqual(button.bounding_box()["height"], 44)
                self.assertFalse(
                    page.evaluate("document.documentElement.scrollWidth > innerWidth + 1")
                )
                combobox.focus()
                page.keyboard.press("ArrowDown")
                page.wait_for_selector('#homeSearchSlot .hs-root[data-open="true"]')
                self.assertTrue(panel.is_hidden())
                self.assertFalse(
                    page.evaluate("document.documentElement.scrollWidth > innerWidth + 1")
                )
                page.keyboard.press("Escape")
                page.wait_for_selector('#homeSearchSlot .hs-root[data-open="false"]')

    def test_home_desk_with_a_chosen_spine_has_no_console_and_keeps_its_layout(self) -> None:
        """IP3: póster + buscador + panel de sección; los estantes debajo, sin consola."""
        page = self.page
        self._open_and_wait_for_catalog(page)
        page.locator(".home-shelf-tape").first.click()
        page.wait_for_function(
            "document.querySelector('#homeSectionPanel').dataset.source === 'shelf'"
        )
        probe = Path(__file__).with_name("home_visual_metrics.js").read_text(encoding="utf-8")
        for width, height in ((1280, 1280), (1440, 1280), (1920, 1280)):
            with self.subTest(viewport=(width, height)):
                page.set_viewport_size({"width": width, "height": height})
                metrics = page.evaluate(probe)
                self.assertLessEqual(metrics["overflow"], 1, metrics)
                self.assertEqual(metrics["consoleCount"], 0, metrics)
                self.assertEqual(metrics["retiredConsoleCount"], 0, metrics)
                self.assertEqual(metrics["posterCount"], 1, metrics)
                self.assertEqual(metrics["searchFieldCount"], 1, metrics)
                self.assertEqual(metrics["retiredCount"], 0, metrics)
                self.assertTrue(metrics["searchBesidePoster"], metrics)
                self.assertFalse(metrics["searchOverlapsPoster"], metrics)
                self.assertTrue(metrics["posterAboveShelves"], metrics)
                self.assertTrue(metrics["sectionPanelVisible"], metrics)
                self.assertTrue(metrics["sectionPanelBelowField"], metrics)
                self.assertTrue(metrics["sectionPanelInsideSlot"], metrics)
                self.assertFalse(metrics["sectionPanelOverlapsPoster"], metrics)
        self.assertEqual(page.locator(".spotlight-preview, .home-console-details").count(), 0)

    def test_home_shelf_furniture_handles_zero_categories_without_empty_controls(self) -> None:
        page = self.page

        def remove_home_sections(route) -> None:
            response = route.fetch()
            payload = response.json()
            home = payload.get("home") or {}
            home["sections"] = []
            payload["home"] = home
            route.fulfill(response=response, json=payload)

        page.route("**/api/items?*", remove_home_sections)
        self._open_and_wait_for_catalog(page)
        self.assertEqual(page.locator(".home-shelf-bay").count(), 0)
        self.assertEqual(page.locator(".home-shelf-scroll-control").count(), 0)
        self.assertTrue(page.locator(".home-videotheque-heading").is_hidden())
        self.assertEqual(page.locator("#homeSections").get_attribute("data-bay-count"), "0")
        self.assertEqual(page.locator("#homeSections").get_attribute("tabindex"), "-1")

    def test_direct_spine_choice_synchronizes_playlist_and_shared_console(
        self,
    ) -> None:
        page = self.page

        def add_sync_sections(route) -> None:
            response = route.fetch()
            payload = response.json()
            items = payload.get("items") or []
            home = payload.get("home") or {}
            if len(items) >= 2:

                def entry(key: str, item_index: int, title: str) -> dict[str, Any]:
                    item = {**items[item_index], "id": f"{key}-item", "title": title}
                    return {
                        "key": key,
                        "origin": {"kind": "catalog"},
                        "item": item,
                        "reason": {"label": "Selección del archivo", "detail": "Disponible."},
                    }

                home["sections"] = [
                    {
                        "id": "available",
                        "title": "Disponible esta noche",
                        "items": [
                            entry("available-heat", 0, "Heat en VHS"),
                            entry("available-akira", 1, "Akira en VHS"),
                        ],
                    },
                    {
                        "id": "memory",
                        "title": "Tu archivo pide memoria",
                        "items": [
                            entry("memory-akira", 1, "Akira recordada"),
                            entry("memory-heat", 0, "Heat recordada"),
                            *[
                                entry(
                                    f"memory-extra-{index}",
                                    index % 2,
                                    f"Recuerdo extra {index + 1}",
                                )
                                for index in range(12)
                            ],
                        ],
                    },
                ]
            payload["home"] = home
            route.fulfill(response=response, json=payload)

        page.route("**/api/items?*", add_sync_sections)
        self._open_and_wait_for_catalog(page)
        self.assertEqual(page.locator("#homeShelfPreview, .home-shelf-preview").count(), 0)

        initial_state = page.evaluate("window.getHomePlaybackState()")
        # Clicking a spine in another visible bay activates that bay and its
        # playlist/consultation. Only the daily poster stays independent (U5).
        memory_spines = page.locator('[data-home-section="memory"] .home-shelf-tape')
        memory_spines.nth(1).click()
        wait_for_consulted_title(page, "Heat recordada")
        self.assertEqual(page.locator(".spotlight-preview").count(), 0)
        state = page.evaluate("window.getHomePlaybackState()")
        self.assertEqual(state["activeShelfId"], "memory")
        self.assertEqual(state["playlistSource"], "shelf:memory")
        self.assertEqual(state["selectedEntryKey"], "memory-heat")
        self.assertEqual(state["selectedItemId"], "memory-heat-item")
        self.assertEqual(state["selectionSource"], "shelf:memory")
        # IP1: ya no hay carrusel; el estado de reproducción sólo describe la consulta.
        self.assertEqual(
            sorted(state),
            [
                "activeShelfId",
                "playlistSource",
                "selectedEntryKey",
                "selectedItemId",
                "selectionSource",
            ],
        )
        self.assertEqual(initial_state["selectionSource"], "daily")
        wait_for_consulted_title(page, "Heat recordada")
        self.assertEqual(
            page.locator('[data-home-section="memory"]').get_attribute("data-active"),
            "true",
        )
        self.assertEqual(
            page.locator('[data-home-section="available"]').get_attribute("data-active"),
            "false",
        )
        self.assertEqual(
            page.locator(".home-consulted-poster").get_attribute("data-consulted-source"),
            "shelf:memory",
        )
        self.assertEqual(
            page.locator(".home-consulted-poster").get_attribute("data-consulted-key"),
            "memory-heat",
        )
        self.assertEqual(
            page.locator("#homeSectionPanelTitle").text_content(),
            "Tu archivo pide memoria",
        )
        self.assertEqual(
            page.locator(
                '[data-home-section="memory"] .home-shelf-tape[aria-pressed="true"]'
            ).get_attribute("data-entry-key"),
            "memory-heat",
        )
        # La lista de la consulta son los lomos del estante: un solo seleccionado y un solo
        # punto de entrada por teclado.
        self.assertEqual(
            memory_spines.evaluate_all(
                "elements => elements.map(element => element.dataset.entryKey)"
            ),
            ["memory-akira", "memory-heat", *[f"memory-extra-{i}" for i in range(12)]],
        )
        self.assertEqual(
            page.locator(
                '[data-home-section="memory"] .home-shelf-tape[aria-pressed="true"]'
            ).count(),
            1,
        )
        self.assertEqual(
            page.locator('[data-home-section="memory"] .home-shelf-tape[tabindex="0"]').count(), 1
        )
        self.assertEqual(page.evaluate("document.activeElement.dataset.entryKey"), "memory-heat")

        # Enter on a spine in a different bay follows the same state transition.
        available_spines = page.locator('[data-home-section="available"] .home-shelf-tape')
        available_spines.nth(1).focus()
        page.keyboard.press("Enter")
        state = page.evaluate("window.getHomePlaybackState()")
        self.assertEqual(state["activeShelfId"], "available")
        self.assertEqual(state["playlistSource"], "shelf:available")
        self.assertEqual(state["selectedEntryKey"], "available-akira")
        self.assertEqual(state["selectionSource"], "shelf:available")
        self.assertEqual(
            page.locator(".home-consulted-poster").get_attribute("data-consulted-key"),
            "available-akira",
        )
        self.assertEqual(
            page.locator(
                '[data-home-section="available"] .home-shelf-tape[aria-pressed="true"]'
            ).get_attribute("data-entry-key"),
            "available-akira",
        )
        self.assertEqual(
            page.evaluate("document.activeElement.dataset.entryKey"), "available-akira"
        )
        focus_ring = available_spines.nth(1).evaluate(
            """element => {
                const style = getComputedStyle(element);
                return { style: style.outlineStyle, width: parseFloat(style.outlineWidth) };
            }"""
        )
        self.assertNotEqual(focus_ring["style"], "none")
        self.assertGreaterEqual(focus_ring["width"], 2)

        # The native plaque button restores that shelf's remembered spine.
        memory_bay = page.locator('[data-click="home-shelf-activate"][data-section-id="memory"]')
        memory_bay.click()
        self.assertEqual(
            page.evaluate("window.getHomePlaybackState().playlistSource"), "shelf:memory"
        )
        self.assertEqual(
            page.evaluate("window.getHomePlaybackState().selectedEntryKey"), "memory-heat"
        )
        self.assertEqual(
            page.locator(".home-consulted-poster").get_attribute("data-consulted-key"),
            "memory-heat",
        )

        selected_row = page.locator(
            '[data-home-section="memory"] .home-shelf-tape[data-vhs-state="selected"]'
        )
        selected_row.focus()
        page_scroll_before = page.evaluate("window.scrollY")
        page.keyboard.press("Home")
        self.assertEqual(page.evaluate("document.activeElement.dataset.entryKey"), "memory-akira")
        self.assertEqual(
            page.locator(
                '[data-home-section="memory"] .home-shelf-tape[data-vhs-state="selected"]'
            ).get_attribute("data-entry-key"),
            "memory-akira",
        )
        page.keyboard.press("End")
        page.wait_for_timeout(350)
        self.assertEqual(
            page.evaluate("document.activeElement.dataset.entryKey"), "memory-extra-11"
        )
        selected_spine = page.locator(
            '[data-home-section="memory"] .home-shelf-tape[data-vhs-state="selected"]'
        )
        self.assertEqual(selected_spine.get_attribute("data-entry-key"), "memory-extra-11")
        self.assertTrue(
            selected_spine.evaluate(
                """element => {
                    const spine = element.getBoundingClientRect();
                    const rail = document.querySelector('#homeSections').getBoundingClientRect();
                    return spine.left >= rail.left - 1 && spine.right <= rail.right + 1;
                }"""
            )
        )
        self.assertGreater(
            page.locator("#homeSections").evaluate("element => element.scrollLeft"),
            0,
        )
        self.assertEqual(page.evaluate("window.scrollY"), page_scroll_before)
        self.assertEqual(
            page.locator(".home-consulted-poster").get_attribute("data-consulted-key"),
            "memory-extra-11",
        )

        self.assertEqual(page.locator(".spotlight-preview").count(), 0)
        self.assertEqual(page.locator("#homeSectionPanel").get_by_role("button").count(), 1)

    def _install_u5_source_fixture(self, count: int = 6) -> None:
        """Extended lists are test-only; no production section limit is changed."""

        def fixture(route) -> None:
            response = route.fetch()
            payload = response.json()
            items = payload["items"]
            daily = [
                {"key": f"shared-{index}", "origin": {"kind": "catalog"}, "item": item}
                for index, item in enumerate(items)
            ]
            payload["home"].update(
                {
                    "featured": daily,
                    "sections": [
                        {
                            "id": "sample",
                            "title": "Memoria del archivo",
                            "items": [
                                {
                                    "key": f"sample-{index}",
                                    "origin": {"kind": "catalog"},
                                    "item": {
                                        **items[index % len(items)],
                                        "title": f"Obra {index + 1:03d} del archivo",
                                    },
                                }
                                for index in range(count)
                            ],
                        },
                        {
                            "id": "club",
                            "title": "Colección seguida",
                            "items": [
                                {
                                    "key": "shared-0",
                                    "origin": {
                                        "kind": "collection",
                                        "collection_id": "club-test",
                                        "collection_title": "Archivo del Club",
                                        "collection_item_id": items[0]["id"],
                                    },
                                    "item": {
                                        **items[0],
                                        "title": "Obra ajena con el mismo identificador",
                                    },
                                }
                            ],
                        },
                    ],
                }
            )
            route.fulfill(response=response, json=payload)

        self.page.route("**/api/items?*", fixture)

    def test_u5_source_counts_keyboard_alignment_and_removal(self) -> None:
        page = self.page
        for count in (0, 1, 6, 20, 100):
            with self.subTest(count=count):
                page.unroute("**/api/items?*")
                self._install_u5_source_fixture(count)
                self._open_and_wait_for_catalog(page)
                if not count:
                    self.assertEqual(page.locator('[data-home-section="sample"]').count(), 0)
                    # Sin estante, la sugerencia del día sigue siendo la consulta y el campo
                    # vacío ofrece las obras programadas (2 del día + 1 de la colección).
                    self.assertEqual(
                        page.locator(".home-consulted-poster").get_attribute("data-consulted-key"),
                        "shared-0",
                    )
                    page.locator("#homeSearchSlot input[role='combobox']").focus()
                    self.assertEqual(page.locator("#homeSearchSlot .hs-suggestion").count(), 3)
                    continue
                plaque = page.locator(
                    '[data-click="home-shelf-activate"][data-section-id="sample"]'
                )
                before = page.evaluate("window.getHomePlaybackState()")
                plaque.focus()
                page.keyboard.press("Tab")
                self.assertEqual(page.evaluate("window.getHomePlaybackState()"), before)
                self.assertEqual(
                    page.evaluate("document.activeElement.dataset.click"), "home-shelf-select"
                )
                page.keyboard.press("Space")
                sample_spines = page.locator('[data-home-section="sample"] .home-shelf-tape')
                self.assertEqual(sample_spines.count(), count)
                self.assertEqual(
                    page.evaluate("document.activeElement.dataset.entryKey"), "sample-0"
                )
                page.locator(
                    '[data-home-section="sample"] .home-shelf-tape[aria-pressed="true"]'
                ).focus()
                scroll_before = page.evaluate("window.scrollY")
                page.keyboard.press("End")
                self.assertEqual(
                    page.evaluate("document.activeElement.dataset.entryKey"), f"sample-{count - 1}"
                )
                self.assertEqual(page.evaluate("window.scrollY"), scroll_before)
                metrics = page.evaluate(
                    Path(__file__).with_name("home_list_metrics.js").read_text(encoding="utf-8")
                )
                self.assertEqual(metrics["consultedKey"], f"sample-{count - 1}", metrics)
                self.assertEqual(metrics["posterHeading"], "Tu selección", metrics)
                self.assertEqual(metrics["consoleCount"], 0, metrics)
                self.assertFalse(metrics["deskOverlapsShelves"], metrics)
                self.assertFalse(metrics["searchOverlapsPoster"], metrics)
                self.assertLessEqual(metrics["overflow"], 1, metrics)
                announcement = page.locator("#homeSelectionAnnouncement").inner_text()
                selected = page.evaluate("window.getHomePlaybackState().selectedEntryKey")
                page.wait_for_timeout(300)
                self.assertEqual(
                    page.locator("#homeSelectionAnnouncement").inner_text(), announcement
                )
                self.assertEqual(page.evaluate("document.activeElement.dataset.entryKey"), selected)
                self.assertEqual(
                    page.evaluate("window.getHomePlaybackState().selectedEntryKey"), selected
                )
                # Live data changes use the real renderer; no stale console actions.
                page.evaluate("""async () => {
                    const home = await import('/static/js/surfaces/home.js');
                    home.editorialHome.sections[0].items = [];
                    home.renderEditorialHome();
                }""")
                self.assertEqual(page.locator(".spotlight-preview").count(), 0)
                self.assertEqual(page.locator(".home-desk-note").count(), 1)
                self.assertEqual(page.locator('[data-home-section="sample"]').count(), 0)
                page.evaluate("""async () => {
                    const home = await import('/static/js/surfaces/home.js');
                    home.editorialHome.sections.shift();
                    home.renderEditorialHome();
                }""")
                self.assertEqual(
                    page.evaluate("window.getHomePlaybackState().playlistSource"), "daily"
                )
                self.assertEqual(page.locator(".home-desk-note").count(), 0)
                self.assertEqual(
                    page.locator(".home-consulted-poster").get_attribute("data-consulted-source"),
                    "daily",
                )
                self.assertIn(
                    "Volvimos a la sugerencia del día",
                    page.locator("#homeSelectionAnnouncement").inner_text(),
                )

    def test_u5_club_collision_dialog_focus_and_single_announcement(self) -> None:
        page = self.page
        self._install_u5_source_fixture()
        self._open_and_wait_for_catalog(page)
        writes = []
        page.on(
            "request",
            lambda request: (
                writes.append(request.url)
                if request.method in ("POST", "PATCH", "PUT", "DELETE") and "/api/" in request.url
                else None
            ),
        )
        page.evaluate("""() => {
            window.u5Announcements = [];
            new MutationObserver(records => window.u5Announcements.push(...records.map(() =>
                document.querySelector('#homeSelectionAnnouncement').textContent)))
                .observe(document.querySelector('#homeSelectionAnnouncement'), {childList: true});
        }""")
        page.locator('[data-home-section="club"] .home-shelf-tape').click()
        self.assertEqual(len(page.evaluate("window.u5Announcements")), 1)
        page.locator('[data-home-section="club"] .home-shelf-tape').click()
        self.assertEqual(len(page.evaluate("window.u5Announcements")), 1)
        self.assertEqual(page.locator('[data-click="edit-home-shelf-entry"]').count(), 0)
        self.assertEqual(
            page.locator(".home-consulted-poster").get_attribute("data-consulted-source"),
            "shelf:club",
        )
        for surface in ("consultation-poster",):
            opener = page.locator(f'[data-home-focus="{surface}"]')
            opener.click()
            page.locator("#sharedDetailDialog").wait_for(state="visible")
            self.assertIn(
                "obra ajena con el mismo identificador",
                page.locator("#sharedDetailBody").inner_text().casefold(),
            )
            self.assertEqual(
                page.locator("#sharedDetailDialog").get_by_text("Editar mi ficha").count(), 0
            )
            self.assertTrue(page.evaluate("typeof window.tickHomeAutoplay === 'undefined'"))
            page.keyboard.press("Escape")
            page.locator("#sharedDetailDialog").wait_for(state="hidden")
            self.assertEqual(page.evaluate("document.activeElement.dataset.homeFocus"), surface)
        # Elegir una obra propia del catálogo abre su ficha local desde el póster, y la
        # consulta anterior (del Club) no deja acciones colgadas.
        page.locator('[data-home-section="sample"] .home-shelf-tape').first.click()
        self.assertEqual(
            page.locator(".home-consulted-poster").get_attribute("data-consulted-source"),
            "shelf:sample",
        )
        self.assertEqual(
            page.locator(
                ".home-consulted-poster [data-click='open-detail-with-case-transition']"
            ).count(),
            1,
        )
        self.assertEqual(page.locator('[data-click="edit-home-shelf-entry"]').count(), 0)
        self.assertEqual(writes, [])

    def test_u5_removed_focused_spine_recovers_without_focusing_a_different_origin(self) -> None:
        page = self.page
        self._install_u5_source_fixture()
        self._open_and_wait_for_catalog(page)
        page.locator('[data-home-section="sample"] .home-shelf-tape').nth(1).click()
        page.evaluate("""async () => {
            const home = await import('/static/js/surfaces/home.js');
            home.editorialHome.sections[0].items.splice(1, 1);
            home.renderEditorialHome();
        }""")
        self.assertEqual(
            page.evaluate("document.activeElement.dataset.click"), "home-shelf-activate"
        )
        self.assertEqual(
            page.evaluate("window.getHomePlaybackState().selectedEntryKey"), "sample-0"
        )
        page.locator('[data-home-section="club"] .home-shelf-tape').click()
        page.locator('[data-home-section="club"] .home-shelf-tape[aria-pressed="true"]').focus()
        page.evaluate("""async () => {
            const home = await import('/static/js/surfaces/home.js');
            home.editorialHome.sections.pop();
            home.renderEditorialHome();
        }""")
        # Sin el lomo del Club, el foco queda en el mueble y nunca en otro origen.
        self.assertEqual(page.evaluate("document.activeElement.id"), "homeSections")
        self.assertEqual(page.evaluate("window.getHomePlaybackState().selectionSource"), "daily")
        self.assertEqual(
            page.locator(".home-consulted-poster").get_attribute("data-consulted-source"), "daily"
        )

    def test_u5_refresh_failure_retry_keeps_selection_and_typed_query(self) -> None:
        # IP1 retiró Hoy/Ayer: lo que queda del recorrido de «día» es la actualización de la
        # programación. Una falla no pierde la consulta ni lo escrito; el reintento sí repone.
        page = self.page
        self._install_u5_source_fixture()
        self._open_and_wait_for_catalog(page)
        page.locator('[data-home-section="sample"] .home-shelf-tape').nth(1).click()
        field = page.locator("#homeSearchSlot input[role='combobox']")
        field.fill("hea")
        page.evaluate("""async () => {
            const home = await import('/static/js/surfaces/home.js');
            home.editorialHome.warnings = ["collections_unavailable"];
            home.renderEditorialHome();
        }""")
        page.route(
            "**/api/home?*", lambda route: route.fulfill(status=503, json={"reason": "offline"})
        )
        retry = page.locator("#homeFeedback button")
        retry.click()
        page.wait_for_function(
            "document.querySelector('#homeFeedback').textContent.includes('No pudimos actualizar')"
        )
        self.assertEqual(
            page.evaluate("window.getHomePlaybackState().selectedEntryKey"), "sample-1"
        )
        self.assertEqual(field.input_value(), "hea")
        page.unroute("**/api/home?*")
        retry.click()
        page.wait_for_function(
            "document.querySelector('#homeView').getAttribute('aria-busy') === 'false' "
            "&& document.querySelector('#homeFeedback').hidden"
        )
        self.assertEqual(page.evaluate("window.getHomePlaybackState().playlistSource"), "daily")
        self.assertEqual(page.evaluate("window.getHomePlaybackState().selectionSource"), "daily")
        # El buscador no se remonta al actualizar: lo escrito sobrevive.
        self.assertEqual(field.input_value(), "hea")

    def test_home_shelf_furniture_compacts_and_labels_short_categories(
        self,
    ) -> None:
        page = self.page

        def add_two_home_sections(route) -> None:
            response = route.fetch()
            payload = response.json()
            items = payload.get("items") or []
            home = payload.get("home") or {}
            if len(items) >= 2:
                home["sections"] = [
                    {
                        "id": "available",
                        "eyebrow": "Para ver ahora",
                        "title": "Disponible esta noche",
                        "description": "Pendientes que confirma tu biblioteca física.",
                        "items": [
                            {
                                "key": "available-heat",
                                "origin": {"kind": "catalog"},
                                "item": items[0],
                                "reason": {"label": "Lista para ver", "detail": "Disponible."},
                            }
                        ],
                    },
                    {
                        "id": "memory",
                        "eyebrow": "Tu archivo pide memoria",
                        "title": "Volvé a esto",
                        "description": "Obras que ya viste y podrían volver a la cartelera.",
                        "items": [
                            {
                                "key": "memory-akira",
                                "origin": {"kind": "catalog"},
                                "item": items[1],
                                "reason": {"label": "Ya la viste", "detail": "Hace tiempo."},
                            }
                        ],
                    },
                ]
            payload["home"] = home
            route.fulfill(response=response, json=payload)

        page.route("**/api/items?*", add_two_home_sections)
        self._open_and_wait_for_catalog(page)

        categories = page.locator(".home-shelf-category")
        self.assertEqual(categories.count(), 0)
        controls = page.locator(".home-shelf-scroll-control")
        self.assertEqual(controls.count(), 2)
        self.assertFalse(page.locator("#homeShelfCategories").is_visible())
        self.assertTrue(all(controls.nth(index).is_disabled() for index in range(2)))
        plaques = page.locator(".home-shelf-bay-plaque")
        self.assertEqual(plaques.count(), 2)
        self.assertTrue(all(plaques.nth(index).is_visible() for index in range(2)))
        self.assertEqual(
            plaques.all_text_contents(),
            ["Disponible esta noche1 título", "Volvé a esto1 título"],
        )
        # One material family; active state belongs to the selected VHS, not a new plaque color.
        self.assertEqual(
            plaques.nth(0).evaluate("element => getComputedStyle(element).color"),
            plaques.nth(1).evaluate("element => getComputedStyle(element).color"),
        )
        self.assertEqual(
            page.locator('.home-program[data-home-section="available"]').get_attribute(
                "data-active"
            ),
            "true",
        )
        self.assertEqual(
            page.locator('.home-program[data-home-section="memory"]').get_attribute("data-active"),
            "false",
        )
        self.assertTrue(page.locator('.home-program[data-home-section="memory"]').is_visible())

        geometry = page.locator("#homeSections").evaluate(
            """element => {
                const bays = [...element.querySelectorAll('.home-shelf-bay')]
                    .map(bay => bay.getBoundingClientRect());
                return {
                    widths: bays.map(bay => bay.width),
                    gap: bays[1].left - bays[0].right,
                    overflows: element.scrollWidth > element.clientWidth + 1,
                };
            }"""
        )
        self.assertTrue(all(width >= 360 for width in geometry["widths"]))
        self.assertGreaterEqual(geometry["gap"], 24)
        self.assertFalse(geometry["overflows"])

        page.locator("#homeSections").focus()
        page.keyboard.press("ArrowRight")
        page.wait_for_timeout(350)
        self.assertTrue(page.locator('.home-program[data-home-section="memory"]').is_visible())
        self.assertEqual(page.locator("#homeSections").evaluate("element => element.scrollLeft"), 0)

        page.set_viewport_size({"width": 390, "height": 844})
        self.assertFalse(page.locator("#homeShelfCategories").is_visible())
        self.assertTrue(page.locator('.home-program[data-home-section="available"]').is_visible())
        self.assertTrue(page.locator('.home-program[data-home-section="memory"]').is_visible())
        self.assertTrue(
            all(
                plaques.nth(index).evaluate(
                    "element => element.getBoundingClientRect().width <= innerWidth "
                    "&& element.getBoundingClientRect().height >= 48"
                )
                for index in range(2)
            )
        )
        self.assertFalse(
            page.evaluate("document.documentElement.scrollWidth > window.innerWidth + 1")
        )

    def test_home_poster_opens_the_personal_ficha_where_editing_lives(self) -> None:
        page = self.page

        def add_mixed_origin_section(route) -> None:
            response = route.fetch()
            payload = response.json()
            items = payload.get("items") or []
            home = payload.get("home") or {}
            if len(items) >= 1:
                home["sections"] = [
                    {
                        "id": "available",
                        "eyebrow": "Para ver ahora",
                        "title": "Disponible esta noche",
                        "description": "Pendientes que confirma tu biblioteca física.",
                        "items": [
                            {
                                "key": "available-heat",
                                "origin": {"kind": "catalog"},
                                "item": items[0],
                                "reason": {"label": "Lista para ver", "detail": "Disponible."},
                            }
                        ],
                    }
                ]
            payload["home"] = home
            route.fulfill(response=response, json=payload)

        page.route("**/api/items?*", add_mixed_origin_section)
        self._open_and_wait_for_catalog(page)

        page.locator('[data-home-section="available"] .home-shelf-tape').first.click()
        # IP3: la consola desapareció; «Editar mi ficha» se alcanza desde la propia ficha.
        self.assertEqual(page.locator(".spotlight-preview, .home-console-edit").count(), 0)
        poster = page.locator(".home-consulted-poster")
        self.assertEqual(poster.get_by_role("button").count(), 1)
        poster.get_by_role("button").click()
        page.wait_for_selector("#detailDrawer[open]")
        edit_sticker = page.locator("#detailDrawer").get_by_role(
            "button", name=re.compile("Editar ficha")
        )
        self.assertEqual(edit_sticker.count(), 1)
        edit_sticker.click()
        page.wait_for_selector("[data-detail-form='personal'], [data-detail-form]")
        self.assertEqual(page.locator("#detailDrawer").get_attribute("data-detail-mode"), "dossier")

    def test_home_shelf_collection_entries_never_show_an_edit_action(self) -> None:
        page = self.page

        def add_collection_origin_section(route) -> None:
            response = route.fetch()
            payload = response.json()
            items = payload.get("items") or []
            home = payload.get("home") or {}
            if len(items) >= 1:
                club_item = dict(items[0])
                club_item["id"] = "club-heat"
                home["sections"] = [
                    {
                        "id": "followed",
                        "eyebrow": "Seguís esto",
                        "title": "De tus colecciones",
                        "description": "Recomendaciones de colecciones que seguís.",
                        "items": [
                            {
                                "key": "followed-heat",
                                "origin": {
                                    "kind": "collection",
                                    "collection_id": "collection-1",
                                    "collection_title": "Noir esencial",
                                    "collection_item_id": "club-heat",
                                },
                                "item": club_item,
                                "reason": {
                                    "label": "En una colección seguida",
                                    "detail": "Todavía no está en tu catálogo.",
                                },
                            }
                        ],
                    }
                ]
            payload["home"] = home
            route.fulfill(response=response, json=payload)

        page.route("**/api/items?*", add_collection_origin_section)
        page.set_viewport_size({"width": 390, "height": 844})
        self._open_and_wait_for_catalog(page)

        page.locator('[data-home-section="followed"] .home-shelf-tape').first.click()
        poster = page.locator(".home-consulted-poster")
        poster_button = poster.get_by_role("button")
        self.assertEqual(poster_button.get_attribute("data-click"), "open-home-collection-detail")
        # The whole point: a not-yet-personal recommendation never offers to
        # "edit my record" for a record that doesn't exist yet.
        self.assertEqual(page.get_by_text("Editar mi ficha").count(), 0)
        poster_box = poster_button.bounding_box()
        self.assertIsNotNone(poster_box)
        self.assertGreater(poster_box["width"], 100)
        self.assertGreaterEqual(poster_box["height"], 44)

        poster_button.click()
        shared_dialog = page.locator("#sharedDetailDialog")
        shared_dialog.wait_for(state="visible")
        self.assertEqual(shared_dialog.get_by_text("Editar mi ficha").count(), 0)
        self.assertEqual(shared_dialog.get_by_text("Agregar a mi catálogo").count(), 1)

    def test_selecting_and_previewing_a_shelf_entry_never_mutates_the_catalog(
        self,
    ) -> None:
        page = self.page

        def add_home_section(route) -> None:
            response = route.fetch()
            payload = response.json()
            items = payload.get("items") or []
            home = payload.get("home") or {}
            if len(items) >= 2:
                home["sections"] = [
                    {
                        "id": "available",
                        "eyebrow": "Para ver ahora",
                        "title": "Disponible esta noche",
                        "description": "Pendientes que confirma tu biblioteca física.",
                        "items": [
                            {
                                "key": "available-heat",
                                "origin": {"kind": "catalog"},
                                "item": items[0],
                                "reason": {"label": "Lista para ver", "detail": "Disponible."},
                            },
                            {
                                "key": "available-akira",
                                "origin": {"kind": "catalog"},
                                "item": items[1],
                                "reason": {"label": "Lista para ver", "detail": "Disponible."},
                            },
                        ],
                    }
                ]
            payload["home"] = home
            route.fulfill(response=response, json=payload)

        page.route("**/api/items?*", add_home_section)
        self._open_and_wait_for_catalog(page)

        write_requests: list[str] = []

        def record_write(request) -> None:
            if request.method in ("POST", "PATCH", "PUT", "DELETE") and "/api/" in request.url:
                write_requests.append(f"{request.method} {request.url}")

        page.on("request", record_write)
        try:
            shelf = page.locator('[data-home-section="available"] .home-shelf-tape')
            shelf.nth(0).focus()
            page.keyboard.press("ArrowRight")
            page.keyboard.press("Home")
            page.keyboard.press("End")
            shelf.nth(0).click()
            page.locator(".home-consulted-poster").get_by_role("button").click()
            page.wait_for_selector("#detailDrawer[open]")
            page.keyboard.press("Escape")
            page.wait_for_selector("#detailDrawer:not([open])", state="hidden")
        finally:
            page.remove_listener("request", record_write)
        self.assertEqual(write_requests, [])

    def test_back_cover_template_mapper_is_stable_for_opaque_ids(self) -> None:
        page = self.page
        self._open_and_wait_for_catalog(page)

        result = page.evaluate(
            """async () => {
                const module = await import('/static/js/core/back-cover.js');
                const ids = ['heat', 'akira', 'movie-42', 'opaque:999', 'opaque-2'];
                const templates = ids.map((id) => [id, module.backCoverTemplateForId(id)]);
                const rendered = ids.map((id) => {
                    const host = document.createElement('div');
                    host.innerHTML = module.renderBackCover({ id, title: id });
                    return {
                        template: host.firstElementChild.dataset.backCoverTemplate,
                        frames: host.querySelectorAll('.vhs-back-cover-frame').length,
                    };
                });
                return { templates, rendered };
            }"""
        )
        self.assertEqual(
            result["templates"],
            [
                ["heat", "episode-collage"],
                ["akira", "rental-classic"],
                ["movie-42", "studio-triptych"],
                ["opaque:999", "midnight-noir"],
                ["opaque-2", "archive-grid"],
            ],
        )
        self.assertEqual([entry["frames"] for entry in result["rendered"]], [0] * 5)
        self.assertEqual(
            [entry["template"] for entry in result["rendered"]],
            [entry[1] for entry in result["templates"]],
        )

    def test_back_cover_images_states_templates_and_late_responses(self) -> None:
        page = self.page
        pending = []
        artwork = (
            '<svg xmlns="http://www.w3.org/2000/svg" width="800" height="450">'
            '<rect width="800" height="450" fill="#214451"/>'
            '<circle cx="400" cy="210" r="100" fill="#e7bd6a"/></svg>'
        )

        def image_response(route) -> None:
            if "slow" in route.request.url:
                pending.append(route)
            elif "rejected" in route.request.url:
                route.fulfill(status=403)
            elif "broken" in route.request.url:
                route.fulfill(status=404)
            else:
                route.fulfill(content_type="image/svg+xml", body=artwork)

        page.route("**/image-cache?*", image_response)
        self._open_and_wait_for_catalog(page)
        page.emulate_media(reduced_motion="reduce")
        # Fixtures sólo en memoria: datos disponibles, rotos, repetidos y ausentes.
        page.evaluate(
            """async () => {
                const state = await import('/static/js/core/state.js');
                const ids = ['heat', 'akira', 'movie-42', 'opaque:999', 'opaque-2'];
                state.setItems(ids.map(id => ({
                    ...state.items[0], id, title: 'Obra de prueba',
                    page_image: '', backdrop_image: ''
                })));
            }"""
        )

        def open_images(item_id, poster="", backdrop="") -> None:
            page.evaluate(
                """async ({id, poster, backdrop}) => {
                    window.closeDetail({restoreFocus: false});
                    const state = await import('/static/js/core/state.js');
                    state.setItems(state.items.map(item => item.id === id
                        ? {...item, page_image: poster, backdrop_image: backdrop} : item));
                    window.openDetail(id, {presentation: 'back-cover'});
                }""",
                {"id": item_id, "poster": poster, "backdrop": backdrop},
            )

        for width in (1280, 390):
            page.set_viewport_size({"width": width, "height": 900})
            for item_id in ("heat", "akira", "movie-42", "opaque:999", "opaque-2"):
                for count in (0, 1, 2):
                    open_images(
                        item_id,
                        "https://fixture.invalid/poster.jpg" if count else "",
                        "https://fixture.invalid/backdrop.jpg" if count == 2 else "",
                    )
                    page.wait_for_function(
                        "!document.querySelector('.vhs-back-cover [aria-busy=true]')"
                    )
                    self.assertEqual(
                        page.locator("[data-back-cover-image-state=loaded]").count(), count
                    )
                    self.assertEqual(
                        page.locator(".vhs-back-cover-images-empty").count(), int(count == 0)
                    )
                    geometry = page.locator(".vhs-back-cover").evaluate(
                        """element => {
                            const content = element.querySelector('.vhs-back-cover-content');
                            const box = content.getBoundingClientRect();
                            return {
                                horizontalOverflow: content.scrollWidth - content.clientWidth,
                                inside: [...element.querySelectorAll('.vhs-back-cover-frame')]
                                    .every(frame => {
                                        const rect = frame.getBoundingClientRect();
                                        return rect.width > 0 && rect.height > 0
                                            && rect.left >= box.left && rect.right <= box.right;
                                    }),
                                images: [...element.querySelectorAll('[data-back-cover-image]')]
                                    .every(image =>
                                    image.naturalWidth > 0
                                    && getComputedStyle(image).objectFit === 'contain'
                                    && image.getAttribute('aria-hidden') === 'false')
                            };
                        }"""
                    )
                    self.assertTrue(geometry["inside"])
                    self.assertTrue(geometry["images"])
                    self.assertLessEqual(geometry["horizontalOverflow"], 1)

        open_images(
            "heat",
            "https://image.tmdb.org/t/p/w500/same.jpg",
            "https://image.tmdb.org/t/p/original/same.jpg",
        )
        self.assertEqual(page.locator("[data-back-cover-image]").count(), 1)
        self.assertEqual(page.locator(".vhs-back-cover-frame figcaption").inner_text(), "Portada")
        for failure in ("broken", "rejected"):
            open_images(
                "heat",
                f"https://fixture.invalid/{failure}.jpg",
                "https://fixture.invalid/backdrop.jpg",
            )
            page.wait_for_selector("[data-back-cover-image-state=error]")
            page.wait_for_selector("[data-back-cover-image-state=loaded]")
            self.assertEqual(page.locator("[data-back-cover-image-state=loaded]").count(), 1)
            self.assertTrue(
                page.get_by_text("No se pudo cargar la imagen", exact=True).is_visible()
            )
        page.keyboard.press("Escape")
        self.assertFalse(page.locator("#detailDrawer").is_visible())

        with page.expect_request("**/*slow*"):
            open_images("heat", "", "https://fixture.invalid/slow.jpg")
        page.wait_for_selector("[data-back-cover-image-state=loading]")
        self.assertTrue(page.get_by_text("Cargando imagen…", exact=True).is_visible())
        open_images("akira", "https://fixture.invalid/poster.jpg")
        page.wait_for_selector("[data-back-cover-image-state=loaded]")
        for route in pending:
            route.fulfill(content_type="image/svg+xml", body=artwork)
        self.assertEqual(page.locator(".vhs-back-cover").get_attribute("data-item-id"), "akira")
        self.assertEqual(page.locator("[data-back-cover-image]").count(), 1)
        self.assertNotIn("slow", page.locator("[data-back-cover-image]").get_attribute("src"))

    def test_home_shelf_opens_back_cover_with_interruptible_local_animation(
        self,
    ) -> None:
        page = self.page

        def add_home_section(route) -> None:
            response = route.fetch()
            payload = response.json()
            items = payload.get("items") or []
            home = payload.get("home") or {}
            if len(items) >= 1:
                items[0].update(
                    {
                        "directors": ["Michael Mann"],
                        "writers": ["Michael Mann"],
                        "cast": ["Al Pacino", "Robert De Niro"],
                        "duration_minutes": 170,
                        "genres": ["Crimen", "Drama"],
                        "rating": 9,
                        "review": "Una memoria personal de prueba.",
                        "notes": "Esta nota no debe aparecer como sinopsis.",
                    }
                )
                home["sections"] = [
                    {
                        "id": "available",
                        "eyebrow": "Para ver ahora",
                        "title": "Disponible esta noche",
                        "description": "Pendientes que confirma tu biblioteca física.",
                        "items": [
                            {
                                "key": "available-heat",
                                "origin": {"kind": "catalog"},
                                "item": items[0],
                                "reason": {"label": "Lista para ver", "detail": "Disponible."},
                            }
                        ],
                    }
                ]
            payload["home"] = home
            route.fulfill(response=response, json=payload)

        page.route("**/api/items?*", add_home_section)
        self._open_and_wait_for_catalog(page)
        page.set_viewport_size({"width": 1280, "height": 720})

        # La apertura se anima sobre la caja real, con el diálogo ya interactivo.
        page.locator('[data-home-section="available"] .home-shelf-tape').first.click()
        view_more = page.locator(".home-consulted-poster").get_by_role("button")
        view_more.click()
        page.wait_for_selector("#detailDrawer[open]")

        drawer = page.locator("#detailDrawer")
        self.assertEqual(drawer.get_attribute("data-detail-mode"), "back-cover")
        motion = page.locator("#detailDrawer .vhs-back-cover").evaluate(
            """element => {
                const animation = element.getAnimations()[0];
                if (!animation) return null;
                animation.pause();
                const duration = animation.effect.getTiming().duration;
                const frames = [0, duration / 2, duration].map(time => {
                    animation.currentTime = time;
                    const style = getComputedStyle(element);
                    return {
                        opacity: Number(style.opacity),
                        atRest: new DOMMatrixReadOnly(style.transform).isIdentity,
                    };
                });
                animation.finish();
                return {
                    frames,
                    dialogTransform: getComputedStyle(element.closest('dialog')).transform,
                    pageTransform: getComputedStyle(document.documentElement).transform,
                    backdropAnimation: getComputedStyle(
                        element.closest('dialog'), '::backdrop'
                    ).animationName,
                };
            }"""
        )
        self.assertIsNotNone(motion)
        self.assertEqual(motion["frames"][0]["opacity"], 0)
        self.assertGreater(motion["frames"][1]["opacity"], 0)
        self.assertLess(motion["frames"][1]["opacity"], 1)
        self.assertEqual(motion["frames"][2]["opacity"], 1)
        self.assertFalse(motion["frames"][0]["atRest"])
        self.assertTrue(motion["frames"][2]["atRest"])
        self.assertEqual(motion["dialogTransform"], "none")
        self.assertEqual(motion["pageTransform"], "none")
        self.assertNotEqual(motion["backdropAnimation"], "none")
        self.assertEqual(
            page.locator("#detailDrawerTitle").text_content(), "Contratapa VHS // Heat"
        )
        case = page.locator("#detailDrawer .vhs-back-cover-shell")
        self.assertEqual(
            page.locator("#detailDrawer .vhs-back-cover").get_attribute("data-back-cover-template"),
            "episode-collage",
        )
        self.assertIn(
            "vhs-back-cover-shell-v1.png",
            case.evaluate("element => getComputedStyle(element).backgroundImage"),
        )
        self.assertEqual(page.locator("#detailDrawer .vhs-back-cover-frame").count(), 0)
        self.assertEqual(page.locator("#detailDrawer .vhs-back-cover-images-empty").count(), 1)
        self.assertEqual(page.locator("#detailDrawer .vhs-back-cover-credits").count(), 1)
        self.assertIn("Michael Mann", page.locator("#detailDrawer").inner_text())
        self.assertIn("Una memoria personal de prueba.", page.locator("#detailDrawer").inner_text())
        self.assertNotIn(
            "Esta nota no debe aparecer como sinopsis.",
            page.locator("#detailDrawer .vhs-back-cover-synopsis").inner_text(),
        )
        content_region = page.locator("#detailDrawer .vhs-back-cover-content")
        self.assertEqual(content_region.get_attribute("tabindex"), "0")
        self.assertEqual(content_region.get_attribute("role"), "region")
        self.assertGreaterEqual(
            float(content_region.evaluate("element => getComputedStyle(element).fontSize")[:-2]),
            11,
        )
        self.assertGreaterEqual(case.bounding_box()["width"], 460)
        geometry = page.locator("#detailDrawer .vhs-back-cover").evaluate(
            """element => {
                const shell = element.querySelector(
                    '.vhs-back-cover-shell'
                ).getBoundingClientRect();
                const content = element.querySelector('.vhs-back-cover-content');
                const box = content.getBoundingClientRect();
                return {
                    inside: box.left >= shell.left && box.right <= shell.right
                        && box.top >= shell.top && box.bottom <= shell.bottom,
                    contentOverflow: content.scrollHeight - content.clientHeight,
                };
            }"""
        )
        self.assertTrue(geometry["inside"])
        self.assertLessEqual(geometry["contentOverflow"], 1)
        template_overflows = page.locator("#detailDrawer .vhs-back-cover").evaluate(
            """element => {
                const original = element.dataset.backCoverTemplate;
                const overflows = [
                    'rental-classic',
                    'episode-collage',
                    'studio-triptych',
                    'midnight-noir',
                    'archive-grid',
                ].map((template) => {
                element.className = `vhs-back-cover vhs-back-cover--${template}`;
                const content = element.querySelector('.vhs-back-cover-content');
                return content.scrollHeight - content.clientHeight;
                });
                element.className = `vhs-back-cover vhs-back-cover--${original}`;
                return overflows;
            }"""
        )
        self.assertTrue(all(overflow <= 1 for overflow in template_overflows))

        page.locator("#detailDrawer .vhs-back-cover-synopsis p").evaluate(
            """element => {
                element.textContent = `${element.textContent} `.repeat(80);
                element.classList.add('is-expanded');
            }"""
        )
        content_region.focus()
        self.assertEqual(
            page.evaluate("document.activeElement.classList.contains('vhs-back-cover-content')"),
            True,
        )
        self.assertGreater(
            content_region.evaluate("element => element.scrollHeight - element.clientHeight"), 0
        )
        page.keyboard.press("End")
        page.wait_for_function("document.querySelector('.vhs-back-cover-content').scrollTop > 0")

        # Reversible + doesn't block Escape/focus.
        page.keyboard.press("Escape")
        page.wait_for_selector("#detailDrawer:not([open])", state="hidden")
        page.wait_for_function("document.activeElement.dataset.homeFocus === 'consultation-poster'")

        # Escape interrumpe la entrada, devuelve el foco y permite volver a abrir.
        for width in (1280, 390):
            page.set_viewport_size({"width": width, "height": 800})
            view_more.click()
            page.locator("#detailDrawer .vhs-back-cover").evaluate(
                """element => {
                    const animation = element.getAnimations()[0];
                    animation.pause();
                    animation.currentTime = 80;
                }"""
            )
            page.keyboard.press("Escape")
            page.wait_for_selector("#detailDrawer:not([open])", state="hidden")
            page.wait_for_function(
                "document.activeElement.dataset.homeFocus === 'consultation-poster'"
            )

        page.set_viewport_size({"width": 1280, "height": 720})
        # Movimiento reducido deja la caja legible sin animar caja ni fondo.
        page.emulate_media(reduced_motion="reduce")
        view_more.click()
        page.wait_for_selector("#detailDrawer[open]")
        self.assertEqual(
            page.locator("#detailDrawer .vhs-back-cover").evaluate(
                "element => getComputedStyle(element).animationName"
            ),
            "none",
        )
        self.assertEqual(
            drawer.evaluate("element => getComputedStyle(element, '::backdrop').animationName"),
            "none",
        )
        page.keyboard.press("Escape")
        page.wait_for_selector("#detailDrawer:not([open])", state="hidden")
        page.wait_for_function("document.activeElement.dataset.homeFocus === 'consultation-poster'")

        # Decisión del owner 2026-12-10: el cierre también es visible en escritorio;
        # un click fuera de la caja sigue cerrándola.
        view_more.click()
        page.wait_for_selector("#detailDrawer[open]")
        close = page.locator("#closeDetail")
        self.assertEqual(close.get_attribute("aria-label") or close.text_content(), "Cerrar")
        self.assertEqual(close.evaluate("element => getComputedStyle(element).opacity"), "1")
        close_box = close.bounding_box()
        self.assertGreaterEqual(close_box["width"], 32)
        self.assertGreaterEqual(close_box["height"], 32)
        page.keyboard.press("Tab")
        close.focus()
        outline = close.evaluate("element => getComputedStyle(element).outlineStyle")
        self.assertNotEqual(outline, "none")
        case_box = page.locator("#detailDrawer .vhs-back-cover-shell").bounding_box()
        page.mouse.click(case_box["x"] + case_box["width"] + 40, case_box["y"] + 200)
        page.wait_for_selector("#detailDrawer:not([open])", state="hidden")
        view_more.click()
        page.wait_for_selector("#detailDrawer[open]")
        close.click()
        page.wait_for_selector("#detailDrawer:not([open])", state="hidden")

    def test_ficha_description_dialog_focus_and_naming(self) -> None:
        page = self.page
        self._open_and_wait_for_catalog(page)

        page.locator("#systemMenu > summary").click()
        page.locator('[data-click="menu-random"]').focus()
        # openSearchDescription(collection, itemId): "" looks the id up in the
        # loaded catalog items rather than in an external-search results list.
        page.evaluate("openSearchDescription('', 'heat')")

        self.assertTrue(page.get_by_role("dialog", name="Heat").is_visible())
        # Accessible name comes from aria-labelledby -> #descriptionDialogTitle;
        # the accessible description (aria-describedby) has to resolve to real,
        # non-empty content too, not just point at an empty element.
        self.assertEqual(page.evaluate("document.activeElement.id"), "closeDescriptionDialog")
        self.assertEqual(
            page.locator("#descriptionDialogText").inner_text(),
            "Un detective y un ladrón profesional se enfrentan en Los Ángeles.",
        )

        page.get_by_role("button", name="Cerrar", exact=True).click()
        self.assertEqual(page.evaluate("document.activeElement.dataset.click"), "menu-random")

    def test_structural_regions_are_not_live_announcements(self) -> None:
        page = self.page
        page.goto(self.base_url)
        page.wait_for_selector("#homeView:not([hidden])")

        structural_ids = (
            "clubCatalogPanel",
            "collectionList",
            "collectionDetailPanel",
            "curationDetail",
            "importDraftList",
            "importReviewPanel",
            "scannerQueue",
            "scannerQueueDetail",
            "libraryList",
            "memberList",
        )
        selector = ", ".join(f"#{element_id}[aria-live]" for element_id in structural_ids)
        self.assertEqual(page.locator(selector).count(), 0)

    def test_ficha_availability_panel_separates_manual_from_server_provenance(self) -> None:
        page = self.page
        self._open_and_wait_for_catalog(page)

        page.evaluate("openDetail('heat')")
        page.wait_for_selector("#detailDrawer[open]")
        # The panel lives inside a collapsed <details> accordion; expand it
        # before reading, the same way a person would need to.
        page.locator('[data-section="availability"]').click()
        heat_panel = page.locator(".availability-panel").inner_text()
        page.evaluate("closeDetail()")

        page.evaluate("openDetail('akira')")
        page.wait_for_selector("#detailDrawer[open]")
        page.locator('[data-section="availability"]').click()
        akira_panel = page.locator(".availability-panel").inner_text()
        page.evaluate("closeDetail()")

        # "Heat" only has a manual declaration; "Akira" only has a real library
        # scan behind it. Their panels must not read the same way.
        self.assertIn("Disponible · Declaración manual", heat_panel)
        self.assertIn("Activa", heat_panel)
        self.assertIn("Sin archivos vinculados", heat_panel)

        self.assertIn("Disponible · Inventario verificado", akira_panel)
        self.assertIn("Inactiva", akira_panel)
        self.assertNotIn("Sin archivos vinculados", akira_panel)

    def test_curation_queue_shows_the_unified_availability_pill(self) -> None:
        page = self.page
        self._open_and_wait_for_catalog(page)

        # Both fixture items are pending Curaduria cases; the shared library
        # scan in setUpClass gives Akira server availability but leaves no
        # Scanner queue item, so the scanner badge must stay hidden.
        page.locator("#systemMenu > summary").click()
        page.locator("[data-menu-inbox-badge]").wait_for(state="visible")
        self.assertEqual(page.locator("[data-menu-inbox-badge]").inner_text(), "2")
        self.assertFalse(page.locator("[data-menu-scanner-badge]").is_visible())

        page.locator('[data-click="menu-inbox"]').click()
        self.assertEqual(page.locator("#inboxCurationMode").inner_text(), "Tu catálogo")
        self.assertIn(
            "Inventario de la instancia",
            page.locator("#inboxScannerMode").get_attribute("title") or "",
        )
        page.locator("#inboxCurationMode").click()

        # "Heat" (manual declaration only) and "Akira" (real library scan only)
        # are the same two items test_ficha_availability_panel_... uses --
        # Curaduria's queue must show the same unified pill, not "manual: si/no".
        page.locator(".curation-queue-item", has_text="Heat").click()
        heat_record = page.locator(".curation-record").inner_text()
        self.assertIn("Disponible · Declaración manual", heat_record)
        self.assertNotIn("manual:", heat_record)
        # Curaduria only ever touches the personal catalog -- the "catalog"
        # scope chip must be active regardless of which case is selected.
        self.assertEqual(
            page.locator('[data-scope-chip="catalog"]').get_attribute("data-active"), "true"
        )
        self.assertEqual(
            page.locator('[data-scope-chip="physical"]').get_attribute("data-active"), "false"
        )

        page.locator(".curation-queue-item", has_text="Akira").click()
        akira_record = page.locator(".curation-record").inner_text()
        self.assertIn("Disponible · Inventario verificado", akira_record)
        self.assertNotIn("manual:", akira_record)

    def test_public_landing_renders_a_revocable_snapshot_without_a_session(self) -> None:
        page = self.page
        headers = {
            "X-Movie-Inbox-Token": self.config.api_token,
            "Origin": self.base_url,
            "Content-Type": "application/json",
        }
        collections = page.request.get(f"{self.base_url}/api/collections", headers=headers).json()
        collection = collections["collections"][0]
        created = page.request.post(
            f"{self.base_url}/api/public-presentations",
            data=json.dumps(
                {
                    "collection_id": collection["id"],
                    "title": "Funciones de prueba",
                    "description": "Sólo disponibilidad verificada.",
                }
            ),
            headers=headers,
        )
        self.assertEqual(created.status, 201)
        public_url = f"{self.base_url}{created.json()['url']}"

        anonymous = self.browser.new_context(viewport={"width": 390, "height": 844})
        try:
            public_page = anonymous.new_page()
            public_page.goto(public_url)
            public_page.locator("h1").filter(has_text="Funciones de prueba").wait_for()
            self.assertIn(
                "Sólo disponibilidad verificada.", public_page.locator("body").inner_text()
            )
            self.assertIn("FUNCIONES", public_page.locator("#publicPresentationCount").inner_text())
            self.assertFalse(public_page.locator("#currentUserName").count())
            self.assertEqual(public_page.locator(".public-presentation__item").count(), 31)
        finally:
            anonymous.close()

    def test_curation_search_keyboard_and_three_member_duplicate_group(self) -> None:
        page = self.page
        availability = {"effective": False, "manual": False, "server": False, "file_count": 0}
        heat_a: dict[str, Any] = {
            "id": "heat-a",
            "ref": "heat-a::catalog.json",
            "source_file": "catalog.json",
            "title": "Heat",
            "year": "1995",
            "kind": "pelicula",
            "source": "imdb",
            "added_at": "2026-08-24T01:00:00Z",
            "local_files": [],
            "status": "to_watch",
            "_availability": availability,
        }
        heat_a["rating"] = 9
        heat_b = {**heat_a, "id": "heat-b", "ref": "heat-b::catalog.json", "rating": 4}
        heat_c = {**heat_a, "id": "heat-c", "ref": "heat-c::catalog.json", "rating": 0}
        akira = {
            **heat_a,
            "id": "akira",
            "ref": "akira::catalog.json",
            "title": "Ákira",
            "year": "1988",
            "source": "wikipedia",
        }
        cases = [
            {
                "id": "duplicate-heat",
                "type": "duplicate",
                "status": "pending",
                "members": [heat_a, heat_b, heat_c],
                "evidence": ["Mismo título y año"],
            },
            {
                "id": "missing-akira",
                "type": "missing_link",
                "status": "pending",
                "primary": akira,
                "secondary": None,
                "evidence": ["Sin referencia externa"],
            },
        ]
        history = [
            {
                "id": "operation-1",
                "action": "merge",
                "label": "Primera combinación",
                "created_at": "2026-08-24T02:00:00Z",
                "status": "applied",
                "can_undo": True,
                "mode": "session",
                "summary": {},
            },
            {
                "id": "operation-2",
                "action": "link_curation",
                "label": "Segunda decisión",
                "created_at": "2026-08-24T03:00:00Z",
                "status": "applied",
                "can_undo": True,
                "mode": "session",
                "summary": {},
            },
        ]
        compare_payload = {
            "group": True,
            "members": [
                {
                    **member,
                    "local_files_count": 0,
                    "reference": {"id": member["id"], "source_file": member["source_file"]},
                }
                for member in (heat_a, heat_b, heat_c)
            ],
            "fields": [
                {
                    "key": "rating",
                    "label": "Puntaje",
                    "group": "personal",
                    "strategy": "scalar",
                    "protected": True,
                    "locked": False,
                    "different": True,
                    "allowed": [heat_a["ref"], heat_b["ref"], heat_c["ref"]],
                    "default_choice": "",
                    "required": True,
                    "values": [
                        {"member_ref": heat_a["ref"], "value": 9},
                        {"member_ref": heat_b["ref"], "value": 4},
                        {"member_ref": heat_c["ref"], "value": 0},
                    ],
                }
            ],
            "groups": [{"key": "personal", "label": "Registro personal"}],
            "survivor_ref": heat_a["ref"],
            "can_select_survivor": True,
            "different_count": 1,
            "review_id": "browser-position-fallback",
        }

        page.route(
            "**/api/curation/history?*",
            lambda route: route.fulfill(
                status=200,
                content_type="application/json",
                body=json.dumps({"operations": history, "count": len(history)}),
            ),
        )

        def compare_group(route) -> None:
            request_body = route.request.post_data_json
            survivor_id = str((request_body.get("survivor") or {}).get("id") or "heat-a")
            payload = {
                **compare_payload,
                "survivor_ref": f"{survivor_id}::catalog.json",
            }
            route.fulfill(status=200, content_type="application/json", body=json.dumps(payload))

        merge_requests: list[dict[str, Any]] = []

        def merge_group(route) -> None:
            merge_requests.append(route.request.post_data_json)
            route.fulfill(
                status=200,
                content_type="application/json",
                body=json.dumps(
                    {
                        "ok": True,
                        "reason": "merged",
                        "item": heat_c,
                        "operation": {
                            "id": "merge-group-1",
                            "action": "merge_group",
                            "can_undo": True,
                        },
                    }
                ),
            )

        page.route("**/api/curation/compare", compare_group)
        page.route("**/api/curation/merge", merge_group)
        page.route(
            "**/api/curation",
            lambda route: route.fulfill(
                status=200,
                content_type="application/json",
                body=json.dumps(
                    {
                        "cases": cases,
                        "counts": {
                            "pending": 2,
                            "duplicates": 1,
                            "missing_link": 1,
                            "deferred": 0,
                        },
                    }
                ),
            ),
        )

        self._open_and_wait_for_catalog(page)
        click_desktop_menu_action(page, "inbox")
        page.wait_for_selector("#inboxView:not([hidden])")

        search = page.locator("#curationQueueSearch")
        search.fill("akira")
        page.wait_for_function("document.querySelectorAll('.curation-queue-item').length === 1")
        self.assertEqual(page.locator(".curation-queue-item").count(), 1)
        self.assertIn("Ákira", page.locator(".curation-queue-item").inner_text())

        search.fill("")
        page.wait_for_function("document.querySelectorAll('.curation-queue-item').length === 2")
        self.assertEqual(page.locator(".curation-queue-item").count(), 2)
        selected_before = page.locator(".curation-queue-item.selected").get_attribute(
            "data-curation-case"
        )
        page.locator(".curation-queue-item.selected").focus()
        page.keyboard.press("ArrowDown")
        page.wait_for_function("document.activeElement.matches('.curation-queue-item.selected')")
        self.assertNotEqual(
            page.locator(".curation-queue-item.selected").get_attribute("data-curation-case"),
            selected_before,
        )

        duplicate = page.locator('[data-curation-case="duplicate-heat"]')
        self.assertIn("3 entradas conectadas", duplicate.inner_text())
        duplicate.click()
        detail_text = page.locator("#curationDetail").text_content() or ""
        self.assertIn("Entrada 1 de 3", detail_text)
        self.assertIn("Entrada 2 de 3", detail_text)
        self.assertIn("Entrada 3 de 3", detail_text)

        page.get_by_role("button", name="Comparar 3 entradas").click()
        page.wait_for_selector("#mergeComparatorDialog[open]")
        page.wait_for_function(
            "document.querySelector('#mergeComparatorDialog').dataset.loading === 'false'"
        )
        self.assertEqual(
            page.locator("#mergeComparatorTitle").text_content(),
            "Heat · 3 entradas",
        )
        summary_text = page.locator("#mergeComparatorSummary").text_content() or ""
        self.assertIn("Entrada 1 de 3", summary_text)
        self.assertIn("Entrada 2 de 3", summary_text)
        self.assertIn("Entrada 3 de 3", summary_text)
        self.assertEqual(
            page.locator('#mergeSurvivorControl input[name="merge-survivor"]').count(), 3
        )
        self.assertEqual(
            page.locator("#confirmReviewedMerge").text_content(), "Combinar 3 entradas"
        )
        self.assertEqual(
            page.locator("#confirmReviewedMerge").get_attribute("aria-describedby"),
            "mergeDecisionStatus",
        )
        self.assertEqual(
            page.locator("#mergeDecisionStatus").locator("xpath=..").get_attribute("aria-live"),
            "polite",
        )
        page.locator('input[name="merge-survivor"][value="heat-c::catalog.json"]').check()
        page.wait_for_function(
            "document.querySelector('#mergeComparatorDialog').dataset.loading === 'false'"
        )
        self.assertTrue(page.locator("#confirmReviewedMerge").is_disabled())
        page.locator('[data-merge-choice="rating"][value="heat-a::catalog.json"]').check()
        page.locator("#confirmReviewedMerge").click()
        page.wait_for_function("!document.querySelector('#mergeComparatorDialog').open")
        self.assertEqual(len(merge_requests), 1)
        self.assertEqual(len(merge_requests[0]["members"]), 3)
        self.assertEqual(merge_requests[0]["survivor"]["id"], "heat-c")
        self.assertEqual(merge_requests[0]["choices"]["rating"], "heat-a::catalog.json")

        page.locator('[data-curation-filter="history"]').click()
        first_history = page.locator(".curation-queue-item.selected")
        self.assertEqual(first_history.get_attribute("data-curation-case"), "operation-1")
        first_history.focus()
        page.keyboard.press("ArrowRight")
        page.wait_for_function("document.activeElement.matches('.curation-queue-item.selected')")
        self.assertEqual(
            page.locator(".curation-queue-item.selected").get_attribute("data-curation-case"),
            "operation-2",
        )

    def _route_file_join_case(
        self, page, file_join: dict[str, Any], history: list[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        """[X12 C4-A / C5-bis] One duplicate case whose two entries bring a file each.

        Returns the list the merge requests land in."""
        availability = {"effective": True, "manual": True, "server": False, "file_count": 1}
        disc_a: dict[str, Any] = {
            "id": "lawrence-a",
            "ref": "lawrence-a::catalog.json",
            "source_file": "catalog.json",
            "title": "Lawrence of Arabia",
            "year": "1962",
            "kind": "pelicula",
            "source": "imdb",
            "added_at": "2026-08-24T01:00:00Z",
            "status": "watched",
            "en_catalogo": True,
            "local_files": [{"name": "Lawrence CD2.avi", "path": "Lawrence CD2.avi", "part": ""}],
            "_availability": availability,
        }
        disc_b = {
            **disc_a,
            "id": "lawrence-b",
            "ref": "lawrence-b::catalog.json",
            "status": "to_watch",
            "en_catalogo": False,
            "local_files": [{"name": "Lawrence CD1.avi", "path": "Lawrence CD1.avi", "part": ""}],
        }
        case = {
            "id": "duplicate-lawrence",
            "type": "duplicate",
            "status": "pending",
            "level": "same",
            "basis": "title_year",
            "members": [disc_a, disc_b],
            "evidence": ["Mismo título y año"],
            "file_join": file_join,
        }
        references = [disc_a["ref"], disc_b["ref"]]
        compare_payload = {
            "group": True,
            "members": [
                {
                    **member,
                    "local_files_count": 1,
                    "reference": {"id": member["id"], "source_file": member["source_file"]},
                }
                for member in (disc_a, disc_b)
            ],
            "fields": [
                {
                    "key": "status",
                    "label": "Estado personal",
                    "group": "personal",
                    "strategy": "scalar",
                    "protected": True,
                    "locked": False,
                    "different": True,
                    "allowed": references,
                    "default_choice": "",
                    "required": True,
                    "values": [
                        {"member_ref": disc_a["ref"], "value": "watched"},
                        {"member_ref": disc_b["ref"], "value": "to_watch"},
                    ],
                }
            ],
            "groups": [{"key": "personal", "label": "Registro personal"}],
            "survivor_ref": disc_a["ref"],
            "can_select_survivor": True,
            "different_count": 1,
            "review_id": "browser-file-join",
            "file_join": {
                "parts": bool(file_join.get("parts")),
                "copies": bool(file_join.get("copies")),
                "file_count": 2,
                "order": [disc_b["ref"], disc_a["ref"]] if file_join.get("parts") else [],
                "files": [
                    {
                        "ref": disc_a["ref"],
                        "name": "Lawrence CD2.avi",
                        "part": "",
                        "detected_part": "2",
                    },
                    {
                        "ref": disc_b["ref"],
                        "name": "Lawrence CD1.avi",
                        "part": "",
                        "detected_part": "1",
                    },
                ],
            },
        }
        merge_requests: list[dict[str, Any]] = []

        def merge(route) -> None:
            merge_requests.append(route.request.post_data_json)
            route.fulfill(
                status=200,
                content_type="application/json",
                body=json.dumps(
                    {
                        "ok": True,
                        "reason": "merged",
                        "item": disc_a,
                        "operation": {"id": "merge-1", "action": "merge_parts", "can_undo": True},
                    }
                ),
            )

        page.route(
            "**/api/curation/history?*",
            lambda route: route.fulfill(
                status=200,
                content_type="application/json",
                body=json.dumps({"operations": history, "count": len(history)}),
            ),
        )
        page.route(
            "**/api/curation/compare",
            lambda route: route.fulfill(
                status=200, content_type="application/json", body=json.dumps(compare_payload)
            ),
        )
        page.route("**/api/curation/merge", merge)
        page.route(
            "**/api/curation",
            lambda route: route.fulfill(
                status=200,
                content_type="application/json",
                body=json.dumps(
                    {
                        "cases": [case],
                        "counts": {"pending": 1, "duplicates": 1, "missing_link": 0, "deferred": 0},
                    }
                ),
            ),
        )
        self._open_and_wait_for_catalog(page)
        click_desktop_menu_action(page, "inbox")
        page.wait_for_selector("#inboxView:not([hidden])")
        page.locator('[data-curation-case="duplicate-lawrence"]').click()
        return merge_requests

    def test_curation_joins_two_entries_as_the_parts_of_one_copy(self) -> None:
        page = self.page
        history = [
            {
                "id": "operation-parts",
                "action": "merge_parts",
                "label": "Partes de Lawrence of Arabia: 2 archivos",
                "created_at": "2026-12-10T02:00:00Z",
                "status": "applied",
                "can_undo": True,
                "mode": "persistent",
                "summary": {"part_count": 2},
            }
        ]
        merge_requests = self._route_file_join_case(page, {"parts": True}, history)

        page.get_by_role("button", name="Unir como partes de la misma obra (CD1/CD2)").click()
        page.wait_for_selector("#mergeComparatorDialog[open]")
        page.wait_for_function(
            "document.querySelector('#mergeComparatorDialog').dataset.loading === 'false'"
        )
        self.assertIn("partes", page.locator("#mergeComparatorSubtitle").inner_text())
        confirm = page.locator("#confirmReviewedMerge")
        self.assertEqual(confirm.text_content(), "Unir como 2 partes")
        # The names propose the order: the second entry holds CD1.
        part_a = '[data-merge-part-choice="lawrence-a::catalog.json"]'
        part_b = '[data-merge-part-choice="lawrence-b::catalog.json"]'
        self.assertTrue(page.locator(f'{part_a}[value="2"]').is_checked())
        self.assertTrue(page.locator(f'{part_b}[value="1"]').is_checked())
        # A different personal status still has to be chosen by hand.
        self.assertTrue(confirm.is_disabled())
        page.locator('[data-merge-choice="status"][value="lawrence-a::catalog.json"]').check()
        self.assertTrue(confirm.is_enabled())
        # The same part twice blocks the join until the order is whole again.
        page.locator(f'{part_a}[value="1"]').check()
        self.assertTrue(confirm.is_disabled())
        self.assertEqual(
            page.locator("#mergeDecisionStatus").text_content(),
            "Cada parte tiene que usarse una sola vez",
        )
        page.locator(f'{part_b}[value="2"]').check()
        self.assertTrue(confirm.is_enabled())
        confirm.click()
        page.wait_for_function("!document.querySelector('#mergeComparatorDialog').open")

        self.assertEqual(len(merge_requests), 1)
        self.assertEqual(
            merge_requests[0]["parts"], ["lawrence-a::catalog.json", "lawrence-b::catalog.json"]
        )
        self.assertEqual(merge_requests[0]["choices"]["status"], "lawrence-a::catalog.json")
        page.wait_for_function(
            "(document.querySelector('#curationFeedback')?.textContent || '')"
            ".includes('unidas como partes')"
        )
        page.locator('[data-curation-filter="history"]').click()
        self.assertIn("Unión como partes", page.locator("#curationDetail").text_content() or "")

    def test_curation_merges_copies_keeping_every_file(self) -> None:
        page = self.page
        merge_requests = self._route_file_join_case(
            page, {"parts": False, "copies": True, "file_count": 2}, []
        )
        # Without one single file per entry, only the copies wording is offered.
        self.assertEqual(
            page.get_by_role("button", name="Unir como partes de la misma obra (CD1/CD2)").count(),
            0,
        )
        page.get_by_role(
            "button", name="Son copias de la misma obra: unir conservando los 2 archivos"
        ).click()
        page.wait_for_selector("#mergeComparatorDialog[open]")
        page.wait_for_function(
            "document.querySelector('#mergeComparatorDialog').dataset.loading === 'false'"
        )
        subtitle = page.locator("#mergeComparatorSubtitle").inner_text()
        self.assertIn("Son copias de la misma obra", subtitle)
        self.assertIn("Vista o por ver se elige una sola vez", subtitle)
        self.assertIn("«en catálogo» queda en sí si alguna copia lo estaba", subtitle)
        confirm = page.locator("#confirmReviewedMerge")
        self.assertEqual(confirm.text_content(), "Unir conservando 2 archivos")
        self.assertEqual(page.locator("[data-merge-part-choice]").count(), 0)
        self.assertTrue(confirm.is_disabled())
        page.locator('[data-merge-choice="status"][value="lawrence-b::catalog.json"]').check()
        confirm.click()
        page.wait_for_function("!document.querySelector('#mergeComparatorDialog').open")

        self.assertEqual(len(merge_requests), 1)
        # The same merge as ever: no parts, no new data.
        self.assertNotIn("parts", merge_requests[0])
        self.assertEqual(merge_requests[0]["choices"]["status"], "lawrence-b::catalog.json")
        page.wait_for_function(
            "(document.querySelector('#curationFeedback')?.textContent || '')"
            ".includes('Copias unidas')"
        )

    def test_catalog_compare_mode_refine_keeps_external_pick_and_searches_local_only(self) -> None:
        page = self.page
        self._open_and_wait_for_catalog(page)

        def handle_search(route) -> None:
            url = route.request.url
            body: dict[str, Any]
            if "external=true" in url:
                body = {"results": []}
                if "source=wikipedia" in url:
                    body = {
                        "results": [
                            {
                                "title": "Heat",
                                "year": "1995",
                                "source": "wikipedia",
                                "url": "https://es.wikipedia.org/wiki/Heat",
                            }
                        ]
                    }
            else:
                body = {"catalog": {"results": []}}
            route.fulfill(status=200, content_type="application/json", body=json.dumps(body))

        page.route("**/api/search?*", handle_search)
        candidate = {"id": "heat", "title": "Heat", "year": "1995", "kind": "pelicula"}
        page.route(
            "**/api/search/catalog-candidates",
            lambda route: route.fulfill(
                status=200,
                content_type="application/json",
                body=json.dumps({"results": [candidate]}),
            ),
        )

        page.locator("#catalogButton").click()
        page.locator("#query").focus()
        page.locator("#externalSource").check()
        page.locator("#query").fill("Heat")
        page.locator("#searchButton").click()
        page.wait_for_selector('[data-click="prepare-merge"][data-index="0"]')

        page.locator('[data-click="prepare-merge"][data-index="0"]').click()
        page.wait_for_function(
            "(document.querySelector('#catalogMergeResults').textContent || '').includes('Heat')"
        )
        self.assertIn("mode=compare", page.url)
        self.assertIn("candidate_source=wikipedia", page.url)
        self.assertIn("candidate_ref=", page.url)
        self.assertIn("Heat", page.locator("#collectionAnchor").inner_text())
        external_before = page.locator("#manualSearchResults").inner_text()
        self.assertIn("Heat", external_before)

        page.route(
            "**/api/search?*",
            lambda route: route.fulfill(
                status=200,
                content_type="application/json",
                body=json.dumps({"catalog": {"results": []}}),
            ),
        )
        page.locator("#query").fill("Heat edición restaurada")
        page.locator("#searchButton").click()
        page.wait_for_function(
            "document.querySelector('#catalogMergeStatus').textContent.includes('0 entradas')"
        )

        # El lado externo (ya fijo) no debe haberse vuelto a pedir ni a perder.
        self.assertEqual(page.locator("#manualSearchResults").inner_text(), external_before)
        self.assertFalse(page.locator("#backToCollection").is_hidden())
        merge_section_class = page.locator("#catalogMergeSection").get_attribute("class") or ""
        self.assertIn("active", merge_section_class)

        page.reload()
        page.wait_for_function(
            "document.querySelector('#collectionView').dataset.searchMode === 'compare'"
        )
        self.assertIn("Heat", page.locator("#collectionAnchor").inner_text())
        self.assertFalse(page.locator("#collectionAnchor").is_hidden())

    def test_search_unifies_saved_and_external_results_by_relevance(self) -> None:
        page = self.page
        self._open_and_wait_for_catalog(page)

        def handle_search(route) -> None:
            url = route.request.url
            body: dict[str, Any] = {"results": []}
            if "external=false" in url:
                body = {
                    "catalog": {
                        "results": [
                            {
                                "id": "heat",
                                "title": "Heat",
                                "year": "1995",
                                "kind": "pelicula",
                                "_search": {"score": 100},
                            }
                        ]
                    }
                }
            elif "source=wikipedia" in url:
                body = {
                    "results": [
                        {
                            "title": "Heat: documental",
                            "year": "2010",
                            "source": "wikipedia",
                            "url": "https://en.wikipedia.org/wiki/Heat",
                            "_search": {"score": 65},
                        }
                    ]
                }
                body["results"].extend(
                    {
                        "title": f"Heat {number}",
                        "source": "wikipedia",
                        "url": f"https://example.com/heat/{number}",
                        "_search": {"score": 40},
                    }
                    for number in range(5)
                )
            elif "source=imdb" in url:
                body = {
                    "results": [
                        {
                            "title": "Heat",
                            "year": "1995",
                            "source": "imdb",
                            "url": "https://www.imdb.com/title/tt0113277/",
                            "_search": {"score": 100},
                        }
                    ]
                }
            route.fulfill(json=body)

        page.route("**/api/search?*", handle_search)
        page.locator("#catalogButton").click()
        page.locator("#externalSource").check()
        page.locator("#query").fill("Heat")
        page.locator("#searchButton").click()
        page.wait_for_function("!document.querySelector('#searchButton').disabled")
        rows = page.locator(".unified-result-list article")
        self.assertEqual(rows.count(), 6)
        self.assertEqual(rows.nth(0).get_attribute("data-local-id"), "heat")
        self.assertEqual(rows.nth(1).get_attribute("data-result-source"), "imdb")
        self.assertEqual(rows.nth(2).get_attribute("data-result-source"), "wikipedia")
        self.assertTrue(page.locator("#grid").is_hidden())
        self.assertTrue(page.locator("#catalogMergeSection").is_hidden())
        self.assertEqual(page.locator(".search-source-heading").count(), 0)
        page.locator(".unified-load-more").click()
        self.assertEqual(rows.count(), 8)
        self.assertTrue(rows.nth(6).locator("h3").evaluate("el => document.activeElement === el"))
        self.assertTrue(page.locator(".unified-load-more").is_hidden())
        rows.nth(0).get_by_role("button", name="Abrir VHS").click()
        page.wait_for_selector("#detailDrawer[open] .vhs-back-cover")
        page.keyboard.press("Escape")
        page.set_viewport_size({"width": 320, "height": 740})
        self.assertTrue(page.evaluate("document.documentElement.scrollWidth <= innerWidth"))
        page.locator("#clearManualSearch").click()
        self.assertTrue(page.locator("#grid").is_visible())

    def test_catalog_can_search_and_add_a_jikan_result(self) -> None:
        page = self.page
        self._open_and_wait_for_catalog(page)
        submitted: list[dict[str, Any]] = []

        def handle_search(route) -> None:
            url = route.request.url
            body: dict[str, Any]
            if "external=true" not in url:
                body = {"catalog": {"results": []}}
            elif "source=jikan" in url:
                body = {
                    "results": [
                        {
                            "title": "Kimi no Na wa.",
                            "english_title": "Your Name.",
                            "year": "2016",
                            "kind": "anime",
                            "source": "jikan",
                            "url": "https://myanimelist.net/anime/32281",
                            "myanimelist_url": "https://myanimelist.net/anime/32281",
                            "mal_id": "32281",
                        }
                    ]
                }
            else:
                body = {"results": []}
            route.fulfill(status=200, content_type="application/json", body=json.dumps(body))

        def handle_add(route) -> None:
            submitted.append(route.request.post_data_json)
            route.fulfill(
                status=200,
                content_type="application/json",
                body=json.dumps({"ok": True, "reason": "added"}),
            )

        page.route("**/api/search?*", handle_search)
        page.route("**/api/add", handle_add)
        page.locator("#catalogButton").click()
        page.locator("#query").focus()
        page.locator("#externalSource").check()
        page.locator("#query").fill("Your Name")
        page.locator("#searchButton").click()

        jikan_group = page.locator('.external-result[data-result-source="jikan"]')
        jikan_group.get_by_role("heading", name="Kimi no Na wa.", exact=True).wait_for()
        self.assertIn(
            "no está afiliada a MyAnimeList", page.locator("#manualSearchResults").inner_text()
        )
        jikan_group.get_by_role("button", name="Agregar").click()
        page.wait_for_function(
            "[...document.querySelectorAll('[data-result-source=\"jikan\"] button')]"
            ".some((button) => button.textContent === 'Agregado')"
        )

        self.assertEqual(len(submitted), 1)
        self.assertEqual(submitted[0]["source"], "jikan")
        self.assertEqual(submitted[0]["mal_id"], "32281")
        self.assertEqual(submitted[0]["myanimelist_url"], "https://myanimelist.net/anime/32281")

    def test_external_rows_review_duplicate_without_repeating_search(self) -> None:
        page = self.page
        self._open_and_wait_for_catalog(page)
        search_requests: list[str] = []
        add_requests: list[dict[str, Any]] = []

        def handle_search(route) -> None:
            url = route.request.url
            search_requests.append(url)
            body: dict[str, Any]
            if "external=true" in url and "source=wikipedia" in url:
                body = {
                    "results": [
                        {
                            "title": "Heat",
                            "year": "1995",
                            "kind": "pelicula",
                            "source": "wikipedia",
                            "url": "https://en.wikipedia.org/wiki/Heat_(1995_film)",
                            "description": (
                                "Una película de Michael Mann sobre dos hombres "
                                "enfrentados por un robo en Los Ángeles."
                            ),
                        }
                    ]
                }
            elif "external=true" in url:
                body = {"results": []}
            else:
                body = {"catalog": {"results": []}}
            route.fulfill(status=200, content_type="application/json", body=json.dumps(body))

        def handle_add(route) -> None:
            payload = route.request.post_data_json
            add_requests.append(payload)
            if payload.get("action") == "force":
                body = {"ok": True, "reason": "added"}
            else:
                body = {
                    "ok": False,
                    "reason": "possible_duplicate",
                    "candidates": [
                        {
                            "id": "heat",
                            "title": "Heat",
                            "year": "1995",
                            "kind": "pelicula",
                            "reason": "exact_title_year",
                            "source": "wikipedia",
                        }
                    ],
                }
            route.fulfill(status=200, content_type="application/json", body=json.dumps(body))

        page.route("**/api/search?*", handle_search)
        page.route("**/api/add", handle_add)
        page.locator("#catalogButton").click()
        page.locator("#externalSource").check()
        page.locator("#query").fill("Heat")
        page.locator("#searchButton").click()

        row = page.locator('.external-result[data-result-source="wikipedia"]')
        row.get_by_role("heading", name="Heat", exact=True).wait_for()
        self.assertLess(row.bounding_box()["height"], 220)
        self.assertEqual(
            page.locator("#manualSearchResults").evaluate(
                "element => element.scrollWidth <= element.clientWidth"
            ),
            True,
        )
        row.get_by_role("link", name="Abrir en Wikipedia").wait_for()
        page.set_viewport_size({"width": 320, "height": 740})
        self.assertTrue(
            row.locator(".result-summary").evaluate(
                "element => element.scrollHeight <= element.clientHeight"
            )
        )
        self.assertTrue(page.evaluate("document.documentElement.scrollWidth <= innerWidth"))
        page.set_viewport_size({"width": 1440, "height": 900})
        add_button = row.get_by_role("button", name="Agregar a colección")
        add_button.click()

        review = page.locator("#duplicateReview")
        review.get_by_role("heading", name="Revisá esta posible coincidencia").wait_for()
        self.assertIn("título y año exactos", review.inner_text())
        self.assertIn("Esta obra todavía no se agregó", review.inner_text())
        self.assertEqual(
            review.get_by_role("button", name="Abrir ficha guardada").get_attribute("data-id"),
            "heat",
        )
        review.get_by_role("button", name="Abrir ficha guardada").click()
        page.wait_for_selector("#detailDrawer[open]")
        self.assertEqual(page.locator("#detailDrawer .drawer-title-main").text_content(), "Heat")
        page.keyboard.press("Escape")
        count_before_dismiss = len(search_requests)
        review.get_by_role("button", name="Seguir buscando").click()
        self.assertTrue(review.is_hidden())
        self.assertEqual(len(search_requests), count_before_dismiss)
        self.assertTrue(add_button.evaluate("element => document.activeElement === element"))

        add_button.click()
        review.locator("summary").click()
        review.get_by_role("button", name="Agregar como obra distinta").click()
        page.wait_for_function("document.querySelector('#duplicateReview').hidden")
        self.assertEqual(add_requests[-1]["action"], "force")

    def test_jikan_cooldown_shows_labeled_offline_fallback_and_attribution(self) -> None:
        page = self.page
        self._open_and_wait_for_catalog(page)

        def handle_search(route) -> None:
            url = route.request.url
            body: dict[str, Any] = {"results": []}
            if "source=jikan" in url:
                body = {
                    "results": [
                        {
                            "title": "Death Note",
                            "year": "2006",
                            "kind": "anime",
                            "source": "anime_offline_database",
                            "_search_shelf": "jikan",
                            "fallback_reason": "rate_limited",
                            "offline": True,
                            "url": "https://myanimelist.net/anime/1535",
                            "myanimelist_url": "https://myanimelist.net/anime/1535",
                            "mal_id": "1535",
                            "snapshot_date": "2026-07-04",
                        }
                    ],
                    "external": {
                        "sources": {
                            "jikan": {
                                "status": "cooldown",
                                "error": "HTTP Error 429",
                                "retry_after_seconds": 90,
                            },
                            "anime_offline_database": {
                                "status": "ok",
                                "snapshot_date": "2026-07-04",
                                "result_count": 1,
                            },
                        }
                    },
                }
            route.fulfill(status=200, content_type="application/json", body=json.dumps(body))

        page.route("**/api/search?*", handle_search)
        page.locator("#catalogButton").click()
        page.locator("#query").focus()
        page.locator("#externalSource").check()
        page.locator("#query").fill("Death Note")
        page.locator("#searchButton").click()

        jikan_group = page.locator('.external-result[data-result-source="anime_offline_database"]')
        jikan_group.get_by_role("heading", name="Death Note", exact=True).wait_for()
        page.locator(".unified-sources summary").click()
        text = page.locator("#manualSearchResults").inner_text()
        self.assertIn("Respaldo local", text)
        self.assertIn("Anime DB offline", text)
        self.assertIn("ODbL/DbCL", text)
        self.assertIn("Jikan alcanzó su límite temporal", text)

    def test_catalog_link_mode_refine_keeps_local_item_and_searches_external_only(self) -> None:
        page = self.page
        self._open_and_wait_for_catalog(page)

        def handle_search(route) -> None:
            url = route.request.url
            body: dict[str, Any] = {"results": []}
            if "source=wikipedia" in url and "restaurada" in url:
                body = {
                    "results": [
                        {
                            "title": "Heat (edición restaurada)",
                            "year": "1995",
                            "source": "wikipedia",
                            "url": "https://es.wikipedia.org/wiki/Heat_restaurada",
                        }
                    ]
                }
            route.fulfill(status=200, content_type="application/json", body=json.dumps(body))

        page.route("**/api/search?*", handle_search)

        page.evaluate("openDetail('heat')")
        page.wait_for_selector("#detailDrawer[open]")
        page.locator('[data-section="availability"]').click()
        page.locator('[data-click="find-link"]').click()
        page.wait_for_selector("#catalogMergeSection.active")
        self.assertIn("mode=link", page.url)
        self.assertIn("link_id=heat", page.url)
        self.assertIn("Heat", page.locator("#collectionAnchor").inner_text())
        local_before = page.locator("#catalogMergeResults").inner_text()
        self.assertIn("Heat", local_before)

        page.locator("#query").fill("Heat edición restaurada")
        page.locator("#searchButton").click()
        page.wait_for_function(
            "document.querySelector('#manualSearchResults').textContent.includes('restaurada')"
        )

        # El lado local (ya fijo) no debe haberse alterado por refinar la query.
        self.assertEqual(page.locator("#catalogMergeResults").inner_text(), local_before)
        self.assertFalse(page.locator("#backToCollection").is_hidden())

        page.go_back()
        page.wait_for_function(
            "document.querySelector('#catalogMergeSection').classList.contains('active')"
        )
        self.assertIn("Heat", page.locator("#catalogMergeResults").inner_text())
        self.assertFalse(page.locator("#backToCollection").is_hidden())


class ScannerBrowserTests(unittest.TestCase):
    """Bandeja > Scanner coverage. Isolated from BrowserInterfaceTests because
    confirming "Conservar ambas" writes a new catalog item -- sharing that
    mutation with read-only assertions elsewhere would make test order
    matter."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.temporary = tempfile.TemporaryDirectory()
        root = Path(cls.temporary.name)
        cls.catalog_path = root / "catalog.json"
        JsonCatalogRepository(cls.catalog_path, normalize_item).write(
            [
                normalize_item(
                    {
                        "id": "legacy-1917",
                        "title": "1917",
                        "year": "1917",
                        "kind": "pelicula",
                        "source": "imdb",
                        "url": "https://www.imdb.com/title/tt8579674/",
                        "imdb_url": "https://www.imdb.com/title/tt8579674/",
                    }
                ),
            ]
        )
        cls.owner_password = "a-long-scanner-browser-test-password"
        cls.instance_path = root / "instance.db"
        cls.media_path = root / "media"
        cls.media_path.mkdir()
        (cls.media_path / "1917.2019.1080p.BluRay.mkv").write_bytes(b"numeric-title")
        AuthService(SqliteIdentityRepository(cls.instance_path)).bootstrap_owner(
            "lucas",
            cls.owner_password,
            catalog_name="Catálogo de Lucas",
            source_paths=[str(cls.catalog_path)],
            write_path=str(cls.catalog_path),
        )
        cls.port = available_port()
        cls.base_url = f"http://127.0.0.1:{cls.port}"
        cls.config = ViewerConfig(
            patterns=[str(cls.catalog_path)],
            title="Movie Inbox Scanner Test",
            write_json=str(cls.catalog_path),
            image_cache=False,
            image_cache_dir=str(root / "images"),
            image_cache_max_bytes=1024,
            port=cls.port,
            api_token="scanner-browser-test-token",
            instance_db=str(cls.instance_path),
            member_catalog_dir=str(root / "member-catalogs"),
            library_allowed_roots=(str(cls.media_path),),
            library_scheduler_poll_seconds=3600,
        )
        cls.server = uvicorn.Server(
            uvicorn.Config(
                create_app(cls.config), host="127.0.0.1", port=cls.port, log_level="error"
            )
        )
        cls.server_thread = threading.Thread(target=cls.server.run, daemon=True)
        cls.server_thread.start()
        wait_until_healthy(cls.base_url)

        cls.playwright = sync_playwright().start()
        cls.browser = cls.playwright.chromium.launch()
        # bypass_csp: without it, Page.evaluate/wait_for_function on any page
        # after the first one opened in a context hits the app's strict CSP
        # ("script-src 'self'", no 'unsafe-eval') and raises EvalError -- a
        # Playwright/Chromium quirk unrelated to the app itself, only visible
        # to test automation.
        cls.context = cls.browser.new_context(
            viewport={"width": 1280, "height": 900}, bypass_csp=True
        )
        setup_page = cls.context.new_page()
        setup_page.goto(cls.base_url)
        setup_page.get_by_label("Usuario").fill("lucas")
        setup_page.get_by_label("Contraseña", exact=True).fill(cls.owner_password)
        setup_page.get_by_role("button", name="Entrar").click()
        setup_page.wait_for_selector("#homeView:not([hidden])")

        cls.headers = {
            "X-Movie-Inbox-Token": cls.config.api_token,
            "Origin": cls.base_url,
            "Content-Type": "application/json",
        }
        library = setup_page.request.post(
            f"{cls.base_url}/api/libraries",
            data=json.dumps(
                {"name": "Peliculas", "root_path": str(cls.media_path), "schedule": "manual"}
            ),
            headers=cls.headers,
        ).json()["library"]
        cls.library_id = library["id"]
        run_library_scan(setup_page, cls.base_url, cls.headers, library["id"])
        deadline = time.monotonic() + 10
        queue: dict[str, object] = {}
        while time.monotonic() < deadline:
            queue = setup_page.request.get(
                f"{cls.base_url}/api/scanner/queue", headers=cls.headers
            ).json()
            if queue.get("count"):
                break
            time.sleep(0.1)
        else:
            raise RuntimeError("Scanner queue was not populated in time")
        queue_items = queue.get("items")
        if not isinstance(queue_items, list) or not queue_items:
            raise RuntimeError("Scanner queue did not include any items")
        queue_item = queue_items[0]
        if not isinstance(queue_item, dict) or not isinstance(queue_item.get("id"), str):
            raise RuntimeError("Scanner queue item did not include an id")
        cls.queue_item_id = queue_item["id"]
        setup_page.close()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.context.close()
        cls.browser.close()
        cls.playwright.stop()
        cls.server.should_exit = True
        cls.server_thread.join(timeout=10)
        cls.temporary.cleanup()

    def test_bandeja_scanner_confirms_a_distinct_work_behind_a_review_step(self) -> None:
        page = self.context.new_page()
        page.goto(self.base_url)
        page.wait_for_selector("#homeView:not([hidden])")

        click_desktop_menu_action(page, "inbox")
        page.locator("#inboxScannerMode").click()
        page.locator(f'[data-scanner-item="{self.queue_item_id}"]').click()

        # Step 1: the guard renders as "review-distinct" and is not yet
        # confirming. Title/year/kind fields are pre-filled from the scanned
        # filename, so no form input is needed for either step to submit.
        page.wait_for_selector('[data-scanner-review="review-distinct"]')
        self.assertEqual(page.locator("section.scanner-create-guard.is-confirming").count(), 0)
        page.locator('[data-scanner-review="review-distinct"]').click()

        # Step 2: the same section now carries "is-confirming" and the button
        # flips to "create-distinct" -- the server-issued review token that
        # gates this, not copy, is what makes the second click succeed.
        page.wait_for_selector('[data-scanner-review="create-distinct"]')
        self.assertGreater(page.locator("section.scanner-create-guard.is-confirming").count(), 0)
        page.locator('[data-scanner-review="create-distinct"]').click()

        page.wait_for_function(
            f"""
            () => fetch('/api/scanner/queue', {{
                headers: {{'X-Movie-Inbox-Token': '{self.config.api_token}'}}
            }}).then((response) => response.json()).then((data) => data.count === 0)
            """,
            timeout=10000,
        )

        # Regression: #curationFeedback used to be nested inside
        # #curationInboxPanel, which goes `hidden` in Scanner mode -- every
        # Scanner success message rendered into a display:none element. It
        # now lives as a sibling of the mode tabs, so it must be visible here.
        # The queue-count wait above only proves the server finished; give the
        # frontend's own re-render (loadScannerQueue + setCurationFeedback)
        # a moment to catch up before reading the feedback text.
        page.wait_for_function(
            "() => (document.querySelector('#curationFeedback')?.textContent"
            " || '').includes('cambió')"
        )
        self.assertTrue(page.locator("#curationFeedback").is_visible())
        self.assertIn("Tu catálogo cambió", page.locator("#curationFeedback").inner_text())

        page.close()

    def test_badge_and_scope_strip_separate_scanner_from_personal_scope(self) -> None:
        page = self.context.new_page()
        page.goto(self.base_url)
        page.wait_for_selector("#homeView:not([hidden])")

        # This fixture's only catalog item ("legacy-1917") already has an
        # imdb_url, so it never shows up as a pending Curaduria case -- the
        # personal badge must stay hidden while the scanner one is not.
        # loadCatalog() populates both counts asynchronously after the home
        # view is already visible, so wait for the scanner badge specifically
        # rather than reading a snapshot right after page load.
        open_desktop_menu(page)
        page.locator("[data-menu-scanner-badge]").wait_for(state="visible")
        self.assertFalse(page.locator("[data-menu-inbox-badge]").is_visible())
        self.assertEqual(page.locator("[data-menu-scanner-badge]").inner_text(), "1")

        page.locator('[data-click="menu-inbox"]').click()
        self.assertEqual(page.locator("#inboxCurationMode").inner_text(), "Tu catálogo")
        self.assertIn(
            "Inventario de la instancia",
            page.locator("#inboxScannerMode").get_attribute("title") or "",
        )

        page.locator("#inboxScannerMode").click()
        page.locator(f'[data-scanner-item="{self.queue_item_id}"]').click()
        page.wait_for_selector('[data-scope-chip="identity"][data-active="true"]')
        summary = page.locator("#scopeStripSummary").inner_text()
        self.assertIn("archivo físico", summary)
        self.assertIn("identidad compartida", summary)

        page.close()

    def test_bandeja_scanner_candidate_shows_your_catalog_origin(self) -> None:
        # Runs before test_bandeja_scanner_confirms_a_distinct_work_behind_a_review_step
        # (alphabetical "candidate" < "confirms"): that test consumes the only
        # queue item, so this read-only assertion has to observe it first.
        page = self.context.new_page()
        page.goto(self.base_url)
        page.wait_for_selector("#homeView:not([hidden])")

        click_desktop_menu_action(page, "inbox")
        page.locator("#inboxScannerMode").click()
        page.locator(f'[data-scanner-item="{self.queue_item_id}"]').click()

        origin = page.locator(".scanner-candidate-origin").first
        origin.wait_for(state="visible")
        # text-transform: uppercase (same styling as .scanner-candidate-index)
        # means inner_text() reflects the rendered case, not the DOM string.
        self.assertEqual(origin.inner_text(), "EN TU CATÁLOGO")

        page.close()

    def test_bandeja_scanner_cause_bucket_badges_and_filters_the_queue(self) -> None:
        # Runs before ..._confirms_... (alphabetical "cause" < "confirms"):
        # read-only, but the queue item needs to still be pending.
        page = self.context.new_page()
        page.goto(self.base_url)
        page.wait_for_selector("#homeView:not([hidden])")

        click_desktop_menu_action(page, "inbox")
        page.locator("#inboxScannerMode").click()
        page.wait_for_selector(f'[data-scanner-item="{self.queue_item_id}"]')

        # "1917" detected as title="1917"/year="2019" against a catalog item
        # year="1917" -- exact title, year conflict -- lands in year_type_conflict.
        self.assertEqual(page.locator("#scannerAllCount").inner_text(), "1")
        self.assertEqual(page.locator("#scannerYearTypeConflictCount").inner_text(), "1")
        self.assertEqual(page.locator("#scannerMissingIdentityCount").inner_text(), "0")
        self.assertEqual(page.locator("#scannerLikelyExistingCount").inner_text(), "0")
        self.assertEqual(page.locator("#scannerNoSignalCount").inner_text(), "0")

        row = page.locator(f'[data-scanner-item="{self.queue_item_id}"]')
        # .member-state is text-transform: uppercase; inner_text() reflects
        # the rendered case, not the DOM string (same as P1-b's origin chip).
        self.assertIn("CONFLICTO DE AÑO/TIPO", row.inner_text())
        self.assertGreater(row.locator(".member-state-attention").count(), 0)

        page.locator('[data-scanner-filter="missing_identity"]').click()
        page.wait_for_selector(".curation-empty.compact")

        page.locator('[data-scanner-filter="year_type_conflict"]').click()
        page.wait_for_selector(f'[data-scanner-item="{self.queue_item_id}"]')

        page.close()

    def test_bandeja_scanner_candidates_beyond_three_stay_collapsed(self) -> None:
        # Independent of the alphabetical-order convention the other tests in
        # this class rely on: this one cleans up its own queue item via
        # addCleanup, so it can't leak state into ..._confirms_... regardless
        # of when it runs.
        (self.media_path / "Quartz Lantern Meridian.2010.1080p.mkv").write_bytes(
            b"collapsed-candidates"
        )

        def add_items(items: list[CatalogItem]) -> tuple[bool, None]:
            items.extend(
                normalize_item(row)
                for row in [
                    {
                        "id": "quartz-a",
                        "title": "Quartz Lantern Meridian",
                        "year": "2010",
                        "kind": "documental",
                    },
                    {
                        "id": "quartz-b",
                        "title": "Quartz Lantern Meridian",
                        "kind": "pelicula",
                    },
                    {
                        "id": "quartz-c",
                        "title": "Quartz Lantern Meridian",
                        "year": "2010",
                        "kind": "serie",
                    },
                    {
                        "id": "quartz-d",
                        "title": "Quartz Lantern Meridian",
                        "year": "1975",
                        "kind": "pelicula",
                    },
                    {
                        "id": "quartz-e",
                        "title": "Quartz Lantern Meridian",
                        "year": "1980",
                        "kind": "pelicula",
                    },
                ]
            )
            return True, None

        JsonCatalogRepository(self.catalog_path, normalize_item).mutate(add_items)

        page = self.context.new_page()
        page.goto(self.base_url)
        page.wait_for_selector("#homeView:not([hidden])")
        run_library_scan(page, self.base_url, self.headers, self.library_id)

        deadline = time.monotonic() + 10
        queue_item_id = ""
        while time.monotonic() < deadline:
            queue = page.request.get(
                f"{self.base_url}/api/scanner/queue", headers=self.headers
            ).json()
            match = next(
                (
                    item
                    for item in queue["items"]
                    if item["detected_title"] == "Quartz Lantern Meridian"
                ),
                None,
            )
            if match:
                queue_item_id = match["id"]
                break
            time.sleep(0.1)
        else:
            raise RuntimeError("New scanner item was not found in time")

        self.addCleanup(
            lambda: self.context.request.post(
                f"{self.base_url}/api/scanner/queue/{queue_item_id}",
                data=json.dumps({"action": "ignore"}),
                headers=self.headers,
            )
        )

        click_desktop_menu_action(page, "inbox")
        page.locator("#inboxScannerMode").click()
        page.locator(f'[data-scanner-item="{queue_item_id}"]').click()
        page.wait_for_selector(".scanner-candidate-card")

        # All 5 fixture items must surface as candidates -- if the legacy
        # silent-auto-match path swallowed one, this catches it directly.
        self.assertEqual(page.locator(".scanner-candidate-card").count(), 5)
        self.assertEqual(page.locator(".scanner-candidates > .scanner-candidate-card").count(), 3)
        hidden_cards = page.locator("details.scanner-candidates-more .scanner-candidate-card")
        self.assertEqual(hidden_cards.count(), 2)
        self.assertFalse(hidden_cards.first.is_visible())

        page.locator("details.scanner-candidates-more summary").click()
        self.assertTrue(hidden_cards.first.is_visible())

        page.close()


class LoginAccessibilityTests(unittest.TestCase):
    """Login page coverage. Only needs the server up, not an authenticated
    session, so it gets its own minimal fixture."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.temporary = tempfile.TemporaryDirectory()
        root = Path(cls.temporary.name)
        catalog_path = root / "catalog.json"
        JsonCatalogRepository(catalog_path, normalize_item).write(
            [normalize_item({"id": "heat", "title": "Heat", "year": "1995"})]
        )
        instance_path = root / "instance.db"
        AuthService(SqliteIdentityRepository(instance_path)).bootstrap_owner(
            "lucas",
            "a-long-login-browser-test-password",
            catalog_name="Catálogo de Lucas",
            source_paths=[str(catalog_path)],
            write_path=str(catalog_path),
        )
        cls.port = available_port()
        cls.base_url = f"http://127.0.0.1:{cls.port}"
        config = ViewerConfig(
            patterns=[str(catalog_path)],
            title="Movie Inbox Login Test",
            write_json=str(catalog_path),
            image_cache=False,
            image_cache_dir=str(root / "images"),
            image_cache_max_bytes=1024,
            port=cls.port,
            api_token="login-browser-test-token",
            instance_db=str(instance_path),
            member_catalog_dir=str(root / "member-catalogs"),
        )
        cls.server = uvicorn.Server(
            uvicorn.Config(create_app(config), host="127.0.0.1", port=cls.port, log_level="error")
        )
        cls.server_thread = threading.Thread(target=cls.server.run, daemon=True)
        cls.server_thread.start()
        wait_until_healthy(cls.base_url)
        cls.playwright = sync_playwright().start()
        cls.browser = cls.playwright.chromium.launch()

    @classmethod
    def tearDownClass(cls) -> None:
        cls.browser.close()
        cls.playwright.stop()
        cls.server.should_exit = True
        cls.server_thread.join(timeout=10)
        cls.temporary.cleanup()

    def test_decorative_member_photo_is_not_an_empty_landmark(self) -> None:
        page = self.browser.new_page()
        page.goto(f"{self.base_url}/login")
        page.wait_for_selector("#loginForm")

        # A decorative image wrapped only in `aria-hidden="true"` produces no
        # landmark at all; the old markup used a bare <aside>, which browsers
        # expose as an (empty, unlabelled) "complementary" landmark region.
        snapshot = page.locator("body").aria_snapshot()
        self.assertNotIn("complementary", snapshot)
        page.close()

    def test_login_password_eye_and_compact_submit_fit_the_membership_card(self) -> None:
        page = self.browser.new_page(viewport={"width": 480, "height": 900})
        page.goto(f"{self.base_url}/login")
        page.wait_for_selector("#loginForm")

        password_box = page.locator("#loginPassword").bounding_box()
        visibility = page.locator("#showPassword")
        visibility_box = visibility.bounding_box()
        submit_box = page.locator("#loginSubmit").bounding_box()
        pass_box = page.locator(".member-login-pass").bounding_box()
        self.assertIsNotNone(password_box)
        self.assertIsNotNone(visibility_box)
        self.assertIsNotNone(submit_box)
        self.assertIsNotNone(pass_box)
        self.assertGreaterEqual(visibility_box["height"], 44)
        self.assertGreaterEqual(visibility_box["x"], password_box["x"] + password_box["width"] - 48)
        self.assertLessEqual(
            visibility_box["y"] + visibility_box["height"],
            password_box["y"] + password_box["height"] + 1,
        )
        self.assertGreaterEqual(submit_box["y"], password_box["y"] + password_box["height"])
        self.assertGreaterEqual(submit_box["width"], 132)
        self.assertLess(submit_box["width"], password_box["width"])
        self.assertAlmostEqual(
            submit_box["x"] + submit_box["width"] / 2,
            password_box["x"] + password_box["width"] / 2,
            delta=1,
        )
        self.assertLess(pass_box["height"], pass_box["width"])
        self.assertEqual(page.locator("#loginForm input[type='checkbox']").count(), 0)
        self.assertEqual(page.get_by_role("button", name="Entrar", exact=True).count(), 1)
        self.assertEqual(page.locator("#loginPassword").get_attribute("type"), "password")
        self.assertEqual(visibility.get_attribute("aria-label"), "Mostrar contraseña")
        visibility.click()
        self.assertEqual(page.locator("#loginPassword").get_attribute("type"), "text")
        self.assertEqual(visibility.get_attribute("aria-pressed"), "true")
        self.assertEqual(visibility.get_attribute("aria-label"), "Ocultar contraseña")
        visibility.click()
        self.assertEqual(page.locator("#loginPassword").get_attribute("type"), "password")

        page.evaluate("setFeedback('Usuario o contraseña incorrectos.')")
        feedback_box = page.locator("#loginFeedback").bounding_box()
        footer_box = page.locator(".login-pass-footer").bounding_box()
        self.assertIsNotNone(feedback_box)
        self.assertIsNotNone(footer_box)
        self.assertLessEqual(feedback_box["y"] + feedback_box["height"], footer_box["y"])
        page.close()


if __name__ == "__main__":
    unittest.main()
