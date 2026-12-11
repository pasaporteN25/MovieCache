"""The review pass survives a reload and supports keyboard and touch-sized layouts."""

from __future__ import annotations

import unittest
from typing import Any

from tests.browser import test_ui_browser as fixture


class CharadesReviewTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture.BrowserInterfaceTests.setUpClass.__func__(cls)

    @classmethod
    def tearDownClass(cls):
        fixture.BrowserInterfaceTests.tearDownClass.__func__(cls)

    setUp = fixture.BrowserInterfaceTests.setUp
    tearDown = fixture.BrowserInterfaceTests.tearDown

    def test_keyboard_tap_undo_and_resume(self):
        state: dict[str, Any] = {}
        for width in (1280, 390):
            with self.subTest(width=width):
                self.page.set_viewport_size({"width": width, "height": 800})
                state["works"] = [
                    {"key": str(i), "title": f"Obra {i}", "year": "1990"} for i in range(1, 4)
                ]
                state["decisions"] = {}

                def review(route):
                    pending = [w for w in state["works"] if w["key"] not in state["decisions"]]
                    route.fulfill(
                        json={
                            "pending": len(pending),
                            "works": pending,
                            "difficulties": ["facil", "medio", "medio_alto", "dificil"],
                        }
                    )

                def save(route):
                    decisions = state["decisions"]
                    body = route.request.post_data_json
                    if body["difficulty"]:
                        decisions[body["key"]] = body["difficulty"]
                    else:
                        decisions.pop(body["key"], None)
                    route.fulfill(json={"ok": True, "reason": "difficulty_saved"})

                self.page.route("**/api/charades/review?*", review)
                self.page.route("**/api/charades/difficulty", save)
                self.page.goto(self.base_url)
                fixture.wait_for_app_ready(self.page)
                self.page.locator("#systemMenu summary").click()
                self.page.locator("#charadesReviewButton").click()
                self.page.locator("#charadesList [role=option]").first.wait_for()
                self.page.keyboard.press("ArrowDown")
                self.page.keyboard.press("2")
                self.page.get_by_text("Obra 2: Medio. Guardado.").wait_for()
                self.page.locator('[data-difficulty="facil"]').click()
                self.page.get_by_text("Obra 3: Fácil. Guardado.").wait_for()
                self.page.locator("#charadesUndo").click()
                self.page.get_by_text("Se deshizo la asignación de Obra 3.").wait_for()
                self.assertEqual(state["decisions"], {"2": "medio"})
                self.assertTrue(
                    self.page.evaluate("document.documentElement.scrollWidth <= innerWidth")
                )
                self.page.reload()
                fixture.wait_for_app_ready(self.page)
                self.page.locator("#systemMenu summary").click()
                self.page.locator("#charadesReviewButton").click()
                self.page.get_by_text("2 obras pendientes").wait_for()
                self.assertEqual(self.page.locator("#charadesList [role=option]").count(), 2)
                self.assertNotIn("Obra 2", self.page.locator("#charadesList").inner_text())
                self.page.unroute("**/api/charades/review?*", review)
                self.page.unroute("**/api/charades/difficulty", save)
