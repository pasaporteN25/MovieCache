# [MW1.1] Auditoría de todas las superficies — teléfono y escritorio

**Fecha:** 2026-12-10. **Base:** rama `feature/review-impeccable-mobile`, creada desde
`origin/feature/turban` (0.11.0 + IP1/IP2/IP3). **Alcance:** diagnóstico y backlog. Este
documento no corrige nada: los arreglos los ejecuta el frente visual en MW1.2–MW1.4.

La dirección visual (videoclub nocturno, mostrador de búsqueda, VHS, petróleo y latón)
está aprobada por el owner. Esta revisión juzga **la ejecución contra esa dirección**, no
propone otra estética. El antecedente `docs/design/mb2-mobile-audit-2026-09-07.md` se
usó para comparar, no como diagnóstico vigente.

## Método

**Emulación, no dispositivo real.** Todo se midió con Chromium (headless shell 1248)
manejado por Playwright, con `is_mobile`, eventos touch, DPR 2–3 y user agent de Android
en los anchos de teléfono. No se usó un teléfono físico. Lo que la emulación **no**
reproduce: barras dinámicas del navegador, el teclado virtual real, inercia del scroll,
safe areas reales (Chromium emulado devuelve 0 en `env(safe-area-inset-*)`), Safari/iOS
y lectores de pantalla reales. Todo eso queda para MW1.5.

**Datos descartables.** Copia del catálogo demo de
`/home/newman/orca/qa/moviecache-mobile/demo-catalog.json` (40 obras), sembrada por el
script: 8 obras vistas con puntaje y reseña, una obra de título extremo
(«Dr. Insólito o: Cómo aprendí a dejar de preocuparme…»), y una biblioteca de 13 archivos
de video vacíos que el scanner real recorrió (prueba + aplicación). Resultado: 10 obras
disponibles, 1 caso en «Tu catálogo» y 4 en «Inventario». Los resultados externos del
buscador se simulan con rutas de Playwright (sin red), igual que `tests/browser`.

**Anchos.** 320×640, 360×740, 390×844, 430×932 (vertical), 844×390 (horizontal),
640×400 con DPR 2 (equivale a 1280×800 con **zoom del navegador al 200 %**), 1280×800 y
1440×900. **28 estados** por ancho: Inicio (normal, estante, desplegable vacío y con
texto, sección elegida, azar, vacío, error, carga), Colección (normal, grilla, filtros,
búsqueda, alta U12, sin resultados), contratapa (normal y título extremo), editor,
ficha desde Inicio, Club, Bandeja (Tu catálogo, Inventario, Importaciones), menú,
dispositivos, administración y login. En total 224 capturas y mediciones.

**Qué mide cada captura** (`capture.py`, reutilizable para el antes/después):

- desborde horizontal del documento y elementos que se salen sin un scroller que los contenga;
- objetivos táctiles < 44 px y < 24 px (piso WCAG 2.5.8), con el `<label>` como objetivo
  efectivo de un checkbox (corrige el error de la primera pasada de MB2);
- texto < 10 px (piso del proyecto) separando lo decorativo (`aria-hidden`);
- contraste estimado contra el fondo opaco más cercano (sobre imágenes no se mide);
- controles sin nombre accesible;
- barras fijas o pegajosas y su altura;
- recorrido de foco con Tab (anillo visible y foco tapado por una barra fija) en 390, 1440 y zoom 200 %;
- teclado virtual **aproximado** achicando el alto 42 % (modelo `resizes-content`; Chrome
  Android por defecto achica sólo el viewport visual, así que es una cota);
- gestos táctiles **sintetizados por CDP** (`Input.dispatchTouchEvent`) sobre el estante
  VHS y la contratapa.

Cómo repetir la medición:

```bash
TMPDIR=/tmp/mi-carpeta .venv/bin/python docs/design/mw1-audit-2026-12-10/capture.py \
    --source /ruta/a/demo-catalog.json --out /tmp/mw1-despues
# comparar /tmp/mw1-despues/summary.md con baseline-summary.md
```

`baseline-summary.md` es la tabla completa de esta corrida (las 224 mediciones). Las 35
capturas de referencia están en `shots/` (JPG, todas < 150 KB).

## Qué dijo cada skill

### `impeccable:impeccable` (principal) — modo audit + critique

Se cargó el contexto del proyecto (`impeccable context`: PRODUCT.md + DESIGN.md) y se
siguieron los playbooks `audit` y `critique`.

**DEGRADADO: contexto único.** El playbook `critique` pide dos sub-agentes aislados
(revisión de diseño y detector). En este entorno los sub-agentes sólo se lanzan a pedido
explícito del usuario, así que las dos evaluaciones corrieron en el mismo contexto. La
mayor parte de la revisión visual (capturas a 390) se hizo antes de leer la salida del
detector, pero no hubo aislamiento estricto. Tampoco se inyectó el overlay en vivo del
detector (`live-server`): no hay pestaña «[Human]» con marcas.

**Puntaje técnico (audit), 0–4 por dimensión:**

| # | Dimensión | Puntaje | Hallazgo clave |
|---|---|---|---|
| 1 | Accesibilidad | 2 | Foco tapado por la barra inferior (2.4.11), texto de la contratapa < 10 px, reflow a 200 % |
| 2 | Rendimiento | no medido | No se perfiló; fuera del alcance de esta revisión |
| 3 | Theming | 2 | 217 colores literales distintos fuera de DESIGN.md (353 apariciones) |
| 4 | Responsive | 1 | Bandeja y Administración desbordan; horizontal inutilizable; menú inalcanzable |
| 5 | Integridad de implementación | 3 | Mundo material propio y coherente en Inicio/Colección/ficha; dos sistemas conviven |
| **Total** | | **8/16** | **Aceptable con trabajo significativo** (equivale a 10/20) |

**Heurísticas de Nielsen (critique), 0–4:**

| # | Heurística | Puntaje | Problema principal |
|---|---|---|---|
| 1 | Visibilidad del estado | 3 | Estados de carga/error claros; contadores honestos |
| 2 | Relación con el mundo real | 3 | Metáfora VHS consistente; «Inventario/Identidad compartida» es jerga operativa |
| 3 | Control y libertad | 2 | Contratapa en táctil sin cierre visible; menú inalcanzable en horizontal |
| 4 | Consistencia | 2 | Dos lenguajes visuales; cinco familias de botón en una misma pantalla |
| 5 | Prevención de errores | 3 | «Revisar» nunca escribe; guardado del editor explícito |
| 6 | Reconocer antes que recordar | 3 | Chips de filtro activos, recientes en el buscador |
| 7 | Flexibilidad y eficiencia | 3 | `/` enfoca, filtros enlazables, flechas en el buscador |
| 8 | Estética y minimalismo | 2 | En el teléfono el «cromo» y los controles se comen la primera pantalla |
| 9 | Recuperación de errores | 3 | Error de carga con «Reintentar»; sin resultados ofrece ampliar |
| 10 | Ayuda y documentación | 2 | Textos de ayuda largos en mono; poca guía en Bandeja |
| **Total** | | **26/40** | **Bueno con debilidades concentradas en el teléfono** |

**Veredicto de especificidad.** Inicio, Colección, contratapa y editor **no son
intercambiables** con otro producto: estantes con lomos reales, placas de latón,
cinta de fibrón, sticker como botón de edición. Eso está muy bien y hay que protegerlo.
La debilidad es de ejecución en el teléfono (el cromo de la app y los controles le roban
la pantalla al objeto) y de consistencia: Club, Bandeja y Administración siguen en el
lenguaje anterior (degradé violeta, display itálico, Space Grotesk), así que cambiar de
pestaña en la barra inferior se siente como cambiar de app. DESIGN.md sanciona esa
separación («no cambia marca, Club ni dossier»), por eso se anota como decisión del
owner y no como defecto.

**Detector determinístico** (`impeccable detect --json src/movie_inbox/web/static`,
383 hallazgos, salida 2):

- 353 `design-system-color`: colores fuera del frontmatter de DESIGN.md, concentrados en
  `vhs-experience.css` (92), `home-inset.css` (66), `search-workbench.css` (49),
  `collection-counter.css` (43), `collection-filters.css` (24) y `home-console.css` (21).
  Muchos son legítimos (los materiales U4/U10 están descritos en prosa en DESIGN.md pero
  no como tokens), así que la acción es **documentar las rampas**, no repintar.
- 10 `design-system-radius` (2/5/10 px) y 6 `design-system-font-size` (19/25 px y
  extremos de `clamp`): deriva menor, consistente con «esquinas de 2–3 px» de U10.
- `side-tab` en `home-inset.css:64` (`border-left: 3px solid #e980b3`): es el indicador
  aprobado de sección elegida; **falso positivo** para este proyecto.
- `broken-image` en `index.dialogs.html` (`<img>` sin `src` hasta que se carga): plantilla,
  **falso positivo** si el JS siempre completa el `src` antes de mostrarla.
- `flat-type-hierarchy` en `login.html` y `password-change.html` (h1 = h2 = 16 px):
  verdadero, pulido.
- `public.html` (cartelera pública `/p/`, fuera del alcance pedido): texto 10,88 px,
  debajo del piso de 11 px del detector pero arriba del piso de 10 px del proyecto.
- Además, el detector escaneó `home.css`, `home-console.css`, `home-acceptance.css`,
  `home-plaques.css` y `home-furniture-continuity.css`, que **no se importan** desde
  `style.css` (sólo los sostiene `tests/test_package_layout.py`): CSS muerto que confunde
  a quien vaya a corregir Inicio.

Coinciden el detector y la revisión en la deriva de tokens; el detector no ve nada del
teléfono (desbordes, barras, foco tapado), que es donde está el grueso del problema.

### `design-taste-frontend` (taste-skill 2.5.1) — sólo como lente anti-genérico

Se invocó. Está escrita para sitios de marketing; de ella se usó:

- **`copy-lint.mjs`** sobre el DOM renderizado a 1440 (`html/*.html`). Resultado: 0 FAIL
  propios. Los avisos son falsos positivos para una app de catálogo: `copy-stat-strip`
  señala los contadores de la barra («1 / 4»), y el único FAIL (`effortlessly`) y los
  guiones largos vienen de sinopsis de Wikipedia, no de copy de la interfaz. Sí deja ver
  un dato real: **las sinopsis del demo están en inglés** (ver «Observaciones de datos»).
- **Lente «un solo sistema»** (botones, bordes, enlaces): en Colección a 390 conviven
  cinco familias de botón en la misma pantalla (placa dorada Oswald «+ AGREGAR OBRA»,
  petróleo Oswald «Buscar», contorno violeta Noto «Filtros», «Mezclar vista» violeta,
  «Restablecer orden» petróleo). En la sección elegida de Inicio, «Ver colección» (Oswald)
  y «Volver a la sugerencia» (Plex mono) son dos botones vecinos con dos tipografías.
- **Lente de bordes iguales**: los bordes laterales están bien en Inicio y Colección; la
  Bandeja los rompe por el desborde.

Se descartaron explícitamente, por no aplicar a una app de catálogo con dirección aprobada:
una sección por pantalla, hero con entrada animada, «momentos» y escenas, fotos de stock,
íconos de marca, prohibición del violeta (choca con Tape Violet, que es paleta aprobada),
`gate.mjs` y `consistency.mjs` (exigen metadatos de página de marketing y el kit propio;
no se corrieron) y las reglas de micro-animación al hover (la app ya define su propio
vocabulario de movimiento en DESIGN.md).

## Lo que está bien (conservar)

- **Inicio en el teléfono no desborda a ningún ancho**, ni siquiera a 320. El desplegable
  del buscador ocupa la pantalla, oculta la barra inferior y anuncia «0 en tu colección,
  3 para agregar» (`shots/m390-home-dropdown-typed.jpg`). Cumple el brief IP2.
- **Gestos del estante VHS**: un barrido horizontal sintetizado mueve el estante
  (157 px a 390, 227 px a 320) y un barrido vertical que empieza sobre el estante desplaza
  la página (+346 px). No hay captura del gesto por el estante.
- **Foco visible en todo**: cero controles sin anillo en Inicio, Colección, contratapa y
  Bandeja a 390, 1440 y zoom 200 %. Cero controles sin nombre accesible en 224 mediciones.
- **Filtros de Colección** en el teléfono: hoja de una columna, pie pegajoso
  «Mostrar 41 obras» y safe area inferior (`shots/m390-collection-filters.jpg`).
- **Editor de escritorio** sólido y legible (`shots/d1440-editor.jpg`); en el teléfono
  mantiene «Guardar cambios» visible.
- MB2 medía 53 nodos de contenido a 10 px en Bandeja; hoy **ninguno queda debajo de 10 px**
  fuera de la contratapa.

## Hallazgos por superficie

Severidad: **bloqueante** (impide completar la tarea en ese contexto), **importante**
(dificultad real o falla WCAG AA), **pulido** (molestia o deriva sin bloqueo). Los IDs
se usan en el backlog.

### Cáscara: cabecera, barra inferior, menú (todas las vistas)

**S1 — Bloqueante. En horizontal (844×390) la app es casi inutilizable y el menú de cuenta
es inalcanzable.** La cabecera pegajosa mide 143 px y la barra inferior 68 px: **211 de
390 px (54 %)** quedan fijos. El panel del menú cuelga de la cabecera pegajosa y se mete
debajo de la barra inferior: «Mis dispositivos», «Privacidad», «Administrar» y
«Cerrar sesión» no se pueden tocar ni alcanzar desplazando (el script no pudo hacer clic
en «Mis dispositivos»: `land/devices` termina por timeout). Causa: `.app-header` con
`position: sticky` también bajo `(max-height: 520px) and (pointer: coarse)` en `core.css`,
y `.system-menu-panel` absoluto sin `max-height`.
Capturas: `shots/land-home.jpg`, `shots/land-menu.jpg`.

**S2 — Importante. En vertical, la cabecera pegajosa y translúcida ocupa 143 px fijos.**
Con la barra inferior, el cromo se lleva 211 px: 25 % a 844 px de alto y 33 % a 640.
Además el fondo de la cabecera es semitransparente y el contenido se ve fantasma por
detrás al desplazar (títulos de cajas y placas leídos a través de «MOVIE INBOX»). En el
teléfono la navegación ya vive en la barra inferior; la cabecera no necesita quedar
pegada a ese tamaño. Capturas: `shots/m390-home-shelf.jpg`, `shots/m390-collection-grid.jpg`.

**S3 — Importante (WCAG 2.4.11). La barra inferior tapa el elemento enfocado.** Con Tab,
la barra inferior queda encima del foco en Inicio a 390 (placa «Tu archivo pide memoria»)
y, con zoom al 200 %, en Colección («Buscar», «Filtros», «Ordenar colección») y en Bandeja
(6 controles). No hay `scroll-padding` que compense las barras fijas.
Captura: `shots/z200-collection.jpg`.

**S4 — Importante (WCAG 1.4.10). Con zoom al 200 % en una pantalla de 1280×800 la app
pasa al diseño de teléfono pero conserva la cabecera grande:** 155 + 68 px de 400 (56 %).
Bandeja desborda 95 px a ese zoom. Capturas: `shots/z200-collection.jpg`, `shots/z200-inbox.jpg`.

**S5 — Importante (aproximado). Teclado virtual a 320:** con el viewport achicado como si
el teclado lo redimensionara, la barra inferior queda encima del campo de búsqueda de
Colección (campo en 289–333 px, barra en 303–371 px). En Chrome Android por defecto
(teclado que sólo achica el viewport visual) la barra quedaría detrás del teclado y no
taparía: **confirmar en teléfono real (MW1.5)**. A 360–430 el campo queda libre. El
campo de Inicio y el login no quedan tapados.

**S6 — Pulido. El botón de cuenta dice «DE +».** Las iniciales más el signo de
divulgación «+» se leen como «agregar». A 320 el círculo de las iniciales se deforma en
óvalo (`shots/m320-admin.jpg`, `shots/m320-collection.jpg`).

**S7 — Pulido. La marca cambia entre anchos:** «MOVIE INBOX» rosa con brillo en
escritorio, blanco-cian itálico con «Video club // night shift» en el teléfono. Puede ser
intencional (U2-R); conviene confirmarlo y dejarlo escrito en DESIGN.md.

**S8 — No verificable aquí. Safe areas.** El viewport usa `viewport-fit=cover`; `main` y
la barra inferior usan `env(safe-area-inset-*)`, pero el `top` de la cabecera pegajosa no
suma `safe-area-inset-top`. En una pestaña normal el inset superior es 0; en modo
standalone o con muesca en horizontal podría quedar bajo la barra de estado. Emulación
no lo puede mostrar: MW1.5.

### Inicio (mostrador, estante VHS, azar)

**I1 — Importante. A 390×844 la primera pantalla no muestra ningún VHS.** Cabecera
(143 px), campo, un panel de contexto de cuatro líneas en mono y un póster «Sin portada»
de ~400 px ocupan todo; la primera placa de la videoteca aparece recién en la segunda
pantalla (≈1100 px). El brief pide el campo arriba a todo el ancho (se cumple) pero el póster y el
texto de contexto no necesitan esa altura en el teléfono. Captura: `shots/m390-home.jpg`.

**I2 — Importante (escritorio). A 1280×800 y 1440×900 el mostrador deja un vacío y el
estante queda cortado.** El mostrador mide ~410 px por la altura del póster; bajo el
panel «Sugerencia del día» hay ~200 px de negro vacío en la columna izquierda. Los lomos
empiezan a ~655 px y sus títulos se leen de abajo hacia arriba desde el pie del lomo, así
que **en la primera pantalla no se lee ningún título completo**: sólo «TEXAS»,
«JE DE CHIHIRO», «TOWN». A 1280 la placa de la tercera sección queda recortada.
Capturas: `shots/d1440-home.jpg`, `shots/d1280-home.jpg`.

**I3 — Importante. Estado vacío con dos mensajes que compiten.** Con el catálogo vacío,
dentro del mostrador aparece «La pantalla espera una obra disponible — Vinculá un archivo
o declará una obra disponible para que Inicio te sugiera qué ver» y debajo «Prepará tu
primera cartelera» con «Importar lista» y «Explorar Club». El brief dice que el buscador
hace de bienvenida, sin sugerencias; el primer mensaje habla de disponibilidad y archivos
a alguien que todavía no tiene ninguna obra. Captura: `shots/m390-home-empty.jpg`.

**I4 — Pulido. Panel «Sección seleccionada»:** a 390 empuja el póster ~200 px hacia abajo,
y sus dos botones usan dos tipografías distintas (Oswald y Plex mono).
Captura: `shots/m390-home-section.jpg` (en escritorio se repite el mismo par de botones).

**I5 — Pulido. Error de carga:** «Reintentar» queda sangrado respecto del mensaje y no
alinea con su borde izquierdo. Captura: `shots/m390-home-error.jpg`.

**I6 — Pulido. Resultados externos sin imagen** muestran un rectángulo vacío en lugar de
la placa tipográfica que el brief pide para «Sin imagen».
Capturas: `shots/m390-home-dropdown-typed.jpg`, `shots/d1440-home-dropdown-typed.jpg`.

**I7 — Pulido. Carga:** correcta y honesta («Preparando tu videoteca»), pero el marco del
póster vacío de ~370 px domina la pantalla. Captura: `shots/m390-home-loading.jpg`.

Azar (`shots/m390-home-random.jpg`): la bahía con un solo lomo se ve bien; sin hallazgos.
Contraste 1,18 en «Sugerencia» (placa del póster) es **falso positivo**: el texto oscuro
va sobre la placa crema, que es una imagen que el medidor no ve.

### Colección (grilla, filtros, búsqueda y alta U12)

**C1 — Importante. A 390 los controles se comen la primera pantalla.** Campo, «Buscar»
solo en una fila alineado a la derecha, «Filtros» solo en otra, dos casillas, una línea,
«Mezclar vista» y «Restablecer orden» en tamaño grande, conteo y orden: la primera fila
de cajas empieza a ~690 px y queda bajo la barra inferior. Las acciones de mezclar y
restablecer tienen más peso visual que el conteo. Captura: `shots/m390-collection.jpg`.

**C2 — Importante. A 320 la placa parte la palabra «COLECCIÓ / N»** y «Restablecer orden»
queda recortado por el contenedor (no cuenta como desborde del documento porque lo corta
un `overflow`, pero el botón no se lee entero). Captura: `shots/m320-collection.jpg`.

**C3 — Importante (WCAG 2.5.8). Objetivos chicos en búsqueda:** el «×» de limpiar mide
16×44 px (menos de 24 de ancho) y «Ver más» en cada resultado 52×18 px. Aparece en todos
los anchos. Captura: `shots/m390-collection-search.jpg`.

**C4 — Pulido. Tarjetas de resultado en el teléfono:** cada resultado apila tres acciones
de ancho completo; con 12 resultados la lista se vuelve muy larga.
Captura: `shots/m390-collection-add.jpg`.

**C5 — Pulido (sistema). Cinco familias de botón en la misma pantalla** (ver lente
taste-skill). Captura: `shots/m390-collection.jpg`.

Escritorio (`shots/d1440-collection.jpg`): sin hallazgos de peso.

### Contratapa VHS, ficha y editor

**F1 — Importante. La contratapa tiene texto debajo del piso de 10 px en todos los
anchos**, porque escala con la caja: «Movie Inbox // archivo personal» 7,9–8,3 px,
encabezados «Sinopsis», «Créditos», «Mi registro» 9,5–9,9 px, «Sin imágenes guardadas»
9,8 px y el pie «Contratapa generada con datos e imágenes» 7,3 px (`.vhs-back-cover-footer p`
a `0.64em` en `core-detail.css`). En escritorio la caja mide ~490 px de ancho en una
pantalla de 1440 y la sinopsis queda chica para leer de corrido. Capturas: `shots/m390-backcover.jpg`,
`shots/d1440-backcover.jpg`.

**F2 — Importante. En táctil la contratapa esconde sus dos salidas.** El sticker (único
camino al editor) queda fuera de la primera vista dentro de un scroller interno
(`.vhs-back-cover-content`; a 390 el sticker empieza en y=877 con 844 de alto) y no hay
indicio de que la caja se desplaza. Cerrar es sólo tocar fuera: el botón X no se dibuja
salvo con foco de teclado (decisión del owner del 2026-09-24). El toque fuera **sí**
cierra (verificado), pero nadie lo descubre. En escritorio a 1440×900 también se corta
«Mi registro» y el sticker queda abajo. **Requiere decisión del owner** porque toca una
regla aprobada (X sólo con teclado). Capturas: `shots/m390-backcover.jpg`, `shots/d1440-backcover.jpg`.

**F3 — Importante. Las diez estrellas de puntaje miden 25×32 px** en el teléfono (pasan
el mínimo de 24 px pero están muy por debajo de 44 y pegadas entre sí: un dedo toca la
vecina). Capturas: `shots/m390-editor.jpg`, `shots/m390-dossier.jpg`.

**F4 — Pulido. Pestañas del editor en el teléfono:** la cuarta queda cortada («Dispo…») y
«Opciones avanzadas» fuera de vista, sin degradé ni indicio de desplazamiento.
Captura: `shots/m390-editor.jpg`.

**F5 — No medido de forma confiable. Teclado sobre «Mi reseña».** La sonda enfocó el
contenedor y no el textarea; queda para MW1.5. Visualmente, el textarea queda a ras de la
barra pegajosa de guardar.

### Club

**K1 — Pulido / decisión del owner. Club, Bandeja y Administración están en el lenguaje
anterior** (degradé violeta, display itálico Arial, Space Grotesk), mientras Inicio,
Colección y la contratapa usan petróleo, latón, Oswald, Barlow y Plex. DESIGN.md lo
sanciona; conviene decidir si MW1 lo acepta o si se abre un frente aparte.
Captura: `shots/m390-club.jpg`.

**K2 — Pulido. A 390 las colecciones empiezan a ~720 px:** introducción larga,
«Actualizar club» como botón de ancho completo, pestañas y un segundo título grande.

### Bandeja (Tu catálogo, Inventario, Importaciones)

**B1 — Bloqueante. Bandeja desborda horizontalmente 305–415 px en todos los anchos de
teléfono y 95 px con zoom al 200 %** (MB2 medía 317/387: el problema sigue y empeoró
algo). Causa medida: `#inboxView` es `display: grid` y sus hijos
(`header.curation-heading`, `nav.inbox-mode-tabs`, `div.scope-strip`,
`section#curationInboxPanel` con `nav.curation-tabs`) tienen `min-width: auto`, así que
las barras de pestañas que deberían desplazarse en su lugar (735 px de contenido) ensanchan
la pista de la grilla. **Efecto secundario grave:** en Chrome móvil el viewport de
diseño se ensancha a 735 px, la barra inferior fija se estira con él y **«Club» y parte
de «Bandeja» quedan fuera de la pantalla**; el texto de la cabecera se corta. A 320 el
script no pudo tocar la pestaña «Inventario» (timeout). Captura: `shots/m390-inbox.jpg`.

**B2 — Importante. Demasiadas capas antes de la primera decisión.** Cuatro botones grandes
y una casilla, luego pestañas de modo, chips de alcance, pestañas de cola y búsqueda:
en el teléfono el primer caso aparece a ~765 px, al pie de la primera pantalla y bajo la
barra inferior; en escritorio hay tres barras de
navegación apiladas (`shots/d1440-inbox.jpg`).

**B3 — Importante. Inventario a 390:** los cinco filtros de cola son botones de ancho
completo y 32 px de alto (debajo de 44), apilados antes del primer caso.
Captura: `shots/m390-inbox-scanner.jpg`.

**B4 — Pulido (escritorio). Un título extremo se repite tres veces** en display itálico
mayúscula gigante (cola, encabezado y tarjeta) y la miniatura de respaldo corta a mitad
de palabra («Dr. Insólito o: Có»). Captura: `shots/d1440-inbox.jpg`.

### Menú, cuenta, dispositivos, administración, login

**M1 — Importante. Administración desborda 74 px a 320 y 33 px a 360** (3 px a 390). Misma
causa que B1: `#adminView` en grilla con hijos de 302 px en una pista de 292 px; la fila
de exportación (`#catalogExportActions`) es la más ancha. La barra inferior se desplaza y
«Club» queda medio afuera. Captura: `shots/m320-admin.jpg`.

**M2 — Bloqueante en horizontal** (ver S1): menú de cuenta inalcanzable.

**M3 — Pulido. Login y cambio de contraseña con jerarquía plana** (h1 = h2 = 16 px,
detector). El login funciona bien con el teclado aproximado.

Sin hallazgos: menú en vertical (`shots/m390-menu.jpg`), hoja de dispositivos
(`shots/m390-devices.jpg`).

### Observaciones de datos (no son de interfaz; para el frente lógico)

El catálogo demo trae títulos con el sufijo de desambiguación de Wikipedia
(«Alien (film)», «Paris, Texas (film)»), `spanish_title` = «Fa yeung nin wa» para
*In the Mood for Love* (romanización tomada como título en español) y sinopsis en inglés.
Son efectos del enriquecimiento del demo, no de la interfaz; conviene confirmar si el
enriquecimiento real produce lo mismo antes de usarlos como referencia visual.

## Lo que esta auditoría no midió

Teléfono real (gestos, inercia, teclado, barras dinámicas, safe areas), Safari/iOS,
lectores de pantalla reales (sólo se revisaron roles y nombres en el DOM), rendimiento,
modo de alto contraste/`forced-colors`, la cartelera pública `/p/` y el flujo completo de
importación con un archivo real. La sonda de teclado y la de contraste son aproximaciones
y lo dicen en sus datos.

---

## Backlog de arreglos

Cuatro paquetes ejecutables **en paralelo** sin tocar los mismos archivos, más uno de
escritorio. Antes de empezar: los archivos `home.css`, `home-console.css`,
`home-acceptance.css`, `home-plaques.css` y `home-furniture-continuity.css` **no se
cargan** (no están en `style.css`); no corregir nada ahí.

«Potencia extra» = necesita criterio visual fino o decisión de diseño (modelo grande,
idealmente con revisión del owner). «Mecánico» = el criterio de cierre alcanza para
verificarlo. Todo criterio se mide con `capture.py` salvo que diga otra cosa.

### MW1.2 — Inicio y VHS táctiles

Archivos propios: `css/home-inset.css`, `css/home-spines.css`, `css/home-material.css`,
`css/home-search.css`, `css/home-random.css`, `css/home-type.css`,
`js/surfaces/home.js`, `js/surfaces/home-search.js`, `js/surfaces/home-random.js`.
No toca `core.css` (la cabecera es de MW1.3).

| Ítem | Hallazgo | Archivos probables | Criterio de cierre | Tipo |
|---|---|---|---|---|
| 2.1 | I1 | `home-inset.css` (bloque ≤860), `home-material.css` | A 390×844 y 360×740, la primera placa de la videoteca empieza por encima de `innerHeight − 68`; sin desborde a 320. | Potencia extra |
| 2.2 | I2 [escritorio] | `home-inset.css` (bloque ≥861), `home-spines.css` | A 1280×800 y 1440×900, al menos un título de lomo completo visible sin desplazar; sin vacío > 80 px en la columna del buscador; placas no recortadas a 1280. | Potencia extra |
| 2.3 | I3 | `js/surfaces/home.js`, `home-inset.css` | Con catálogo vacío (`home-empty`) hay un solo llamado: el buscador como bienvenida + acciones secundarias; ninguna mención a disponibilidad. Actualizar el test de estado vacío si existe. | Mecánico (copy a confirmar con el owner) |
| 2.4 | I4 | `home-search.css` o `home-inset.css` (panel `#homeSectionPanel`) | Ambos botones del panel con la misma familia tipográfica; a 390 el póster sube ≥ 100 px respecto de la base. | Potencia extra |
| 2.5 | I5 | `home-inset.css` | Botón «Reintentar» alineado al borde izquierdo del mensaje en `home-error` a 320–1440. | Mecánico |
| 2.6 | I6 | `home-search.css`, `home-search.js` | Fila externa sin imagen muestra placa tipográfica (inicial o título corto), nunca un rectángulo vacío. | Mecánico |
| 2.7 | I7 | `home-inset.css` | En `home-loading` a 390 el marco del póster no supera 60 % del alto visible. | Mecánico |

### MW1.3 — Ficha, cáscara y utilidades

Archivos propios: `css/core.css` (cabecera, barra inferior, menú), `css/core-detail.css`,
`css/core-vhs.css`, `css/vhs-experience.css`, `css/admin.css`, `css/club.css`,
`css/login.css`, `js/core/back-cover.js`, `js/core/detail-editor.js`,
`js/core/personal-controls.js`, `static/login.html`, `static/password-change.html`.

| Ítem | Hallazgo | Archivos probables | Criterio de cierre | Tipo |
|---|---|---|---|---|
| 3.1 | S1, M2 | `core.css` (`@media (max-height: 520px) and (pointer: coarse)`, `.system-menu-panel`) | A 844×390: cromo fijo ≤ 30 % del alto; `land/devices` sin error; los cuatro botones del menú alcanzables. | Potencia extra |
| 3.2 | S2 | `core.css` (`.app-header` ≤860) | A 390×844 la cabecera no queda pegada con más de 64 px (o deja de ser pegajosa) y su fondo es opaco; nada se ve a través al desplazar (`home-shelf`, `collection-grid`). | Potencia extra |
| 3.3 | S3 | `core.css` (`html { scroll-padding-* }`) | Recorrido de foco de `capture.py`: lista `covered` vacía en m390 y z200 para home, collection, backcover e inbox. | Mecánico |
| 3.4 | S4 | `core.css` | A z200 (640×400): cromo fijo ≤ 30 % del alto. | Potencia extra (comparte decisión con 3.1/3.2) |
| 3.5 | S5 | `core.css` | Ocultar o bajar la barra inferior mientras un campo de texto tiene foco en puntero grueso; en la sonda de teclado, `coveredBy` vacío para `collection` a 320. Verificar en teléfono real en MW1.5. | Mecánico |
| 3.6 | S6 | `core.css` (`.account-mark`, `.system-menu > summary::after`) | El botón de cuenta tiene un ícono/rótulo de menú inequívoco (no «+»); el círculo mantiene relación 1:1 a 320. | Mecánico |
| 3.7 | F1 | `core-detail.css` (`.vhs-back-cover-footer p`, encabezados), `vhs-experience.css` | `tinyContentTextCount = 0` en `backcover` y `backcover-extreme` a todos los anchos. | Mecánico |
| 3.8 | F2 | `back-cover.js`, `core-detail.css`, `vhs-experience.css` | **Decisión del owner primero.** Propuesta: en puntero grueso, cierre visible y el sticker (o un acceso «Editar ficha») dentro de la primera vista. Criterio: sonda de gestos con `stickerInViewport: true` y `closeButtonVisible: true` a 390; en 1440×900 la caja no corta «Mi registro». | Potencia extra |
| 3.9 | F3 | `core-vhs.css` o `vhs-experience.css` (`.vhs-stars`) | Cada estrella ≥ 32×44 px con separación ≥ 4 px a 360–430, o control alternativo accesible; sigue anunciando «N de 10». | Potencia extra |
| 3.10 | F4 | `core-detail.css` (pestañas del editor ≤640) | Indicio visible de desplazamiento (degradé o flecha) cuando hay pestañas fuera de vista. | Mecánico |
| 3.11 | M1 | `admin.css` (`#adminView` y fila de exportación) | `overflowX = 0` en `admin` a 320, 360 y 390. Pista de grilla `minmax(0, 1fr)` / `min-width: 0` en hijos. | Mecánico |
| 3.12 | K2 | `club.css` | A 390 la primera colección empieza antes de 600 px. | Mecánico |
| 3.13 | M3 | `login.css` | h1 del login más grande que el cuerpo (paso ≥ 1,25). | Mecánico |
| 3.14 | S7, K1 | DESIGN.md (sólo nota) | Decisión del owner registrada: marca por ancho y si Club/Bandeja/Admin migran al mundo petróleo. | Decisión |

### MW1.3b — Colección (puede ir en paralelo con MW1.3)

Archivos propios: `css/collection-counter.css`, `css/catalog.css`,
`css/search-workbench.css`, `css/collection-filters.css`,
`js/surfaces/catalog-grid.js`, `js/surfaces/catalog-search.js`,
`js/surfaces/catalog-search-cards.js`, `static/index.collection.html`.

| Ítem | Hallazgo | Archivos probables | Criterio de cierre | Tipo |
|---|---|---|---|---|
| 3b.1 | C1 | `collection-counter.css` (≤640/≤860), `index.collection.html` | A 390×844 la primera fila de cajas empieza ≤ 520 px; «Buscar» en la misma fila que el campo; «Mezclar vista/Restablecer orden» con peso secundario (o dentro del orden). | Potencia extra |
| 3b.2 | C2 | `collection-counter.css` | A 320 la placa no parte palabras y ningún botón queda recortado. | Mecánico |
| 3b.3 | C3 | `search-workbench.css`, `catalog.css` | `below24Count = 0` en `collection-search`, `collection-add` y `collection-noresults` a todos los anchos. | Mecánico |
| 3b.4 | C4 | `search-workbench.css`, `catalog-search-cards.js` | En el teléfono cada resultado muestra una acción principal y agrupa el resto. | Potencia extra |
| 3b.5 | C5 | `collection-counter.css`, `search-workbench.css` | Una familia de botón primaria y una secundaria en la cabecera de Colección. | Potencia extra |

### MW1.4 — Bandeja

Archivos propios: `css/curation.css`, `css/scanner.css`, `css/imports.css`,
`static/index.inbox-shell.html`, `index.inbox-curation.html`, `index.inbox-scanner.html`,
`index.inbox-imports.html`, `js/surfaces/inbox-curation.js`, `inbox-scanner.js`,
`inbox-imports.js`, `js/core/scope-strip.js`.

| Ítem | Hallazgo | Archivos probables | Criterio de cierre | Tipo |
|---|---|---|---|---|
| 4.1 | B1 | `curation.css` (`#inboxView`, `.inbox-mode-tabs`, `.curation-tabs`, `.scope-strip`, `.curation-heading-actions`) | `overflowX = 0` en `inbox`, `inbox-scanner` e `inbox-imports` a 320–430 y z200; `m320/inbox-scanner` sin error; la barra inferior entera a la vista. Las barras de pestañas desplazan dentro de sí mismas. | Mecánico |
| 4.2 | B2 | `curation.css`, `index.inbox-shell.html` | A 390×844 el primer caso de la cola entra completo en la primera pantalla por encima de la barra inferior (≤ 700 px); acciones de mantenimiento (limpiar historial, resolver duplicados, actualizar) agrupadas en un menú o al pie. | Potencia extra |
| 4.3 | B3 | `scanner.css`, `inbox-scanner.js` | Filtros de cola ≥ 44 px de alto en el teléfono y sin apilar cinco botones de ancho completo (chips desplazables o selector). | Potencia extra |
| 4.4 | B4 | `curation.css` | En escritorio el título de la obra aparece una vez en display; la miniatura de respaldo no corta a mitad de palabra. | Mecánico |

### MW1.E — Escritorio y sistema

Los hallazgos de escritorio que viven en archivos de otro paquete se marcaron allí con
**[escritorio]** (2.2, parte de 3.8 y 4.4) para no pisar archivos. Este paquete se queda
con lo que no comparte archivos:

| Ítem | Hallazgo | Archivos probables | Criterio de cierre | Tipo |
|---|---|---|---|---|
| E.1 | CSS muerto | `css/home.css`, `home-console.css`, `home-acceptance.css`, `home-plaques.css`, `home-furniture-continuity.css`, `tests/test_package_layout.py` | **Decisión del owner**: borrar o archivar; si se borran, la suite completa sigue verde y `test_view_http` sigue confirmando que no se importan. | Mecánico tras la decisión |
| E.2 | Deriva de tokens (detector) | DESIGN.md (frontmatter o sidecar) | Las rampas de material U4/U10 (petróleo, latón, tinta cálida, metadata) documentadas como tokens; `impeccable detect` baja de 353 a sólo colores realmente nuevos. No se repinta CSS. | Mecánico |

### Orden sugerido

1. **MW1.4 (4.1) y MW1.3 (3.11)**: son los dos desbordes, mecánicos y con la misma causa
   (grilla con `min-width: auto`). Destraban la barra inferior en Bandeja y Administración.
2. **MW1.3 (3.1–3.5)**: la cáscara. Conviene decidir 3.1, 3.2 y 3.4 juntos.
3. **MW1.2, MW1.3b y el resto de MW1.3** en paralelo.
4. **MW1.5**: repetir `capture.py`, comparar con `baseline-summary.md` y probar en un
   teléfono real lo que la emulación no puede (S5, S8, F5, gestos con inercia, lector).

## Capturas de referencia (`shots/`)

| Archivo | Hallazgos |
|---|---|
| `m390-home.jpg` | I1, S2 |
| `m390-home-shelf.jpg` | S2 (cabecera translúcida sobre el estante) |
| `land-home.jpg`, `land-menu.jpg` | S1, M2 |
| `m390-home-dropdown-typed.jpg`, `d1440-home-dropdown-typed.jpg` | positivo; I6 |
| `m390-home-section.jpg` | I4 |
| `m390-home-random.jpg` | azar (sin hallazgos) |
| `m390-home-empty.jpg` | I3 |
| `m390-home-error.jpg` | I5 |
| `m390-home-loading.jpg` | I7 |
| `m320-home.jpg` | 320 sin desborde (positivo) |
| `d1440-home.jpg`, `d1280-home.jpg` | I2 |
| `m390-collection.jpg` | C1, C5 |
| `m320-collection.jpg` | C2, S6 |
| `m390-collection-grid.jpg` | S2 |
| `m390-collection-filters.jpg` | positivo |
| `m390-collection-search.jpg` | C3 |
| `m390-collection-add.jpg` | C4 |
| `d1440-collection.jpg` | escritorio sin hallazgos de peso |
| `m390-backcover.jpg`, `d1440-backcover.jpg` | F1, F2 |
| `m390-editor.jpg`, `m390-dossier.jpg` | F3, F4 |
| `d1440-editor.jpg` | positivo |
| `m390-club.jpg` | K1, K2 |
| `m390-inbox.jpg` | B1, B2 |
| `m390-inbox-scanner.jpg` | B3 |
| `d1440-inbox.jpg` | B2, B4 |
| `m320-admin.jpg` | M1, S6 |
| `z200-collection.jpg`, `z200-inbox.jpg` | S3, S4, B1 |
| `m390-menu.jpg`, `m390-devices.jpg` | sin hallazgos |
