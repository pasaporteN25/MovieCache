from __future__ import annotations

import json
import unittest

import test_ui_browser as fixtures

# Measure the API keys section itself: the admin export row still overflows by a few
# pixels at 390 px, which the mobile audit tracks as MW1.3 item 3.11.
SECTION_FITS = """() => {
    const list = document.querySelector('#apiKeysList');
    const section = list.closest('section') || list;
    const box = section.getBoundingClientRect();
    return box.right <= innerWidth + 0.5 && section.scrollWidth <= section.clientWidth + 0.5;
}"""


class ApiKeysBrowserTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixtures.BrowserInterfaceTests.setUpClass.__func__(cls)

    @classmethod
    def tearDownClass(cls):
        fixtures.BrowserInterfaceTests.tearDownClass.__func__(cls)

    setUp = fixtures.BrowserInterfaceTests.setUp
    tearDown = fixtures.BrowserInterfaceTests.tearDown

    def open_admin(self):
        self.page.goto(self.base_url + "/?view=admin")
        self.page.wait_for_selector("#adminView:not([hidden])")
        self.page.wait_for_selector("#apiKeysList .api-key-row")

    def test_save_and_remove_on_desktop_and_mobile(self):
        for width in (1280, 390):
            with self.subTest(width=width):
                self.page.set_viewport_size({"width": width, "height": 900})
                self.open_admin()
                field = self.page.locator("#apiKeysList input")
                self.assertEqual(field.get_attribute("type"), "password")
                field.fill("synthetic-token-1234")
                self.page.locator("#apiKeysList button[type=submit]").click()
                self.page.wait_for_function(
                    "document.querySelector('#apiKeysFeedback').textContent.includes('guardada')"
                )
                self.assertIn("…1234", self.page.locator("#apiKeysList").inner_text())
                self.assertEqual(self.page.locator("#apiKeysList input").input_value(), "")
                self.assertTrue(self.page.evaluate(SECTION_FITS))
                self.page.once("dialog", lambda dialog: dialog.accept())
                self.page.locator("#apiKeysList").get_by_role("button", name="Quitar").click()
                self.page.wait_for_function(
                    "document.querySelector('#apiKeysFeedback').textContent.includes('quitada')"
                )
                self.assertIn("Sin configurar", self.page.locator("#apiKeysList").inner_text())

    def test_server_key_and_insecure_channel(self):
        def status(route):
            route.fulfill(
                content_type="application/json",
                body=json.dumps(
                    {
                        "secure_channel": False,
                        "keys": [
                            {
                                "name": "tmdb",
                                "label": "TMDb",
                                "configured": True,
                                "origin": "server",
                                "managed_by_server": True,
                                "hint": "…1234",
                            },
                            {
                                "name": "other",
                                "label": "Otra fuente",
                                "configured": False,
                                "origin": "none",
                                "managed_by_server": False,
                                "hint": "",
                            },
                        ],
                    }
                ),
            )

        self.page.route("**/api/admin/api-keys", status)
        self.page.set_viewport_size({"width": 390, "height": 900})
        self.open_admin()
        rows = self.page.locator("#apiKeysList .api-key-row")
        self.assertIn("La administra el servidor", rows.nth(0).inner_text())
        self.assertEqual(rows.nth(0).locator("input, button").count(), 0)
        self.assertTrue(rows.nth(1).locator("input").is_disabled())
        self.assertTrue(rows.nth(1).locator("button").is_disabled())
        self.assertIn("HTTPS", self.page.locator("#apiKeysList").inner_text())
        self.assertTrue(self.page.evaluate(SECTION_FITS))
