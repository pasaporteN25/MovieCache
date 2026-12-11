"""IP5: identidad elegida por una persona, con API simulada."""

import unittest
from pathlib import Path

from playwright.sync_api import expect

from tests.browser import test_ui_browser as fixture


class PeopleUITests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture.BrowserInterfaceTests.setUpClass.__func__(cls)

    @classmethod
    def tearDownClass(cls):
        fixture.BrowserInterfaceTests.tearDownClass.__func__(cls)

    setUp = fixture.BrowserInterfaceTests.setUp
    tearDown = fixture.BrowserInterfaceTests.tearDown

    def test_homonyms_require_choice_and_existing_qid_is_reused(self):
        writes = []
        candidates = [
            {
                "person_ref": "wikidata:Q1",
                "name": "Kim",
                "description": "Director",
                "image_url": "https://image.tmdb.org/t/p/w185/test.jpg",
                "sources": ["wikidata"],
                "existing": None,
            },
            {
                "person_ref": "wikidata:Q2",
                "name": "Kim",
                "description": "Actor",
                "sources": ["wikidata"],
                "existing": {
                    "collections": [
                        {"collection_id": "c2", "role": "cast", "followed": False, "count": 3}
                    ]
                },
            },
        ]
        self.page.route(
            "**/api/people/search?*",
            lambda route: route.fulfill(
                json={
                    "chosen": None,
                    "sources": {"wikidata": "ok", "tmdb": "not_configured"},
                    "candidates": candidates,
                }
            ),
        )
        image = (
            Path(__file__).resolve().parents[2]
            / "src/movie_inbox/web/static/img/home-category-plaque-v1.png"
        )
        self.page.route("**/image-cache?*", lambda route: route.fulfill(path=image))

        def create(route):
            writes.append(route.request.post_data_json)
            route.fulfill(json={"ok": True, "created": False, "collection": {"id": "c2"}})

        self.page.route("**/api/people/collections", create)
        self.page.goto(self.base_url)
        fixture.wait_for_app_ready(self.page)
        group = self.page.get_by_role("radiogroup", name="Tipo de búsqueda")
        group.get_by_role("radio", name="Obra").focus()
        self.page.keyboard.press("ArrowRight")
        self.assertTrue(group.get_by_role("radio", name="Persona").is_checked())
        self.page.get_by_role("searchbox", name="Buscar por nombre").fill("Kim")
        actor = self.page.get_by_role("article", name="Kim").nth(1)
        actor.wait_for()
        follow = actor.get_by_role("button", name="Seguir la existente · Reparto")
        expect(follow).to_have_accessible_description("Kim Actor")
        self.page.get_by_text("TMDb no está configurado en esta instancia.").wait_for()
        self.page.locator(".person-candidate .person-portrait img.is-loaded").wait_for()
        expect(actor.locator(".person-portrait-initial")).to_have_text("K")
        expect(actor.locator(".person-portrait-initial")).to_be_visible()
        self.assertEqual(writes, [])
        self.page.emulate_media(reduced_motion="reduce")
        for width in (320, 390, 768, 860, 861, 1024, 1280, 1440, 1920):
            with self.subTest(width=width):
                self.page.set_viewport_size({"width": width, "height": 900})
                self.assertTrue(
                    self.page.evaluate(
                        """() => {
                            const {clientWidth, scrollWidth} = document.documentElement;
                            const selector = '.hs-mode label, .person-role-action';
                            const pairs = document.querySelectorAll(
                                '.hs-mode, .person-role-actions'
                            );
                            return scrollWidth <= clientWidth && [...pairs].every(pair => {
                                const [first, second] = [...pair.children].map(
                                    el => el.getBoundingClientRect()
                                );
                                return first.top === second.top && first.right <= second.left;
                            }) &&
                                [...document.querySelectorAll(selector)].every(control => {
                                    const {left, right, height} = control.getBoundingClientRect();
                                    return height >= 44 && left >= 0 && right <= clientWidth &&
                                        getComputedStyle(control).transitionDuration === '0s';
                                });
                        }"""
                    )
                )
        self.page.set_viewport_size({"width": 1280, "height": 900})
        follow.click()
        self.page.get_by_text("Colección existente seguida. Encontrala en Club.").wait_for()
        self.assertEqual(writes, [{"person_ref": "wikidata:Q2", "role": "cast", "follow": True}])

    def test_person_source_error_is_visible(self):
        self.page.route(
            "**/api/people/search?*",
            lambda route: route.fulfill(
                json={
                    "chosen": None,
                    "sources": {"tmdb": "ok"},
                    "attribution": (
                        "This product uses the TMDB API but is not endorsed or certified by TMDB."
                    ),
                    "candidates": [
                        {
                            "person_ref": "tmdb-person:12",
                            "name": "Ana",
                            "sources": ["tmdb"],
                            "existing": None,
                        }
                    ],
                }
            ),
        )
        self.page.route(
            "**/api/people/collections",
            lambda route: route.fulfill(
                status=409, json={"ok": False, "reason": "tmdb_not_configured"}
            ),
        )
        self.page.goto(self.base_url)
        fixture.wait_for_app_ready(self.page)
        self.page.get_by_role("radio", name="Persona", exact=True).click()
        self.page.get_by_role("searchbox", name="Buscar por nombre").fill("Ana")
        results = self.page.get_by_role("region", name="Resultados de personas")
        results.get_by_text("This product uses the TMDB API", exact=False).wait_for()
        self.assertIn(
            "This product uses the TMDB API", results.locator(":scope > :last-child").inner_text()
        )
        self.assertEqual(results.get_by_role("status").count(), 0)
        self.page.get_by_role("button", name="Crear y seguir · Dirección").click()
        self.page.get_by_text("TMDb no está configurado en esta instancia.").wait_for()
