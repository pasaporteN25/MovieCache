"""U9: preferencia por dispositivo y carga diferida en Chromium."""

import unittest

from tests.browser import test_ui_browser as fixture


class LibrarySoundTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture.BrowserInterfaceTests.setUpClass.__func__(cls)

    @classmethod
    def tearDownClass(cls):
        fixture.BrowserInterfaceTests.tearDownClass.__func__(cls)

    setUp = fixture.BrowserInterfaceTests.setUp
    tearDown = fixture.BrowserInterfaceTests.tearDown

    def test_preference_and_lazy_audio(self):
        self.page.add_init_script("localStorage.removeItem('movie-inbox-library-sound')")
        requests = []
        self.page.on(
            "request",
            lambda request: (
                requests.append(request.url) if "/static/sound/" in request.url else None
            ),
        )
        self.page.goto(self.base_url)
        fixture.wait_for_app_ready(self.page)
        self.assertEqual(requests, [])
        fixture.open_desktop_menu(self.page)
        switch = self.page.get_by_role("switch", name="Sonidos de la biblioteca")
        self.assertFalse(switch.is_checked())
        self.page.locator("#librarySoundSelection").select_option("02-clic")
        switch.check()
        self.page.wait_for_timeout(300)
        self.assertTrue(any(url.endswith("/02-clic.wav") for url in requests))
        switch.uncheck()
        self.assertFalse(switch.is_checked())
        state = self.page.evaluate("JSON.parse(localStorage.getItem('movie-inbox-library-sound'))")
        self.assertFalse(state["enabled"])
        self.assertEqual(state["selection"], "02-clic")
