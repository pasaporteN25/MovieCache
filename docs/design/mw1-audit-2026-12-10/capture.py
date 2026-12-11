"""MW1.1 — capturas y mediciones reproducibles de todas las superficies.

Levanta una instancia descartable de Movie Inbox, la siembra con un catálogo demo,
recorre cada superficie en varios anchos (teléfono emulado, horizontal, escritorio y
zoom 200 %) y deja:

- una captura JPG por superficie y ancho (``<out>/<viewport>/<surface>.jpg``);
- ``<out>/metrics.json`` con desborde del documento, elementos fuera de pantalla,
  objetivos táctiles chicos, texto chico, contraste estimado, nombres accesibles,
  foco tapado por barras fijas, la prueba de teclado virtual y (en m390/m320) gestos
  táctiles sintetizados por CDP sobre el estante VHS y la contratapa;
- ``<out>/html/*.html`` con el DOM renderizado a 1440 (para linters de copy);
- ``<out>/summary.md`` con una tabla por superficie para comparar antes/después.

Es **emulación de Chromium con Playwright** (``is_mobile``, touch, DPR 2/3, UA de
Android), no un teléfono real: no mide inercia, teclado real, barras dinámicas del
navegador ni lectores de pantalla reales.

Uso (desde la raíz del repo, con el venv que tiene ``playwright``)::

    .venv/bin/python docs/design/mw1-audit-2026-12-10/capture.py \
        --source /ruta/al/demo-catalog.json --out /tmp/mw1-shots

    # sólo algunas superficies o anchos ("gestures" es la sonda táctil)
    ... --only home,collection,gestures --viewports m390,d1440

Si la versión de Playwright no coincide con el Chromium instalado, se usa el
headless shell más nuevo de ``~/.cache/ms-playwright`` o ``CHROME_PATH``. Conviene
``TMPDIR`` apuntando a un directorio propio: ahí se crea la instancia descartable.

El catálogo fuente nunca se modifica: se copia a un directorio temporal y la copia
se siembra (estados vista/pendiente, puntajes, una obra de título extremo y archivos
de video vacíos para que el scanner produzca disponibilidad y casos de Bandeja).
"""

from __future__ import annotations

import argparse
import contextlib
import json
import os
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Callable
from urllib.request import urlopen

from playwright.sync_api import Page, sync_playwright

ANDROID_UA = (
    "Mozilla/5.0 (Linux; Android 14; Pixel 8) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Mobile Safari/537.36"
)

# name: (width, height, device_scale_factor, mobile)
VIEWPORTS: dict[str, tuple[int, int, float, bool]] = {
    "m320": (320, 640, 2, True),
    "m360": (360, 740, 3, True),
    "m390": (390, 844, 3, True),
    "m430": (430, 932, 3, True),
    "land": (844, 390, 3, True),
    "z200": (640, 400, 2, False),  # 1280x800 de escritorio con zoom del navegador al 200 %
    "d1280": (1280, 800, 1, False),
    "d1440": (1440, 900, 1, False),
}

SCREENSHOT_QUALITY = 50
# Para que las capturas pesen poco: los anchos con DPR 3 se fotografían en escala CSS*2.
MAX_SHOT_DPR = 2

USER = "demo"
TERMINAL_STATES = ("completed", "partial", "failed", "blocked")

# ---------------------------------------------------------------------------
# Siembra del catálogo (sólo sobre la copia temporal)
# ---------------------------------------------------------------------------

WATCHED = {
    "Blade Runner": (9, "La volví a ver en la copia del director. Lluvia, neón y preguntas."),
    "Akira": (10, ""),
    "Stalker": (8, "Lenta y enorme. La Zona sigue en la cabeza días después."),
    "Chinatown": (9, ""),
    "Nueve reinas": (8, "Buenos Aires de 2000 en estado puro."),
    "Heat": (9, ""),
    "Fargo": (8, ""),
    "Seven Samurai": (10, "Tres horas y media que pasan volando."),
}
# Títulos con archivo físico en la biblioteca descartable (nombre de archivo realista).
ON_DISK = {
    "Blade Runner": "Blade.Runner.1982.Final.Cut.1080p.mkv",
    "Akira": "Akira.1988.BDRip.mkv",
    "Stalker": "Stalker (1979)/Stalker.1979.CD1.mkv",
    "Heat": "Heat.1995.1080p.mkv",
    "The Godfather": "The.Godfather.1972.mkv",
    "Spirited Away": "Spirited.Away.2001.mkv",
    "In the Mood for Love": "In.the.Mood.for.Love.2000.mkv",
    "Koyaanisqatsi": "Koyaanisqatsi.1982.mkv",
}
# Archivos que deben terminar en la Bandeja del scanner (sin coincidencia o dudosos).
QUEUE_FILES = [
    "Solaris.1972.720p.mkv",
    "Heat.1986.mkv",  # mismo título que una obra existente, otro año: revisión humana
    "Paris.Texas.1984.mkv",
    "La.Cienaga.2001.mkv",
    "Un.titulo.de.archivo.extremadamente.largo.para.probar.el.desborde.de.la.cola.del.scanner.en.celular.2003.mkv",
]
EXTREME_ITEM = {
    "id": "mw1-extreme-title",
    "title": (
        "Dr. Insólito o: Cómo aprendí a dejar de preocuparme y amar la bomba "
        "(versión restaurada con comentarios)"
    ),
    "original_title": "Dr. Strangelove or: How I Learned to Stop Worrying and Love the Bomb",
    "year": "1964",
    "duration_minutes": 95,
    "kind": "pelicula",
    "status": "to_watch",
    "en_catalogo": True,
    "description": (
        "Un general enloquecido ordena un ataque nuclear y el gabinete de guerra intenta "
        "detenerlo. " * 6
    ).strip(),
    "directors": ["Stanley Kubrick"],
    "genres": ["comedia negra", "sátira", "bélica"],
}


def prepare_catalog(source: Path, workdir: Path) -> tuple[Path, Path]:
    data = json.loads(source.read_text(encoding="utf-8"))
    items = data["items"] if isinstance(data, dict) else data
    for item in items:
        title = item.get("title", "")
        if title in WATCHED:
            rating, review = WATCHED[title]
            item.update(status="watched", rating=rating, review=review, watched_at="2026-11-02")
    if not any(item.get("id") == EXTREME_ITEM["id"] for item in items):
        # Se clona una obra existente para heredar todos los campos del esquema.
        extreme = json.loads(json.dumps(items[0]))
        extreme.update(EXTREME_ITEM)
        extreme.update(spanish_title=EXTREME_ITEM["title"], english_title="", alternative_titles=[],
                       local_name="", composers=[], producers=[], countries=[], release_dates=[],
                       metadata_sources={}, locked_fields=[], local_files=[], local_path="",
                       page_image="", backdrop_image="", wikipedia_url="", imdb_url="",
                       filmaffinity_url="", wikidata_id="", tmdb_id="", tmdb_url="", url="",
                       wikipedia_title="", wikipedia_extract="", cast=[], writers=[])
        items.append(extreme)
    ITEM_IDS.update({item.get("title", ""): item["id"] for item in items})
    catalog = workdir / "catalog.json"
    catalog.write_text(
        json.dumps(data if isinstance(data, dict) else {"items": items}, ensure_ascii=False),
        encoding="utf-8",
    )
    media = workdir / "media"
    for relative in list(ON_DISK.values()) + QUEUE_FILES:
        path = media / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"mw1-placeholder")
    return catalog, media


# ---------------------------------------------------------------------------
# Servidor descartable
# ---------------------------------------------------------------------------


def free_port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        return int(listener.getsockname()[1])


@contextlib.contextmanager
def disposable_server(catalog: Path, media: Path, workdir: Path, port: int):
    password = secrets.token_urlsafe(24)
    password_file = workdir / "pw"
    password_file.write_text(password, encoding="utf-8")
    command = [
        sys.executable, "-m", "movie_inbox", "serve", str(catalog),
        "--host", "127.0.0.1", "--port", str(port),
        "--instance-db", str(workdir / "instance.db"),
        "--owner-username", USER, "--owner-password-file", str(password_file),
        "--library-root", str(media),
        "--image-cache-dir", str(workdir / "images"),
        "--identity-resolution-interval-seconds", "0",
        "--no-open",
    ]
    log = (workdir / "server.log").open("w")
    process = subprocess.Popen(command, stdout=log, stderr=subprocess.STDOUT)
    base_url = f"http://127.0.0.1:{port}"
    try:
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            if process.poll() is not None:
                raise RuntimeError(f"El servidor terminó: ver {workdir / 'server.log'}")
            with contextlib.suppress(OSError):
                with urlopen(f"{base_url}/healthz", timeout=0.5) as response:
                    if response.status == 200:
                        break
            time.sleep(0.2)
        else:
            raise RuntimeError("El servidor no respondió a tiempo")
        yield base_url, password
    finally:
        process.terminate()
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.kill()
        log.close()


def launch_browser(playwright: Any) -> Any:
    """Chromium de Playwright; si la versión instalada no coincide con la de la
    biblioteca, usar CHROME_PATH o el headless shell más nuevo de ~/.cache/ms-playwright."""
    explicit = os.environ.get("CHROME_PATH")
    if explicit:
        return playwright.chromium.launch(executable_path=explicit)
    try:
        return playwright.chromium.launch()
    except Exception:  # noqa: BLE001 - caer al binario instalado
        cache = Path.home() / ".cache" / "ms-playwright"
        candidates = sorted(cache.glob("chromium_headless_shell-*/*/chrome-headless-shell"))
        candidates += sorted(cache.glob("chromium-*/chrome-linux64/chrome"))
        if not candidates:
            raise
        return playwright.chromium.launch(executable_path=str(candidates[-1]))


def login(page: Page, base_url: str, password: str) -> None:
    page.goto(base_url)
    page.get_by_label("Usuario").fill(USER)
    page.get_by_label("Contraseña", exact=True).fill(password)
    page.get_by_role("button", name="Entrar").click()
    page.wait_for_selector("#homeView:not([hidden])")


def api_headers(page: Page, base_url: str) -> dict[str, str]:
    token = page.locator("meta[name='movie-inbox-token']").get_attribute("content")
    return {"X-Movie-Inbox-Token": token or "", "Origin": base_url, "Content-Type": "application/json"}


def seed_library(page: Page, base_url: str, media: Path) -> None:
    headers = api_headers(page, base_url)
    response = page.request.post(
        f"{base_url}/api/libraries",
        data=json.dumps({"name": "Discos del living", "root_path": str(media), "schedule": "manual"}),
        headers=headers,
    )
    library = response.json()["library"]
    for mode in ("dry_run", "apply"):
        deadline = time.monotonic() + 30
        while True:
            payload = page.request.post(
                f"{base_url}/api/libraries/{library['id']}/runs",
                data=json.dumps({"mode": mode}), headers=headers,
            ).json()
            if "run" in payload:
                break
            if time.monotonic() > deadline:
                raise RuntimeError(f"No se pudo lanzar el escaneo {mode}: {payload}")
            time.sleep(0.5)  # library_scan_busy: la verificación inicial todavía corre
        run_id = payload["run"]["id"]
        deadline = time.monotonic() + 30
        while time.monotonic() < deadline:
            run = page.request.get(f"{base_url}/api/library-runs/{run_id}", headers=headers).json()["run"]
            if run["status"] in TERMINAL_STATES:
                print(f"escaneo {mode}: {run['status']} {json.dumps(run, ensure_ascii=False)[:600]}")
                break
            time.sleep(0.2)


# ---------------------------------------------------------------------------
# Mediciones en la página
# ---------------------------------------------------------------------------

METRICS_JS = r"""
() => {
  const doc = document.documentElement;
  const vw = doc.clientWidth, vh = window.innerHeight;
  const cssPath = (el) => {
    const parts = [];
    for (let n = el; n && n.nodeType === 1 && parts.length < 4; n = n.parentElement) {
      let s = n.tagName.toLowerCase();
      if (n.id) { s += '#' + n.id; parts.unshift(s); break; }
      const cls = [...n.classList].slice(0, 2).join('.');
      if (cls) s += '.' + cls;
      parts.unshift(s);
    }
    return parts.join(' > ');
  };
  const isVisible = (el) => {
    if (!el.isConnected) return false;
    if (el.closest('[hidden], [inert]')) return false;
    const r = el.getBoundingClientRect();
    if (r.width < 1 || r.height < 1) return false;
    const st = getComputedStyle(el);
    if (st.visibility === 'hidden' || st.display === 'none' || Number(st.opacity) === 0) return false;
    if (el.checkVisibility && !el.checkVisibility({ opacityProperty: true, visibilityProperty: true })) return false;
    return true;
  };
  const clippedByScroller = (el) => {
    for (let p = el.parentElement; p && p !== document.body; p = p.parentElement) {
      const ox = getComputedStyle(p).overflowX;
      if (ox !== 'visible') return true;
    }
    return false;
  };
  const decorative = (el) => !!el.closest('[aria-hidden="true"]');
  const textOf = (el) => (el.innerText || el.value || el.getAttribute('aria-label') || '').trim().replace(/\s+/g, ' ').slice(0, 60);

  // 1. Desborde del documento y elementos que se salen del viewport sin un scroller que los contenga.
  const overflowX = Math.max(0, doc.scrollWidth - vw);
  const offscreen = [];
  for (const el of document.body.querySelectorAll('*')) {
    if (!isVisible(el)) continue;
    const r = el.getBoundingClientRect();
    if ((r.right > vw + 1 || r.left < -1) && !clippedByScroller(el)) {
      offscreen.push({ el: cssPath(el), left: Math.round(r.left), right: Math.round(r.right) });
    }
  }

  // 2. Objetivos táctiles. El objetivo efectivo de un input envuelto en <label> es el label.
  const interactiveSel = 'a[href], button, input:not([type=hidden]), select, textarea, summary, [role=button], [role=tab], [role=option], [role=switch], [tabindex]:not([tabindex="-1"])';
  const targets = [];
  for (const el of document.querySelectorAll(interactiveSel)) {
    if (!isVisible(el) || el.disabled) continue;
    let r = el.getBoundingClientRect();
    const label = el.closest('label') || (el.id && document.querySelector(`label[for="${CSS.escape(el.id)}"]`));
    if (label && isVisible(label)) {
      const lr = label.getBoundingClientRect();
      if (lr.width * lr.height > r.width * r.height) r = lr;
    }
    const w = Math.round(r.width), h = Math.round(r.height);
    if (w < 44 || h < 44) {
      // Texto corrido: un enlace dentro de un párrafo queda exento (WCAG 2.5.8 inline).
      const inline = el.tagName === 'A' && getComputedStyle(el).display === 'inline';
      targets.push({ el: cssPath(el), text: textOf(el), w, h, below24: w < 24 || h < 24, inline });
    }
  }

  // 3. Texto chico y contraste estimado (fondo opaco más cercano; con imagen = desconocido).
  const parseColor = (c) => {
    const m = c.match(/rgba?\(([^)]+)\)/);
    if (!m) return null;
    const p = m[1].split(/[ ,/]+/).filter(Boolean).map(Number);
    return { r: p[0], g: p[1], b: p[2], a: p.length > 3 ? p[3] : 1 };
  };
  const lum = ({ r, g, b }) => {
    const f = (v) => { v /= 255; return v <= 0.03928 ? v / 12.92 : Math.pow((v + 0.055) / 1.055, 2.4); };
    return 0.2126 * f(r) + 0.7152 * f(g) + 0.0722 * f(b);
  };
  const bgOf = (el) => {
    for (let n = el; n; n = n.parentElement) {
      const st = getComputedStyle(n);
      if (st.backgroundImage && st.backgroundImage !== 'none') return null;
      const c = parseColor(st.backgroundColor);
      if (c && c.a >= 0.85) return c;
    }
    return { r: 8, g: 10, b: 24, a: 1 };
  };
  const small = [], tiny = [], lowContrast = [];
  const seen = new Set();
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
  for (let t = walker.nextNode(); t; t = walker.nextNode()) {
    const text = t.textContent.trim();
    const el = t.parentElement;
    if (!text || !el || seen.has(el) || !isVisible(el)) continue;
    if (el.closest('.sr-only, script, style, noscript')) continue;
    seen.add(el);
    const st = getComputedStyle(el);
    const size = parseFloat(st.fontSize);
    const entry = { el: cssPath(el), text: text.slice(0, 40), size, decorative: decorative(el) };
    if (size < 10) tiny.push(entry); else if (size < 12) small.push(entry);
    const fg = parseColor(st.color), bg = bgOf(el);
    if (fg && bg) {
      const a = fg.a;
      const mix = { r: fg.r * a + bg.r * (1 - a), g: fg.g * a + bg.g * (1 - a), b: fg.b * a + bg.b * (1 - a) };
      const L1 = lum(mix), L2 = lum(bg);
      const ratio = (Math.max(L1, L2) + 0.05) / (Math.min(L1, L2) + 0.05);
      const large = size >= 24 || (size >= 18.66 && Number(st.fontWeight) >= 700);
      if (ratio < (large ? 3 : 4.5) && !entry.decorative) lowContrast.push({ ...entry, ratio: Math.round(ratio * 100) / 100 });
    }
  }

  // 4. Controles sin nombre accesible.
  const unnamed = [];
  for (const el of document.querySelectorAll('button, a[href], input:not([type=hidden]), select, textarea, [role=button], [role=combobox]')) {
    if (!isVisible(el)) continue;
    const labelled = el.getAttribute('aria-label') || el.getAttribute('aria-labelledby') || el.getAttribute('title')
      || (el.labels && el.labels.length) || (el.innerText || '').trim() || el.querySelector('img[alt]:not([alt=""])')
      || el.getAttribute('placeholder');
    if (!labelled) unnamed.push(cssPath(el));
  }

  // 5. Barras fijas/pegajosas (para el teclado virtual y el foco tapado).
  const fixed = [];
  for (const el of document.body.querySelectorAll('*')) {
    const pos = getComputedStyle(el).position;
    if ((pos === 'fixed' || pos === 'sticky') && isVisible(el)) {
      const r = el.getBoundingClientRect();
      if (r.width > vw * 0.5) fixed.push({ el: cssPath(el), pos, top: Math.round(r.top), bottom: Math.round(r.bottom), h: Math.round(r.height) });
    }
  }

  const headings = [...document.querySelectorAll('h1,h2,h3,h4')].filter(isVisible).map((h) => h.tagName + ' ' + h.innerText.trim().slice(0, 40));
  return {
    viewport: { vw, vh, scrollHeight: doc.scrollHeight },
    overflowX,
    offscreen: offscreen.slice(0, 15), offscreenCount: offscreen.length,
    smallTargets: targets.filter((t) => !t.inline).slice(0, 40),
    smallTargetCount: targets.filter((t) => !t.inline).length,
    below24Count: targets.filter((t) => t.below24 && !t.inline).length,
    tinyText: tiny.slice(0, 30), tinyTextCount: tiny.length,
    tinyContentTextCount: tiny.filter((t) => !t.decorative).length,
    smallTextCount: small.length,
    lowContrast: lowContrast.slice(0, 20), lowContrastCount: lowContrast.length,
    unnamed: unnamed.slice(0, 15),
    fixedBars: fixed,
    headings: headings.slice(0, 12),
  };
}
"""

# Recorre el foco con Tab y registra los objetivos sin indicador visible o tapados por
# una barra fija (la cabecera o la barra inferior de navegación).
FOCUS_JS = r"""
() => {
  const el = document.activeElement;
  if (!el || el === document.body) return null;
  el.scrollIntoView({ block: 'nearest' });
  const r = el.getBoundingClientRect();
  const st = getComputedStyle(el);
  const ring = (st.outlineStyle !== 'none' && parseFloat(st.outlineWidth) > 0) || st.boxShadow !== 'none';
  const cx = Math.min(Math.max(r.left + r.width / 2, 0), innerWidth - 1);
  const cy = Math.min(Math.max(r.top + r.height / 2, 0), innerHeight - 1);
  const hit = document.elementFromPoint(cx, cy);
  const covered = !!hit && hit !== el && !el.contains(hit) && !hit.contains(el);
  const name = (el.getAttribute('aria-label') || el.innerText || el.value || el.id || el.tagName).trim().replace(/\s+/g, ' ').slice(0, 40);
  return { name, ring, covered, coveredBy: covered ? (hit.id || hit.className || hit.tagName).toString().slice(0, 50) : '' };
}
"""


def focus_walk(page: Page, steps: int = 40) -> dict[str, Any]:
    page.evaluate("window.scrollTo(0, 0); document.activeElement && document.activeElement.blur()")
    no_ring, covered, visited = [], [], []
    for _ in range(steps):
        page.keyboard.press("Tab")
        info = page.evaluate(FOCUS_JS)
        if not info:
            continue
        visited.append(info["name"])
        if not info["ring"]:
            no_ring.append(info["name"])
        if info["covered"]:
            covered.append(f"{info['name']} ⟵ {info['coveredBy']}")
    return {"visited": visited, "noRing": sorted(set(no_ring)), "covered": sorted(set(covered))}


# ---------------------------------------------------------------------------
# Superficies
# ---------------------------------------------------------------------------

EXTERNAL_RESULTS = [
    {"title": "Solaris", "year": "1972", "kind": "pelicula", "source": "wikipedia",
     "url": "https://es.wikipedia.org/wiki/Solaris_(pel%C3%ADcula_de_1972)",
     "_search": {"score": 0.95}, "_membership": {"state": "missing"}},
    {"title": "Solaris", "year": "2002", "kind": "pelicula", "source": "imdb",
     "url": "https://www.imdb.com/title/tt0307479/",
     "_search": {"score": 0.8}, "_membership": {"state": "review"}},
    {"title": "Heat", "year": "1995", "kind": "pelicula", "source": "wikipedia",
     "url": "https://es.wikipedia.org/wiki/Heat", "_search": {"score": 0.9},
     "_membership": {"state": "present", "item_id": None}},
]


def mock_external(page: Page) -> None:
    def handle(route: Any) -> None:
        if "external=true" not in route.request.url:
            route.fallback()
            return
        route.fulfill(status=200, json={"results": EXTERNAL_RESULTS, "external": {"sources": {}}})

    page.route("**/api/search?*", handle)


def wait_ready(page: Page) -> None:
    page.wait_for_function(
        "document.querySelector('#homeView')?.getAttribute('aria-busy') === 'false'", timeout=20000
    )
    page.wait_for_timeout(400)


def goto(page: Page, base_url: str, query: str = "") -> None:
    page.goto(f"{base_url}/{query}")
    wait_ready(page)


ITEM_IDS: dict[str, str] = {}  # título -> id, completado por prepare_catalog


def first_item_id(page: Page, title_fragment: str) -> str:
    for title, item_id in ITEM_IDS.items():
        if title_fragment in title:
            return item_id
    return next(iter(ITEM_IDS.values()))


def s_home(page: Page, base: str) -> None:
    goto(page, base)


def s_home_shelf(page: Page, base: str) -> None:
    goto(page, base)
    page.locator("#homeSections").scroll_into_view_if_needed()
    page.wait_for_timeout(300)


def s_home_dropdown_empty(page: Page, base: str) -> None:
    goto(page, base)
    page.locator("#homeSearchSlot input[role='combobox']").focus()
    page.wait_for_timeout(500)


def s_home_dropdown_typed(page: Page, base: str) -> None:
    mock_external(page)
    goto(page, base)
    field = page.locator("#homeSearchSlot input[role='combobox']")
    field.focus()
    field.fill("Sol")
    page.wait_for_timeout(1500)


def s_home_section(page: Page, base: str) -> None:
    goto(page, base)
    spine = page.locator("#homeSections .home-shelf-tape:not(.home-random-tape)").first
    spine.scroll_into_view_if_needed()
    spine.click()
    page.wait_for_timeout(600)
    page.evaluate("window.scrollTo(0, 0)")


def s_home_random(page: Page, base: str) -> None:
    goto(page, base)
    tape = page.locator(".home-random-tape")
    tape.scroll_into_view_if_needed()
    tape.click()
    page.wait_for_timeout(1200)


def s_home_empty(page: Page, base: str) -> None:
    def empty(route: Any) -> None:
        response = route.fetch()
        payload = response.json()
        payload["items"] = []
        if isinstance(payload.get("home"), dict):
            payload["home"]["featured"] = []
            payload["home"]["sections"] = []
        route.fulfill(response=response, json=payload)

    page.route("**/api/items?*", empty)
    goto(page, base)


def s_home_error(page: Page, base: str) -> None:
    page.route("**/api/items?*", lambda route: route.fulfill(status=500, json={"detail": "boom"}))
    page.goto(base)
    page.wait_for_timeout(2500)


def s_home_loading(page: Page, base: str) -> None:
    page.route("**/api/items?*", lambda route: None)  # nunca responde: estado de carga
    page.goto(base)
    page.wait_for_timeout(1500)


def s_collection(page: Page, base: str) -> None:
    goto(page, base, "?view=catalog")


def s_collection_scrolled(page: Page, base: str) -> None:
    goto(page, base, "?view=catalog")
    page.locator("#grid").scroll_into_view_if_needed()
    page.evaluate("window.scrollBy(0, 200)")
    page.wait_for_timeout(300)


def s_collection_filters(page: Page, base: str) -> None:
    goto(page, base, "?view=catalog")
    page.locator("#openCollectionFilters").click()
    page.wait_for_timeout(500)


def s_collection_search(page: Page, base: str) -> None:
    goto(page, base, "?view=catalog&q=the")
    page.wait_for_timeout(600)


def s_collection_add(page: Page, base: str) -> None:
    mock_external(page)
    goto(page, base, "?view=catalog&mode=add&q=Solaris")
    page.wait_for_timeout(1500)


def s_collection_empty_search(page: Page, base: str) -> None:
    goto(page, base, "?view=catalog&q=zzzzqx")
    page.wait_for_timeout(600)


def s_backcover(page: Page, base: str) -> None:
    goto(page, base)
    item_id = first_item_id(page, "Blade Runner")
    goto(page, base, f"?view=catalog&movie={item_id}")
    page.wait_for_timeout(800)


def s_backcover_extreme(page: Page, base: str) -> None:
    goto(page, base, "?view=catalog&movie=mw1-extreme-title")
    page.wait_for_timeout(800)


def s_editor(page: Page, base: str) -> None:
    s_backcover(page, base)
    sticker = page.locator(".vhs-edit-sticker").first
    sticker.scroll_into_view_if_needed()
    sticker.click()
    page.wait_for_timeout(800)


def s_editor_review(page: Page, base: str) -> None:
    """Editor con foco en el último campo de texto visible (simula escribir la review)."""
    s_editor(page, base)
    fields = page.locator("dialog[open] textarea, .detail-editor textarea, textarea:visible")
    if fields.count():
        fields.last.focus()
        page.wait_for_timeout(300)


def s_dossier_home(page: Page, base: str) -> None:
    goto(page, base)
    item_id = first_item_id(page, "Akira")
    goto(page, base, f"?movie={item_id}")
    page.wait_for_timeout(800)


def s_club(page: Page, base: str) -> None:
    goto(page, base, "?view=club")
    page.wait_for_timeout(800)


def s_inbox(page: Page, base: str) -> None:
    goto(page, base, "?view=inbox")
    page.wait_for_timeout(800)


def s_inbox_scanner(page: Page, base: str) -> None:
    goto(page, base, "?view=inbox")
    page.locator("#inboxScannerMode").click()
    page.wait_for_timeout(1200)


def s_inbox_imports(page: Page, base: str) -> None:
    goto(page, base, "?view=inbox")
    page.locator("#inboxImportsMode").click()
    page.wait_for_timeout(800)


def s_menu(page: Page, base: str) -> None:
    goto(page, base)
    page.locator("#systemMenu > summary").click()
    page.wait_for_timeout(400)


def s_devices(page: Page, base: str) -> None:
    s_menu(page, base)
    page.locator("#devicesButton").click()
    page.wait_for_timeout(800)


def s_admin(page: Page, base: str) -> None:
    goto(page, base, "?view=admin")
    page.wait_for_timeout(800)


def s_login(page: Page, base: str) -> None:
    page.context.clear_cookies()
    page.goto(base)
    page.wait_for_selector("input[type=password]")
    page.wait_for_timeout(300)


SURFACES: dict[str, Callable[[Page, str], None]] = {
    "home": s_home,
    "home-shelf": s_home_shelf,
    "home-dropdown-empty": s_home_dropdown_empty,
    "home-dropdown-typed": s_home_dropdown_typed,
    "home-section": s_home_section,
    "home-random": s_home_random,
    "home-empty": s_home_empty,
    "home-error": s_home_error,
    "home-loading": s_home_loading,
    "collection": s_collection,
    "collection-grid": s_collection_scrolled,
    "collection-filters": s_collection_filters,
    "collection-search": s_collection_search,
    "collection-add": s_collection_add,
    "collection-noresults": s_collection_empty_search,
    "backcover": s_backcover,
    "backcover-extreme": s_backcover_extreme,
    "editor": s_editor,
    "editor-review": s_editor_review,
    "dossier": s_dossier_home,
    "club": s_club,
    "inbox": s_inbox,
    "inbox-scanner": s_inbox_scanner,
    "inbox-imports": s_inbox_imports,
    "menu": s_menu,
    "devices": s_devices,
    "admin": s_admin,
    "login": s_login,  # va al final: borra la sesión del contexto
}

# Superficies donde se prueba el teclado virtual: (superficie, selector del campo).
KEYBOARD_CASES = {
    "home-dropdown-typed": "#homeSearchSlot input[role='combobox']",
    "collection": "#query",
    "editor-review": "textarea",
    "login": "input[type=password]",
}
KEYBOARD_HEIGHT = 0.42  # fracción aproximada de la pantalla que ocupa un teclado Android

FOCUS_SURFACES = ("home", "collection", "backcover", "inbox")


def keyboard_probe(page: Page, selector: str, width: int, height: int) -> dict[str, Any]:
    """Aproxima el teclado virtual achicando el alto del viewport (interactive-widget
    resizes-content). Chrome Android por defecto achica sólo el viewport visual: esta
    prueba es una cota, no el comportamiento exacto de un teléfono."""
    page.set_viewport_size({"width": width, "height": int(height * (1 - KEYBOARD_HEIGHT))})
    page.wait_for_timeout(400)
    field = page.locator(selector).first
    if not field.count():
        return {"skipped": f"sin {selector}"}
    field.focus()
    page.wait_for_timeout(300)
    result = page.evaluate(
        """(sel) => {
            const el = document.activeElement;
            const r = el.getBoundingClientRect();
            const bars = [...document.querySelectorAll('body *')].filter((n) => {
                const p = getComputedStyle(n).position;
                return (p === 'fixed' || p === 'sticky') && n.getBoundingClientRect().height > 0
                  && n.getBoundingClientRect().width > innerWidth * 0.5 && !n.closest('[hidden]');
            }).map((n) => { const b = n.getBoundingClientRect(); return { cls: (n.id || n.className).toString().slice(0, 40), top: Math.round(b.top), bottom: Math.round(b.bottom) }; });
            const coveredBy = bars.filter((b) => b.top < r.bottom && b.bottom > r.top).map((b) => b.cls);
            const visibleH = Math.max(0, Math.min(r.bottom, innerHeight) - Math.max(r.top, 0));
            return { focused: el.id || el.tagName, top: Math.round(r.top), bottom: Math.round(r.bottom), viewportH: innerHeight,
                     visibleFraction: r.height ? Math.round(visibleH / r.height * 100) / 100 : 0, coveredBy,
                     barsInView: bars.filter((b) => b.bottom > 0 && b.top < innerHeight) };
        }""",
        selector,
    )
    page.set_viewport_size({"width": width, "height": height})
    return result


GESTURE_STATE_JS = r"""
() => {
  const rail = document.querySelector('.home-shelf-rail');
  return { railScroll: rail ? Math.round(rail.scrollLeft) : null,
           railScrollable: rail ? rail.scrollWidth > rail.clientWidth + 1 : null,
           pageY: Math.round(window.scrollY) };
}
"""


def gesture_probe(page: Page, base: str) -> dict[str, Any]:
    """Gestos táctiles sintetizados por CDP (Chromium): barrido horizontal sobre un
    estante VHS y barrido vertical que empieza sobre el estante. Luego la contratapa:
    ¿el sticker de edición está a la vista?, ¿se llega desplazando?, ¿un toque fuera
    la cierra? Sigue siendo emulación: no reemplaza un teléfono real."""
    result: dict[str, Any] = {}
    goto(page, base)
    rail = page.locator(".home-shelf-rail").first
    if rail.count():
        rail.evaluate("(el) => el.scrollIntoView({ block: 'center' })")
        page.wait_for_timeout(300)
        box = rail.bounding_box()
        cdp = page.context.new_cdp_session(page)

        def swipe(x: float, y: float, dx: float, dy: float) -> None:
            cdp.send("Input.dispatchTouchEvent", {"type": "touchStart", "touchPoints": [{"x": x, "y": y}]})
            for step in range(1, 11):
                cdp.send("Input.dispatchTouchEvent", {
                    "type": "touchMove", "touchPoints": [{"x": x + dx * step / 10, "y": y + dy * step / 10}]})
                page.wait_for_timeout(16)
            cdp.send("Input.dispatchTouchEvent", {"type": "touchEnd", "touchPoints": []})
            page.wait_for_timeout(500)

        x, y = box["x"] + box["width"] * 0.7, box["y"] + box["height"] * 0.5
        before = page.evaluate(GESTURE_STATE_JS)
        swipe(x, y, -220, 0)
        after_h = page.evaluate(GESTURE_STATE_JS)
        swipe(x, y, 0, -260)
        after_v = page.evaluate(GESTURE_STATE_JS)
        result["shelf"] = {"before": before, "afterHorizontalSwipe": after_h, "afterVerticalSwipe": after_v}
    goto(page, base, f"?view=catalog&movie={first_item_id(page, 'Blade Runner')}")
    page.wait_for_timeout(800)
    sticker = page.locator(".vhs-edit-sticker").first
    info = page.evaluate(
        """() => {
            const s = document.querySelector('.vhs-edit-sticker');
            const r = s ? s.getBoundingClientRect() : null;
            const scrollers = [...document.querySelectorAll('#detailDrawer *')].filter((n) => {
              const st = getComputedStyle(n);
              return /(auto|scroll)/.test(st.overflowY) && n.scrollHeight > n.clientHeight + 2;
            }).map((n) => (n.className || n.tagName).toString().slice(0, 40));
            const close = [...document.querySelectorAll('#detailDrawer button')].find((b) => /cerrar/i.test(b.getAttribute('aria-label') || b.innerText));
            const cr = close ? close.getBoundingClientRect() : null;
            return { stickerInViewport: !!r && r.top >= 0 && r.bottom <= innerHeight,
                     stickerTop: r && Math.round(r.top), viewportH: innerHeight, innerScrollers: scrollers,
                     closeButtonVisible: !!cr && cr.width > 2 && cr.height > 2 && getComputedStyle(close).opacity !== '0' };
        }"""
    )
    if sticker.count():
        sticker.scroll_into_view_if_needed()
        info["stickerReachableByScroll"] = page.evaluate(
            "() => { const r = document.querySelector('.vhs-edit-sticker').getBoundingClientRect(); return r.top >= 0 && r.bottom <= innerHeight; }")
    page.touchscreen.tap(6, 6)
    page.wait_for_timeout(600)
    info["closedByOutsideTap"] = page.evaluate("() => !document.querySelector('#detailDrawer[open]')")
    result["backCover"] = info
    return result



def shoot(base_url: str, password: str, out: Path, only: list[str], viewports: list[str]) -> dict:
    results: dict[str, Any] = {}
    with sync_playwright() as playwright:
        browser = launch_browser(playwright)
        for vp_name in viewports:
            width, height, dpr, mobile = VIEWPORTS[vp_name]
            context = browser.new_context(
                viewport={"width": width, "height": height},
                device_scale_factor=min(dpr, MAX_SHOT_DPR),
                is_mobile=mobile,
                has_touch=mobile,
                user_agent=ANDROID_UA if mobile else None,
                bypass_csp=True,
                locale="es-AR",
            )
            setup = context.new_page()
            login(setup, base_url, password)
            setup.close()
            (out / vp_name).mkdir(parents=True, exist_ok=True)
            if vp_name in ("m390", "m320") and (not only or "gestures" in only):
                page = context.new_page()
                try:
                    results[f"{vp_name}/gestures"] = gesture_probe(page, base_url)
                    print(f"ok   {vp_name}/gestures", flush=True)
                except Exception as error:  # noqa: BLE001
                    results[f"{vp_name}/gestures"] = {"error": str(error).splitlines()[0]}
                    print(f"FAIL {vp_name}/gestures: {error}", flush=True)
                finally:
                    page.close()
            for name, action in SURFACES.items():
                if only and name not in only:
                    continue
                page = context.new_page()
                key = f"{vp_name}/{name}"
                try:
                    action(page, base_url)
                    page.screenshot(
                        path=str(out / vp_name / f"{name}.jpg"), type="jpeg", quality=SCREENSHOT_QUALITY
                    )
                    entry = page.evaluate(METRICS_JS)
                    if vp_name == "d1440":  # HTML renderizado, para linters de copy externos
                        (out / "html").mkdir(exist_ok=True)
                        (out / "html" / f"{name}.html").write_text(page.content(), encoding="utf-8")
                    if name in FOCUS_SURFACES and vp_name in ("m390", "d1440", "z200"):
                        entry["focus"] = focus_walk(page)
                    if name in KEYBOARD_CASES and mobile and height > width:
                        entry["keyboard"] = keyboard_probe(page, KEYBOARD_CASES[name], width, height)
                    results[key] = entry
                    print(f"ok   {key}  overflowX={entry['overflowX']} small={entry['smallTargetCount']} "
                          f"tiny={entry['tinyContentTextCount']}", flush=True)
                except Exception as error:  # noqa: BLE001 - registrar y seguir con el resto
                    results[key] = {"error": str(error).splitlines()[0]}
                    print(f"FAIL {key}: {results[key]['error']}", flush=True)
                finally:
                    page.close()
            context.close()
        browser.close()
    return results


def write_summary(results: dict[str, Any], out: Path) -> None:
    lines = [
        "# MW1 — resumen de mediciones",
        "",
        "| Captura | Desborde X | Fuera de pantalla | Táctil <44 | Táctil <24 | Texto <10 px (contenido) | Contraste bajo* | Sin nombre |",
        "| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for key, m in sorted(results.items()):
        if "overflowX" not in m and "error" not in m:
            continue
        if "error" in m:
            lines.append(f"| {key} | error: {m['error'][:60]} |||||||")
            continue
        lines.append(
            f"| {key} | {m['overflowX']} | {m['offscreenCount']} | {m['smallTargetCount']} | "
            f"{m['below24Count']} | {m['tinyContentTextCount']} | {m['lowContrastCount']} | {len(m['unnamed'])} |"
        )
    lines += ["", "*Contraste estimado contra el fondo opaco más cercano; sobre imágenes no se mide."]
    (out / "summary.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--source", type=Path, required=True, help="Catálogo JSON demo (no se modifica)")
    parser.add_argument("--out", type=Path, required=True, help="Directorio de salida de capturas")
    parser.add_argument("--only", default="", help="Superficies separadas por coma")
    parser.add_argument("--viewports", default=",".join(VIEWPORTS), help="Anchos separados por coma")
    parser.add_argument("--jobs", type=int, default=4, help="Anchos en paralelo")
    parser.add_argument("--keep-workdir", action="store_true", help="No borrar la instancia temporal")
    args = parser.parse_args()

    only = [s for s in args.only.split(",") if s]
    viewports = [v for v in args.viewports.split(",") if v]
    unknown = [v for v in viewports if v not in VIEWPORTS] + [s for s in only if s not in SURFACES and s != "gestures"]
    if unknown:
        parser.error(f"desconocido: {', '.join(unknown)}")
    args.out.mkdir(parents=True, exist_ok=True)
    workdir = Path(tempfile.mkdtemp(prefix="mw1-instance-"))
    try:
        catalog, media = prepare_catalog(args.source, workdir)
        with disposable_server(catalog, media, workdir, free_port()) as (base_url, password):
            with sync_playwright() as playwright:
                browser = launch_browser(playwright)
                page = browser.new_page()
                login(page, base_url, password)
                seed_library(page, base_url, media)
                browser.close()
            # Un hilo (con su propio Playwright) por ancho; el servidor es uno solo.
            results: dict[str, Any] = {}
            with ThreadPoolExecutor(max_workers=max(1, args.jobs)) as pool:
                for partial in pool.map(
                    lambda vp: shoot(base_url, password, args.out, only, [vp]), viewports
                ):
                    results.update(partial)
        (args.out / "metrics.json").write_text(
            json.dumps(results, ensure_ascii=False, indent=1), encoding="utf-8"
        )
        write_summary(results, args.out)
    finally:
        if args.keep_workdir:
            print(f"instancia conservada en {workdir}")
        else:
            shutil.rmtree(workdir, ignore_errors=True)
    print(f"listo: {args.out}")
    return 0


if __name__ == "__main__":
    os.environ.setdefault("PYTHONUNBUFFERED", "1")
    raise SystemExit(main())
