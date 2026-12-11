"""VHS consultation and persistent editor drafts on disposable catalogues."""

import os
import unittest
from pathlib import Path
from typing import Any, cast

from tests.browser import test_collection_counter as collection_fixture
from tests.browser import test_ui_browser as fixture


class VhsEditorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        fixture.BrowserInterfaceTests.setUpClass.__func__(cls)

    @classmethod
    def tearDownClass(cls):
        fixture.BrowserInterfaceTests.tearDownClass.__func__(cls)

    setUp = fixture.BrowserInterfaceTests.setUp
    tearDown = fixture.BrowserInterfaceTests.tearDown

    def open_case(self):
        self.page.goto(self.base_url + "?view=catalog")
        fixture.wait_for_app_ready(self.page)
        self.page.locator('#grid [data-id="heat"] .dvd-open-surface').click()
        self.page.wait_for_selector('[data-detail-mode="back-cover"] .vhs-edit-sticker')

    def test_touch_back_cover_close_is_visible_and_usable(self):
        # Decisión del owner 2026-12-10: el cierre táctil queda visible.
        context = self.browser.new_context(
            viewport={"width": 390, "height": 844},
            has_touch=True,
            is_mobile=True,
            reduced_motion="reduce",
            bypass_csp=True,
            storage_state=self.context.storage_state(),
        )
        try:
            page = context.new_page()
            page.goto(self.base_url + "?view=catalog")
            fixture.wait_for_app_ready(page)
            page.locator('#grid [data-id="heat"] .dvd-open-surface').tap()
            close = page.locator("#closeDetail")
            close.wait_for(state="visible")
            self.assertEqual(close.get_attribute("aria-label") or close.text_content(), "Cerrar")
            self.assertEqual(close.evaluate("el => getComputedStyle(el).opacity"), "1")
            box = close.bounding_box()
            self.assertGreaterEqual(box["width"], 44)
            self.assertGreaterEqual(box["height"], 44)
            self.assertGreaterEqual(box["y"], 0)
            self.assertLessEqual(box["y"] + box["height"], 844)
            page.keyboard.press("Tab")
            close.focus()
            self.assertNotEqual(close.evaluate("el => getComputedStyle(el).outlineStyle"), "none")
            close.tap()
            page.wait_for_selector("#detailDrawer:not([open])", state="hidden")
        finally:
            context.close()

    def test_synopsis_disclosure_only_for_overflow_and_resets_on_new_work(self):
        page = self.page
        page.emulate_media(reduced_motion="reduce")
        self.open_case()
        button = page.locator(".vhs-back-cover-read-more")
        self.assertTrue(button.is_hidden())
        for width in (1440, 390):
            page.set_viewport_size({"width": width, "height": 900})
            page.evaluate("""async () => {
                const state = await import('/static/js/core/state.js');
                const detail = await import('/static/js/core/detail.js');
                state.items.find(item => item.id === 'heat').description =
                    'Una historia extensa de dos personajes y su ciudad. '.repeat(35);
                detail.renderDetail({force: true});
            }""")
            button = page.locator(".vhs-back-cover-read-more")
            page.wait_for_function("!document.querySelector('.vhs-back-cover-read-more').hidden")
            paragraph = page.locator(".vhs-back-cover-synopsis p")
            collapsed = paragraph.evaluate(
                """el => ({height: el.clientHeight, full: el.scrollHeight,
                    line: parseFloat(getComputedStyle(el).lineHeight)})"""
            )
            self.assertGreater(collapsed["full"], collapsed["height"])
            self.assertLessEqual(collapsed["height"], collapsed["line"] * 6 + 2)
            evidence_dir = os.environ.get("VHS_SYNOPSIS_EVIDENCE_DIR")
            if evidence_dir:
                Path(evidence_dir).mkdir(parents=True, exist_ok=True)
                page.screenshot(path=str(Path(evidence_dir) / f"synopsis-closed-{width}.png"))
            button.focus()
            page.keyboard.press("Enter")
            page.wait_for_function(
                "document.querySelector('.vhs-back-cover-read-more')"
                ".getAttribute('aria-expanded') === 'true'"
            )
            self.assertEqual(button.get_attribute("aria-expanded"), "true")
            self.assertEqual(button.inner_text(), "Leer menos")
            self.assertEqual(paragraph.evaluate("el => el.clientHeight"), collapsed["full"])
            if evidence_dir:
                page.screenshot(path=str(Path(evidence_dir) / f"synopsis-open-{width}.png"))
            button.scroll_into_view_if_needed()
            page.keyboard.press("Enter")
            page.wait_for_function(
                "document.querySelector('.vhs-back-cover-read-more')"
                ".getAttribute('aria-expanded') === 'false'"
            )
            self.assertEqual(button.get_attribute("aria-expanded"), "false")
            self.assertTrue(button.evaluate("el => el === document.activeElement"))
            self.assertEqual(paragraph.evaluate("el => el.clientHeight"), collapsed["height"])
            self.assertTrue(
                button.evaluate("""el => {
                const view = el.closest('.vhs-back-cover-content').getBoundingClientRect();
                const box = el.getBoundingClientRect();
                return box.top >= view.top && box.bottom <= view.bottom;
            }""")
            )
            page.evaluate("window.openDetail('akira', {presentation: 'back-cover'})")
            page.wait_for_function(
                "document.querySelector('.vhs-back-cover').dataset.itemId === 'akira'"
            )
            self.assertTrue(page.locator(".vhs-back-cover-read-more").is_hidden())
            page.evaluate("window.openDetail('heat', {presentation: 'back-cover'})")
            page.wait_for_function(
                "document.querySelector('.vhs-back-cover').dataset.itemId === 'heat'"
            )
            page.wait_for_function("!document.querySelector('.vhs-back-cover-read-more').hidden")
            self.assertEqual(
                page.locator(".vhs-back-cover-read-more").get_attribute("aria-expanded"), "false"
            )
            self.assertLess(
                page.locator(".vhs-back-cover-synopsis p").evaluate("el => el.clientHeight"),
                collapsed["full"],
            )

    def test_rating_stars_and_spanish_date_picker_write_the_same_fields(self):
        """[X12 E3/E4]: ten stars and a Spanish calendar in place of the browser's controls."""
        page = self.page
        self.open_case()
        page.locator(".vhs-edit-sticker").click()
        page.wait_for_selector("[data-rating-field]")
        page.locator('[data-star="7"]').click()
        self.assertEqual(page.locator("[data-personal-rating]").input_value(), "7")
        self.assertEqual(page.locator('[data-star="7"]').get_attribute("aria-checked"), "true")
        page.keyboard.press("ArrowRight")
        self.assertEqual(page.locator("[data-personal-rating]").input_value(), "8")
        page.keyboard.press("Delete")
        self.assertEqual(page.locator("[data-personal-rating]").input_value(), "0")
        page.keyboard.press("9")
        self.assertEqual(page.locator("[data-personal-rating]").input_value(), "9")

        page.locator("[data-date-toggle]").click()
        page.wait_for_selector("[data-calendar]:not([hidden])")
        months = [
            "enero",
            "febrero",
            "marzo",
            "abril",
            "mayo",
            "junio",
            "julio",
            "agosto",
            "septiembre",
            "octubre",
            "noviembre",
            "diciembre",
        ]
        head = page.locator(".vhs-calendar-head strong").inner_text().lower()
        self.assertTrue(any(head.startswith(month) for month in months), head)
        self.assertEqual(page.locator(".vhs-weekdays abbr").first.inner_text().lower(), "lu")
        page.keyboard.press("Escape")
        self.assertTrue(page.locator("[data-calendar]").is_hidden())
        self.assertEqual(page.locator("#detailDrawer[open] .vhs-editor").count(), 1)
        page.locator("[data-date-toggle]").click()
        page.locator('[data-date-shortcut="yesterday"]').click()
        yesterday = page.evaluate(
            "(() => { const d = new Date(); d.setDate(d.getDate() - 1);"
            " return d.getFullYear() + '-' + String(d.getMonth() + 1).padStart(2, '0') + '-'"
            " + String(d.getDate()).padStart(2, '0'); })()"
        )
        self.assertEqual(page.locator("[data-personal-watched-at]").input_value(), yesterday)

        page.locator("[data-editor-save]").click()
        page.wait_for_function(
            "document.querySelector('[data-editor-feedback]').textContent === 'Cambios guardados'"
        )
        headers = {"X-Movie-Inbox-Token": self.config.api_token}
        items = page.request.get(self.base_url + "/api/items", headers=headers).json()["items"]
        saved = next(item for item in items if item["id"] == "heat")
        self.assertEqual((saved["rating"], saved["watched_at"]), (9, yesterday))

    def test_back_cover_arrows_and_keys_move_between_works(self):
        """[X12 E2]: previous / next live on the back cover, not in the editor."""
        page = self.page
        self.open_case()
        first = page.locator(".vhs-back-cover").get_attribute("data-item-id")
        self.assertGreater(page.locator(".vhs-side-arrow").count(), 0)
        page.keyboard.press(
            "ArrowRight" if page.locator(".vhs-side-arrow.is-next").count() else "ArrowLeft"
        )
        page.wait_for_function(
            f"document.querySelector('.vhs-back-cover').dataset.itemId !== {first!r}"
        )
        page.locator(".vhs-edit-sticker").click()
        page.wait_for_selector("[data-detail-form='personal']")
        self.assertEqual(page.locator(".vhs-side-arrow").count(), 0)
        self.assertEqual(page.locator(".drawer-back").count(), 1)

    def test_drafts_survive_sections_save_and_guard_return(self):
        page = self.page
        self.open_case()
        page.locator(".vhs-edit-sticker").click()
        page.locator("[data-personal-review]").fill("Recuerdo de prueba VHS")
        page.locator('[data-section="data"]').click()
        page.locator('[data-metadata-field="directors"]').fill("Dirección de prueba")
        page.locator('[data-section="images"]').click()
        page.locator('[data-metadata-field="backdrop_image"]').fill(
            "https://example.test/frame.jpg"
        )
        page.locator('[data-section="personal"]').click()
        self.assertEqual(
            page.locator("[data-personal-review]").input_value(), "Recuerdo de prueba VHS"
        )
        page.locator("[data-editor-save]").click()
        page.wait_for_function(
            "document.querySelector('[data-editor-feedback]').textContent === 'Cambios guardados'"
        )
        headers = {"X-Movie-Inbox-Token": self.config.api_token}
        items = page.request.get(self.base_url + "/api/items", headers=headers).json()["items"]
        saved = next(item for item in items if item["id"] == "heat")
        self.assertEqual(saved["review"], "Recuerdo de prueba VHS")
        self.assertEqual(saved["directors"], ["Dirección de prueba"])
        self.assertEqual(saved["backdrop_image"], "https://example.test/frame.jpg")
        page.locator("[data-personal-review]").fill("Borrador pendiente")
        page.locator(".drawer-back").click()
        page.wait_for_selector("#unsavedDetailDialog[open]")
        page.locator("#keepEditingDetail").click()
        self.assertEqual(page.locator("[data-personal-review]").input_value(), "Borrador pendiente")
        page.locator(".drawer-back").click()
        page.locator("#discardDetailChanges").click()
        page.wait_for_selector('[data-detail-mode="back-cover"]')
        page.wait_for_function("document.activeElement.classList.contains('vhs-edit-sticker')")
        page.keyboard.press("Escape")
        page.wait_for_function("document.activeElement.dataset.id === 'heat'")

    def test_responsive_editor_and_case_evidence(self):
        page = self.page
        errors = []
        page.on("pageerror", lambda error: errors.append(str(error)))
        page.set_viewport_size({"width": 1440, "height": 1000})
        page.emulate_media(reduced_motion="reduce")
        page.goto(self.base_url + "?view=catalog")
        fixture.wait_for_app_ready(page)
        page.evaluate("document.fonts.ready")
        output = Path(os.environ.get("VHS_EVIDENCE_DIR", "docs/design/vhs-case-v1"))
        output.mkdir(parents=True, exist_ok=True)
        if os.environ.get("VHS_EVIDENCE"):
            page.screenshot(path=str(output / "collection-desktop.png"))
        card = page.locator('#grid article[data-id="heat"]')
        before = card.bounding_box()
        card.locator(".dvd-open-surface").evaluate("el => el.focus({preventScroll: true})")
        self.assertEqual(card.bounding_box(), before)
        if os.environ.get("VHS_EVIDENCE"):
            page.screenshot(path=str(output / "case-focus.png"))
        card.locator(".dvd-open-surface").click()
        page.wait_for_selector(".vhs-edit-sticker")
        if os.environ.get("VHS_EVIDENCE"):
            page.screenshot(path=str(output / "back-cover-desktop.png"))
        page.locator(".vhs-edit-sticker").click()
        for width in (1440, 1000, 390, 320):
            page.set_viewport_size({"width": width, "height": 900})
            page.evaluate("document.fonts.ready")
            for section in ("personal", "data", "images", "availability", "advanced"):
                page.locator(f'[data-section="{section}"]').click()
                self.assertFalse(
                    page.locator(".vhs-editor-content").evaluate(
                        "el => el.scrollWidth > el.clientWidth + 1"
                    )
                )
                self.assertTrue(page.locator("[data-editor-save]").is_visible())
            page.locator('[data-section="personal"]').click()
            if os.environ.get("VHS_EVIDENCE"):
                page.screenshot(path=str(output / f"editor-{width}.png"))
        self.assertEqual(errors, [])

    def test_slow_save_blocks_switching_works_and_keeps_metadata_target(self):
        page = self.page
        self.open_case()
        page.locator(".vhs-edit-sticker").click()
        pending = []
        metadata = []
        page.route("**/api/personal", lambda route: pending.append(route))

        def save_metadata(route: Any) -> None:
            metadata.append(route.request.post_data_json)
            route.fulfill(json={"ok": True})

        page.route("**/api/metadata", save_metadata)
        page.locator("[data-personal-review]").fill("Guardado lento")
        page.locator('[data-section="data"]').click()
        page.locator('[data-metadata-field="directors"]').fill("Dirección lenta")
        with page.expect_request("**/api/personal"):
            page.locator("[data-editor-save]").click()
        self.assertTrue(page.locator(".drawer-back").is_disabled())
        self.assertTrue(page.locator("#closeDetail").is_disabled())
        page.evaluate("""async () => {
            const detail = await import('/static/js/core/detail.js');
            detail.navigateDetail(1);
            detail.openDetail('akira');
            detail.closeDetail();
        }""")
        self.assertEqual(page.locator(".drawer-title-main").text_content(), "Heat")
        self.assertFalse(page.locator("#unsavedDetailDialog").is_visible())
        pending[0].fulfill(json={"ok": True})
        page.wait_for_function(
            "document.querySelector('[data-editor-feedback]').textContent === 'Cambios guardados'"
        )
        self.assertEqual(metadata[0]["id"], "heat")
        self.assertFalse(page.locator("#closeDetail").is_disabled())

    def test_complete_artwork_and_missing_cover_in_pointer_and_keyboard_states(self):
        page = self.page
        page.set_viewport_size({"width": 1440, "height": 1100})
        page.emulate_media(reduced_motion="reduce")
        collection_fixture.CollectionCounterTests.open_collection(cast(Any, self), count=15)
        page.wait_for_selector(".collection-case-front img.is-loaded")
        page.evaluate("document.fonts.ready")
        card = page.locator('#grid article[data-id="counter-0"]')
        card.scroll_into_view_if_needed()
        photo = card.locator("img")
        self.assertEqual(photo.evaluate("el => getComputedStyle(el).objectFit"), "contain")
        self.assertEqual(
            card.locator(".collection-zoom-title").evaluate("el => getComputedStyle(el).opacity"),
            "0",
        )
        front_before = card.locator(".collection-case-front").bounding_box()
        photo_before = photo.bounding_box()
        card_before = card.bounding_box()
        page.keyboard.press("Tab")
        card.locator(".dvd-open-surface").focus()
        card.hover()
        self.assertEqual(
            card.locator(".collection-zoom-title").evaluate("el => getComputedStyle(el).opacity"),
            "0",
        )
        self.assertEqual(
            card.locator(".collection-case-label").evaluate("el => getComputedStyle(el).opacity"),
            "1",
        )
        front_after = card.locator(".collection-case-front").bounding_box()
        photo_after = photo.bounding_box()
        self.assertEqual(card.bounding_box(), card_before)
        for before, after in ((front_before, front_after), (photo_before, photo_after)):
            self.assertAlmostEqual(after["width"] / before["width"], 1.045, places=2)
            self.assertAlmostEqual(after["height"] / before["height"], 1.045, places=2)
        if os.environ.get("VHS_EVIDENCE"):
            card.screenshot(
                path=str(
                    Path(os.environ.get("VHS_EVIDENCE_DIR", "docs/design/vhs-case-v1"))
                    / "case-artwork-focus.png"
                )
            )
            page.mouse.move(0, 0)
            card.locator(".dvd-open-surface").blur()
            page.locator("#grid").screenshot(
                path=str(
                    Path(os.environ.get("VHS_EVIDENCE_DIR", "docs/design/vhs-case-v1"))
                    / "cases-with-artwork.png"
                )
            )
        page.mouse.move(0, 0)
        card.locator(".dvd-open-surface").blur()
        self.assertEqual(
            card.locator(".collection-case-label").evaluate("el => getComputedStyle(el).opacity"),
            "1",
        )
        broken = page.locator('#grid article[data-id="counter-1"]')
        self.assertTrue(broken.locator(".dvd-placeholder").is_visible())
        broken.locator(".dvd-open-surface").focus()
        self.assertEqual(
            broken.locator(".collection-zoom-title").evaluate("el => getComputedStyle(el).opacity"),
            "0",
        )
        # Packaged assets have the right MIME type and arrive under the existing CSP.
        for asset, mime in [
            ("img/brand/vhs-blank-512.webp", "image/webp"),
            ("fonts/permanent-marker-regular.ttf", "font/ttf"),
        ]:
            response = page.request.get(self.base_url + "/static/" + asset)
            self.assertEqual(response.status, 200)
            self.assertEqual(response.headers["content-type"], mime)
        self.assertTrue(page.evaluate("document.fonts.check('20px \"VHS Marker\"')"))


if __name__ == "__main__":
    unittest.main()
