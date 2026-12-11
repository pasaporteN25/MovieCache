"""Vista previa de temas en Inicio, con FilmAffinity simulado sin red."""

from __future__ import annotations

import unittest
from typing import Any

from tests.browser import test_home_search as home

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
