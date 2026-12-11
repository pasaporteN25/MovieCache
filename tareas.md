# Tareas — Movie Inbox

Panel de filtros de Colección aprobado e implementado el 2026-10-04: ver
[`collection-controls-v1`](docs/briefs/collection-controls-v1.md) y capturas de
[la implementación v2](docs/design/collection-controls-v2/README.md). Conserva VHS,
facetas múltiples e historial; edición en borrador con confirmación explícita.

Tablero en Markdown, versionado en el repo. Columnas = estado (`Backlog` / `En curso` /
`Hecho`). Dentro de `Backlog`, las tareas se agrupan por frente. Cada tarea tiene alcance
de archivo/línea concreto, dependencias explícitas y un nivel de modelo sugerido —
mecánica de un solo archivo sin decisiones → chico; pocos imports cruzados ya resueltos →
medio; requiere criterio, coordina 3+ archivos o toca semántica sutil (matching,
identidad) → grande. Nunca asignar una tarea de "requiere criterio" a un modelo chico.

Al cerrar una tarea: moverla a `Hecho` con fecha y commit, no borrarla. Al abrir un frente
nuevo (Integraciones, Landing, lo que sea), agregar una sección `### Frente: X` nueva acá
mismo — este archivo es el tablero completo, no uno por fase.

---

## Backlog

La cola se ejecuta en el orden de las secciones y tareas, salvo que una dependencia
explicita diga lo contrario. Una tarea bloqueada por una decision externa no detiene la
cola: se documenta aca y se toma la siguiente accionable. Los conteos de errores son una
foto diagnostica, no un criterio estable entre versiones de herramientas.

## Resumen operativo

**Corte vigente, 2026-12-11: la 0.11.0 está a punto de cerrarse; la próxima versión
abierta será la 0.12.0.** Las tandas de revisión del 2026-12-10/11 quedaron integradas
en `feature/turban` (PRs #7–#26; #19 y #21 se cerraron como integrados por merge directo)
y registradas en `Hecho`, en «Tandas de revisión 2026-12-10/11». La aceptación
automatizada de la candidata no encontró bloqueantes funcionales; el único bloqueante
documental se arregló en `bc4e96f`. Para etiquetar la 0.11.0 faltan el commit de cierre
(`0.11.0.dev0` → `0.11.0`), el merge de los PRs #6 y #4 y el tag. Todo lo nuevo que se
abra desde acá va a la 0.12.0: lo anotado para ella está en `Backlog`, en sus frentes,
marcado «para la 0.12.0».

**Corte de lectura anterior, 2026-10-04:** ver
[`docs/release-0.11.0-status.md`](docs/release-0.11.0-status.md) para separar lo que
ya está en `master`, lo implementado en 0.11.0 y lo pendiente. Las notas fechadas
anteriores no reabren releases cerradas. Nuevo frente visual: opciones de controles
de Colección en [`docs/briefs/collection-controls-v1.md`](docs/briefs/collection-controls-v1.md).
Se elige una opción antes de implementar el rediseño.

| Orden | Tarea | Resultado esperado | Dependencia |
| --- | --- | --- | --- |
| — | [U4] | **Cerrada 2026-09-24.** Home integrada como una única consola, gate visual y de regresión en verde | — |
| — | [U7] entrega A | **Integrada 2026-09-26 (`0970482`).** Imágenes en contratapa, estados 0/1/2 y errores | Evidencia `docs/design/u7-first-delivery/` |
| 2 | [U9] | **Mecanismo integrado 2026-12-10 (`a3e1bb1`, PR #14).** Sonido opcional, apagado por defecto | Falta que el owner elija las muestras (0.12.0) |
| Según dependencias | [U7] entrega B | Adquisición, galería y corrección persistente | Contrato y resolver del frente lógico |
| — | [U8] | **Cerrada 2026-09-26 (merge `e179d6b`).** VHS al azar con sorteo compartido y efecto B elegido por el owner | Retomada a pedido del owner el mismo día |
| — | [B1] | **Cerrada 2026-09-11.** Alcance cubierto, medido y con gates en CI | criterio de cierre acordado con el owner |
| 3 | [A2] | **Se mudó a `../movieIndexAndroid`** (2026-09-13) | tablero propio de ese repositorio |
| 4 | [M1] | Descubrimiento de verticales propias | frentes previos estables |
| — | [MW1] | **MW1.1–MW1.5 integradas 2026-12-10/11.** Auditoría y correcciones de web en celular y escritorio | Mobile = app Android híbrida (decisión del owner del 2026-12-10) |
| — | [I1] | **Cerrada 2026-09-07.** Evaluación hecha, construcción postergada | ADR-0006/0007/0008 |

**Corte vigente del frente visual, 2026-09-26:** el owner prioriza planificar U7 y U9;
U8 queda fuera. Orden propuesto: U7 visual con campos actuales → U9; el tramo de
adquisición/galería U7 avanza por sus dependencias de lógica. Desglose, responsables,
criterios y decisiones por comparar en [plan U7/U9](docs/design/u7-u9-plan-2026-09-26.md).
La barra compacta, entrada de contratapa y skeleton están implementados localmente;
los apartados históricos que describen dos ventanas de consola no son el encaje actual.
Este corte prevalece sobre las prioridades visuales antiguas conservadas abajo.

**Aviso entre frentes, 2026-09-11 — del lado lógica.** Este archivo lo escriben los dos
frentes y conviene decir en voz alta quién movió qué, porque durante esta semana se
desincronizó.

- **Lo que movió lógica**: [B1] quedó **cerrada** con el criterio acordado con el owner, y
  se abrió [B2] con los dos pendientes que deja. **[B2.1] es del frente visual**: el corte
  de dos caracteres en `catalog-search.js` es lo único que hoy impide que una consulta de
  una sola letra —`M`, `Z`, `9` son películas— funcione desde la caja de búsqueda; por API
  y por CLI ya funciona desde `57ad234`.
- **Cómo se editó, para que nadie pierda trabajo**: cada commit de lógica se prepara contra
  `HEAD` y toca **sólo sus propias secciones**, y después se vuelve a aplicar sobre el árbol
  de trabajo. Por eso ninguno de esos commits arrastró las líneas sin commitear del otro
  frente, y por eso la fila de [B1] en la tabla se escribió resistente a las dos formas que
  la tabla tiene ahora mismo.
- **Lo que conviene mirar**: al 2026-09-11 este archivo tiene ~118 líneas sin commitear del
  frente visual, entre ellas un párrafo que sigue diciendo que *"[B1] queda en espera por
  ser un frente de lógica"*. Eso ya no es cierto y va a contradecir la fila de la tabla
  cuando se commitee. **La cura no es coordinar mejor: es commitear más seguido.** Mientras
  un frente retiene cambios en un archivo compartido, el otro está escribiendo sobre una
  versión que no ve.


**Reordenamiento del 2026-09-09, por decisión del owner.** Las integraciones externas
([I1]) siguen postergadas; en ese corte [B1] quedaba en espera por ser lógica
(cerró posteriormente, el 2026-09-11). La prioridad
es el nuevo pulido visual de Home [U4], abierto después de la aceptación de [U2-P].

- **Último corte visual:** [U4.4] implementada; [U4.6a] y [U7.5a] verificadas el
  2026-09-13. Restan la regresión histórica [U4.6b] y datos/galería [U7.5b]. [U6.1]
  cerró con B elegida y [U4.3] está integrada (2026-09-13). La Home ya
  integra el encuadre de [U4.2d.1], selección de [U4.2d.2] y consola única de d.3.
  [U4.2a/b] aprobadas; [U4.2c] integrada.
  Sin framework nuevo; bases previas rechazadas.
- **Cerrado recientemente:** [U2-R] cerró su gate técnico el 2026-09-06 y [U2-P]
  recibió aceptación visual el 2026-09-08;
  [U3], [C2], [D1], [W1], [W2], [W3], [U1] y la base técnica [U2] conservan su historia en
  `Hecho`.
- **Lectura:** `Backlog` contiene solo trabajo pendiente; `Hecho` preserva decisiones,
  pruebas y commits sin mezclarlo con la cola.

### Frente: Inicio videoclub (integración material U4)

#### [U4] Integrar Home como una única consola de archivo audiovisual — **cerrada 2026-09-24**

**Abierta y aprobada 2026-09-09.** El mueble, la cartelera y sus controles conservan su
función y contenido, pero deben dejar de verse como capas HTML apoyadas sobre imágenes.
El fondo de ladrillos actual se descarta por completo. La dirección aprobada es una
consola gráfica semiilustrada: formas controladas, metal pintado, serigrafía, sombras
internas y luz contenida, con un campo nocturno abstracto que prolonga el objeto.

- **Alcance:** composición y materialidad de Home en escritorio. Unificar profundidad,
  iluminación, alineaciones y uniones entre controles, imágenes, lomos y carcasa. No se
  presupone que la franja superior sea un único panel; sí que sus partes formen una
  composición armónica.
- **Criterio de cierre:** 1280×720, 1440×900 y 1920×1080 muestran una escena continua,
  sin tarjetas flotantes, costuras laterales, poste ornamental ni vacío negro; controles y
  texto siguen siendo HTML accesible. Móvil recibe sólo smoke de reflow/overflow porque
  la experiencia vertical prioritaria se diseñará más adelante en Kotlin.
- **Fuera de alcance:** lógica de catálogo/datos, nuevas funciones, tipografía global
  y rediseño móvil profundo. Excepción solicitada para [U4.2d.2/d.3]: conectar la
  selección visual común y preservar acciones, navegación y permisos existentes.
- **Brief:** `docs/briefs/home-u4-material-integration-v1.md`.

  - [x] **[U4.1] Explorar tres composiciones visuales.** Crear north stars de escritorio
    sobre contenido realista, variando topología, profundidad y unión de los módulos sin
    cambiar la dirección material. Presentarlas juntas y elegir qué elementos continúan;
    no tocar todavía la Home de producción. **Opción B — Espina de control— elegida el
    2026-09-09. El owner pidió conservar sus ventilaciones y las leyendas laterales.**
  - [x] **[U4.2] Reemplazar escenario y recomponer carcasa.** Base actual aceptada
    visualmente por el owner el 2026-09-12; cierre de esta etapa, no de todo U4.
    Sustituir por completo la
    pared fotográfica; recomponer el encuadre sin costuras ni vacío negro. La continuidad
    unilateral se reemplaza por el frente centrado propuesto en [U4.2d].
    **Reabierta el 2026-09-09:** se rechazó la
    carcasa rasterizada v3 y también la reconstrucción CSS. Tras comparar tres opciones,
    el owner pidió planificar una **videoteca empotrada con fondo/frente continuos**.
    Plan: `docs/design/u4-2-inset-library-plan.md`; arranque autorizado conservando la
    base tecnológica. Nueva base integrada en [U4.2c] y reencuadrada en d.3, aceptada.
    Material [U4.2a] aprobado el 2026-09-10; entrega compuesta CSS + fuentes RGB en
    `docs/design/u4-2a-material-kit-v1/`. Cierre registrado en `Hecho`; no son PNG alpha.
    Encuentro [U4.2b] aprobado; cierre y ajuste de escala registrados en `Hecho`.
    - [x] **[U4.2c] Base Home continua.** Aplicar el kit aprobado a fondo y aberturas;
      verificar márgenes, scroll y continuidad derecha en los tres anchos desktop.
      **Implementada:** `home-inset.css` + `home-material.css`, sin cambios a JS/APIs.
      Seis filas sin scroll interno; ampliación pedida por el owner. Evidencia en
      `docs/design/u4-2c-evidence/`; aceptada en el conjunto actual el 2026-09-12.
    - [x] **[U4.2d] Reencuadre y consola única.** Conjunto aceptado el 2026-09-12.
      Pedido posterior a c; se resuelve
      antes de U4.3 para no pulir dos componentes que luego se consolidarán.
      - [x] **[U4.2d.1] Composición visual.** Comparador entregado el 2026-09-10 en
        `docs/design/u4-2d-1-composition/`: ancho común centrado, dos retornos finos,
        sin consola inferior en Propuesta. QA 1280/1440/1920/2482 y smoke móvil 390;
        revisión independiente sin fixes materiales. Encuadre integrado por d.3;
        aceptación visual conjunta el 2026-09-12. Se conservan VHS y seis filas.
      - **[U4.2d.2] Selección compartida — implementada.** Cierre técnico en `Hecho`;
        no implica consolidación visual ni retiro del panel inferior.
      - **[U4.2d.3] Consolidación — implementada.** Encuadre y consola única reales;
        contenido/acciones trasladados y componente inferior retirado. Cierre técnico
        en `Hecho`; aceptación visual el 2026-09-12. Absorbe la consolidación de U4.5.
  - **[U4.3] Integración implementada.** B aprobada y trasladada a Home;
    cierre técnico y evidencia en `Hecho` (2026-09-13).
  - **[U4.4] Implementada.** Placas ancladas, VHS asentados y luz/desgaste unificados;
    evidencia en `docs/design/u4-4-visual-gate/`, cierre técnico en `Hecho`.
  - **[U4.5] Cerrada por absorción en d.3/U4.3.** Sin panel inferior separado;
    registro en `Hecho` junto con la integración de B.
  - [x] **[U4.6] Gate visual y responsive acotado.** Comparar los tres anchos desktop,
    verificar foco y contraste, y hacer sólo un smoke móvil de reflow y overflow.
    Actualizar/correr las aserciones geométricas de navegador que aún describen U2
    y la carcasa rechazada; U4.2c tiene QA conectado y 20 tests de servicio/packaging.
    - [x] **[U4.6a] Gate visual conectado.** 2026-09-13: 1280/1440/1920, smoke
      390/320, foco separado de selección, contraste de pantalla, 0/1/2 imágenes,
      error, vacío, título largo y origen Club. Evidencia `u4-4-visual-gate/`.
    - [x] **[U4.6b] Regresión histórica de navegador.** **Cerrada** (commits
      `f66beab` "test: migrate the browser suite to the single Home console" y
      `214a753` "test: measure Home's height once drawn, against the accepted U4
      contract"). Los tests de interacción que usaban `.home-shelf-preview`/señal
      eliminada ya se migraron a la consola única; `tests/browser/test_ui_browser.py`
      ahora afirma que esos selectores dan `count() == 0`. Suite completa verificada
      en verde el 2026-09-24 (`scripts\check.ps1`, 1105 pruebas). **Cierra [U4.6] y con
      él todo [U4].**

### Frente: Home — lista del conjunto seleccionado

#### [U5] Revisar la sincronización VHS / lista Winamp

**Abierta 2026-09-12.** El owner confirma cambio automático al seleccionar un VHS.
Revisa el contrato U2-R/U4.2d.2 que reservaba el cambio de lista a activar la categoría;
preserva la independencia de la cartelera Hoy/Ayer. Plan detallado, matrices y gates:
`docs/design/home-evolution-backlog-2026-09-12.md`.

**Corte v0.9.0 actualizado 2026-09-14:** completar el cierre de U4/U5/U6 y el
tramo visual U7.5a ya integrado. U8 pasa a otra release, sin número asignado;
retoques no bloqueantes posteriores al fix. Subdivisión y contrato
propuesto: `docs/design/home-v0-9-0-u5-u8-plan.md`. No se declara implementación.

- [x] **[U5.1] Contrato, foco y alcance del conjunto.** `home.js`/`home_service.py`
  y brief: fuente, consulta, selección vs Tab pasivo, placa y retorno diario; auditar
  muestra editorial vs conjunto completo. Salida: matriz con autoplay/Hoy/Ayer/Club y
  rótulos honestos. Dep.: d.3 aceptada. Modelo grande, diseño y semántica.
  - [x] **[U5.1.1] Auditar alcance y estado existente.** Secciones editoriales de hasta
    seis obras, no conjunto completo; tabla y fuentes ya reutilizables. Evidencia en el plan.
  - [x] **[U5.1.2] Validar matriz y copy.** Contrato documentado: Tab pasivo,
    selección explícita, fuente editorial honesta, retorno diario y recuperación.
    Owner confirma el 2026-09-14 el alcance: mismas obras del estante, actualmente
    hasta seis, no colección completa. Recorridos básicos verificados en la entrega
    conectada; gate extendido U5.4–5 verificado el 2026-09-14. Evidencia: `docs/design/u5-integration-gate.md`.
  - [x] **[U5.1.3] Fixtures del contrato.** Diaria/dos estantes, Club con ID coincidente,
    vacío y 1/6/20/100 filas; base de U5.5, sin ampliar el límite de producción.
- [x] **[U5.2] Coordinar fuente y selección.** `selectHomeShelfEntry()` y resolución
  de estado en `home.js`: VHS cambia lista/consulta; carrusel conserva su estado,
  selección recordada y fallback válido. Dep.: U5.1. Modelo grande.
  Implementada 2026-09-14; memoria por clave/origen y scroll local. Gate U5.5 verificado.
- [x] **[U5.3] Cabecera y retorno explícitos.** Renderer/Home CSS/HTML: nombre y
  alcance del conjunto, retorno a Hoy/Ayer, placa activable visible y listas largas
  sin hacer crecer todo el documento. Dep.: U5.1–2 + encaje U6.1. Modelo medio.
  - [x] **[U5.3.1] Fuente y alcance visibles.** Nombre, cantidad y selección editorial
    dentro de la cabecera existente; títulos largos sin achicar toda la Home.
  - [x] **[U5.3.2] Retorno y placa activable.** Volver a programación y botón de placa
    integrado, semántico, con foco estable; conservar Hoy/Ayer independiente.
  - [x] **[U5.3.3] Densidad y lista larga.** Seis filas completas y scroll local para
    más entradas, sin desplazar la página ni ocultar la selección.
    Implementada 2026-09-14: ventana acotada, encabezado fijo, scroll por fuente y
    recuperación al redimensionar. Evidencia: `docs/design/u5-long-list-gate/`.
  - [x] **[U5.3.4] Evidencia visual conectada.** Tres desktops, reflow/zoom y estados
    largos/vacíos; cerrar con U5.4–5, no sólo con capturas de maqueta.
    - [x] 0/1/6/20/100 obras en 1280/1440/1920; capturas y métricas de geometría.
    - [x] Reflow 390/320 y equivalente 720; Inicio/Fin nativos, encabezado fijo,
      fila enfocada visible y sin scroll de documento causado por selección.
    - [x] Aceptación manual del owner tras procedimiento de zoom real 200%,
      2026-09-14. Tres capturas aprobadas; porcentaje/navegador no visibles en PNG.
      Cierre por aceptación, no medición automatizada: `docs/design/u5-u6-owner-acceptance/`.
- [x] **[U5.4] Teclado y origen.** Home/bootstrap: foco estable fila/lomo/diálogo,
  anuncio único y acciones de Club sin edición personal. Dep.: U5.2–3. Modelo grande.
  Verificada 2026-09-14: foco recuperable tras eliminación, tres accesos de Club
  con retorno nativo, IDs coincidentes sin cruce de origen, Tab pasivo, anuncio
  idempotente y reduced-motion. Sin modificar el mundo visual aprobado.
- [x] **[U5.5] Gate de fuentes.** `tests/js/home-selection.test.mjs` y tests de
  navegador: 0/1/6/20/100 entradas, autoplay, cambios de día, origen y eliminación;
  migrar las aserciones del gesto anterior. Dep.: U5.4. Modelo grande para revisión.
  Verificado 2026-09-14: 15 pruebas Chromium, 26 JS y 17 Python; respuestas de día
  obsoletas ignoradas, error/reintento y cambios de fuente conservan contexto/foco.
  Evidencia reproducible: `docs/design/u5-integration-gate.md`. No sustituye zoom
  real 200% de U5.3.4, suite histórica completa U4.6b ni CI/gate de release.

### Frente: Home — segunda cartelera de consulta

#### [U6] Cartelera derecha simétrica

**Abierta 2026-09-12.** Derecha muestra la obra consultada desde fila/VHS/azar;
izquierda conserva Hoy/Ayer. Una consola única. La simetría y reducción de ancho de
la lista quedan fijadas por la opción B elegida. Plan: `home-evolution-backlog-2026-09-12.md`.

- **[U6.1] Cerrada: opción B elegida.** Comparador y capturas preservados;
  decisión registrada en `Hecho` el 2026-09-13.
- [x] **[U6.2] Portada ligada a consulta.** `home.js`/brief: obra y origen compartidos,
  sin segundo autoplay, estados vacío/ausente/rota y placa de consulta. Salida: contrato
  que nunca conserva portada ajena. Dep.: U6.1. Modelo grande.
- [x] **[U6.3] Encaje y assets integrados.** `home-inset.css`, `home-material.css`,
  HTML/renderer y marco existente: misma profundidad, portadas completas, centro
  legible y consola única. Rehacer asset sólo si se deforma. Dep.: opción U6.1 elegida,
  U6.2/U5.3; coordinar U4.3. Modelo grande, visual.
- [x] **[U6.4] Acción y carga de derecha.** Home/bootstrap/card: ficha de misma obra,
  origen Club, prioridad visible y rechazo de respuestas de consulta anterior.
  Dep.: U6.2–3. Modelo medio.
  **Base U6.2–4 implementada con U4.3 (2026-09-13):** portada derivada de consulta,
  acción personal/Club, carga y fallback propios, retícula B. No rehacer esa base;
  compatibilidad U5 verificada en U5.4–5; cierre consolidado con aceptación U6.5.
- [x] **[U6.5] Gate espacial.** Capturas reales, roles iguales/distintos, errores,
  vacío, largo, zoom 200% y seis filas completas en desktop; documentar adaptación
  al faltar ancho. Dep.: U6.4. Modelo grande para revisión visual.
  Cerrado 2026-09-14 por aceptación manual del owner y evidencia previa U4/U5.
  Capturas y límites de verificación: `docs/design/u5-u6-owner-acceptance/`.

### Frente: Home — imágenes de cada obra

#### [U7] Imágenes de la obra en la ficha actual

**Abierta 2026-09-12.** Investigar adquisición/cobertura además de presentación.
Los escalares y el cache existentes no descubren URLs vacías ni almacenan una galería
de dos panorámicas. Plan y fuentes primarias: `home-evolution-backlog-2026-09-12.md`.

**Replanificada 2026-09-26:** se propone usar los espacios de la contratapa VHS,
sin restaurar imágenes en la barra de consulta compacta. El renderer actual sólo
dibuja placeholders. **Entrega A visual:** U7.0 + U7.1b + U7.5c, usando los escalares
existentes. **Entrega B mixta:** U7.2–4 + U7.5b + U7.6. U9 no espera a B.
Plan ejecutable: `docs/design/u7-u9-plan-2026-09-26.md`; conserva la historia de U7.5a.

- [x] **[U7.0] Ajustar destino y composición.** `back-cover.js`/`core-detail.css`:
  comparar 0/1/2 imágenes en las cinco plantillas actuales, con muestra descartable.
  Decidir una ventana amplia vs dos antes de integrar. Medio, visual; sin dependencia
  de una API nueva. Entrega: composición registrada y estados definidos.
- [ ] **[U7.1] Diagnóstico de cobertura por causa.** `image_warmer.py`, payload
  editorial y diagnóstico de conteos: vacío/roto/cache frío/identidad, tipo y origen.
  Sin descarga masiva. Dep.: ninguna de implementación; muestra descartable.
  Modelo grande, investigación; traspaso de datos.
  - [x] **[U7.1a] Herramienta y prueba sintética existentes.** Entregadas por lógica;
    ver `docs/analisis/u7-1-cobertura-de-imagenes-2026-09-12.md`. No reconstruir.
  - [x] **[U7.1b] Matriz actual para presentación.** URLs vacías/rechazadas/rotas,
    cache frío y variantes repetidas; fixtures descartables. Medio, visual.
  - [x] **[U7.1c] Corrida real agregada.** Lógica, con autorización específica del
    catálogo/entorno al tomarla; no es prerrequisito para U7 A ni para U9.
- [x] **[U7.2] Fuentes y selección de imagen.** `external/tmdb.py`, metadata y
  autoridad: IDs confirmados, imágenes distintas, procedencia/atribución y cobertura
  por cine/series/anime. Sin matching por título parecido. Dep.: U7.1 + elección de
  contenido de las dos ventanas. Modelo grande, lógica/investigación.
- [x] **[U7.3] Contrato de assets portable.** `catalog.schema.json`, schema,
  repositorios JSON/SQLite, serializers/API: lista acotada con rol/origen y selección
  manual, compatibilidad con escalares y export/import. Dep.: U7.2. Modelo grande,
  principalmente lógica; visual entrega consumo/estados.
  **Decisión de imágenes 2026-09-12:** dos distintas como preferencia; panorámica
  + portada permitidas, incluso con portada a la derecha. Repetición de la única
  disponible permitida como fallback visual, sin duplicar el asset almacenado.
- [x] **[U7.4] Adquisición y cache acotados.** Resolver/proxy/warmer: identidad,
  dedupe de misma imagen en tamaños distintos, prioridad de consulta, backoff,
  cache y corrección manual preservada. Dep.: U7.3. Modelo grande, lógica.
  **U7.1c–U7.4 lógica, 2026-09-26/27:** cobertura real sin ninguna obra con TMDb;
  opción A (sin galería guardada) y cruce de ids IMDb/Wikidata → TMDb aprobados por
  el owner. Implementado: candidatas en vivo, fill-only con procedencia, lote
  `movie-inbox images fill --limit N`. Contrato, casos y prueba del owner en
  `docs/analisis/u7b-contrato-imagenes-2026-09-26.md`. Sigue U7.5b (visual).
- [ ] **[U7.5] Ventanas y corrección visual.** Separación aprobada por el owner
  el 2026-09-13: cierre visual ahora, integración de datos explícitamente pendiente.
  `homeSelectionPreview()`/Home CSS y
  ficha: 0/1/2 imágenes, carga/error, medida reservada, procedencia y corrección sin
  inutilizar Ver más. Comparar una ventana amplia vs segundo fallback cuando sólo
  hay una. Dep.: U7.2–4 + encaje U6.3. Modelo grande, visual.
  **Corte visual integrado 2026-09-13:** 0/1/2 imágenes desde campos actuales,
  una ventana amplia si sólo hay una, carga/error reales y reserva estable.
  Ver más funciona aunque fallen las imágenes. Pendientes procedencia/corrección
  persistida y consumo del contrato de assets U7.2–4. Evidencia: `u4-3-b-integration/`.
  - [x] **[U7.5a] Presentación y recuperación actuales.** 0/1/2 imágenes,
    carga/error independientes, «Revisar imágenes en ficha», dossier personal y
    ficha Club correcta, retorno de foco. Guardado de panorámica comprobado con
    catálogo descartable. No promete editar portada ni atribución no registrada.
    Evidencia: `u4-4-visual-gate/`.
  - [ ] **[U7.5b] Integrar galería y corrección completa.** Tras U7.2–4: consumir
    roles/procedencia/licencia reales, editar portada y segunda imagen, respetar
    bloqueo manual, deduplicar tamaños y verificar persistencia/export/import.
    Reutilizar ventanas y acceso existentes; no reconstruir la consola. Incluir
    permisos de Club, rechazo de respuestas viejas y error recuperable.
    - [ ] **[U7.5b.1] Consumo del contrato y atribución.** Adaptar el resolver de A,
      compatibilidad antigua/nueva; dep. U7.3–4. Medio, visual.
    - [ ] **[U7.5b.2] Corrección persistente.** Selección de imágenes desde la ficha
      editable, bloqueo manual, permisos y feedback; dep. b.1. Grande, visual + lógica.
  - [x] **[U7.5c] Contratapa con imágenes actuales — primera entrega.** Independiente
    de U7.2–4; reemplaza el encaje de consola de U7.5 para este corte.
    - [x] **[U7.5c.1] Resolver 0/1/2 imágenes.** `page_image`/`backdrop_image`, rol
      honesto y orden estable; reusar proxy. Dep. U7.0/U7.1b. Medio, visual.
    - [x] **[U7.5c.2] Render y estados.** `back-cover.js`/`core-detail.css`: carga,
      ausencia/error local, dimensiones, alt y pie correcto. Dep. c.1. Grande, visual.
    - [x] **[U7.5c.3] Gate de primera entrega.** Cinco plantillas, móvil/escritorio,
      cambios rápidos, permisos y foco; sin imagen anterior ni bloquear apertura.
      Dep. c.2. Medio, visual. Cierra A, no toda U7.
    **2026-09-26:** implementada localmente, sin commit. 45 pruebas de navegador,
    31 JS y controles de empaquetado/cobertura aprobados. Comparación y cierre técnico
    en `docs/design/u7-first-delivery/README.md`. U7 B sigue pendiente; próximo frente U9.
- [ ] **[U7.6] Gate de cobertura e identidad.** Tests del resolver/intercambio y QA
  visual: remake/homónimo/idioma/origen, offline y manual bloqueado; conteos antes/
  después por causa, sin promesa de 100%. Dep.: U7.5. Modelo grande.

### Frente: Home — VHS al azar

#### [U8] Sorteo visible al final de la biblioteca

**2026-09-26:** el owner deja U8 fuera del corte U7/U9. Es un frente mixto:
selección/sorteo/sincronización son lógica; lomo y revelación son visuales.
Se conserva el plan, sin comenzar su implementación.

**Abierta 2026-09-12.** Categoría especial con un lomo que reemplaza su título mediante
animación y consulta el resultado. Botón existente y lomo comparten sorteo. Apagado y
«?» tenue sólo para resultado no disponible; título/foco siempre legibles.
Plan: `home-evolution-backlog-2026-09-12.md`.

**Fuera de v0.9.0 por decisión del owner (2026-09-14):** posponer U8 completa
a otra release, sin número asignado. Conservar el botón Al azar existente;
no implementar aún lomo nuevo, sorteo conectado ni animación. Se conserva el plan
`home-v0-9-0-u5-u8-plan.md` como referencia histórica y diseño futuro.
Owner confirma 2026-09-13: revelar resultado y actualizar consola/derecha; no abrir
ficha automáticamente. «Ver más» la abre. La animación A/B aún debe compararse.

**Retomada en 0.10.0 por pedido del owner (2026-09-26).** Rama `feat/u8-random-vhs`,
sin mezclar con U7/U9 del otro frente. Alcance en Inicio: todo el catálogo personal,
según «Solo disponibles»; nunca sólo el estante ni Club. El resultado alimenta lomo,
consola, cartel derecho y «Ver más»; la lista conserva su fuente y no inventa fila.
Botón «Al azar» del encabezado: en Inicio sortea en el lomo (revela la bahía, sin
ficha); fuera de Inicio sigue abriendo una ficha. Owner 2026-09-26: aprueba la
lámina de estados y elige el efecto B (tira de títulos); A se retiró.

- [x] **[U8.1] Alcance y recorrido del comando.** `randomCandidates()`/detail/Home:
  auditar todo catálogo vs página cargada, filtros, disponibilidad y cero candidatos;
  definir resultado en consulta vs apertura final de ficha. Home no debe sortear sólo
  el estante accidentalmente. Dep.: U5.1 y respuesta del owner. Modelo grande.
- [x] **[U8.2] Lomo terminal y estados.** Fixture/asset VHS/Home CSS: inicial,
  ocupado, disponible, no disponible y vacío; comparación de «?» como decoración,
  rótulo semántico y contraste. Dep.: U8.1 + U4.4/encaje U6.1. Modelo grande, visual.
  - [x] **[U8.2.1] Encaje terminal.** Placa AL AZAR y un lomo, fuera del conteo de
    secciones editoriales, mismo material/tamaño que los VHS existentes.
  - [x] **[U8.2.2] Estados y copy.** Inicial/ocupado/disponible/no disponible/vacío,
    error y resultado fuera de alcance; «?» decorativo, título y foco legibles.
  - [x] **[U8.2.3] Objeto integrado.** Foco/navegación reales, no colección ficticia;
    enlazar resultado de U8.3 sin duplicar lógica ni consola.
- [x] **[U8.3] Resultado único y alcance común.** Servicio JS de sorteo y, si hace
  falta, Python/API: un ID para todas las superficies, no repetición inmediata con
  varios candidatos, cambio de preferencia y resultado fuera de alcance. Dep.: U8.1;
  no nueva API si catálogo completo ya está disponible. Modelo grande, lógica.
- [x] **[U8.4] Comparar y construir revelación.** Animación de etiqueta rebobinada
  o tira breve; elegir con muestras, reduced motion directo, coalescing y anuncio sólo
  del resultado. Dep.: U8.2–3. Modelo grande, visual/interacción.
  - [x] **[U8.4.1] Comparación A/B.** Ambas construidas sobre la etiqueta real y
    grabadas; el owner eligió B el 2026-09-26. Rebobinado recomendado frente a tira breve;
    muestras para elegir antes de cerrar la dirección del efecto.
  - [x] **[U8.4.2] Efecto elegido.** Sólo etiqueta, resultado elegido de antemano,
    sin relayout del rail ni títulos anunciados durante la transición.
  - [x] **[U8.4.3] Movimiento/foco/concurrencia.** Reduced motion directo, clics
    coalescidos, control estable y un anuncio final; sin sonido U9.
  - [x] **[U8.4.4] Gate conectado.** Duración/performance y estados finales con
    U8.5–6; ninguna obra distinta entre lomo, consola, derecha y ficha.
- [x] **[U8.5] Integración del botón, lomo y consulta.** Home/bootstrap/detail:
  llegar al módulo sin perder foco, derecha/consola con mismo resultado, lista según
  contrato y comando usable fuera de Home. Dep.: U5/U6 + U8.3–4. Modelo grande.
- [x] **[U8.6] Gate del sorteo.** 0/1/muchos, switch/todo/no disponible, rápido,
  teclado, obra removida, offline/autoplay/reduced motion; sin cambios personales.
  Dep.: U8.5. Modelo grande.


### Frente: Busqueda, comparacion y composicion de fuentes

#### [B2] Los dos pendientes que deja [B1]

Abierta el 2026-09-11 al cerrar [B1], para que lo que quedó afuera tenga número y dueño en
vez de vivir dentro de una épica cerrada. Ninguno de los dos bloquea nada.

- **[B2.1]** se cerró el 2026-12-10 (`bc8ec2b`, PR #8): ver `Hecho`, «Tandas de revisión
  2026-12-10/11».
- [x] **[B2.2] La consulta por fuente de Wikipedia, medida.** 2026-09-20. Con
  `ExternalSourceService` en el medio y sólo el adaptador de Wikipedia, una consulta cada
  12 s: ocho obras cuyo original no está en español y una en español, más un control con el
  título en inglés o español de cada una. Un intento que devuelve 429 se marca inválido y se
  repite tras el cooldown; nunca cuenta como fallo de búsqueda (el defecto de la medición del
  2026-09-11). **La hipótesis —"ya está resuelto por [Q3]"— se refuta a medias.** Primera
  consulta **5 de 8**, respuesta final **7 de 8**, control **9 de 9**. El alias de Wikidata
  rescata a `Addio zio Tom` y a `Le fabuleux destin d'Amélie Poulain`, a 9–10 pedidos cada
  uno. La que queda, `Sen to Chihiro no kamikakushi`, no era cobertura sino un descarte:
  ver [B2.3].
  - **Una corrección a mi propia primera lectura.** El guion marcó como fallos a `Der
    Untergang` y a `Cidade de Deus` por palabras clave mal elegidas: el artículo de
    es.wikipedia se llama literalmente "Der Untergang", y "Ciudad de Dios" es la película (el
    barrio, "Cidade de Deus, Rio de Janeiro", sale primero). Se verificó contra la API. Con
    eso la cuenta es la de arriba.
  - **El 429 no era culpa del guion.** A una búsqueda cada 12 s, **8 de 26 intentos** tuvieron
    al menos un 429, y el `Retry-After` leído llegó a 36 s. Vienen de Wikipedia **y** de
    Wikidata: una búsqueda por alias son 9–10 pedidos en un par de segundos, y la siguiente sale
    limitada entera, con los cuatro pedidos.
  - **Un 429 parcial se cuenta como éxito.** Si sólo se limita uno de los dos idiomas, o el
    puente de alias, la respuesta llega al registry como buena: no abre cooldown y se cachea 15
    minutos. Se vio con el control de `Amélie` (429, 200, 429) y su reintento salió de la caché
    con 0 pedidos.
  - **A/B, una corrida por lado.** Mismas consultas originales y mismo ritmo, con un
    `User-Agent` que identifica el proyecto en lugar de `MovieInbox/0.2 (+local personal
    catalog)`: **0 de 9** intentos limitados, contra 5 de 14. Una corrida por lado indica pero
    no prueba; por eso [B2.4] es una decisión del owner y no un cambio.
- [x] **[B2.3] Una redirección de Wikipedia es un nombre del artículo.** 2026-09-20. Sale de
  [B2.2]: en.wikipedia redirige "Sen to Chihiro no kamikakushi" a "Spirited Away", el adaptador
  lo encontraba, la fila puntuaba 16.6 contra el piso de 28.0 y el registry la descartaba; y el
  reintento por alias buscaba el título japonés y el español en la Wikipedia en inglés, donde
  no son títulos de artículo. **El arreglo:** la resolución por título exacto lee el
  `redirects` de la respuesta y el título pedido pasa a `alternative_titles` del artículo al
  que Wikipedia lo redirige (`external/wikipedia.py::_with_redirect_titles`); sólo en esa vía,
  así que lo que llega por el buscador se puntúa igual que antes. Sube la fila de 16.6 a 100.
  **Antes y después, en el laboratorio:** el caso nuevo
  `external-wikipedia-redirect-carries-the-query` (HTTP real recortado) falla sin el arreglo
  con `discarded_by_threshold: score=16.6` —6 de 7 casos, Recall@5 0,875, gate en rojo— y
  pasa con él, 7 de 7 y Recall@5 1,0, con 4 pedidos en vez de 8 a 10. Dos pruebas de punta a
  punta (adaptador más registry, sin red) también fallan si se revierte. **A revisar:**
  `alternative_titles` también lo lee `title_match_keys_for_item` y por lo tanto
  `decide_match`; el título que se agrega es exactamente el que la persona pidió y Wikipedia
  declara nombre del artículo, la misma superficie que el alias confirmado por Wikidata de
  [Q3]. El gate de auto-match sigue en precisión 1.000 y cero falsos positivos. **Modelo
  sugerido**: Medio.
- [x] **[B2.4] Identificarse ante Wikimedia y no esconder el 429 parcial.** *Decidido por el
  owner el 2026-09-20: entra en la 0.9.0, con un `User-Agent` que trae el nombre, la versión
  y la URL del repositorio, más un contacto opcional que pone quien corre cada instancia, y
  sólo para los hosts de Wikimedia.* El `User-Agent` de `fetch_text` era `MovieInbox/0.2
  (+local personal catalog)`, sin forma de contacto, y Wikimedia pide uno descriptivo; el A/B
  de [B2.2] sugería que eso es lo que costaba el 429.
  - [x] **[B2.4a] El `User-Agent`.** 2026-09-20. `external/common.py::user_agent_for` devuelve
    `MovieInbox/<versión> (+<repo>[; <contacto>])` para `wikipedia.org`, `wikidata.org` y
    `wikimedia.org` (con la comparación sobre las etiquetas del host, no sobre el texto:
    `notwikipedia.org` y `wikipedia.org.evil.example` no cuentan) y deja el de siempre a
    todo lo demás. Lo usan `fetch_text` y el proxy de portadas (`upload.wikimedia.org`). El
    contacto es de quien opera cada instancia —cada instalación es un cliente distinto para
    Wikimedia— y llega por `--operator-contact` o `MOVIE_INBOX_OPERATOR_CONTACT` (en Docker,
    `.env`); se rechaza en vez de limpiarse si no es ASCII imprimible sin paréntesis, porque
    va en una cabecera. **Modelo sugerido**: Chico.
  - [x] **[B2.4b] Un 429 parcial cuenta.** 2026-09-20. `fetch_text` deja constancia de cada
    429 por host (`external/common.py::note_rate_limit`) y el registry, al terminar de
    consultar una fuente que declara sus hosts (`rate_limit_hosts`; hoy sólo Wikipedia:
    `wikipedia.org` y `wikidata.org`), abre el cooldown con el `Retry-After` más largo, deja
    su salud en `cooldown` / `rate_limited`, **conserva las filas que sí encontró** y no
    cachea la respuesta. Es lo que mostró la medición de [B2.2]: un 429 sólo en el puente de
    alias, o en un idioma, pasaba por éxito y la búsqueda siguiente chocaba contra el mismo
    límite. Efecto visible: mientras dura el cooldown (hasta 36 s en lo medido) no se
    consulta a Wikipedia, en lugar de pedir y recibir 429 uno por uno. **Modelo sugerido**:
    Medio.
- **Modelo sugerido**: Chico. Son dos puntas acotadas, no un frente.

### Frente: Fuentes externas y especializacion de anime

- [ ] **Dos verificaciones en vivo que esperan un entorno**, colas de frentes cerrados.
  Ninguna bloquea nada; se anotan para que no dependan de la memoria de nadie.
  - **Overlay de Docker de TMDb** (cola de [F5.4]): el smoke de
    `compose.tmdb.example.yaml` nunca corrió porque la máquina de trabajo no tiene Docker;
    re-medido el 2026-09-11, sigue sin tenerlo. Espera un host con Compose.
  - **Puntajes de TMDb contra la API real** (cola de [F6.2]): es lo único de [F6.2] que no
    se verificó en vivo, porque el archivo del token no estaba en la máquina. Queda como
    `tests/test_external_tmdb_live_smoke.py`, que se salta solo sin token.

### Frente: Inicio videoclub (exploraciones posteriores)

[U2-R] quedó cerrada y se preserva en `Hecho`. Las dos exploraciones siguientes no
bloquean U3 ni reabren la recuperación aceptada.

  - [ ] **[U2-X.1] Prototipar transición vertical de cartelera.** Experimento posterior,
    no bloqueante para U2-R: conservar poster saliente/entrante como una tira que avanza
    verticalmente detrás del marco, medir fluidez con imágenes reales y definir fallback
    directo para reduced motion antes de decidir si se incorpora.
  - [ ] **[U2-X.2] Evaluar señal temporal basada en medios reales.** Después de U2-R,
    investigar si archivos locales autorizados o una fuente con licencia permiten
    derivar waveform/espectro y marcas temporales reales. No bloquear la preview ni
    representar datos inventados como análisis de la película.

### Frente: Clientes, integraciones y nuevos medios

#### [A2] Cliente Android autónomo — **se mudó a su propio repositorio el 2026-09-13**

El cliente vive en `../movieIndexAndroid`, con su propio tablero (`tareas.md`), hoja de
ruta y README. Así lo había decidido el owner el 2026-08-17 (`prompt-movie-inbox.md`,
"Pregunta de mobile vs. Fase 5"): toolchain, CI y ciclo de versiones distintos para dos
cosas que sólo se hablan por HTTP. El 2026-09-13 el proyecto se creó primero, por error,
dentro de este repo, en `android/`; se sacó antes de publicarlo. Se mudaron con él la
épica [A2] con sus subtareas, los briefs v1 a v3, la guía de entorno y el plan inicial.

Los números [A2.x] siguen valiendo allá, y la serie A continúa en ese repositorio ([A3],
[A4]). Acá queda lo que el cliente consume, ya construido —la API `/api/v1/`, el
apareamiento, los borradores de dispositivo y las charadas; sus commits están listados en
el tablero del cliente—, y lo que el cliente le pide a este repo, que sigue abajo.

#### [X11] Un id durable por fuente, en lugar de su posición — **hecha el 2026-10-01** *(decidida el 2026-09-20; requisito para publicar el cliente Android)*

- [x] **Hecho el 2026-10-01**, en `release/0.11.0`. Por decisión del owner de ese día, el id
  vive en `instance.db` y no en el almacén de cada catálogo: columna `source_uid` en
  `catalog_sources` y `archived_catalog_sources` (esquema de instancia v24). La migración da
  un id a cada fuente existente; las altas lo crean en la misma transacción, y archivar o
  restaurar un miembro lo conserva. El id del teléfono es
  `HMAC(cuenta, source_uid, id de la obra)` (`web/device_ids.py`,
  `_device_catalog_entries`). `SessionCatalog` rechaza con 503 una cuenta con una fuente
  sin id o con dos fuentes que compartan uno. Los catálogos JSON y SQLite no cambian de
  formato. Los registros de `device_removals` se dejan caducar. Motivo y costo, en la
  sección 6 del diseño de [X5]. Pruebas: `SourceListChangesTests` (reordenar, quitar,
  agregar y mover fuentes no cambia ningún id ajeno), `SessionCatalogSourceUidTests` y
  `SourceUidMigrationTests` en `tests/test_device_sync_identity.py`. Falta del lado del
  cliente: que el tablero de `movieIndexAndroid` lo registre en M2. Ese repo no se tocó
  desde acá.

Surge de evaluar la idea del owner en [X5]. El id que ve el teléfono incluye la posición de la
fuente, así que quitar o reordenar una fuente cambia todos los ids (caso 17 de la matriz de
[A5.1]). Un id **por fuente**, guardado en su propio almacén, lo arregla de raíz sin tocar
las obras. Detalle y comparación con la alternativa por obra en el diseño de [X5], sección 6.

- **Decisión del owner, 2026-09-20:** un id por fuente, no un uid nuevo por obra (el `id` de
  cada obra ya es durable). **No entra en la 0.9.0 y por ahora no se empieza.** Es un
  **requisito para publicar el cliente Android**: su v0.1.0, que se publica al cerrar M2
  (`docs/roadmap.md` de `movieIndexAndroid`), tiene que salir con esto hecho, porque desde
  ese momento cambiar la derivación obliga a re-descargar la réplica y deja huérfanos los
  cambios pendientes. El tablero del cliente tiene que citarlo en M2; ese repositorio no se
  tocó desde acá.
- **Alcance**: un identificador por fuente en el almacén de cada catálogo (esquema portable
  v11 y SQLite v7), con su migración, y la derivación del id del teléfono sobre él.
- **Criterio de cierre**: agregar, quitar o reordenar fuentes no cambia ningún id de teléfono.
- **Al hacerlo, tener en cuenta:** los registros de bajas de [X5] (`device_removals`) guardan
  el id **derivado**, no el interno, así que la migración los tiene que recalcular o dejar que
  caduquen; y la primera derivación nueva cambia todos los ids una vez, así que conviene
  hacerla mientras no haya réplicas que conserven cambios pendientes. **Modelo sugerido**:
  Grande.

#### [X12] Identidad de obras, Curaduría repensada y ficha más limpia — *abierta el 2026-10-01*

El owner encontró dos «Kingdom of Heaven», una enlazada a Wikipedia en inglés y otra en
español, que Curaduría nunca marcó. La causa era que había cinco reglas de identidad
distintas, y la de Curaduría comparaba URLs literales y título+año, sin mirar Wikidata,
TMDb ni MAL. El plan completo (fases A a E) está aprobado y se ejecuta por fases, con un
commit por fase.

- [x] **A. Una sola regla de identidad** (2026-10-01). Nuevo `domain/work_identity.py`:
  `work_profile` y `compare_profiles` dan un veredicto `same`, `possible`, `conflict` o
  `none`, con evidencia en castellano. Lo usan `decide_match`, Curaduría
  (`annotate_duplicate_items`), `catalog_membership`, los candidatos al agregar y la
  identidad de bibliotecas. Los ids de IMDb y FilmAffinity se comparan por id y no por
  URL. Wikipedia se compara por idioma y artículo. Título sin año: «posible» sólo con
  corroboración (dirección, duración ±3 min o el mismo archivo) y sin ids que se
  contradigan. Se quitan los desambiguadores de Wikipedia del título. Gate de búsqueda:
  32/32, precisión de auto-match 1.000. Diagnóstico multilingüe: PASS.
- [x] **B. Completar identidades** (2026-10-01).
  - `application/identity_resolution_service.py`: lotes de 50 artículos por idioma, más
    el año desde Wikidata (P577). Sólo escribe campos vacíos y no bloqueados.
  - Un artículo sin id se recuerda un mes en `identity_resolution_misses` (esquema de
    instancia v25).
  - Un corte de red nunca se registra como «sin id».
  - Corre en segundo plano cada 300 s (`--identity-resolution-interval-seconds`). En
    los tests está apagado, porque `ViewerConfig` arranca con 0.
  - Botón «Completar identidades (N)» en Curaduría, que sólo toca el catálogo propio.
  - `movie-inbox identity resolve`, que imprime sólo conteos.
- [x] **C1. Que se entienda por qué** (2026-10-01). Cada caso dice «Misma obra» o
  «Posible duplicado», y por qué: «Confirmada por un identificador externo» o «Mismo
  título y mismo año». Los confirmados por id van primero. «Resolver duplicados claros»
  ya no une casos «posibles» (invariante 3); test incluido.
- [x] **C2. Foco después de unir** (2026-10-01). La selección no se borra: si el caso
  seleccionado sale de la cola, toma su lugar el que queda en esa posición (el
  siguiente). Si el foco estaba en la cola o en el caso, vuelve al seleccionado, y se
  conserva el scroll. Verificado con Playwright.
- [x] **C. Curaduría, lo que faltaba** (2026-12-10, PR #16, merge `a285e34`; detalle en
  `Hecho`, «Tandas de revisión 2026-12-10/11»):
  - C3, búsqueda de referencia dentro del caso (`cf210c3`);
  - C6, anime directo a Jikan (`0919ffd`);
  - C5, relacionar obras distintas como partes, temporadas o cortes (`7baf316`; sube el
    JSON portable a v11 y el catálogo SQLite a v7, aceptado por el owner);
  - C5-bis, unir CD1/CD2 de una misma obra como sus partes (`6fb69d7`, sin cambio de
    esquema);
  - C4-A, «unir conservando las copias», sólo presentación (`c5ff334`).
- [ ] **[X12 C4-B] Idioma o edición por copia — para la 0.12.0.** Decisión del owner del
  2026-12-10: la opción B de C4 va con la próxima subida de esquema. Cada copia de una obra
  guarda su idioma o edición (`local_files[].label` o `languages`, a decidir al diseñar la
  subida). **Cierre:** el esquema portable y el SQLite suben de versión con migración
  probada en las dos direcciones que corresponda; unir copias conserva el idioma/edición de
  cada archivo; la ficha y Curaduría lo muestran; el idioma nunca decide identidad
  (invariante 3), con prueba; CHANGELOG con la nota de backup antes de actualizar.
  **Modelo sugerido:** Grande.
- [x] **D. Unir desde la búsqueda** (2026-10-02 / 2026-10-06). En los resultados de
  búsqueda, cada ficha guardada tiene «Seleccionar para unir». Una barra «Comparar y unir
  N» abre el comparador de grupo, y un aviso muestra las fichas visibles que ya son o
  parecen la misma obra («Compararlas»). Verificado con Playwright en 1400 y 390 px. Queda
  afuera la selección en la grilla de cajas: el flujo real (buscar el título y ver las dos
  fichas) pasa por la búsqueda.
- [x] **E. Ficha** (2026-10-06).
  - E1: una sola cabecera (título limpio, «Año · Película», «← Contratapa», «Cerrar»).
  - E2: anterior/siguiente sólo en la contratapa, con chevrons SVG discretos a 16 px de la
    caja y ←/→.
  - E3: calendario propio en español (`core/personal-controls.js`).
  - E4: 10 estrellas (`radiogroup`).
  - Mismos campos guardados. Lectura con estrellas chicas. Pruebas en
    `tests/browser/test_vhs_editor.py`. Pasado por Impeccable: sólo avisos de color
    heredados del archivo.

#### [X8] La ficha web no debe deshacer lo que subió un teléfono

Encontrado en la matriz de sincronización del cliente ([A5.1], caso 14). `/api/personal`
(`update_personal`) manda juntos `watched_at`, `rating` y `review` con los valores que tenía
el formulario al abrirse. Si un teléfono sube un puntaje mientras esa ficha sigue abierta,
guardar la review la vuelve al valor viejo, sin aviso — y pasa igual entre dos pestañas del
navegador. [X2] no alcanza para esto: protege el `PATCH` del teléfono, no la escritura de la
web.

- **Alcance**: que la ficha mande sólo los campos que la persona tocó, o que lleve la misma
  precondición que [X2]. Es trabajo compartido con el frente visual, que tiene que dejar de
  mandar el formulario entero de una.
- **Criterio de cierre**: guardar un campo desde la ficha no pisa un cambio que llegó por otro
  lado después de que la ficha se abrió.
- **Depende de**: [X2], si se elige compartir el mecanismo de precondición. **Modelo
  sugerido**: Medio; con el frente visual.
- **Subdividida el 2026-09-19** en tres pasos. Los dos primeros son del frente lógico y dejan
  el servidor listo; el tercero es el que de verdad cierra la tarea, y es de la ficha. **No se
  cierra hasta que la ficha deje de mandar el formulario entero**: el servidor solo no alcanza,
  porque el criterio de cierre habla de lo que pasa al guardar desde la ficha.
  - [x] **[X8.1] Guardado parcial y precondición compartida.** 2026-09-19.
    `CatalogService.update_personal_fields` guarda sólo los campos que recibe y marca sólo esos;
    acepta el mismo `base` que el `PATCH` de [X2]. La precondición (`_stale_personal_fields`) se
    comparte entre los dos, y ahora **da forma a los dos lados** antes de comparar: un `base`
    leído de una fila web (`0`, `""`) y uno leído de la API de dispositivo (`null`) significan lo
    mismo, y ninguno da conflicto en un campo que nadie tocó. Cambia también el `PATCH` de [X2]:
    un `base` con `0` para un puntaje sin poner ya no da un 409 falso. Conserva la tolerancia
    del formulario (fecha vacía la borra, puntaje acotado, sin tope de largo en la review),
    para que el navegador no vea rechazos nuevos. `update_personal` pasa a delegar en él.
  - [x] **[X8.2] `/api/personal` acepta sólo los campos enviados y un `base`.** 2026-09-19. Un campo ausente
    no se toca (hoy ausente = vacío = borra); un `base` viejo responde
    `409 {"ok": false, "reason": "personal_conflict"}` sin escribir. La ficha actual, que manda
    los tres campos, se comporta igual que antes. **Modelo sugerido**: Chico.
  - [x] **[X8.3] Traspaso a la ficha y changelog.** 2026-09-19. Lo que tiene que hacer la
    ficha queda escrito en `Traspasos`, con las reglas que no se pueden romper; el cambio de
    `/api/personal` tiene su entrada en el changelog.
  - [x] **[X8.4] La ficha manda sólo lo que la persona tocó, con un `base`.** Del frente
    visual: `persistPersonalForm` en `js/core/detail.js`. **Cierra X8** con guardado
    parcial y reconciliación explícita. Validación completada 2026-09-20; ver Ficha
    en `Hecho`. Cambios locales sin commit. **Modelo sugerido**: Medio.

#### [M1] Definir verticales de juegos y musica
- **Alcance**: investigar modelos, fuentes, disponibilidad y UX separados; no agregar
  valores a `kind` ni reciclar campos audiovisuales antes de la decision.
- **Criterio de cierre**: ADR por vertical con recomendacion avanzar/descartar y backlog
  independiente si se aprueba.
- **Depende de**: despues de estabilizar los frentes anteriores.
- **Modelo sugerido**: Grande. Descubrimiento de producto, no un cambio de enum.

### Frente: Traspasos del lado lógica al frente visual

Anotado el 2026-09-11 por el frente lógico, al poner el tablero al día. Son superficies
con el backend entregado y probado que **ninguna pantalla muestra todavía**. Se habían
asignado en `docs/analisis/streaming-charadas-movil-2026-09-07.md` y nunca llegaron a este
tablero, que es el que el frente visual lee: es la causa más probable de que no avanzaran.
Cuándo y en qué orden se toman lo deciden el frente visual y el owner; lo que sigue es qué
consumir y qué reglas no se pueden romper.

- **Bandeja en el teléfono** (de [MB2]): consolidado en **[MW1.4]** y cerrado el
  2026-12-10 (`3cbbda4`, PR #17).
- La pasada de revisión de dificultad de charadas y `duplicateSignalsCollide()` se
  cerraron el 2026-12-10: ver `Hecho`, «Tandas de revisión 2026-12-10/11».
- **[B2.1]**, el corte de dos caracteres en la caja de búsqueda, también se cerró el
  2026-12-10 (`bc8ec2b`).

### Frente: Biblioteca — sonido opcional

#### [U9] Respuesta sonora al seleccionar VHS

**Abierta 2026-09-12; priorizada 2026-09-26.** Sigue a la entrega visual U7 A y
no depende de U7 B ni de U8. Un efecto breve y silenciable desde el menú;
el primer foco no garantiza audio permitido por el navegador. Plan detallado:
`docs/design/u7-u9-plan-2026-09-26.md`. Defaults propuestos: apagado inicialmente,
por navegador/dispositivo y sólo ante selección explícita; no hover ni Tab pasivo.

El mecanismo se integró el 2026-12-10 (`a3e1bb1`, PR #14, merge `351522a`): preferencia
por dispositivo en el menú, apagado por defecto, Web Audio cargado sólo al habilitar y
sonido sólo ante un gesto. Lo hecho (U9.1a, U9.2, U9.3 y la parte de U9.1b que ofrece las
candidatas) está en `Hecho`, «Tandas de revisión 2026-12-10/11». Queda:

- [ ] **[U9.1b] El owner elige las muestras — para la 0.12.0.** Hoy hay seis candidatas y
  un default provisorio (01 «roce» al seleccionar, 05 «abrir caja» al abrir); los links
  para escucharlas están en el PR #14. **Cierre:** el owner eligió la muestra de
  selección y la de apertura (o ninguna), la elección queda anotada acá con fecha, el
  default del código coincide, las candidatas descartadas salen del paquete y su
  procedencia/licencia sigue documentada en `docs/design/u9-sound-samples/`. Modelo chico
  una vez elegida.
- [ ] **[U9.4] Gate de silencio y carga.** Navegación rápida, recarga, pestaña oculta,
  políticas Safari/Chromium, lector de pantalla, storage bloqueado y licencia. El PR #14
  pasó las pruebas de navegador, pero este gate no se corrió como tal. Dep.: U9.1b.
  Modelo medio.

### Frente: Mobile web — última prioridad

#### [MW1] Revisión desde navegador de celular

**Abierta 2026-09-12.** Último frente de la cola. Android/Kotlin conserva prioridad
para la experiencia vertical principal. Absorbe la corrección visual del traspaso MB2;
no repite su auditoría como si fuera vigente. Plan: `home-evolution-backlog-2026-09-12.md`.

Cerrada en las tandas del 2026-12-10/11: MW1.1 a MW1.5 están en `Hecho`, «Tandas de
revisión 2026-12-10/11». La auditoría (`docs/design/mw1-audit-2026-12-10/`) renumeró el
trabajo (MW1.2 Inicio, MW1.3 cáscara/ficha/admin, MW1.3b Colección, MW1.4 Bandeja, MW1.5
mundo VHS); el «gate móvil acotado» con teléfono real del MW1.5 original pasa al frente
Android híbrido, porque mobile = app (decisión del owner del 2026-12-10).


### Frente: Inicio, búsqueda de alta y Club por personas — para la 0.12.0

IP3 a IP8 se cerraron en las tandas del 2026-12-10/11 (ver `Hecho`); IP9 sigue en su
sección original, al final del archivo.

- [ ] **[IP5.1] Mejora visual de la pantalla de personas.** El owner aprobó la UI de
  personas de [IP5] para la 0.11.0, pero «no le termina de convencer». Frente visual.
  **Cierre:** una revisión con el owner sobre la pantalla actual (selector Obra | Persona,
  candidatos con homónimos, tarjeta y detalle en Club, casos de identidad en
  Administración) deja anotado acá qué cambia; los cambios se implementan sin tocar el
  contrato de `/api/people/*` ni la regla de no elegir un homónimo por el usuario; las
  pruebas de navegador de IP5 siguen en verde y hay capturas antes/después a 390, 1280 y
  1920 px; el owner da la aceptación visual con fecha. **Modelo sugerido:** Grande, visual.

### Frente: Cliente Android híbrido — lo que debe el servidor (para la 0.12.0)

Decisión del owner del 2026-12-10: mobile = app Android híbrida (WebView ahora, piezas
nativas Kotlin de a una). El cliente vive en su propio repositorio (`MovieCacheAndroid`) y
ahí se planifican **H1** (QR, usar [S1] en el cliente, compartir, háptica, etc.) y **la
firma de release para Play Store**; acá no se anotan como tareas. Lo que sigue son los
pedidos al servidor del brief `docs/briefs/android-client-v4-hybrid.md` de ese repo. Se
citan con el número del brief: **no son** las [S1]–[S4] de streaming ni las [S1]/[S2] de
la purga del historial. Su [S1] (traspaso de sesión) ya está hecho: ver `Hecho`.

- [ ] **[S2] (Android) Reconocer la app por User-Agent** (`MovieInboxAndroid/<versión>`).
  **Cierre:** «Mis dispositivos» muestra la versión de la app; dentro de la app no se
  ofrece «instalá la app» ni lo que no anda sin el puente; una prueba demuestra que el
  User-Agent no interviene en ninguna decisión de autenticación ni de permisos. Chico.
- [ ] **[S3] (Android) La web usa el puente cuando existe.** Detectar
  `window.movieInboxAndroid` y sus capacidades: háptica en confirmaciones, `share()`,
  `copy()` en vez de `navigator.clipboard`, `save()` en vez del `blob:` de la exportación
  y `openNative()`. **Cierre:** prueba JS/navegador con un puente simulado que verifica
  cada llamada, y otra sin puente que demuestra que en el navegador todo sigue igual.
  Medio; del frente visual.
- [ ] **[S4] (Android) Entradas estables de la web.** **Cierre:** las URLs que abre la app
  («Agregar con consulta», `/?view=catalog&mode=add&q=…`, y la ficha, `movie=<id>`) quedan
  declaradas como contrato en la documentación de la API y una prueba falla si el router
  deja de resolverlas. Chico.
- [ ] **[S5] (Android) La web sabe que una pieza es nativa.** **Cierre:** con el puente
  declarando una pieza nativa, la web deja de ofrecer su versión (ficha, «Agregar»), con
  prueba por pieza; sin puente, nada cambia. Chico por pieza; depende de [S3] y de H2/H4
  del cliente.
- [ ] **[S6] (Android) `<meta name="theme-color">`** con el fondo de la web. **Cierre:**
  presente en todas las páginas servidas (incluido el login), con prueba. Chico.

### Frente: Defectos encontrados por la aceptación de la 0.11.0 (para la 0.12.0)

La aceptación automatizada de la candidata 0.11.0 (2026-12-11) no encontró bloqueantes
funcionales; sí estos defectos menores, que **ya existían en la 0.10.0** y por eso no
frenan el cierre.

- [ ] **[QA1] El parser de nombres deja «( ) ES» en títulos con `[ES]`.**
  `parse_release_name("Kingdom of Heaven (2005) [ES].mkv")` devuelve
  `Kingdom of Heaven ( ) ES` (y `Cosmos (1980).mkv` da `Cosmos ( )`); el Scanner y la
  Bandeja lo muestran así y el sufijo baja la similitud, mandando a revisión archivos que
  deberían vincularse. Es conservador: no hay falsos positivos. **Cierre:** pruebas
  unitarias con esos dos nombres y variantes (`[EN]`, `[VOSE]`, dos etiquetas) que dan el
  título limpio y el año; el gate de búsqueda sigue con precisión de auto-match 1.000.
  Frente lógico. Medio.
- [ ] **[QA2] Recargar `/?view=admin` no carga Bibliotecas.** `restoreRoute()` en
  `js/core/router.js` no llama a `loadLibraries()` (ni a `loadImageCacheStatus()`), a
  diferencia de `goToAdmin()`. **Cierre:** prueba de navegador que recarga en
  Administración y ve las bibliotecas y el estado de la caché de imágenes sin pasar por el
  menú. Chico.
- [ ] **[QA3] Un archivo inventariado que pierde el permiso de lectura no se informa**
  mientras su tamaño y su `mtime` no cambien. **Cierre:** el Scanner lo informa como
  ilegible (sin darlo por desaparecido ni borrar su inventario), con prueba sobre un
  archivo descartable sin permiso de lectura. Frente lógico. Medio.
- [ ] **[QA4] Los backups de la CLI quedan `0664`.** Fuera de Docker, el `.tar.gz` y el
  `.sha256` de `movie-inbox backup create` toman el umask del usuario (el wrapper de Docker
  usa `umask 077`). **Cierre:** la CLI crea ambos archivos `0600` desde el inicio, con
  prueba de permisos en Linux. Chico.
- [ ] **[QA5] Contadores pisados en la ficha de biblioteca a 1280 px.** Los rótulos
  «ARCHIVOS / VINCULADOS / COMPARAR / NUEVOS» se superponen. **Cierre:** captura a 1280 y
  1440 px sin solapamiento y una aserción de navegador que lo verifica. Frente visual.
  Chico.

---

## En curso

### [U12] Mesa de búsqueda y revisión de coincidencias — v0.11.0

Dirección aprobada 2026-10-01: filas compactas por fuente y comparación integrada
en la búsqueda. [Brief](docs/briefs/search-workbench-v1.md). La primera entrega
actualiza resultados externos y la decisión ante `possible_duplicate`, sin cambiar
matching ni el comparador de campos.

- [x] U12.1 Estructura de resultados externos y revisión de duplicados.
- [x] U12.2 Gate de interacción, accesibilidad y responsive con datos descartables.
- [x] U12.3 Revisión visual y cierre de esta entrega; la release sigue abierta.
- [x] U12.4 Lista única local/externa por relevancia, paginación común y estados compactos.
- [x] U12.5 Gate de la lista unificada en escritorio, móvil, historial y decisiones.

Revisión aprobada el 2026-10-02: [brief de la lista unificada](docs/briefs/search-unified-v2.md).

Las notas históricas de v0.9.0 que siguen debajo aún no se depuraron.

[U4.2c] integrada en Home tras aprobación de [U4.2b]. Playlist ampliada sin scroll
interno desktop, material continuo y aberturas con apoyo compartido. Comprobación
con app real/datos desechables; revisión independiente aplicada. Aceptación
visual del owner recibida el 2026-09-12 sobre la base actual [U4.2d.3]; [U4.2]
queda cerrada en este alcance. Ambas bases anteriores siguen rechazadas.
[U4.2d.1] entregada como comparador aislado el 2026-09-10; encuadre centrado y una
consola visible. [U4.2d.2] implementada el 2026-09-11; selección común en JS productivo,
8 pruebas JS y 20 Python aprobadas tras d.3, que integra el encuadre y retira
el panel inferior real. Aceptada visualmente el 2026-09-12. Se planificaron U5–U9
y MW1. U6.1 cerró con B elegida; U4.3 integra esa retícula en la Home real el
2026-09-13 y cierra la absorción de U4.5. U4.4 está implementada, U4.6a verificada
y U4.6b pendiente. El 2026-09-14 se implementó la primera entrega U5.1.3/U5.2/U5.3.1–2;
evidencia en `docs/design/u5-first-delivery/`. U5.3.3 y U5.4–5 completadas el 2026-09-14;
U5.3.4/U6.5 aceptadas manualmente por el owner el 2026-09-14; resta U4.6b.
Próximo frente: cerrar esos gates y V9; U8 diferida por el owner a otra release.
U7.5 integra estados visuales con campos actuales y espera el contrato
de adquisición/procedencia para su cierre completo.

### Frente: Versión 0.9.0

#### [V9] Cerrar la 0.9.0 — **abierta desde el 2026-09-13**

La 0.9.0 vive en la rama `release/0.9.0` y se cierra al fusionar su PR contra `master`, por
decisión del owner: todavía no está pulida y se le siguen sumando cambios. Todo lo que se
commitea en este checkout entra en la versión; lo que no tenga que entrar, va en otra rama.
El gate es `docs/release-checklist.md`, y los pasos de cierre están en su sección 8.

| Falta | Quién | Estado |
| --- | --- | --- |
| Lint en verde en lo propio: orden de imports en `home_service.py`, formato de seis archivos, un tipo en `tests/test_catalog_comparison_index.py` y las líneas largas del HTML capturado en `tests/test_external_filmaffinity.py` | Frente lógico | **Hecho** (2026-09-13) |
| Lint/formato del frente visual, incluido el servidor de revisión; mypy global | Frente visual | Pendiente. Diagnóstico 2026-09-14: 61 hallazgos Ruff y 3 archivos sin formato en el subconjunto inspeccionado; mypy de `test_package_layout.py` y `test_ui_browser.py` ya pasa. No repetir como pendientes sus tres errores históricos |
| Incluir Inicio nuevo [U4], U5, cartelera U6 y U7.5a ya integradas; sin nuevas épicas | Owner / frente visual | **Alcance actualizado** 2026-09-14: U8 completa fuera de 0.9.0. Cierre según `docs/design/v0-9-0-visual-closeout.md` |
| Changelog: las entradas del trabajo visual desde la 0.8.0 | Frente visual | Pendiente |
| Changelog: "Antes de actualizar" | Frente lógico | **Hecho** (2026-09-13) |
| ~~Actualizar de 0.8.0 a 0.9.0 en Docker sobre una copia con backup~~ | Owner, o el frente lógico con su autorización | **Hecho** (2026-10-01): Docker ya corre la v0.10.0, que supera este upgrade |
| El gate de `docs/release-checklist.md`, con el CI del PR en verde | Todos | Pendiente |
| Último commit: versión `0.9.0`, changelog, `README.md`, `CLAUDE.md` y roadmap | Frente lógico | **Hecho** (2026-09-24). Gate automático confirmado verde sobre `fee5845` antes del commit: `scripts\check.ps1` completo (Ruff, mypy estricto, compileall, 1105 tests) y los 7 checks de CI del PR #1 (Linux, Windows, wheel, Chromium, Docker Compose, ruff/mypy, search quality gate). Falta la aceptación manual del owner (`docs/release-checklist.md` §2-7) antes de fusionar y taggear |
| Fusionar con merge commit y etiquetar `v0.9.0` | Owner | Pendiente |

- **Modelo sugerido**: Grande para coordinar el cierre; cada fila, por separado, es chica.

#### Cierre visual de V9 — orden acordado 2026-09-14

- [ ] **[V9.V1] U4.6b completo.** Ejecutar la suite de navegador, inventariar fallos,
  migrar contratos retirados sin borrar escenarios y corregir regresiones reales.
- [x] **[V9.V2] U5.3.4/U6.5.** Zoom real 200% en navegador de escritorio; cierre
  conjunto espacial, seis filas, foco y dos carteleras. Consolidar U6.2–4 ya
  implementadas contra la evidencia U4/U5, sin reconstruirlas ni incorporar azar.
  Aceptación manual registrada 2026-09-14 en `docs/design/u5-u6-owner-acceptance/`.
- [ ] **[V9.V3] Higiene y documentación.** Ruff/formato/tipos del frente propio,
  changelog visual, revisión de archivos productivos/evidencia y gate automático local.
  Avance 2026-09-14: Ruff, formato, mypy y compilación globales en verde; changelog
  de Home agregado. La suite local completa corrió 881 pruebas: 880 verdes y una
  expectativa histórica de `test_frontend_assets_are_served_without_inline_code`
  sigue buscando `.spotlight-stage` en el CSS monolítico retirado. Se transfiere a
  U4.6b, que migra tests históricos; no cerrar V9.V3 hasta repetir suite verde.
- [ ] **[V9.V4] Candidata y entrega.** Preparar commit revisado y actualizar PR con
  autorización; CI del commit exacto y ~~upgrade Docker 0.8.0 → 0.9.0 con copia,
  backup y restauración~~ (hecho 2026-10-01: Docker ya corre la v0.10.0). Luego cierre
  de versión/merge/tag por responsables V9.

Detalle y criterios: `docs/design/v0-9-0-visual-closeout.md`.

## Hecho

### Tandas de revisión 2026-12-10/11 (entran en la 0.11.0)

Decisión del owner del 2026-12-10: todo lo de estas tandas entra en la 0.11.0. Cada
trabajo fue en su rama apilada sobre `feature/turban`, con su PR (#7–#26) mergeado en
`feature/turban` el 2026-12-11; #19 y #21 se cerraron como integrados porque GitHub no
dejaba reapuntarlos. Gate local de la integración: 1432 pruebas Python, 104 de navegador y
77 JS en verde. Las decisiones que se citan son las del owner del 2026-12-10.

#### Búsqueda, curaduría y rendimiento

- [x] **[B2.1] Una consulta de una letra sale de la caja de búsqueda.** 2026-12-10,
  `bc8ec2b` (PR #8, merge `c0d80ab`). Cierra el traspaso de [B2].
- [x] **`duplicateSignalsCollide()` compara fuentes, no etiquetas** (hallazgo de [F5.4]).
  2026-12-10, `dfec5e6` (PR #8).
- [x] **Cachés del dominio.** 2026-12-10, `f1f4432` (PR #10). `lru_cache` en helpers puros
  de normalización y nombres de campo resueltos una vez por clase. Catálogo sintético de
  5250 ítems: búsqueda ~9x más rápida (65 búsquedas, 79 s → 8,9 s), anotación de
  duplicados ~5x (2,5 s → 0,46 s). Search Lab idéntico (precisión de auto-match 1.000).
- [x] **[X12] C. Curaduría, lo que faltaba.** 2026-12-10, PR #16 (merge `a285e34`):
  C3 búsqueda de referencia dentro del caso (`cf210c3`); C6 anime directo a Jikan
  (`0919ffd`); C5 relacionar obras distintas como partes, temporadas o cortes, que sube el
  JSON portable a v11 y el catálogo SQLite a v7 (`7baf316`; subida aceptada por el owner,
  con backup recomendado en la guía); C5-bis unir CD1/CD2 de una misma obra marcando
  `local_files[].part`, sin cambio de esquema (`6fb69d7`); C4-A «unir conservando las
  copias», sólo presentación (`c5ff334`); decisiones y nota de backup en `1bfd30f`. C4-B
  quedó en `Backlog` para la 0.12.0.

#### Administración, red y sesión

- [x] **[S1] Traspaso de sesión del teléfono a la web** (el [S1] del brief Android
  `android-client-v4-hybrid`; no es el de streaming ni el de la purga). 2026-12-10,
  `2c4c418`, ajuste de tipos `8eccea1` (PR #22). `POST /api/v1/auth/web-handoff` emite un
  código de un solo uso (60 s, guardado sólo como hash) que el WebView canjea con un POST
  a `/auth/device-handoff` por la cookie web; esa cookie es hija de la sesión de
  dispositivo (`instance.db` v26), así que revocar el teléfono corta las dos. Pedido por el
  owner al aceptar la redacción de los invariantes 2 y 4 para la app.

##### [X13] Claves de API desde el menú — cerrada 2026-12-10

Servidor `81d0d6e` (PR #7) y panel de Administración `d7b1b13` (PR #15, merge `0c6c4ea`).
Lo decidido el 2026-10-01, que la entrega cumple:

- **Decisión del owner:** el dueño puede cargar las claves (hoy, el token de TMDb) desde
  un panel de administración. Se guardan en un **archivo aparte** con permisos 600, en el
  directorio de datos y fuera de `instance.db`, para que un backup o una copia de la base
  no lleve la clave. Al restaurar en otra máquina hay que volver a cargarla.
- El campo nunca muestra el valor guardado (sólo «configurada · …a1b2»), y la app usa
  la clave nueva sin reiniciar.
- Si la clave viene de Docker (`*_FILE`), el panel muestra «la administra el servidor» y
  no deja pisarla.
- Sin HTTPS sólo se acepta desde la misma máquina, para que la clave no viaje en texto
  plano por la red.

##### [X14] HTTPS en la red de casa sin openssl — cerrada 2026-12-10

`0f4aeef`, con dos arreglos de pruebas TLS frágiles en Windows (`8d789ed`, `14e6d91`);
PR #9, merge `e4472cc`. `cryptography` va como extra opcional `[tls]`, instalado en la
imagen Docker; `tls init` escribe la clave 0600 desde su creación, no pisa sin `--force`
e imprime el pin de apareamiento. Lo decidido el 2026-10-01:

- `movie-inbox tls init --ip 192.168.x.x` genera el certificado autofirmado con el
  `subjectAltName` correcto y permisos 600.
- Variables en `compose.yaml` para activar `--ssl-certfile` / `--ssl-keyfile` sin editar
  el `command`.
- Ya existe: el proceso sirve TLS y deriva solo el pin de apareamiento
  (`docs/deployment.md`, «HTTPS en la red local, sin dominio»). Lo que faltaba era no
  tener que usar openssl a mano.

#### Personas y temas de FilmAffinity

- [x] **[IP3] Personas con identidad declarada.** 2026-12-10, `172395a` (PR #25, merge
  `75e1dc6`). `instance.db` v27. Identidad por Wikidata **o** TMDb, nunca por nombre
  (decisión del owner del 2026-12-10, Q4); los homónimos devuelven varios candidatos sin
  elegir; cualquier miembro activo puede agregar y la colección no muestra creador (Q3).
- [x] **[IP4] Filmografía como colección de Club.** 2026-12-10, `a02d3db` (PR #25).
- [x] **[IP6] Bajas, API v1 y Charadas.** 2026-12-10, `1012e0f` (PR #25).
- [x] **Interruptor de Charadas y teléfono para listas de personas y temas** ([IP6]/[IP8]).
  2026-12-11, `467568e` (PR #26, merge `f0214d4`). Decisión del owner del 2026-12-10
  (pregunta 5): esas colecciones quedan fuera de Charadas y de la API del teléfono por
  defecto, y el owner puede activarlas una por una. `instance.db` v28.
- [x] **[IP5] UI de personas.** 2026-12-11, `4a23e98` y `befd208` (merge `3bcd1e6`).
  Selector Obra | Persona en el buscador de Inicio, candidatos que nunca eligen un
  homónimo por el usuario, mismo id reutiliza la colección, tarjetas y detalle en Club,
  casos de identidad en Administración. El owner la aprobó para la 0.11.0 pero «no le
  termina de convencer»: [IP5.1] quedó en `Backlog` para la 0.12.0.
- [x] **[IP7] Vista previa de un tema de FilmAffinity.** 2026-12-10, servidor `aa90477`
  (PR #11) y tarjeta en el buscador de Inicio `3160215` (PR #18, merge `1add07d`).
- [x] **[IP8] Importar un tema de FilmAffinity como colección privada.** 2026-12-10,
  `87587a7` (PR #23, merge `44ebdf7`). Sólo owner, 90 fichas por defecto y 150 como
  máximo, privada, publicar con acción explícita y aviso de origen, sin pósters, notas ni
  sinopsis (decisión del owner del 2026-12-10, preguntas 2–4).

#### Web en celular y mundo VHS ([MW1])

La auditoría renumeró el trabajo de [MW1]; ver la nota en `Backlog`.

- [x] **[MW1.1] Auditoría de todas las superficies.** 2026-12-10, `5ec93fc` (PR #12).
  Emulación con Playwright (no teléfono real) de 28 estados a 320/360/390/430, horizontal,
  zoom 200 % y escritorio; hallazgos por superficie y `capture.py` reutilizable en
  `docs/design/mw1-audit-2026-12-10/`.
- [x] **[MW1.2] Inicio.** 2026-12-10, `a82d022` y `ee27c1a` (merge `4ddb040`; PR #21
  cerrado como integrado). Estante en la primera pantalla del teléfono; referencia de
  escritorio 1920×1080 que achica póster y panel por debajo de 1000 px útiles; estado
  vacío «Buscá la primera película que querés recordar»; CSS sin uso borrado
  (decisiones del owner del 2026-12-10, 1, 6 y 8).
- [x] **[MW1.3] Cáscara, contratapa, ficha y Administración.** 2026-12-10, `523778d` y
  `b2c6ce6` (PR #20, merge `231327c`). Incluye el ítem 3.8: cierre visible de la
  contratapa en todos los punteros, táctil y escritorio (decisión del owner del
  2026-12-10, 2).
- [x] **[MW1.3b] Colección.** 2026-12-10, `f820b01` (merge `6830e08`; PR #19 cerrado como
  integrado).
- [x] **[MW1.4] Bandeja.** 2026-12-10, `3cbbda4` (PR #17, merge `2d5fc2b`). Cierra el
  traspaso de [MB2].
- [x] **[MW1.5] Club, Bandeja y Administración en el mundo VHS.** 2026-12-11, `92083a9`
  (PR #24, merge `016b83f`). Decisión del owner del 2026-12-10, 7. Las vistas
  compartidas no suman datos.

#### Charadas y sonido

- [x] **Revisión de dificultad de charadas** (traspaso de [G2]). 2026-12-10, `04a0bdd`
  (PR #13, merge `e44ec1f`). Lotes de 50, teclas 1–4 y flechas, deshacer el último y
  reanudación desde el servidor.
- [x] **[U9.1a], [U9.2] y [U9.3] Sonido opcional al seleccionar VHS (mecanismo).**
  2026-12-10, `a3e1bb1` (PR #14, merge `351522a`). Preferencia por dispositivo en el menú,
  apagado por defecto, seis muestras candidatas, Web Audio cargado al habilitar y sólo
  ante un gesto. **La elección de muestras sigue pendiente** ([U9.1b] en `Backlog`), igual
  que el gate [U9.4].

#### Aceptación automatizada de la 0.11.0

- [x] **Aceptación de la candidata.** 2026-12-11, sobre `6d1127c` con datos descartables.
  Migración real 0.10.0 → 0.11.0 sin pérdida (foto idéntica antes y después), backup y
  restauración en la misma ruta funcionan, privacidad owner/miembro respetada y consola
  limpia. Sin bloqueantes funcionales. El único bloqueante, documental (changelog y guía
  de Docker incoherentes sobre los esquemas: `instance.db` v28, catálogos v7, JSON v11),
  se arregló en `bc4e96f`. Los defectos menores que ya venían de la 0.10.0 quedaron en
  `Backlog` como [QA1]–[QA5]. No cubrió CI ni `check.sh` completo, que cierra el
  coordinador.

### Cuenta y dispositivos (2026-10-05)

- [x] **La pantalla que genera el QR de apareamiento** (de [A2.1]). `POST
  /api/device-pairing` devuelve el QR como `data:` URI junto con su contenido, que
  conviene ofrecer también como texto para aparear a mano. **No va en `Administrar`**:
  cada cuenta aparea su propio teléfono, así que tiene que estar al alcance de cualquier
  cuenta. El ticket vive cinco minutos, y sin HTTPS configurado el endpoint responde
  `pairing_not_configured`: la pantalla tiene que decirlo en vez de fallar muda.
  Cerrada 2026-10-05 en `8d57590`: UI y QA de cuenta/dispositivos en verde.

- [x] **Teléfonos apareados: verlos y desconectarlos** (de [X4]). Consume `GET
  /api/device-sessions` —`{"devices": [{id, device_name, created_at, last_seen_at,
  expires_at}]}`, el más usado primero— y `DELETE /api/device-sessions/{id}`, que responde
  `{"ok": true}` o 404 `device_not_found`. Va donde está la pantalla del QR, y como ella **no va
  en `Administrar`**: cada cuenta ve y desconecta sólo los suyos, sea owner o miembro. Reglas
  que no se pueden romper: el `id` sólo nombra al teléfono —no es una credencial, no se muestra
  como si lo fuera, y no hay ninguna otra cosa de la sesión que mostrar—; desconectar es
  inmediato e irreversible (el teléfono tiene que volver a aparearse con un QR nuevo), así que
  pide confirmación con el nombre del teléfono; y la lista vacía es un estado normal, no un
  error. `expires_at` es el vencimiento **si no se sincroniza**: se corre 30 días con cada
  sincronización, así que no es una fecha para mostrar como "vence el ...".
  Cerrada 2026-10-05 en `8d57590`: UI y QA de cuenta/dispositivos en verde.


### [U10] Colección — mostrador y portadas grandes (2026-09-28)

Dirección aprobada por el owner e implementada en `release/0.10.0`.
Commit de entrega: `feat(collection): unify browsing and add the video-store counter`.
[Brief y dependencias](docs/briefs/collection-counter-v1.md) ·
[Evidencia y verificación](docs/design/collection-counter-v1/README.md).

- [x] U10.1 Explorar/Buscar unificados; Agregar conserva consulta y contexto de regreso.
- [x] U10.2 Mostrador con materiales de Inicio, filtros rápidos y orden visible.
- [x] U10.3 Cinco portadas grandes, datos debajo y carga acumulativa de 30 en 30.
- [x] U10.4 Historial, foco, teclado, imágenes, comparación/vinculación y responsive.

61 pruebas de navegador y 34 pruebas JS aprobadas. Los cambios locales de sonido U9
pertenecen a otro trabajo y quedan fuera de esta entrega. No incluye despliegue.

### [U11] Caja VHS, sticker y editor por tareas (2026-09-29)

Dirección aprobada e implementada en `release/0.10.0`.
[Brief](docs/briefs/vhs-case-editor-v1.md) · [Evidencia](docs/design/vhs-case-v1/README.md).

- [x] Caja negra con cinta/fibrón; portada completa y acercamiento sin mover la grilla.
- [x] Clic abre contratapa, sticker Movie Inbox menor lleva a edición propia.
- [x] Logo y sticker: masters PNG y derivados PNG/WebP 128/256/512/1024 en el proyecto.
- [x] Ficha por tareas, borradores persistentes, guardado conjunto y guardia de navegación.
- [x] Revisión visual escritorio/móvil, imágenes ausentes/fallidas y títulos largos.
- [ ] Fondo fotográfico similar a la primera propuesta: diferido por el owner.

Validación final: 68 pruebas de navegador, 80 HTTP/paquete y 34 JS aprobadas (182).
Ruff, mypy y revisión visual aprobados.

No incluye despliegue; los cambios locales de sonido U9 quedan fuera de esta entrega.

### Frente: Ficha — contexto público y guardado seguro

**Implementado 2026-09-19, validado localmente 2026-09-20; sin commit todavía.** El owner
eligió conservar el dossier, priorizar obra/registro y sumar iconos compactos de
biblioteca/streaming en color o gris, con etiquetas para estados desconocidos.
Puntajes y streaming ya se muestran, con país, reintento y atribuciones. Las APIs
aceptan `item_id` opcional para gastar el presupuesto de refresco en la obra abierta,
filtrada dentro del catálogo propio. X8.4 conserva texto ante conflicto y exige una
reconciliación explícita. La carcasa VHS deja de invadir los controles.
Brief: `docs/briefs/detail-public-context-v1.md`. Evidencia y validación:
`docs/design/detail-context-evidence/README.md`. El gate general V9 sigue abierto.

- [x] **Disponibilidad en streaming en la ficha** (el [S4] del análisis; no confundir con
  [S1]/[S2] de la purga del historial, que comparten número). Consume `GET
  /api/streaming/availability` y `GET`/`POST /api/streaming/preferences`. Tres reglas: una
  obra ausente del mapa es "no lo consultamos", nunca "no está disponible"; sólo
  `available_on` es "Disponible en X", y `acquire_on` —alquiler o compra— necesita otro
  verbo; y la atribución a JustWatch, que viene en la respuesta, es obligatoria donde se
  muestre, porque sus términos incluyen revocar el acceso a toda la API. La ficha no lleva
  fecha; `checked_at` se informa en `Administrar`. Traspaso completo en el análisis, §7.
- [x] **Puntajes públicos en la ficha, junto al propio** (la mitad de presentación de
  [F6.2]). Consume `GET /api/ratings`: IMDb y TMDb juntos, ordenados por cantidad de votos
  y no por fuente. Lleva las atribuciones que vienen en la respuesta, y un puntaje marcado
  `is_meaningful: false` —menos de 50 votos— tiene que verse distinto. Nunca se presenta
  como valoración propia.

- [x] **La ficha debe mandar sólo lo que la persona tocó** (de [X8.4], lo que cierra [X8]).
  `persistPersonalForm` (`js/core/detail.js`, lo llaman el guardado de la ficha y el de
  "guardar antes de salir") antes mandaba `watched_at`, `rating` y `review` siempre,
  con lo que tenían al abrirse: podía sobrescribir un cambio de otro dispositivo.
  El servidor (`POST /api/personal`, [X8.2]) y la ficha cumplen estas tres reglas:
  1. **Mandar sólo los campos que cambiaron** respecto de `form.dataset.initial`. Un campo
     ausente no se toca; uno presente se escribe aunque esté vacío (`""` y `0` borran). Un
     POST sin ningún campo da 400, así que sin cambios no se manda nada.
  2. **Mandar un `base`**: `{watched_at, rating, review}` con lo que tenía cada campo cuando
     se abrió la ficha. Los valores de la fila cargada sirven tal cual: el servidor les da la
     misma forma a los dos lados, y `0` y `""` valen "sin poner". Mandar sólo el campo propio
     **no alcanza**: no evita pisar ese mismo campo si otro dispositivo lo cambió.
  3. **Ante `409 {"ok": false, "reason": "personal_conflict"}` no se escribió nada, y no se
     puede perder lo que la persona tipeó.** Recargar la obra, decir qué cambió y dejarla
     decidir —por ejemplo, dejar su texto en el campo y avisar—. Reenviar sin `base` para
     "que pase" es exactamente el pisado que esto evita.
  Criterio de cierre: guardar un campo desde la ficha no pisa un cambio que llegó por otro
  lado después de abrirla, ni entre dos pestañas del navegador. Con una salvedad para el
  navegador: el `409` sólo existe si la ficha manda el `base`.

- [x] **[U4.4] Materialidad de estante.** 2026-09-13. Placas sobre travesaño,
  contacto corto, VHS a 2 px del suelo sin levantarse en hover/selección, luz y
  desgaste más contenidos. Selección magenta con indicador; foco cyan en placa/lomo.
  Refinamiento guiado por Impeccable, sin assets/frameworks nuevos ni cambio U5.
  Evidencia: `docs/design/u4-4-visual-gate/`. Sin commit solicitado.
- [x] **[U7.5a] Cierre visual acotado aprobado.** 2026-09-13. Recuperación de
  imágenes desde ficha correcta y retorno de foco, con guardado de panorámica
  verificado sólo en datos descartables. U7.5b sigue abierta, no se cierra U7 completa.

### Frente: Contrato de sincronización para el cliente Android

- [x] **[X7] Declarar en el contrato los rechazos que el servidor ya da.** 2026-09-17.
  `docs/openapi/device-api-v1.openapi.json` documenta 409 `draft_busy`/`device_draft_full`/
  `draft_limit_reached` en `POST /catalog/drafts` y 400 `invalid_request` en
  `GET /catalog/items`, sin cambiar ningún comportamiento del servidor.
  `tests/test_device_api_contract.py` lo verifica.
- [x] **[X9] Cursor de catálogo firmado con el secreto durable.** 2026-09-17. El cursor de
  `GET /api/v1/catalog/items` firma ahora con el secreto durable de la instancia (el mismo
  que deriva los ids opacos) en vez de con `api_token`, que `serve` regenera al azar en cada
  arranque. `tests/test_device_sync_identity.py::CursorSurvivesRestartTests` reproduce el
  caso exacto — un reinicio a mitad de descarga — y confirma que ya no corta al teléfono.
- [x] **[X1] Vectores de prueba para el cliente Android.** 2026-09-17. **[X1.1]** el pin SPKI
  de los dos certificados reales de `tests/test_pairing_certificate.py` más tres payloads de
  QR, en `docs/briefs/pairing-certificate-v1-vectors.json`. **[X1.2]** `normalize_search_text`,
  `title_match_key` y `title_similarity` con sus casos límite (diacríticos, no-latino,
  ligature NFKC, años en el título), en `docs/briefs/title-normalization-v1-vectors.json`.
  `tests/test_pairing_certificate_vectors.py` y `tests/test_title_normalization_vectors.py`
  recalculan cada valor contra las funciones reales del servidor. La pantalla que genera el
  QR sigue como traspaso al frente visual, ya anotada en esa sección.
- [x] **[X3] Registrar cuándo cambia cada campo personal.** 2026-09-17. Pedido del owner el
  2026-09-14 ([A5.1] de `movieIndexAndroid`). Subdividida en cuatro pasos y commiteada por
  separado, como [X1]: **[X3.1]** modelo, contrato portable (`catalog.schema.json` v9→v10) y
  SQLite (`DATABASE_SCHEMA_VERSION` 5→6, tabla `personal_changes`); **[X3.2]**
  `patch_personal`/`update_personal` marcan al escribir; **[X3.3]** `PersonalState.changed_at`
  en la API de dispositivo; **[X3.4]** `tests/test_sqlite_repository.py::
  test_personal_changed_at_survives_export_and_import` confirma el criterio de cierre
  explícito contra el JSON → SQLite → JSON real (`movie-inbox db export`/`import`), no sólo
  contra el read-after-write de un repositorio. Tres marcas, no cuatro: `watched_at`
  comparte la de `status`, porque siempre cambian juntos. De paso: `catalog.schema.json`
  estaba desalineado desde v7, sin nada que lo probara; se puso al día junto con v10 y quedó
  cubierto por `PortableSchemaDocumentTests`.
- [x] **[X4] Sesiones de dispositivo que no se pierden por un corte.** 2026-09-19. Lo
  encontró la matriz de sincronización del cliente ([A5.1], casos 8, 12 y 18). Subdividida en
  cinco pasos y commiteada por separado: **[X4.1]** la renovación se puede reintentar (esquema
  de `instance.db` v20): el refresh token recién reemplazado vale
  `DEFAULT_DEVICE_REFRESH_GRACE_SECONDS`, 120 s, la ventana se ancla a la primera rotación y un
  reintento no la extiende, y un reintento mintea un par nuevo porque sólo se guardan hashes;
  **[X4.2]** `session_id` estable y aleatorio (v21, con relleno de las filas que ya había) y
  `list_device_sessions`; **[X4.3]** `revoke_device_session` por id, acotado a la cuenta;
  **[X4.4]** `GET /api/device-sessions` y `DELETE /api/device-sessions/{id}` para cualquier
  cuenta, con las guardas del apareamiento; **[X4.5]** el changelog, que además de estas
  entradas y las de [X2], [X3], [X9] y [X10] estaba diciendo que el JSON portable y la base del
  catálogo "siguen como en la 0.8.0", cosa que ya no era cierta desde [X3.1]. El vencimiento
  sigue contándose desde la última sincronización, y cambiar la contraseña o desactivar la
  cuenta sigue cortando todas las sesiones. **Un número para revisar:** la ventana de 120 s;
  la tarea decía "unos segundos", pero un corte real dura más y es del owner. La pantalla es un
  traspaso al frente visual, anotado en su sección.
- [x] **[X5] Bajas que viajan en la sincronización.** 2026-09-19. Decisión del owner del
  2026-09-14 (revierte "nunca borra" de ADR-0005), diseñada en
  `docs/design/x5-removals-in-sync-2026-09-19.md` y commiteada por pasos: **[X5.2]**
  `device_removals` (esquema de `instance.db` v23) y su servicio; **[X5.3]** borrar en la web
  deja el registro; **[X5.4]** unir en Curaduría (dos, un grupo, "resolver los seguros") deja
  `merged` con la obra que quedó, y deshacer lo borra; **[X5.5]** `POST
  /api/v1/catalog/items/status`; **[X5.6]** `POST /api/v1/catalog/items/{itemId}/removal`, con
  `409 removal_conflict` si el servidor tiene una edición personal que el teléfono no vio;
  **[X5.7]** el changelog. Cumple las tres condiciones del owner: una baja viaja sólo como
  registro explícito (una obra que falta, o que un archivo editado a mano hizo desaparecer,
  sale `unknown` y **nunca** se borra); si un lado borró y el otro editó decide la persona; y
  unir cuenta como borrar el duplicado, con un puntero a la obra que queda. **Decisiones
  revisables:** los registros duran 365 días; una baja desde el teléfono sólo mira el estado
  personal, no el resto de la ficha; la `base` tiene que traer los cuatro campos. **Fuera de
  alcance, anotado:** deshacer una operación del Scanner también quita obras y no deja
  registro; esas obras las agregó un proceso, no una decisión sobre una obra. **El
  identificador durable que sugirió el owner no hace falta para esto:** el `id` de cada obra ya
  es durable y lo frágil es la posición de la fuente dentro del id del teléfono; queda como
  propuesta [X11] (un id por fuente), que conviene decidir antes del primer cliente instalado.
- [x] **[X6] Recibos de altas sin conexión.** 2026-09-19. Encontrado en la matriz de
  sincronización del cliente ([A5.1], caso 10). Subdividida en cuatro pasos y commiteada por
  separado: **[X6.1]** `device_receipts` (esquema de `instance.db` v22), un recibo por
  (cuenta, id de cliente) que sobrevive al borrador, y un reintento que se juzga contra él en
  vez de contra el borrador `ready` —cierra el hueco del reintento tardío—; **[X6.2]** aplicar
  o borrar el borrador resuelve los recibos, después de completarlo y nunca antes; **[X6.3]**
  `POST /api/v1/catalog/drafts/receipts` (hasta 100 ids, uno por respuesta, `unknown` incluido)
  con la obra resultante como el id opaco de siempre; **[X6.4]** el changelog. Un borrador que
  ya existía antes de la tarea cuenta como `pending` sin rellenar nada. Los recibos resueltos
  se olvidan a los 365 días. **Encontrado en el camino:** aplicar en la web un borrador que
  vino de un teléfono fallaba **siempre** (`ImportDraftBusy`) desde [A2.3]: `claim_for_apply`
  leía `expires_at = 0` —"nunca"— como un vencimiento ya pasado. Arreglado en su propio commit
  (`260d0d5`) con un test que aplica un borrador de teléfono de punta a punta; nada lo había
  probado. **Dos límites conocidos:** una alta de teléfono trae sólo título y año, y contra un
  ítem del catálogo que se identifica por un id externo queda en `review` —una semejanza no
  es prueba (invariante 3)—, así que `already_in_catalog` es raro para esas altas; y un
  borrador aplicado ocupa un lugar de los 20 por cuenta hasta que alguien lo borre.
- [x] **[X2] Precondición en el `PATCH` personal.** 2026-09-17. `patch_personal` acepta un
  `base` opcional por campo; si el servidor ya no vale eso, responde `409 personal_conflict`
  sin escribir nada, dentro de la misma transacción atómica del repositorio (sin condición de
  carrera: la comparación corre dentro del callback que el repositorio ya ejecuta bajo lock).
  Sin `base`, el comportamiento es exactamente el de antes. `tests/test_catalog_service.py::
  PatchPersonalPreconditionTests` y `tests/test_device_sync_identity.py::
  PersonalPatchConflictHttpTests` reproducen el caso exacto que confirmó el arnés del cliente
  ([A5.3]) el 2026-09-15.
- [x] **[X10] Paginar el catálogo de dispositivo por clave, no por posición.** 2026-09-17.
  `GET /api/v1/catalog/items` resume después de una clave estable (título, año, id de
  dispositivo) en vez de un offset — la búsqueda (`/search`, orden por relevancia, no por esa
  clave) sigue paginando por posición sin cambios. `tests/test_device_sync_identity.py::
  KeysetPaginationTests` reproduce los dos síntomas exactos que describía la tarea (una baja
  saltea la siguiente obra; un alta repite la ya entregada) contra la paginación vieja antes
  de confirmar que la nueva no los tiene.

### Frente: Integración material de Home

- [x] **[U6.1] Estudio de espacio y elección.** 2026-09-13, sin commit solicitado.
  El owner eligió B: dos marcos simétricos, consola común dentro de la abertura
  superior. Comparador A/B y ocho capturas en `docs/design/u4-3-u6-1-u7-5/`.
  No cierra U5 ni el gate U6.5.
- [x] **[U4.3] Consola integrada — opción B.** 2026-09-13, sin commit solicitado.
  Acciones, imágenes, datos y estado sobre retícula común. Segunda cartelera ligada
  a consulta personal/Club; portadas completas y foco de origen conservado.
  QA real 1280/1440/1920/2482 y smoke 390; 13 pruebas JS y 17 Python.
  Evidencia: `docs/design/u4-3-b-integration/`. No sustituye U4.6 ni el gate U6.5.
- [x] **[U4.5] Cierre por absorción.** 2026-09-13, sin commit solicitado.
  d.3 retiró el panel inferior; U4.3 completa el pulido de la consola única.
  No hay una tarea pendiente para reconstruir una consola bajo la biblioteca.

- [x] **[U4.2] Base continua y encuadre aceptados.** 2026-09-12, aceptación del owner
  «Creo que está bien» sobre d.3. Cierra c/d y la base actual, conservando rechazos
  anteriores. U4.3/U4.4/U4.6 siguen pendientes; nuevas funciones planificadas en U5–U9,
  mobile web al final en MW1. Sin commit solicitado en este intercambio.

- [x] **[U4.2d.3] Consolidación técnica.** 2026-09-11, sin commit solicitado.
  Una consola superior con contexto, acciones, sinopsis, imágenes, créditos y estado;
  encuadre centrado con ambos retornos, sin panel inferior ni onda decorativa.
  Foco de ficha/edición recuperado aun tras rotación; anuncios breves de selección.
  8/8 pruebas JS y 20/20 Python; QA conectado con datos desechables.
  Evidencia y límites: `docs/design/u4-2d-3-evidence/`. No cierra el gate visual U4.2
  ni el pulido U4.3/U4.4/U4.6.

- [x] **[U4.2d.2] Selección compartida.** Cierre técnico 2026-09-11, sin commit
  solicitado todavía. Filas/VHS consultan la consola superior sin cambiar programación
  ni permitir que autoplay pise la consulta. Origen Club/catálogo preservado, foco y
  estados vacíos cubiertos. 6/6 pruebas JS + 20/20 Python; smoke conectado desktop/móvil.
  Evidencia y límites: `docs/design/u4-2d-2-selection.md`. Sigue d.3: composición
  productiva, consolidación de contenido y retiro del panel inferior.

- [x] **[U4.2b] Encuentro representativo.** Cerrada el 2026-09-10 por aprobación del
  owner. HTML/renderer reales, fixture aislada, esquina compartida de póster/playlist
  y arranque de estante. Evidencia: `docs/design/u4-2b-integrated-junction-v1/`.
  Ajuste solicitado —más escala y seis filas sin scroll interno— aplicado en U4.2c.
  **Commit pendiente de solicitud del owner.**

- [x] **[U4.2a] Material y kit de muestra.** Cerrada el 2026-09-10 con aprobación
  explícita del acabado. `docs/design/u4-2a-material-kit-v1/` entrega textura petróleo v2,
  canto y placa mediante `material-components.css` + fuentes RGB con recortes declarados.
  No se presentan como PNG con alpha. Probado también en el encuentro U4.2b; sin
  cambios nuevos a Home. **Commit pendiente de solicitud del owner.**

### Frente: Colección, búsqueda y alta

#### [U3] Replantear Colección como destino único de descubrimiento

**Cerrada el 2026-09-08.** Colección funciona como destino único con modos visibles
`Explorar`, `Buscar`, `Agregar`, `Comparar` y `Vincular`; conserva query, filtros, ancla,
posición y foco en URL/historial. Evidencia responsive en `docs/design/u3-23-evidence/`.

- [x] **[U3.1] Arquitectura.** Brief, wireflow y contrato aprobados; commit `adbe319`.
- [x] **[U3.2] Entrada y filtros.** Cabecera de tarea unificada, alta diferenciada,
  filtros cotidianos visibles, divulgación avanzada, chips y vacíos contextuales.
- [x] **[U3.3] Modos e historial.** Rutas canónicas para search/add/compare/link,
  anclas estables, restauración de foco/scroll/cantidad visible y pruebas de navegador.
  Cierre técnico: 36 pruebas de navegador y 7 de layout en verde, sin overflow en
  1440/390/320 y sin hallazgos de layout en Impeccable.

### Frente: Inicio videoclub (afinación visual U2-P)

#### [U2-P] Afinar Home según la comparación anotada del usuario

**Cerrada y aprobada 2026-09-08 — commits `88eaa0d` y `44ab864`.** La Home quedó
alineada con la revisión visual: cartelera centrada sin indicadores, tipografías libres
integradas, lomos más altos con lectura ascendente, placas materiales Oswald 400,
mueble continuo fuera de pantalla y consola ampliada con sinopsis, dos imágenes,
créditos y estado resumido. En móvil, la ficha acompaña a la categoría activa.

- [x] **[U2-P.0] Relevamiento y decisiones.** Brief consolidado en
  `docs/briefs/home-u2-p-refinement-v1.md`.
- [x] **[U2-P.1–P.5] Cartelera, tipografía, lomos, placas y mueble.** Entrega
  `88eaa0d`, con evidencia visual por etapa.
- [x] **[U2-P.6] Consola.** Dos imágenes con fallback honesto, créditos, estado,
  firma VHS y adaptación móvil. Evidencia en `docs/design/u2-p6-evidence/`.
- [x] **[U2-P.7] Aceptación.** El usuario aprobó 1A/2A/3A; evidencia en
  `docs/design/u2-p7-evidence/`. Regresión final: **44/44 pruebas**, sin overflow
  horizontal en 1280/1440/1920/390/320.

### Frente: Inicio videoclub (recuperación visual prioritaria)

**Decisión original 2026-09-03.** [U2] había quedado técnicamente cerrada, pero la
revisión visual rechazó su composición: hero convencional, lomos aislados y exceso de
vacío no expresaban el videoclub continuo aprobado. Sin borrar esa historia, [U2-R]
conservó los contratos útiles de permisos, teclado y datos y reemplazó la arquitectura
visual antes de [U3] y [A2]. La referencia vinculante es
`docs/design/u2-recovery-north-star-v1.png`; el contrato autosuficiente está en
`docs/briefs/home-videotheque-recovery-v1.md`. Para la franja superior, la corrección
vinculante más reciente es `docs/design/u2-r4-annotated-review-v1.png`.

#### [U2-R] Recuperar Inicio según el north star aceptado
**Cerrado 2026-09-06 — commit `a322d1f`.** Gate integral 17/20, sin hallazgos P0/P1
abiertos.
- **Alcance**: reconstruir Inicio de escritorio como una escena física compacta: una
  cartelera vertical autónoma, una lista tipo Winamp cuya fuente puede ser la
  programación diaria o una estantería, y cuatro módulos dentro de un mueble horizontal
  continuo. `Ver más` abre una contratapa VHS y `Editar mi ficha` reutiliza el editor.
- **Criterio de cierre**: el mueble muestra continuidad lateral sin scrollbar visible;
  1280×720 permite flujo vertical antes que ocultar o comprimir contenido; no hay
  overflow horizontal; cartelera automática y selección manual no se pisan; fila/lomo
  coinciden dentro de la fuente activa y el lomo directo gobierna la ficha inferior sin
  reprogramar la playlist; teclado/touch/lector/reduced motion son equivalentes; móvil
  no queda peor que antes de U2.
- **Depende de**: base técnica de [U2]. **Precede a**: [U3] y [A2]. No cambia `/api/home`,
  A1, permisos ni rutas públicas.
- **Modelo sugerido**: Medio por subtask de implementación; Grande para la exploración
  de diseño [U2-R.4e] y el gate [U2-R.7]. Las partes están ordenadas y acotadas para
  poder delegarlas sin pedir a un modelo menor que redescubra la arquitectura.

  - [x] **[U2-R.1] Construir el escenario desktop y el mostrador mínimo.** Aplicar pared,
    marco y grilla física; dejar `Colección` + `Menú` juntos, marca → Inicio y el resto
    de comandos dentro del menú; encuadrar cartelera/lista/mueble dentro de 1280×720 sin
    tocar comportamiento. Acotar a `index.shell-open.html`, `index.home.html`,
    `css/core.css`, `css/home.css` y tests estructurales. Los selectores nuevos se
    prefijan `home-videotheque-*`. **Modelo: Medio. Depende de U2-R.0.**
    - [x] **[U2-R.1a] Mostrador y arquitectura de navegación.** Marca enlazada a Inicio,
      `Colección` y `Menú` como únicos destinos visibles del mostrador desktop; Bandeja,
      Club, azar, buscar y agregar conservan sus handlers dentro del menú.
    - [x] **[U2-R.1b] Escenario material y aislamiento responsive.** Aplicar los assets
      originales de pared, marco, shelf bay y lomo sólo en desktop, preservando el DOM y
      la navegación móvil previos.
    - [x] **[U2-R.1c] Gate de encuadre.** Verificar 1280×720 sin scroll vertical tanto con
      cartelera poblada como vacía y conservar el indicio de continuidad inferior.
    - **Cierre**: escenario desktop material aplicado sobre los assets de U2-R.0;
      `Colección` + `Menú` forman el mostrador, la marca vuelve a Inicio y los comandos
      reubicados conservan navegación, foco y contadores. El modo compacto de altura
      mantiene la composición poblada dentro de 1280×720 y móvil conserva su shell.
  - [x] **[U2-R.2] Separar cartelera automática, fuente de playlist y selección.** En
    `js/surfaces/home.js`, modelar `carouselItemId`, `playlistSource` y `selectedItemId`;
    renderizar la lista tabular con fuente visible y autoplay que sólo cambia el item al
    aire. Probar click/Enter en cartelera, flechas/Home/End, brillo no seleccionado y que
    el timer no roba foco/preview. **Modelo: Medio. Depende de U2-R.1.**
    - [x] **[U2-R.2a] Estado independiente.** Separar item al aire, fuente activa y obra
      seleccionada sin cambiar `/api/home`.
    - [x] **[U2-R.2b] Playlist Winamp accesible.** Tabla HTML real con fuente, columnas,
      selección roving y preview sincronizado para cartelera o estantería.
    - [x] **[U2-R.2c] Autoplay y navegación de borde.** Cerrar wrap de anterior/siguiente,
      pausa efectiva fuera de Inicio, preservación de foco/preview y sus regresiones.
    - [x] **[U2-R.2d] Ampliar la programación visible.** Elevar a seis el contrato acotado
      de funciones destacadas en servidor, snapshots y cliente, manteniendo el límite
      explícito en `home.limits.featured_items` y su fallback compatible.
    - [x] **[U2-R.2e] Recuperar la cartelera física y el selector temporal.** Renderizar el
      marco vertical sin deformar su relación 2:3, retirar la barra superior redundante y
      reubicar Hoy/Ayer como interruptor físico compacto dentro del reproductor.
    - [x] **[U2-R.2f] Cerrar el gate visual de playlist y preview.** Dar a la tabla el
      lenguaje CRT/Winamp de la referencia, diferenciar al aire de selección y componer
      una preview compacta con datos útiles y las acciones doradas a la izquierda.
    - **Cierre**: `carouselItemId`, `playlistSource`, `selectedItemId` y la selección de
      fila son estados independientes. La cartelera gira sin alterar preview/foco; la
      playlist usa tabla HTML CRT de seis funciones y navegación roving;
      anterior/siguiente envuelven, el timer se detiene fuera de Inicio o con movimiento
      reducido y el marco/selector temporal/preview respetan el north star a 1280×720.
  - [x] **[U2-R.3] Convertir las categorías en mueble horizontal continuo.** Sustituir el
    selector de una sola fila por cuatro bays contiguos, con placa por categoría, un bay
    dominante y el siguiente cortado; rueda/trackpad/Shift+rueda/flechas desplazan con
    límites y equivalente enfocable sin barra visible. Usar `vhs-shelf-bay-v1.png` y
    `vhs-spine-shell-v1.png`; mantener texto/estado en DOM. Archivos: `home.js`,
    `home.css`, pruebas de 0/1/4 categorías y overflow. **Modelo: Medio. Depende de
    U2-R.1.**
    - [x] **[U2-R.3a] Mueble y bays.** Renderizar hasta cuatro secciones simultáneas como
      módulos contiguos sobre el asset de estantería, con uno dominante y continuidad
      parcial visible.
    - [x] **[U2-R.3b] Recorrido multimodal.** Implementar rueda vertical/horizontal,
      trackpad, Shift+rueda, flechas y controles enfocables sobre un scroll lateral
      acotado, sin scrollbar y con reduced motion.
    - [x] **[U2-R.3c] Casos de borde y aislamiento.** Probar 0/1/2/4 módulos, overflow y
      límites; conservar la composición móvil anterior sin mostrar los controles nuevos.
    - **Cierre**: las categorías dejan de reemplazarse mediante pestañas y conviven en un
      único mueble con scroll real. En desktop se ve el siguiente bay cortado; teclado,
      touch y rueda disponen de caminos equivalentes, y móvil conserva su presentación.
  - [x] **[U2-R.4] Sincronizar playlist, lomo y preview y cerrar la composición
    superior.** Click/Enter en un bay cambia la fuente; click/Enter en un lomo
    selecciona/alinea su fila; flechas en la lista seleccionan y llevan a vista el lomo
    correspondiente. Preview, fila y lomo deben compartir ID tras cada camino. Poner
    **a la izquierda** `Ver más` y `Editar mi ficha`, ambos con el mismo estilo físico
    dorado y diferente intensidad; conservar el gate real de permisos. Archivos:
    `home.js`, `home.css`, `test_ui_browser.py`. **Modelo: Medio. Depende de U2-R.2 y
    U2-R.3.**
    - [x] **[U2-R.4a] Unificar selección y alineación.** Converger click/Enter de bay o
      lomo y flechas/Home/End de playlist en el mismo entry/item; conservar selección
      recordada, foco y scroll visible en ambos sentidos.
    - [x] **[U2-R.4b] Preview compartida y permisos.** Sustituir previews repetidas por
      una única franja activa bajo el mueble; mantener `Ver más` y `Editar mi ficha` a
      la izquierda, y omitir edición para obras de Club.
    - [x] **[U2-R.4c] Pulido de cartelera y encuadre.** Llenar el hueco con el poster sin
      caption redundante ni flechas, integrar puntos al zócalo, liberar el fondo,
      agrupar `Colección`/`Menú`, contener Hoy/Ayer y sostener 1280×720 poblado.
    - [x] **[U2-R.4d] Corregir encastre y programa temporal.** Respetar la abertura real
      del marco sin recortar el poster, usar la placa como rótulo dinámico `Hoy`/`Ayer`
      e integrar el selector temporal al flujo del encabezado Winamp sin superposición.
    - [x] **[U2-R.4e] Explorar el mostrador superior con dirección de diseño.** Encargar a
      un subagente de diseño 2–3 composiciones acotadas para la barra, usando como entrada
      el north star y la revisión anotada. Debe mantener marca → Inicio y
      `Colección` + `Menú`, resolver marca/estadísticas en una única línea y evitar una
      barra genérica o más alta. Entregar comparación visual y una recomendación antes
      de tocar código. **Modelo: Grande. Sin dependencia técnica; primera prioridad.**
    - [x] **[U2-R.4f] Implementar el mostrador elegido.** Llevar la variante confirmada a
      `index.shell-open.html` y `css/core.css`; conservar handlers, permisos, foco,
      contadores y ancho sin wrap en desktop, con fallback de altura/zoom y sin modificar
      la navegación móvil. **Modelo: Medio. Depende de U2-R.4e.**
    - [x] **[U2-R.4g] Liberar y jerarquizar la cartelera.** Eliminar el rectángulo exterior
      que encajona la marquesina, agrandar y centrar el marco dentro de su columna,
      centrar `Hoy`/`Ayer` en la placa y retirar el contador `01 / 06`. Preservar encastre
      completo del poster, autoplay independiente, click/Enter y puntos en el zócalo.
      **Modelo: Medio. Depende de U2-R.4f.**
    - [x] **[U2-R.4h] Rebalancear la playlist de hasta seis funciones.** Distribuir las
      filas para aprovechar la altura disponible sin scroll ni enormes huecos laterales;
      mantener tabla real, columnas, selección/al aire y legibilidad en 1–6 resultados.
      Probar títulos/géneros largos y que una lista corta no produzca filas absurdamente
      altas. **Modelo: Medio. Depende de U2-R.4g.**
    - [x] **[U2-R.4i] Destilar la preview del reproductor.** Retirar el motivo redundante
      `Disponible y pendiente` sobre el título, conservar identidad, metadatos y hechos
      útiles una sola vez, y redistribuir acciones, miniatura y ficha sin romper el gate
      de edición para obras propias/Club. **Modelo: Medio. Depende de U2-R.4h.**
    - [x] **[U2-R.4j] Incorporar una señal temporal decorativa y determinista.** Ocupar el
      centro libre de la preview con una visualización SVG/CSS estable derivada del ID:
      aspecto de forma de onda/espectro sobre una línea de tiempo, claramente decorativa,
      `aria-hidden`, sin afirmar que proviene del audio real. Debe variar entre obras sin
      cambiar al rerenderizar y degradar a un trazo estático con reduced motion.
      **Modelo: Medio. Depende de U2-R.4i.**
    - [x] **[U2-R.4k] Gate visual de la franja superior.** Comparar implementación con
      `u2-r4-annotated-review-v1.png` en 1280×720, 1440×900 y 1920×1080; verificar 1/6
      funciones, poster roto, textos extensos, teclado, autoplay, zoom y ausencia de
      scroll vertical. Documentar capturas y no cerrar R.4 sólo por tests verdes.
      **Modelo: Medio. Depende de U2-R.4f–U2-R.4j.**
    - [x] **[U2-R.4l] Segunda pasada de legibilidad del reproductor.** Dar mayor presencia
      al rótulo `Hoy`/`Ayer` y a los indicadores del zócalo, ampliar identidad y señal de
      preview, incorporar `Director` con ausencia explícita y limpiar el indicador de la
      fila activa. **Modelo: Medio. Depende de U2-R.4k.**
    - [x] **[U2-R.4m] Fijar geometría y eliminar frontend obsoleto.** Anclar placa e
      indicadores a bandas verificables del asset, reservar al menos 38 % de la preview
      para la señal y forzar revalidación ETag de assets no versionados. **Modelo: Medio.
      Depende de U2-R.4l.**
    - [x] **[U2-R.4n] Recuperar el mueble continuo de la referencia.** Reemplazar la
      repetición de fondos por `vhs-continuous-furniture-v2.png`: un único hueco sin
      divisores donde conviven hasta cuatro categorías y la siguiente queda cortada.
      Encastrar lomos sobre el estante, mantener un único scroll lateral y retirar las
      placas del travesaño: la categoría activa vive discretamente abajo. Integrar las
      acciones en el panel físico izquierdo, una pantalla retrofuturista tipo Winamp/CRT
      con dos fotogramas placeholder en el panel central y el distintivo VHS en el panel
      derecho. Suavizar la pared con tratamiento gráfico y cañerías laterales decorativas
      sin alterar móvil. **Modelo: Medio. Depende de U2-R.4m.**
    - **Cierre 2026-09-03**: se eligió una marquesina abierta y continua, con marca y
      estadísticas en una línea y `Colección`/`Menú` como placas contiguas. La cartelera
      queda libre de caja y contador; seis filas llenan el reproductor sin inflar listas
      cortas; preview, fila y lomo comparten selección, y la preview elimina razones
      redundantes y suma una señal decorativa estable por obra. La biblioteca inferior
      usa un solo mueble continuo con consola integrada, no módulos raster repetidos. El
      gate y las decisiones están documentados en `docs/design/u2-r4-upper-gate-v1.md`.
  - [x] **[U2-R.5] Implementar la contratapa determinista.** Extraer un mapper puro de ID
    opaco → una de 4–5 plantillas estables; componer sobre
    `vhs-back-cover-shell-v1.png` sinopsis, créditos, año, duración, géneros,
    disponibilidad/memoria y dos placeholders de imagen. `Ver más` abre con transición
    breve, Escape/reduced motion y retorno de foco; `Editar` sigue abriendo la ficha
    actual. Acotar a un módulo JS nuevo, integración mínima en `home.js`, CSS de
    contratapa y tests del mapper/foco. **Modelo: Medio. Depende de U2-R.4k.**
    - **Cierre 2026-09-04**: `back-cover.js` concentra el hash puro y cinco plantillas
      estables sin exponer el ID; `Ver más` compone la contratapa sobre el shell
      original con sinopsis, ficha, disponibilidad, memoria y exactamente dos
      placeholders honestos. El diálogo existente conserva Escape, retorno de foco y
      reduced motion con una transición breve; `Editar mi ficha` sigue entrando al
      dossier editable. La cobertura de navegador valida las cinco asignaciones,
      encastre, contenido, foco y separación de ambos flujos.
  - [x] **[U2-R.C] Corregir la franja inferior antes del gate.** Aplicar los hallazgos
    acotados de `docs/design/u2-lower-review-2026-09-05.md` sin reabrir la base técnica
    ni rediseñar toda la home. **Depende de U2-R.4n y U2-R.5. Precede a U2-R.7.**
    - [x] **[U2-R.C1] Recuperar lectura de lomos.** Reservar el track principal al título
      y llevar año/formato a un pie compacto, conservando el nombre accesible completo.
    - [x] **[U2-R.C2] Corregir selección directa entre categorías.** Click o Enter sobre
      cualquier lomo activa su categoría y ficha inferior en el mismo gesto, sin cambiar
      la playlist superior.
    - [x] **[U2-R.C3] Recuperar altura útil de la consola.** Mostrar título, año,
      dirección y sinopsis breve legibles en los tres tamaños desktop; metadata principal
      de 12 px o más y flujo vertical cuando la altura o el zoom no alcancen.
      - **Cierre 2026-09-05:** la pantalla central mide 114/114/124 px en los tres
        viewports objetivo, conserva sinopsis de dos líneas y metadata de 12 px sin
        overflow; los botones quedan contenidos y 720p usa scroll vertical de página.
        La descripción propia y luego Wikipedia preceden al motivo editorial.
    - [x] **[U2-R.C4] Resolver orientación y grupos cortos.** Comparar placas pequeñas por
      categoría con el rótulo inferior activo y evitar huecos desproporcionados.
      - **Cierre 2026-09-06:** cada grupo desktop expone una placa con nombre y cantidad;
        la activa usa el estado dorado y la consola repite el contexto seleccionado. Los
        grupos de 1–2 obras bajan a 192–220 px, los gaps a 20–36 px y la navegación sólo
        se muestra cuando el mueble tiene overflow real. Móvil conserva el flujo previo.
  - [x] **[U2-R.6] Aislar desktop y recuperar móvil.** Auditar los cambios responsive de
    U2 contra la composición previa; fuera del breakpoint desktop conservar/restaurar
    la navegación y flujo móvil anterior, sin intentar este rediseño material. Probar
    390×844, zoom alto, poster roto, título largo y acciones por permiso. **Modelo:
    Medio. Depende de U2-R.1–U2-R.5.**
    - **Cierre 2026-09-06:** la cabecera móvil reserva una fila completa a la marca y otra
      a sus cuatro utilidades; la preview apila display y acciones, recupera portada +
      texto en 92 px + resto y conserva sinopsis de 15 px y controles de 44 px. Posters
      rotos muestran fallback, títulos largos no fragmentan la marca, 390/320 px no
      desbordan y las variantes personal/Club respetan sus permisos. Playwright 35/35 y
      detector de layout en verde; lector, touch real y gate visual completo pasan a R.7.
  - [x] **[U2-R.7] Ejecutar gate visual y de regresión.** Comparar con el north star en
    1280×720, 1440×900 y 1920×1080; revisar coherencia de estado, flujo vertical legible
    a 720p, ausencia de overflow horizontal, indicio lateral, teclado, touch, lector,
    reduced motion y suites completas.
    Corregir sólo defectos del gate, documentar capturas y no declarar cierre por tests
    verdes si la composición vuelve a divergir. **Modelo: Grande. Depende de todo
    U2-R.**
    - [x] **[U2-R.7a] Gate de encuadre desktop.** Capturar una home sintética poblada en
      1280×720, 1440×900 y 1920×1080; comparar cabecera, cartelera/playlist, continuidad
      del mueble y consola con las dos láminas vinculantes. Medir overflow y flujo a
      720p, registrar evidencia y corregir sólo bloqueos visuales de este gate.
      - **Auditoría inicial 2026-09-06:** integridad visual aprobada y cero overflow
        horizontal. Gate todavía rojo: texto operativo de 8–10 px y 202 px de flujo
        vertical incluso en 1920×1080. Evidencia y score preliminar en
        `docs/design/u2-r7a-visual-gate-2026-09-06.md`.
      - **Cierre 2026-09-06:** decisión 1A + 2A aplicada. La escena completa entra en
        1920×1080, 1440×900 reduce el recorrido a 154 px y 720p conserva flujo vertical
        sin comprimir la consola. Estadísticas/celdas usan 12 px, encabezados 11 px y
        metadata de lomo 10 px; seis funciones y hechos operativos quedan contenidos.
        Evidencia final, score 17/20 y verificaciones en el mismo documento.
    - [x] **[U2-R.7b] Matriz de contenido y estados límite.** Verificar 0/1/4 categorías,
      filas vacías, poster roto, título/género extensos, permisos personal/Club y
      contratapa determinista con sus dos placeholders.
      - **Cierre 2026-09-06:** estado totalmente vacío, 1/2/4 categorías, título y
        géneros extensos, nombre de instancia completo, posters ausentes/rotos,
        permisos personal/Club y cinco contratapas con dos marcos quedaron cubiertos.
        Se añadieron fallbacks consistentes a cartelera/preview y una escala compacta de
        marca sin overflow. Matriz y evidencia en
        `docs/design/u2-r7b-content-state-matrix-2026-09-06.md`; suite 32/32.
    - [x] **[U2-R.7c] Gate de interacción y accesibilidad.** Recorrer click, Enter,
      flechas, cambio de estantería, temporizador, foco/retorno, touch, nombres
      accesibles y reduced motion; repetir reflow móvil en 390/320 px sin callejones.
      - **Cierre 2026-09-06:** click/Enter/flechas, sincronización explícita de módulo,
        temporizador, foco/retorno, nombres accesibles, reduced motion y tap real quedaron
        cubiertos. El contexto móvil 390/320 conserva targets de 44×44 px y cero overflow
        horizontal. Matriz y score 17/20 en
        `docs/design/u2-r7c-interaction-accessibility-gate-2026-09-06.md`; gate focal 10/10.
    - [x] **[U2-R.7d] Regresión y cierre contractual.** Ejecutar suites completas,
      resolver o documentar cualquier gate rojo, validar formato/tipos/compilación,
      actualizar brief/revisión/backlog y cerrar U2-R sólo con evidencia integral.
      - **Cierre 2026-09-06 — commit `a322d1f`:** 560 pruebas generales y 31 de
        navegador quedaron verdes; Ruff, formato, mypy estricto, `compileall`, sintaxis
        de 26 módulos JavaScript y `git diff --check` pasaron. El brief y la revisión
        reflejan el contrato final; evidencia integral en
        `docs/design/u2-r7d-contract-closure-2026-09-06.md`.

#### [U2-R.0] Congelar dirección y kit material
**Cerrado 2026-09-03 — commit `9406887`.**

Se versionó la composición aprobada en
`docs/design/u2-recovery-north-star-v1.png` y se convirtió la conversación en un
contrato durable de layout, estado, interacción, accesibilidad y aceptación dentro de
`docs/briefs/home-videotheque-recovery-v1.md`. El brief fija, entre otras decisiones,
`Colección` junto a `Menú`, autoplay independiente de selección, correlación
lista-lomo-preview, cuatro bays continuos y `Ver más`/`Editar mi ficha` agrupados a la
izquierda con el mismo lenguaje físico dorado.

El kit original y auditado suma pared, marco de cartelera con hueco alfa, módulo vacío
de estantería, shell de lomo y shell de contratapa. Ningún asset contiene texto, marca,
obra o datos rasterizados; `docs/assets/home-videotheque-kit-v1.md` registra dimensiones,
hashes, prompts, procedencia y reglas de integración. No se tocó código de interfaz.

### Frente: Inicio videoclub

#### [U2.4] Conectar edición explícita desde la previsualización y la ficha
**Cerrado 2026-09-03, cierra [U2] completo.**
`docs/briefs/home-edit-permissions-v1.md` documenta la auditoría: antes de escribir
código, se revisaron las tres superficies que Inicio puede abrir para confirmar si
faltaba alguna gate real. `#detailDrawer` sólo puede mostrar un `id` del catálogo del
usuario autenticado (estructuralmente imposible que muestre una obra ajena);
`EditorialHomeService` sólo produce `origin.kind` `catalog` o `collection` (ya cubiertos
por la gate de [U2.2]); y `#sharedDetailDialog` — reusado por la recomendación de Club
en Inicio y por el catálogo compartido de otro miembro en Club — nunca arma un botón de
edición en ninguno de sus dos usos. El modelo de permisos ya estaba bien conectado; lo
que faltaba era verificarlo con pruebas, no agregar gates nuevas.

Dos pruebas de navegador nuevas cierran ese verificación:
`test_home_shelf_collection_entries_never_show_an_edit_action` (una recomendación de
colección nunca ofrece `Editar mi ficha`, ni en la previsualización ni en el diálogo
compartido) y
`test_selecting_and_previewing_a_shelf_entry_never_mutates_the_catalog` (navegar,
seleccionar, previsualizar y abrir/cerrar el dossier no dispara ningún
`POST`/`PATCH`/`PUT`/`DELETE` contra `/api/*`, registrado en vivo durante la secuencia).
560 pruebas unitarias, 27 de navegador, Ruff, formato, mypy estricto, `compileall` y
`git diff --check` en verde.

#### [U2.3] Abrir la caja para el detalle extendido
**Cerrado 2026-09-03.** `docs/briefs/home-dossier-case-open-v1.md` documenta la
entrega. `Ver más` en la previsualización de una estantería abre el mismo
`#detailDrawer` compartido de siempre (sin cambios de ruta/API); esta entrega suma una
transición decorativa reversible y un cassette VHS negro permanente en el dossier
compartido (decisión del owner: aplica sin importar el punto de entrada — Inicio,
Colección o Club — no sólo cuando se abre desde una estantería).

`openDetailWithCaseTransition()` (`detail.js`) envuelve la apertura en
`document.startViewTransition()` cuando el navegador lo soporta y no hay
`prefers-reduced-motion`, y `closeDetail()` recuerda si el dossier actual se abrió así
para envolver el cierre de la misma manera — reversible de verdad, no sólo una entrada
animada. Sólo el botón `Ver más` de la previsualización usa este camino; el resto de
los puntos de entrada al dossier (`Editar mi ficha`, Colección, Club, Al azar) siguen
abriendo directo. Un fix necesario en el camino: el foco de retorno comparaba
`data-click` contra el literal `"open-detail"`, que dejó de coincidir con el nuevo
valor; ahora usa `dataset.click?.startsWith("open-detail")`.

El cassette negro (`.drawer-vhs-case` + dos `.drawer-vhs-reel`, 100% CSS, sin librería
ni asset nuevo) vive en `drawerPoster()`, la única función que arma la portada del
dossier personal, la ficha compartida de Club y el detalle de una recomendación de
colección en Inicio — un solo lugar, tres superficies. Es decorativo
(`aria-hidden`/`pointer-events: none`) y nunca compite con los estados de carga/error
de la portada real, que siguen intactos.

Verificado con una prueba de navegador nueva
(`test_home_shelf_view_more_opens_dossier_with_reversible_case_transition`: cassette
inerte, Escape no bloquea foco, `prefers-reduced-motion` sigue funcionando) más toda la
suite existente actualizada donde hacía falta (el foco esperado tras Tab desde la
estantería cambió de `open-detail` a `open-detail-with-case-transition`). En el camino
se corrigieron dos cosas de la prueba en sí, no de la app: `wait_for_selector` para un
diálogo cerrado necesita `state="hidden"` (el default es `"visible"`, que nunca se
cumple ahí) y el foco tras cerrar hay que sondearlo con `wait_for_function` en vez de
leerlo una sola vez, porque Chromium lo asienta un tick después de cerrar el `<dialog>`
mientras la transición todavía se captura — instrumentar
`document.startViewTransition` para contar invocaciones introducía esa misma carrera,
así que la prueba verifica comportamiento end-to-end en su lugar. 560 pruebas
unitarias, 25 de navegador, Ruff, formato, mypy estricto, `compileall` y
`git diff --check` en verde. Verificado también visualmente en un servidor
descartable en 1345px y 375px.

#### [U2.2] Convertir cada fila editorial en una estantería de lomos
**Cerrado 2026-09-03.** `docs/briefs/home-shelves-v2.md` documenta la entrega, que
reemplaza el tratamiento visual de U1.2 sin tocar `/api/home` ni `home_service.py`.
`#homeShelfCategories` suma un selector de categorías con roving tabindex
(flechas/Home/End/clic): en escritorio (`min-width: 861px`) sólo la estantería activa
se muestra (`.home-program[data-active="false"] { display: none; }`), sin apilar todas
las filas; en móvil (`≤860px`) el selector se oculta y todas vuelven a apilarse y hacer
scroll vertical, como antes. Con una sola sección no hace falta elegir, así que el
selector no se renderiza.

Cada obra de la fila pasó de una caja frontal (`vhs-cassette-frame-v1.png`) a un lomo
angosto (`.vhs-spine`, texto vertical real vía `writing-mode`, sin imagen): el marco
auditado se movió a la previsualización (`.home-shelf-preview-frame`), que ahora sí es
"una previsualización basada en `vhs-cassette-frame-v1.png`, caja frontal/portada" tal
como pedía el brief maestro. El botón de detalle se renombró a `Ver más`; se sumó
`Editar mi ficha` sólo para entradas de origen `catalog` (reutiliza
`openDetail()`+`editPersonalRecord()` vía la nueva `openDetailForPersonalEdit()` en
`detail.js`, sin editor nuevo), ausente para recomendaciones de Club sin agregar
(`origin.kind === "collection"`) — el endurecimiento completo de permisos queda para
[U2.4].

Verificado con dos pruebas de navegador nuevas (categorías con teclado/mobile,
`Editar mi ficha` sólo en entradas propias y foco en el campo de fecha al abrir) más la
prueba de estanterías existente actualizada para el nuevo marco/spines; también en un
servidor descartable con siete obras en 1345px y 375px. 560 pruebas unitarias, 24 de
navegador, Ruff, formato, mypy estricto, `compileall` y `git diff --check` en verde.

#### [U2.1] Fijar y prototipar la cartelera-lista
**Cerrado 2026-09-02.** `docs/briefs/home-cartelera-winamp-v1.md` documenta la
entrega. U1.1 ya había resuelto la mecánica de teclado (flechas, Home/End, Enter vía
semántica nativa de `<button>`) y click/tap como alternativa; esta entrega es
puramente visual y no toca `/api/home` ni `home_service.py`. El kicker de la sección
pasa de "Programación personal" a `Cartelera disponible` (el término exacto del brief
maestro); las filas del selector bajan de 64px a 52px con un indicador triangular
decorativo en la fila activa, más denso y parecido a una lista de reproducción.

`.spotlight-ambience` agrega una capa `aria-hidden`/`pointer-events: none` detrás de
la barra y el escenario. El owner generó y auditó `night-cinema-ambient-v1.png`
(prompt, procedencia C2PA, hash y licencia en `docs/assets/night-cinema-ambient-v1.md`)
y quedó integrado como fondo real de esa capa, con un tinte de marca liviano encima
(sin logos, actores ni texto agregado por CSS).

La primera integración dejaba el fondo casi invisible: `.spotlight-selector` tenía un
`background-color` opaco de respaldo y `.spotlight-bar` alfas de 0.92–0.98 (92-100% de
tapado), y dentro de `.spotlight-ambience` los gradientes CSS estaban listados antes
que la imagen en el `background-image` (la primera capa listada es la más cercana a
quien mira), tapándola aún donde sí se veía. Se corrigió reordenando la imagen como
capa de fondo real, aligerando los gradientes a un tinte y bajando `.spotlight-bar` a
0.78–0.86 y `.spotlight-selector` a un degradé con alfa 0.88–0.9 en vez del color
opaco. Verificado visualmente en un servidor descartable (1280px y 375px, con y sin
`page_image` para aislar el efecto): la ambientación ahora se distingue como puntos de
luz reales, y el contraste del texto de la lista se mantiene alto porque la foto es
mayormente oscura.

Estados de carga, vacío y advertencia/error ya existían de U1.1-U1.3 y no cambiaron.
Verificado con una prueba de navegador nueva
(`test_home_marquee_shows_the_available_billboard_label_and_decorative_ambience`) más
toda la suite existente sin tocar un assert: 560 pruebas unitarias, 22 de navegador,
Ruff, formato, mypy estricto, `compileall` y `git diff --check` en verde.

#### [U2.0] Integrar navegación y utilidades en el escenario
**Cerrado 2026-09-02.** `docs/briefs/home-control-desk-v1.md` fija la arquitectura de
información de la cabecera compartida antes de que U2.1 la reemplace visualmente:
`Inicio`/`Colección`/`Bandeja`/`Club` siguen siendo los destinos de `.primary-nav`, sin
cambios de IDs, rutas ni estado activo; `.header-utilities` suma `Buscar` y `Agregar`
junto a `Al azar` y `Usuario` ya existentes. `Buscar` navega a `Colección` y enfoca
`#query` (`goToCollectionSearch()`); `Agregar`, por decisión del owner, navega a
`Colección` igual que el botón de navegación (`goToCollectionRoot()`) como redirección
interina, porque la intención real de "buscar para agregar" implica repensar
`Colección`/su buscador — tarea futura, todavía sin numerar, que el brief deja
documentada y fuera de alcance de U2.

Ningún destino ni utilidad existente cambió de comportamiento; el orden de tabulación
queda destinos → `Buscar` → `Agregar` → `Al azar` → `Usuario`, sin trampas de foco y con
el tamaño táctil de 44px heredado en móvil. Verificado con Playwright real
(`test_header_utilities_open_collection_search_and_add` nueva, más las aserciones de
foco y de layout sin scroll horizontal en escritorio/390px ya existentes) y visualmente
en un servidor descartable en 800px y 375px: sin overflow ni recorte de texto. 560
pruebas unitarias y 21 de navegador, Ruff, formato, mypy estricto, `compileall` y
`git diff --check` en verde.

#### [U1.1] Definir el selector fijo de Inicio a partir de la variante A
**Cerrado 2026-09-02, commit `f6a1c60`.** El carrusel inferior se reemplazó por un
selector editorial fijo que gobierna una única ficha panorámica, sin tocar las secciones
inferiores. `docs/briefs/home-selector-v1.md` fija el contrato: una a cuatro opciones,
estado vacío existente, orden selector → ficha en móvil y ninguna ruta/dato nuevo. El
selector usa botones nativos con roving tabindex; flechas, Home/End, Enter y clic
actualizan la ficha y conservan el foco, mientras `Ver ficha` abre el dossier ya
existente. `tests/browser/test_ui_browser.py` cubre foco, teclas, activación y ancho
móvil; la suite de navegador completa quedó en verde.

#### [U1.2] Convertir la variante C en estanterías horizontales con señales reales
**Cerrado 2026-09-02, commit `d5eae4b`.** `docs/briefs/home-shelves-v1.md` registra el
contrato de las filas sin modificar `/api/items`: el orden y los datos provienen de
`EditorialHomeService` (`available`, `followed`, `memory`, `route`/`recent` y
`anniversary`), cada una conserva hasta seis obras, su razón y su destino existente;
las vacías se omiten. La interfaz presenta etiquetas compactas en una tira horizontal
con selección roving y una ficha breve de portada, procedencia, metadatos y acción
explícita al detalle. Flechas, Home/End, Enter y clic actualizan la selección sin
trampas de foco; móvil conserva scroll táctil dentro de la tira, no de la página. La
prueba de navegador cubre esa interacción y el ancho; la caja VHS/activos reutilizables
quedan deliberadamente para [U1.3].

#### [U1.3] Crear un kit VHS reutilizable y aplicar el sistema por superficie
**Cerrado 2026-09-02, commit `ca537b7`.** El kit compartido `core-vhs.css` define una
carcasa `closed`/`selected` y una caja `open`; Inicio la aplica a sus estanterías sin
mover datos del catálogo a una imagen. El PNG RGBA local
`static/img/vhs-cassette-frame-v1.png` no contiene texto, logos, obras ni información
del owner; títulos, metadatos, foco y botones siguen siendo HTML. Su hash, licencia GPL,
procedencia C2PA y prompt están auditados en `docs/assets/vhs-cassette-frame-v1.md`, y
`pyproject.toml`/el servidor declaran y sirven PNG estático. La prueba de navegador
cubre los tres estados, teclado, móvil y movimiento reducido; el asset se sirve desde la
misma instancia. La cartelera pública y su payload v1 no se tocaron.

### Frente: Clientes, integraciones y nuevos medios

#### [A1] Definir API versionada y sesiones para dispositivos — **cerrada 2026-09-07**
- **Alcance**: contrato minimo para login contra URL HTTPS elegida, catalogo,
  busqueda/detalle y cambios personales; expiracion/revocacion sin administrar Scanner.
- **Criterio de cierre**: OpenAPI/versionado, threat model y pruebas de compatibilidad
  servidor-cliente antes de iniciar una app.
- **Depende de**: [T4], [D1].
- **Modelo sugerido**: Grande. Prerrequisito de cualquier cliente externo.

  - [x] **[A1.1] Congelar contrato de dispositivo v1.** ADR y OpenAPI estático para
    HTTPS, login/refresh/revocación, identidad, catálogo, detalle, búsqueda local y
    patch personal; deja fuera Scanner, administración, Club e importaciones. Incluye
    prueba de que la superficie y la serialización no heredan rutas o paths internos.
  - [x] **[A1.2] Implementar sesiones opacas por dispositivo.** Migración aislada,
    access/refresh con hash, expiración, rotación, logout/revocación, rate limiting y
    dependencias Bearer que no acepten cookie ni el token CSRF web. Cerrar contraseña,
    desactivar o archivar una cuenta invalida también sus sesiones de dispositivo.
  - [x] **[A1.3] Implementar recursos v1 y compatibilidad.** Serializador allowlist,
    paginación/cursor firmado, lectura de disponibilidad resumida, patch idempotente de
    estado personal y fixtures cliente-servidor contra el contrato congelado. Los IDs
    expuestos son opacos por catálogo y no revelan paths, fuentes o IDs internos.
  - [x] **[A1.4] Clave de sincronización durable.** Cerrada 2026-09-07, commit `609f56e`.
    Nació de los tres huecos que midió ADR-0005 para un cliente con réplica local. Sólo
    uno era un problema de corrección y se arregló: el id opaco se derivaba del
    `api_token` rotable más la ruta del archivo, así que rotar el token o mover el
    catálogo re-clavaba todas las obras. Ahora sale de un secreto de instancia persistente
    (migración v16, tabla `instance_secrets`) más la *posición* de la fuente, que no lleva
    ruta. Los otros dos huecos —marcas de tiempo y feed de cambios— se dejaron sin hacer a
    propósito, con el motivo escrito en la sección 6.1 de `docs/adr/0005-mobile-direction.md`:
    ningún timestamp registra hoy una edición personal, y la fusión a tres bandas no
    necesita un feed para ser correcta.

#### [I1] Evaluar Radarr, Sonarr y Letterboxd — **cerrada 2026-09-07**

Criterio de cierre cumplido: matriz en
`docs/analisis/i1-radarr-sonarr-letterboxd-2026-09-07.md` y un ADR por integración.
**Ninguna se construyó, y por decisión del owner ninguna se construye por ahora**: la
evaluación queda como trabajo hecho para cuando haga falta.

- **Radarr — aceptada con condiciones (ADR-0006).** Entrega `tmdbId`, la identidad fuerte
  que `decide_match` ya reconoce: empareja con `shared_tmdb_id` a 1.0. No acelera al
  Scanner, **le evita adivinar**. Compuerta que no es técnica: si el owner no corre Radarr,
  vale cero.
- **Sonarr — rechazada por ahora (ADR-0007).** Misma API, veredicto distinto, y no por la
  fuente. Informa `episodeFileCount`/`totalEpisodeCount`; medido, 3 de 86 episodios, y
  `en_catalogo` es booleano: `true` y `false` son las dos falsas. Reabre cuando se decida
  qué significa "tener" una serie parcial.
- **Letterboxd — rechazada como integración, aceptada como importación (ADR-0008).** API
  por invitación sin garantía, export con Pro, y el CSV **no trae ningún identificador**.
  El parser existente ya lee el archivo y el emparejamiento por títulos alternativos
  funciona; el homónimo es el techo, así que la persona se queda en el medio.

**Si esto se retoma**, la tarea más chica y con mejor relación valor/costo es el preset de
importación de Letterboxd: armar el `column_map` solo, decidir qué se hace con `Rewatch` y
`Tags` —que no tienen destino— y convertir la escala de estrellas a 1–10.

### Frente: Streaming, charadas, puntajes públicos y TMDb en vivo

Los frentes que abrió el análisis del 2026-09-07
(`docs/analisis/streaming-charadas-movil-2026-09-07.md`), anotados en este tablero recién
el 2026-09-11: se cerraron mientras el archivo tenía trabajo sin commitear del frente
visual, así que quedaron registrados sólo en el análisis, que sigue siendo donde está el
razonamiento completo. Las [S1]–[S3] de streaming son las que citan sus commits y **no
son** las [S1]/[S2] de la purga del historial, más abajo; no se renumeran para no romper
esas referencias.

- [x] **[F5.4] Activar y validar TMDb contra la API real.** 2026-09-07, `a08298c` y
  `40cd9b8`. Smoke en vivo 4/4, verificación en navegador con token válido y un alta real
  entrando por enriquecimiento. La corrida real encontró dos cosas: la relajación de TLS
  de [F1] culpaba a la cadena de Amazon por lo que hacía un antivirus local —se revirtió—,
  y TMDb no tenía etiqueta en el frontend. Quedó sin correr el overlay de Docker; está en
  `Backlog`.
- [x] **[F6.1] Conectar el índice local de IMDb.** 2026-09-07, `7fe6966`; índice liviano
  en `f90d764`. La política de [Q5] nombraba como primera fuente a un índice que
  producción no podía consultar; ahora puede. Busca sólo por id de IMDb, es opt-in, y una
  instalación sin índice enriquece igual que antes. El índice bajó de ~8,1 GB a ~1,1 GB
  estimados.
- [x] **[F6.2] Puntajes públicos, lado de datos.** 2026-09-07, `1f17507` y `bad682f`. IMDb
  sale del índice y se lee al mostrar; TMDb se guarda como snapshot fechado, con 30 días
  de refresco y 180 de tope contractual. Que un puntaje público nunca llegue al `rating`
  personal ahora es estructural. La presentación está entre los traspasos al frente
  visual.
- [x] **[S1] Back office de regiones y plataformas.** 2026-09-07, `63c3253` y `6ea04c7`.
  El owner decide qué mercados consulta la instancia y si los miembros pueden elegir; un
  miembro elige sólo entre los habilitados.
- [x] **[S2] Elegir la fuente de disponibilidad.** 2026-09-07, `3de406e` y ADR-0004. TMDb,
  con dos condiciones: atribución obligatoria a JustWatch y el tope de retención aplicado
  al snapshot.
- [x] **[S3] Consulta, persistencia y procedencia.** 2026-09-07, `1e0b2b7`. Snapshot
  fechado en tabla propia; `en_catalogo` no se toca y `en_plataforma` se deriva al leer.
  "No lo consultamos" nunca se presenta como "no está disponible".
- [x] **[G1] Contrato de charadas.** 2026-09-07, `ff91867`, `5f40b8c` y `2d23b39`;
  `docs/briefs/charades-v1.md`. El conteo de votos no sirve para clasificar la banda
  media, así que se automatizan sólo los extremos y el resto lo decide una persona.
- [x] **[G2] Generador y dificultad.** 2026-09-07, `72d1f31`. Generador portable —FNV-1a
  más un LCG documentado— para que el teléfono arme el mismo mazo; una dificultad puesta
  por una persona sobrevive a cualquier recálculo. La pasada de revisión está entre los
  traspasos; el juego va en [A2.4].
- [x] **[MB1] Dirección móvil.** 2026-09-07, `a8f5a32` y `50e86a7`; ADR-0005. Cliente
  autónomo, sincronización que inicia una persona y nunca borra, fusión a tres bandas.
- [x] **[MB2] Auditoría móvil, mitad medible.** 2026-09-07, `2bd43ca`. Bandeja es la única
  superficie con problemas reales; el arreglo está entre los traspasos.

### Frente: Superficie publica y despliegue

#### [D1.1] Fijar la topología privada/pública de HTTPS
**Cerrado 2026-09-01.** La receta soportada separa `inbox` (login y aplicación) de
`cartelera` (solo `/p/`, `/public/` y tres assets mínimos), ambos detrás de Nginx y
contra un único Uvicorn loopback. `--public-presentation-origin` permite ese segundo
host en la allowlist de `Host`, pero no se agrega a los orígenes de login/CSRF. Las
pruebas confirman que el host público admite una lectura anónima uniforme y rechaza el
login con `invalid_origin`.

#### [D1.2] Documentar proxy, certificado, renovación y diagnóstico
**Cerrado 2026-09-01.** `docs/deployment.md` describe bootstrap ACME sin aplicación
HTTP, certificado SAN, Nginx de dos hosts, cabeceras reenviadas sin spoofing de IP,
HSTS opt-in, ausencia deliberada de WebSocket y hook de renovación. Las plantillas de
Nginx restringen la cartelera a sus rutas/activos y quitan de los logs cualquier
capacidad. Docker, systemd, `.env` y el checklist de release usan los nuevos orígenes.

#### [D1.3] Ejecutar la validacion descartable de la receta Nginx
**Cerrado 2026-09-02.** El workflow `tests` #76 para `f3287f2` termino exitoso e
incluyo la comprobacion temporal de ambos templates con `nginx -t`. El error observado
en el run #75 correspondia a `a8009da`, anterior a `ea2b68e`, que normaliza las rutas
Windows al pedir repositorios de catalogo durante el retiro externo. La regresion queda
cubierta por `tests/test_external_retirement.py`; la ejecucion local del modulo y la
suite completa la reproducen en verde. El checklist conserva hosts separados, loopback
y renovacion como controles de release.

#### [W3] Disenar paquetes compartibles y sincronizacion entre homeservers
**Cerrado 2026-09-02.** Se dividio y cerro en tres partes para separar las decisiones
de confianza del experimento de formato. `docs/adr/0002-homeserver-package-exchange.md`
define el limite de intercambio entre owners sin servicio central; el contrato y
prototipo son offline y no abren rutas, listeners ni clientes HTTP. La implementacion
productiva queda como trabajo posterior: identidad persistida, receipts, preview privado,
firma interoperable y pairing directo requieren sus propias tareas.

##### [W3.1] Casos de uso, identidad y privacidad
**Cerrado 2026-09-02.** El intercambio aprobado es de una coleccion curada que dos
owners ya decidieron compartir, por archivo o un canal que eligieron; no hay cuenta
global, directorio, DNS, descubrimiento ni relay. Cada homeserver futuro se identifica
con un UUID aleatorio persistente, sin usuario, host o dominio. El payload excluye por
allowlist rutas, archivos, bibliotecas, disponibilidad, estado personal, procedencia,
sesiones, configuracion y enlaces remotos.

##### [W3.2] Contrato, conflictos y revocacion
**Cerrado 2026-09-02.** `docs/homeserver-package-v1.schema.json` fija el manifiesto
versionado, la coleccion portable y su integridad SHA-256. El modo manual exige confirmar
digest/origen por un canal independiente; `ed25519` queda reservado para una entrega con
JCS, claves locales, rotacion y vectores cruzados, no se simula una firma. El importador
futuro primero hara preview privado: IDs externos compatibles+tipo sugieren merge, IDs
incompatibles lo bloquean y titulo/año/director nunca fusionan solos. Un paquete es una
foto: revocarlo no borra una copia ajena y la sincronizacion/pairing quedan fuera de v1.

##### [W3.3] Prototipo descartable sin red
**Cerrado 2026-09-02.** `scripts/homeserver_package_prototype.py` construye e
inspecciona exclusivamente un `.mipkg` manual (`manifest.json` + `payload.json`): JSON
estricto, allowlist, limite de 1 MiB, digest, nombres ZIP exactos y sin extraccion.
No importa catalogos ni modifica la aplicacion. `tests/test_homeserver_package_prototype.py`
cubre ronda completa, manipulación/doble entrada y campos privados/ZIP extra rechazados.

#### [W2.1] Persistir snapshots y separar la lectura publica
Se suma la migracion de instancia v11 con `public_presentations`: guarda solo el hash
SHA-256 de una capacidad URL-safe de 256 bits y un snapshot allowlist v1 de hasta 200
obras. El router publico propio sirve unicamente `GET`/`HEAD` para `/p/{capacidad}` y
`/public/v1/presentations/{capacidad}`; no interpreta cookies, no emite sesiones y
responde `404` uniforme para capacidades inexistentes, invalidas o revocadas. La
lectura lleva `no-store`, CSP sin terceros, `no-referrer`, robots cerrados y limite de
20 en rafaga / 60 por minuto por IP+capacidad.
2026-09-01.

#### [W2.2] Dar controles privados y revocables al owner
El panel admin permite elegir una coleccion propia, previsualizar el snapshot, crear la
cartelera, refrescarla de forma deliberada y revocarla. La URL con capacidad plana se
muestra una sola vez al crearla; listados posteriores guardan solo su resumen. Todo el
flujo owner usa las rutas privadas autenticadas y CSRF existentes; la pagina publica
queda desligada de Club, del catalogo personal y de tokens privados.
2026-09-01.

#### [W2.3] Publicar una cartelera responsive y verificar el limite
La landing anonima renderiza el contrato v1 como cartelera de videoclub sin imagenes,
IDs, enlaces externos ni estado de visitante. El navegador pide el JSON con
`credentials: omit`. Las pruebas HTTP verifican allowlist profunda, aislamiento con y
sin cookie, cabeceras, revocacion y ausencia de `Set-Cookie`; la prueba Playwright
abre una instancia anonima en viewport movil y valida la cartelera completa.
2026-09-01.

#### [W1.1] Delimitar la presentacion publica y su privacidad
**Cerrado 2026-09-01.** El ADR-0001 decide que la primera superficie publica no es
Club ni un catalogo personal: es una presentacion de disponibilidad activada por un
owner, construida desde un snapshot curado y sin publicacion implicita de cuentas,
bibliotecas o colecciones. La URL lleva una capacidad URL-safe aleatoria de 256 bits de
la que el servidor conserva solo el hash; no hay slugs, listado, busqueda ni OpenAPI
publica. El contrato excluye explicitamente identidad de miembro, IDs, rutas, archivos,
inventario, estado/review/nota personales, decisiones, procedencia, imagenes y enlaces
externos. El snapshot se refresca solo por accion del owner, por lo que un cambio de
Club, scanner o catalogo no ensancha la exposicion por arrastre.

#### [W1.2] Versionar payload y operacion segura
**Cerrado 2026-09-01.** `docs/public-presentation-v1.schema.json` define la allowlist
cerrada (`additionalProperties: false`): encabezado editorial y hasta 200 obras con
titulo, titulo original, ano, tipo, generos y duracion. El transporte sera
`/p/{capacidad}` mas `/public/v1/presentations/{capacidad}`, con `schema_version: 1`;
un cambio incompatible abre v2. La respuesta de contenido usa `Cache-Control: no-store`
para que revocar sea efectivo en la siguiente consulta, sin CORS ni cookies; solo assets
sin datos del owner podran ser inmutables. El limite fijado es rafaga de 20 y 60
lecturas/minuto por capacidad+IP, con `429`/`Retry-After`; los IDs invalidos, revocados
o inexistentes responden el mismo `404` generico.

#### [W1.3] Aislar sesiones y documentar amenazas
**Cerrado 2026-09-01.** El ADR exige router y servicio propios, exclusivamente
`GET`/`HEAD`, sin importaciones de `/api/*`, `SessionCatalog`, `PrivacyService` o
`CollectionService`, sin leer ni emitir cookies y sin escrituras. Las acciones del owner
siguen privadas y protegidas por CSRF; preview tampoco usa una capacidad. El modelo de
amenazas cubre enumeracion, fuga de campos, CSRF/sesion, revocacion, abuso, tracking,
cache y XSS, con verificaciones concretas para [W2]. La configuracion soportada para
Internet separa host publico y privado; [D1] proveera la receta HTTPS. El tablero y la
hoja de ruta reflejan que [W2]/[W3] dependen de estas tres partes. No se modifico el
comportamiento de la instancia: hoy continua completamente privada por defecto.

### Frente: Busqueda, comparacion y composicion de fuentes

Diagnostico del 2026-08-26: la busqueda local principal usa titulos, aliases, IDs y
archivos; `directors` existe en el modelo pero se excluye deliberadamente de la
evidencia de identidad. Las tres fuentes externas reciben hoy casi la misma consulta:
IMDb hace una sola llamada al endpoint de sugerencias, Wikipedia busca en ingles y
espanol agregando `film`/`pelicula`, y FilmAffinity envia el texto literal. El puente de
aliases de Wikidata para IMDb se activa solo si IMDb devolvio filas pero todas quedaron
debajo del umbral; no se activa cuando la sugerencia vino vacia. Esto explica por que
agregar `Jacopetti` puede ayudar a FilmAffinity sin rescatar necesariamente IMDb o
Wikipedia. Ademas, `runSearch()` restablece el modo `browse`, por lo que editar la
consulta durante `Comparar` pierde el contexto y ejecuta una busqueda comun.

> **Corrección del 2026-09-10.** Dos de esas afirmaciones ya no son ciertas y conviene no
> volver a salir a arreglarlas: el puente de aliases de IMDb **sí** se activa con una
> respuesta vacía desde [Q3] (`imdb.py`, rama `is_empty`), y Wikipedia y FilmAffinity
> tienen desde entonces su propio reintento por alias confirmado. El contexto de
> `Comparar` lo cerró [U3]. Lo que queda en pie del párrafo es que las tres fuentes
> reciben una consulta muy parecida.

#### [B1] Mejorar el algoritmo de búsqueda y de colecciones — **cerrada 2026-09-11**

**Abierto el 2026-09-07 por decisión del owner**, que pidió priorizar esto por encima de
las integraciones externas. Es el lado de infraestructura; la presentación de las mismas
superficies es [U3], del frente visual, y las dos conviene que avancen conversando.

- **Alcance**: la calidad del resultado, no su dibujo. Ranking, evidencia de identidad,
  composición entre fuentes y cómo se arma y ordena una colección.
- **Punto de partida ya escrito**: el diagnóstico del 2026-08-26 en este mismo archivo
  (frente de búsqueda) y `docs/search-quality.md`. De las tres cosas concretas que ese
  diagnóstico nombraba, **dos ya están cerradas** y quedaron marcadas allá con una
  corrección fechada el 2026-09-10: el puente de aliases de IMDb sí dispara con respuesta
  vacía desde [Q3], y el contexto de `Comparar` lo cerró [U3]. Se anota acá porque salir a
  arreglarlas de nuevo fue el costo real de no haberlo actualizado a tiempo.
- **Lo único que queda en pie de aquel diagnóstico**: las tres fuentes externas reciben una
  consulta muy parecida. **Medido el 2026-09-11 y resultó ser mucho menos de lo que el
  diagnóstico sugería** — ver la nota de medición al final de la ficha.
  `docs/search-quality.md` está al día y no necesita corrección.
- **Herramienta que ya existe**: `movie-inbox search-lab run --enforce` mide el ranking
  productivo sin cambiarlo y es gate en CI desde v0.3.0. Cualquier cambio de algoritmo se
  mide contra él **antes y después**, o no se sabe si mejoró.
- **Criterio de cierre**: pendiente de acotar con el owner. No se abren subtareas todavía
  para no inventar alcance.
- **Invariante que no se negocia**: el gate de v0.3.0 sigue en pie — cero falsos positivos
  conocidos en auto-match. Un ranking más generoso que gane recall rompiendo eso no es una
  mejora.

**Avances del 2026-09-09 (lado infraestructura).** Cuatro arreglos de ranking, cada uno
medido con `search-lab run` antes y después, y cada uno con un caso propio en el corpus
dorado que falla si se revierte el arreglo. Un caso que pasa igual con y sin el arreglo es
decoración, así que se verificó uno por uno.

- `ad3e1e7` — un artículo compartido dejó de ser evidencia de identidad. "The Fly" y "The
  Gift" valían 0.5 de similitud por culpa de "the". Precision@5 0.933 → 1.000, casos
  estrictos 26/29 → 29/29.
- `1d38c6a` — un término de dos letras no coincidía ni con uno idéntico, porque las dos
  pruebas de subcadena arrancaban en tres caracteres y no había prueba de igualdad. "Ed"
  no encontraba nada en un catálogo con "Ed Wood". El corpus estaba ciego a esto: todos
  sus casos de título corto consultaban con año, que cae en la ruta de título exacto.
- `32461b0` — una palabra corta metida adentro de otra más larga dejó de contar como
  palabra compartida, y la comparación de respaldo pasó a medir palabras con contenido en
  vez de cadenas crudas. Buscar "The Fly" traía "M. Butterfly" (32.2) por encima de "The
  Flies" (29.0).
- `57ad234` — una consulta de una sola letra es una consulta real. "M" no se podía buscar
  por su propio título, ni siquiera agregando el año.
- `13e9aab` — la misma ancla, sobre la regla que compara la consulta entera contra el
  título entero. Era peor de lo anotado: "Age" puntuaba 82 contra "Carnage" y buscar
  "Fly" ponía "M. Butterfly" **arriba de las dos películas llamadas "The Fly"**, porque
  empataba en puntaje y ganaba el desempate alfabético.

Corpus al cierre: 30 items, 32 casos, 32/32 estrictos, todas las métricas en 1.000, cero
hits prohibidos y precisión de auto-match 1.000. **Ninguno de los cinco abre un
auto-match nuevo**: la aceptación se decide en `decide_match`, que `rank_catalog_candidates`
corre sobre todo el catálogo sin leer el gate de búsqueda. Se midió, no se supuso.

**Colecciones, 2026-09-10.** El commit `5bdf32e` arregla dos defectos independientes de la
colección [P2] que una biblioteca publica en Club, encontrados sondeando esa superficie y
reproducidos de punta a punta antes de tocarlos.

- **Publicación que fallaba en silencio.** Un archivo emparejado conserva la identidad con
  la que se emparejó hasta que cambia su huella, así que una biblioteca con dos copias de
  la misma película —una escaneada antes de que su ficha se enriqueciera— reportaba la obra
  **dos veces**. Dos items de colección con la misma clave primaria: el insert fallaba, la
  colección no se creaba nunca y la única señal era `set_share_availability` devolviendo
  `synced=False`, que está documentado como un tropiezo transitorio que el próximo escaneo
  arregla. Este era permanente. De paso corregía mal la cuenta de disponibilidad en la
  ficha: informaba una copia donde había dos.
- **Orden publicado tomado de un id interno.** La colección se numeraba por `work_key`, así
  que un estante se leía Casablanca, Alien, Blade Runner, Dune —ids de TMDb comparados como
  texto, 78 cae entre 348 y 841— y una película sin id de TMDb quedaba después de todas las
  que sí lo tenían. Peor que arbitrario: se movía, porque la clave pasa de `work:<hash>` a
  `tmdb:movie:<id>` en cuanto el enriquecimiento la encuentra, y el título saltaba de lugar
  en una colección que otros ya estaban mirando. Ahora se lee alfabéticamente por el título
  que se muestra, igual que la grilla del catálogo. **Sólo para colecciones que nadie
  ordenó**: el orden de una colección curada es la declaración de quien la armó y no se
  toca.

**Colecciones curadas, 2026-09-11.** El commit `a82927e`. La mitad que faltaba de
colecciones: no la derivada de una biblioteca sino las que arma una persona.

- **Lo que se revisó y está bien**, dicho para que nadie lo vuelva a mirar: el camino de
  importación arma los items con el id normalizado —no con el crudo, que puede venir
  vacío— y los deja en el orden del archivo de origen. Ese orden **es** la declaración de
  quien importó la lista, así que se respeta, igual que la regla que quedó escrita con
  [P2]. El corte por duplicados dentro de una misma importación ya existía
  (`collection_eligible`), así que el choque de clave primaria que rompía la colección
  derivada no puede pasar por acá. Verificado corriendo el servicio de verdad.
- **Lo que estaba roto es el costo de armarla.** `possible_duplicate_candidates` compara
  una ficha contra todo el catálogo y, mientras lo hace, vuelve a calcular las claves de
  título de cada ficha del catálogo. Una vez no es nada; una vez por cada elemento de una
  lista es **todo** el costo. Perfilado sobre un catálogo de 5000 y una colección de 200:
  normalizar el catálogo una vez son 0.124 s, y la página lo hacía 200 veces — **24.9 s de
  los 28 que tardaba**, contra 2.3 s de comparación real. El 92% del tiempo era recalcular
  lo mismo.
- **Tres pantallas hacían exactamente eso**: abrir una colección, refrescar un borrador de
  importación y armar Inicio a partir de las colecciones seguidas. Inicio es la peor de las
  tres, porque las fichas de una colección seguida están mayormente **ausentes** del
  catálogo y una ficha ausente no puede cortar temprano: recorre el catálogo entero.
  Preparado una vez: **39.7 s → 2.8 s**.
- **El detalle que vale releer**: el índice es perezoso a propósito. La primera versión
  preparaba todo por adelantado y hacía más lento el caso contrario —`catalog_membership`
  devuelve apenas reconoce un id, así que quien pregunta una sola vez por una ficha que
  está en la posición 3 de 5000 habría pagado por preparar las 5000—. Las filas se calculan
  a medida que se llega a ellas y quedan cacheadas, así que el corte temprano sobrevive:
  medido en 0.2 ms, sin cambio.
- Las pruebas cuentan llamadas en vez de segundos, porque una aserción de tiempo en una
  suite mide la máquina que la corre.

**Fuentes externas, 2026-09-10.** El commit `07e12be`. Lo primero que apareció al ir a
buscar los dos defectos que el diagnóstico del 2026-08-26 nombraba: **los dos ya estaban
arreglados** por [Q2] y [Q3], y la nota nunca se actualizó. Lo que seguía siendo cierto es
que nadie medía si [Q3] había servido — el corpus de diagnóstico tenía tres casos, los tres
de IMDb, así que el reintento por alias que [Q3] le dio a Wikipedia y a FilmAffinity nunca
se ejercitó.

Servía a medias. El reintento encuentra la película y después el piso de relevancia la
descarta, porque la fila vuelve titulada en el idioma del mercado y se puntúa contra una
consulta que está en otro. Medido contra la consulta de la que salió cada reintento, con
el piso en 28:

| Consulta | Fila que encuentra | Puntaje |
| --- | --- | --- |
| Der Untergang | El hundimiento (2004) | 13.9 |
| Kimi no na wa | Your Name. (2016) | 21.5 |
| Sen to Chihiro no kamikakushi | El viaje de Chihiro (2001) | 25.5 |
| Les quatre cents coups | Los cuatrocientos golpes (1959) | 35.1 |
| Addio zio Tom | Adiós, tío Tom (1971) | 41.2 |

Sólo pasaban los cognados: el reintento rendía justo donde menos falta hacía. IMDb nunca
tuvo el problema porque su propio puente arma la fila desde la entidad de Wikidata, que se
lleva el título original con ella. Ahora un `AliasVariant` viaja con la entidad que lo
respalda y `with_alias_identity()` copia sus títulos confirmados **sólo sobre la fila cuyo
título es el que se reintentó** — una búsqueda por el alias puede devolver una página
entera, y estampar identidad sobre toda ella sería inventarla. Los tres primeros pasan a
100.

El instrumento también estaba mal: `_FALLBACK_SIGNATURES` decía que FilmAffinity no tenía
fallback propio —cierto cuando se escribió, falso desde [Q3]— así que un reintento que
disparaba se reportaba como ninguno, y de los dos fallbacks de Wikipedia reconocía uno.

- El caso nuevo de Wikipedia discrimina: sin el arreglo el gate **falla** con
  `it/wikipedia` Recall@5 en 0.000 y el motivo nombrado como el instrumento fue construido
  para nombrarlo — `discarded_by_threshold: score=23.2`, que es "la fuente la devolvió y la
  tiramos" y no "la fuente nunca la tuvo".

**FilmAffinity, 2026-09-11.** El commit `5ad2f52`, a pedido del owner: grabar las
respuestas reales para el caso de diagnóstico que faltaba. **La grabación contradijo de
entrada el escenario que estaba por escribir de memoria.** FilmAffinity no falla con los
títulos originales; lo que hace es contestar una búsqueda que resuelve a una sola película
con **la ficha de esa película en vez de un listado** — dos de los cuatro títulos que sondeé,
así que no es un caso de borde — y Movie Inbox leía esa ficha con el parser escrito para
listados.

Buscar `Sen to Chihiro no kamikakushi` devolvía ocho filas y **ninguna era la película**. Las
dos primeras eran la navegación de la propia página, tituladas "Ficha" e "Imágenes"; el
resto eran otras películas de Ghibli del carrusel de relacionadas. "Ficha" puntuaba 10.2
contra un piso de 28.0, así que FilmAffinity no aportaba nada para una consulta cuya
respuesta era lo primero que venía en lo que el sitio había mandado. `Addio zio Tom` se
comportaba igual.

La página dice de qué tipo es (`og:type` `video.` y un `og:url` que apunta a sí misma en vez
de a la búsqueda), así que ahora la lee el parser de ficha que ya existía, que recupera el
título original — el único campo que hace que una fila así puntúe contra una consulta en su
propio idioma. Medido sobre los cuerpos capturados: 10.2 → **100.0**.

El corpus gana el caso de FilmAffinity que le faltaba, así que **las tres fuentes están
medidas**. Su cuerpo es la respuesta real capturada por el `fetch_text` del propio adaptador
y recortada, y el recorte se verificó por partida doble en vez de mirarlo a ojo: con el
arreglo produce un resultado idéntico al del cuerpo completo de 117 KB, y sin el arreglo
sigue reproduciendo la falla original, así que el caso discrimina por el motivo correcto.

**Reintento por piso, 2026-09-11.** El commit `c4382da` cierra el punto anterior. La
condición era *"¿la fuente contestó?"* y tenía que ser *"¿contestó algo que sirva?"*. Un
listado de FilmAffinity para `Der Untergang` devuelve cinco películas, la mejor "El
hundimiento" a 17.4 contra un piso de 28.0 — la fuente no aportó nada y el reintento que la
recupera no corría, porque un listado no está vacío. El puente de IMDb dispara con esa
condición desde [Q3]; a las otras dos fuentes les llegó sólo la mitad.

Lo que más vale la pena anotar es de dónde salió. `docs/search-quality.md` tenía archivada
como *"limitación conocida"* la falta de casos de corpus para Wikipedia y FilmAffinity, con
el motivo: encontrar una búsqueda que volviera genuinamente vacía *"resultó más difícil de
lo esperado"* porque `gsrsearch` casi siempre devuelve algo. **Esa dificultad no era un
problema del corpus: era el defecto, escrito y no reconocido.** Una búsqueda casi nunca
vuelve vacía y vuelve inútil todo el tiempo. La nota quedó marcada como resuelta con lo que
resultó ser.

Verificado en vivo antes de escribir nada: grabar FilmAffinity para `Der Untergang` hace
seis peticiones —el listado, las cuatro de Wikidata y un reintento sobre "El hundimiento"—
y devuelve la película a **100.0** llevando "Der Untergang" como título original.

De paso, `with_alias_identity` dejó de tirar un título confirmado cuando la fuente ya había
ocupado ese campo: FilmAffinity etiqueta como español todo título que devuelve, así que una
película cuya fila viene titulada en catalán bloqueaba el título español confirmado fuera de
su propio campo. Ahora el valor desplazado cae en `alternative_titles`, que el puntaje
también lee.

- **El costo, escrito en vez de dejarlo implícito**: el reintento no cambió por disparo,
  pero ahora se dispara cada vez que una respuesta es mala en vez de sólo cuando falta. El
  presupuesto de `docs/search-quality.md` quedó actualizado con eso.
- **Diferencia de tipo que se dejó a propósito**: "Light" sigue trayendo "Moonlight", pero
  a 41.4 por similitud de caracteres en vez de a 82 por una regla que afirmaba que la
  palabra estaba ahí. Las dos cadenas son 71% iguales; esa afirmación es honesta a 41 y
  deshonesta a 82.
- **Dependencia del frente visual**: `catalog-search.js` descarta las consultas de menos de
  dos caracteres antes de salir del navegador. Mientras eso siga, la consulta de una letra
  funciona por API y por CLI pero no desde la caja de búsqueda.

**Composición entre fuentes, 2026-09-11.** El commit `bc8a2ba`. Último punto del alcance
declarado de [B1].

- **Lo que es a propósito y quedó con prueba que lo cuida**: la composición es **por
  fuente**. Cada una conserva su estante y la misma obra encontrada por dos de ellas se
  muestra dos veces, porque son dos registros de la obra y no uno. Colapsarlas tiraría el
  que haya contestado segundo. Hay una prueba que lo fija para que nadie lo "arregle" en un
  dedupe entre fuentes.
- **Lo que estaba mal es la misma obra dos veces dentro de un mismo estante.** A un
  artículo de Wikipedia se llega por dos caminos: su buscador, y una resolución por título
  exacto cuando el buscador no devolvió el título pedido. La resolución contesta con la
  `canonicalurl` del artículo; el buscador no la pedía, así que la URL se **construía** a
  partir del título — y una URL construida escribe los paréntesis de "The Fly (1986 film)"
  escapados, mientras Wikipedia los escribe literales. Dos cadenas, un artículo, y el
  dedupe las comparaba como texto. Casi toda ficha de cine está desambiguada así, y la
  resolución se dispara justo cuando la consulta está en otro idioma que el artículo.
- **Arreglado por los dos lados**: el buscador ahora pide `inprop=url`, así que la
  dirección la da Wikipedia en vez de adivinarse —confirmado contra la API en vivo, que
  devuelve los paréntesis literales—, y la clave de dedupe dejó de ser sensible a cómo está
  escapada una URL.
- **El hueco del instrumento, que es el hallazgo más útil**: `UnrecordedRequestError`
  heredaba de `Exception`, y todos los adaptadores capturan `Exception` alrededor de sus
  propias llamadas —así es como una fuente caída se convierte en un estante vacío—, o sea
  que **un fixture faltante era indistinguible de una fuente que no contestó nada**. Ya
  había costado algo: al cambiar la URL de búsqueda, el caso de Wikipedia quedó apuntando a
  una grabación que ya no coincidía y **siguió pasando**, por un camino que no fue escrito
  para ejercitar. Ahora hereda de `BaseException` para que llegue al harness, que lo captura
  por nombre. Apenas se cambió, encontró un segundo fixture viejo en las pruebas de replay.

**Medición de la consulta por fuente, 2026-09-11.** Seis títulos cuyo original no está en
español, corriendo los adaptadores de verdad contra los sitios de verdad.

- **FilmAffinity: no hay headroom.** La primera consulta supera el piso en **5 de 6**, la
  respuesta final en **6 de 6**, con 11 peticiones en total. El único que falla —
  `Der Untergang` — lo recupera el reintento por piso a un costo de 5 peticiones extra.
  FilmAffinity indexa bien los títulos originales; mandarle a propósito el título en
  español como primera consulta no compraría corrección, sólo cambiaría de lugar el gasto.
  **No se cambia la construcción de la consulta: se midió y no rendía.**
- **Wikipedia: medición inválida, no se reporta.** Devolvió `429 Too Many Requests` y los
  dos supuestos fallos de búsqueda eran eso. Vale la pena anotar por qué: el script llamaba
  a los adaptadores **directo**, salteando `ExternalSourceService`, que es justamente quien
  maneja el 429 —`rate_limited` más un cooldown leído del header `Retry-After`
  (`registry.py::_source_error_state`)—. El sistema hace lo correcto; la medición no. Y el
  abanico paralelo en/es de Wikipedia duplica el ritmo de pedidos, así que llega al límite
  antes que las otras dos.
- **Si esto se retoma**: medir Wikipedia con el registry en el medio y a ritmo bajo, o no
  medirlo. [Q3] ya le da a Wikipedia el título original como primer alias, que es
  exactamente lo que su cobertura en/es no cubre, así que la hipótesis a refutar es que ya
  esté resuelto. **Retomado y medido el 2026-09-20 en [B2.2]**: se refuta a medias.

**Cerrada el 2026-09-11, con el criterio acordado con el owner.** Once arreglos, 23
commits y cinco archivos de prueba nuevos.

El criterio no podía ser *"la búsqueda está bien"*: la calidad de búsqueda no tiene fondo y
siempre hay un defecto más si se lo busca. Es un criterio sobre **los instrumentos** — que
cualquier defecto futuro llegue necesariamente con evidencia en vez de con una opinión:

1. **Las cuatro superficies del alcance tienen al menos un caso que falla si se revierte su
   arreglo**, verificado uno por uno y no asumido. Ranking: 32 casos del corpus dorado.
   Fuentes externas: 6 casos de diagnóstico, las tres fuentes, cuatro idiomas. Colecciones:
   19 pruebas. Composición: 7 pruebas.
2. **El gate de v0.3.0 intacto**: cero falsos positivos conocidos en auto-match, precisión
   1.000. Ninguno de los once arreglos abre un auto-match nuevo; la aceptación se decide en
   `decide_match`, que corre sobre todo el catálogo sin leer el gate de búsqueda.
3. **Los dos instrumentos corren en CI**: `search-lab run --enforce` y `search-lab
   external-diagnostics --enforce`, en `.github/workflows/tests.yml`.
4. **Lo que queda sin hacer está escrito con su número y con dueño**, no implícito: ver
   [B2].

**La regla que deja escrita**, que es lo que encontró los once defectos y vale más que
cualquiera de ellos:

> Todo cambio de algoritmo se mide antes y después, y llega con un caso que **falla si se
> revierte el arreglo**. Un caso que pasa igual con y sin el arreglo es decoración.

Dos veces esa regla encontró que la documentación **ya tenía escrito el defecto sin
reconocerlo**: la "limitación conocida" de [Q3] sobre lo difícil que era hallar una
búsqueda genuinamente vacía era, en realidad, el defecto —una búsqueda casi nunca vuelve
vacía y vuelve inútil todo el tiempo—, y el diagnóstico del 2026-08-26 seguía listando como
abiertos dos puntos que [Q3] y [U3] ya habían cerrado.

**Decisión tomada a propósito, que no es deuda**: `"Light"` sigue trayendo `"Moonlight"`,
pero a 41.4 por similitud de caracteres en vez de a 82 por una regla que afirmaba que la
palabra estaba ahí. Las dos cadenas son 71% iguales; esa afirmación es honesta a 41 y
deshonesta a 82.

#### [F2.1] Definir composicion, identidad y autoridad para anime
La decision del owner del 2026-08-29 se conserva: Jikan es la opcion primaria aceptada
para uso personal/no comercial, sin pedir permiso escrito a AniList por ahora, y
`anime-offline-database` es secundaria. La epica no era una sola tarea: faltaba el
contrato que evita mezclar dos bases con edades y semanticas distintas. Queda cerrado
asi:

1. **Roles**. Jikan es la fuente primaria de busqueda y metadata en vivo. Se consulta
   `/anime` para candidatos y solo despues de una seleccion se habilitan detalle y
   staff; no se multiplica el costo por cada tarjeta. `anime-offline-database` es un
   indice secundario local: aporta aliases e IDs cruzados, y puede responder con su
   propia procedencia cuando Jikan esta caido, limitado o no encuentra nada. Una fila
   offline nunca se rotula `jikan`.
2. **Identidad**. [F2.2] agrego dos campos canonicos: `mal_id` y
   `myanimelist_url`. Un `mal_id` compartido es evidencia fuerte de identidad; dos IDs
   MAL distintos son un conflicto y nunca se fusionan automaticamente solo por titulo
   y año. Direccion/staff sigue siendo descubrimiento, no identidad, igual que [Q4].
3. **Mapeo Jikan**. `title`/`title_japanese`/`title_english`, `titles` y `synonyms`
   alimentan titulo, original, ingles y aliases; no se inventa un titulo español si la
   respuesta no lo declara. `year` o `aired.from`, `synopsis`, imagen, generos y
   productores llenan sus equivalentes; `kind` es `anime`. `score`, `rank`,
   popularidad, episodios y duracion por episodio no se copian a `rating` ni a
   `duration_minutes`: esos campos locales tienen otra semantica. Staff puede aportar
   direccion solo en el detalle elegido.
4. **Autoridad/conflictos**. Se conserva la decision de [Q5]: autoridad significa
   orden de relleno, no sobreescritura. Manual/`locked_fields` gana siempre; Jikan
   llena vacios; el snapshot offline solo completa vacios, une aliases/IDs compatibles
   y nunca pisa a Jikan. Cada campo guarda la fuente y URL reales en
   `metadata_sources`. Un conflicto de identidad queda para Comparar/Curaduria.
5. **Resiliencia**. `429` respeta `Retry-After`; timeout/5xx abren cooldown visible en
   health y habilitan fallback si existe indice. Una respuesta vacia exitosa se
   distingue de un error: el indice puede buscar aliases, pero no cambia el estado de
   Jikan. Sin indice configurado, la app se degrada a las fuentes actuales.
6. **Licencia/atribucion**. Jikan se declara no oficial, no afiliado a MyAnimeList y
   responsabiliza al consumidor por respetar sus terminos; no se usaran rutas
   autenticadas. `anime-offline-database` esta bajo ODbL 1.0/DbCL 1.0: snapshot e
   indice quedan separados, reconstruibles y no empaquetados; la UI/CLI muestra
   atribucion al presentar sus datos. Esto es una restriccion de producto, no una
   opinion legal sobre usos futuros.

Fuentes verificadas el 2026-08-31: [README oficial de Jikan](https://github.com/jikan-me/jikan-rest/blob/master/README.MD),
[OpenAPI v4](https://raw.githubusercontent.com/jikan-me/jikan-rest/master/storage/api-docs/api-docs.json),
[README del snapshot](https://github.com/manami-project/anime-offline-database),
[licencia](https://github.com/manami-project/anime-offline-database/blob/master/LICENSE)
y [ultimo release](https://github.com/manami-project/anime-offline-database/releases/tag/2026-27).
El ultimo snapshot declara 41.537 entradas y 65% revisadas; el repo fue archivado el
2026-07-04, por eso es respaldo finito y no autoridad viva. Una consulta live de
control a Jikan devolvio `504` porque no pudo conectar con MyAnimeList: evidencia
concreta de que [F2.3] no es optimizacion prematura. Este item cierra el diseño; la
identidad, red y UI ya comenzaron a materializarse en [F2.2], mientras que el indice
offline sigue separado en [F2.3].
2026-08-31.

#### [F2.2] Integrar Jikan como fuente de anime en vivo
Jikan queda integrado como cuarta fuente, conservando `mal_id` y
`myanimelist_url` como identidad canonica de punta a punta. La busqueda usa una sola
consulta liviana; al seleccionar un candidato se permiten solamente detalle y staff,
con un maximo de dos llamadas adicionales. Staff aporta direccion solo para roles
`Director` y una falla en esa consulta no descarta el resto de la ficha.

La resiliencia es por fuente: `429` respeta `Retry-After`, mientras timeout y `5xx`
abren cooldowns acotados. Health expone estado, codigo, vencimiento y segundos hasta
el reintento; las respuestas fallidas no entran al cache. En la interfaz, Jikan tiene
estanteria y estados propios, reintento visible, atribucion y aviso de no afiliacion a
MyAnimeList. La pasada de diseño Impeccable convirtio cooldown, procedencia y fallback
en estados legibles y accesibles, sin agregar colores literales nuevos.

Quedaron cubiertos sin red: seleccion y staff, fallo parcial de staff, `429` con
`Retry-After`, timeout, `503`, health/cooldown, cache, identidad fuerte y envio de una
ficha desde navegador. Verificacion conjunta de [F2.2]-[F2.3]: 520 tests, Ruff,
formato, mypy estricto, sintaxis JavaScript y `git diff --check` en verde.
2026-08-31, commit `322d741`.

#### [F2.3] Construir indice offline de anime y fallback
Se incorporo `movie-inbox anime-dataset sync/stats/lookup` para construir de forma
atomica un SQLite separado y versionado desde un JSON/JSONL provisto por el owner. La
aplicacion no descarga ni distribuye el dataset: exige licencia ODbL/DbCL, URL HTTPS y
registra fecha, SHA-256, version y estadisticas. El indice conserva `mal_id`, IDs
cruzados, titulos y sinonimos con normalizacion Unicode y busqueda multilingue.

Con Jikan disponible, el indice solo completa aliases e IDs compatibles y conserva
la autoridad/procedencia de cada dato. Si Jikan responde vacio, `429`, `5xx` o
timeout, el resultado offline aparece como fuente propia dentro de la estanteria de
anime; nunca se rotula como Jikan. La activacion es opt-in por
`--anime-offline-index` o `MOVIE_INBOX_ANIME_OFFLINE_INDEX`; Docker cuenta con un
overlay de ejemplo que monta el archivo en modo solo lectura. Sin indice configurado
no hay llamadas al filesystem ni filas fantasma.

El build de control con el snapshot oficial `2026-27` proceso 41.520 entradas utiles
y omitio 17, genero 248.348 titulos/aliases y 189.506 referencias cruzadas en 7,9 s.
El indice resultante midio 77,5 MB y el snapshot de 62.331.124 bytes verifico el
SHA-256 publicado `8a63189782176fe19e00eca275288ba855ce54d6cb4d7ae97ec71450f861b1aa`.
El snapshot y el indice temporales se eliminaron despues de la medicion. Docker no
estaba instalado en el host de validacion; la estructura del overlay quedo cubierta
por una prueba automatizada.
2026-08-31, commit `322d741`.

#### [F3.1] Evaluar terminos y costo operativo de TMDb
TMDb es viable para esta app personal solo como fuente opcional. Requiere token/API
key; el uso no comercial puede usar la API sujeto a sus terminos, mientras que el
comercial necesita acuerdo escrito separado. La UI que consuma datos debe mostrar el
logo y el aviso prominente exigido: “This product uses TMDB and the TMDB APIs but is
not endorsed, certified, or otherwise approved by TMDB.” Los datos cacheados no
pueden conservarse mas de seis meses y, al terminar el uso, hay que dejar de llamar y
retirar el contenido sujeto a esos terminos. El cache de busqueda actual (15 minutos)
entra holgadamente, pero una ficha
persistida exige procedencia y una via de purga; no alcanza con llamarla “cache”.

El limite legacy de 40 requests cada 10 segundos ya no es el contrato; la
documentacion publica describe un techo aproximado de 40 requests por segundo que
puede cambiar, exige respetar `429` y recomienda backoff. El costo funcional se acota
con busqueda liviana y detalle bajo demanda, usando `append_to_response` cuando
corresponda. Una key nunca viaja al navegador, logs, export ni respuestas grabadas.

Fuentes oficiales verificadas el 2026-08-31: [terminos de API](https://www.themoviedb.org/api-terms-of-use),
[autenticacion](https://developer.themoviedb.org/v4/docs/authentication-application) y
[rate limiting](https://developer.themoviedb.org/docs/rate-limiting). Decision:
**apto con condiciones**, nunca default; [F4] debe resolver secretos/activacion antes
de implementar [F5]. Investigacion de terminos, no asesoramiento legal.
2026-08-31.

#### [F3.2] Comparar campos y decidir la integracion de TMDb
La evaluacion se hizo contra el contrato sintetico del proyecto, sin catalogos
personales ni una key prestada. La matriz resultante es:

| Familia | Aporte TMDb | Autoridad/transformacion acordada |
| --- | --- | --- |
| Identidad | `id`, IMDb y Wikidata externos | `tmdb_id` propio; IDs cruzados validan, uno divergente bloquea auto-merge |
| Titulos | original, localizado, traducciones y alternativos | une aliases; IMDb/Wikipedia conservan el orden de [Q5]; nunca traduce texto libre |
| Descripcion | `overview` localizado | Wikipedia primero; TMDb solo llena vacio antes del snippet IMDb/FilmAffinity |
| Estructurados | fecha, runtime, generos, pais e idioma original | normalizar vocabularios; llena vacios, no pisa manual ni `locked_fields` |
| Creditos | cast y crew con roles | mapear roles conocidos; personas nunca son evidencia de identidad |
| Imagenes | poster y backdrop por idioma/tamaño | candidato principal para `backdrop_image`; conservar URL/procedencia TMDb |
| Puntaje publico | `vote_average`/conteo | fuera de alcance: nunca se copia al `rating` personal |

La API documenta busqueda por titulos originales, traducidos y alternativos; detalle
localizable, traducciones, creditos e IDs externos cubren huecos reales de las fuentes
actuales. Referencias: [busqueda de peliculas](https://developer.themoviedb.org/reference/search-movie),
[idiomas](https://developer.themoviedb.org/docs/languages),
[detalle](https://developer.themoviedb.org/reference/movie-details),
[traducciones](https://developer.themoviedb.org/reference/movie-translations),
[creditos](https://developer.themoviedb.org/reference/movie-credits) e
[IDs externos](https://developer.themoviedb.org/reference/movie-external-ids).

Corpus de aceptacion transferido a [F5]: `Addio Zio Tom` prueba original/aliases e ID
IMDb; `Fanny & Alexander`, equivalencia de `&`/`and`; `Verano 1993 (2017)`, que el año
interno del titulo no desplace al año de estreno; y un homonimo movie/TV, que el tipo
no se pierda. [Q2]-[Q3] ya resolvieron localmente las dos primeras formas de variacion
y [Q4] la ambiguedad del año; TMDb debe recibir titulo/año/idioma estructurados y no
reimplementar ese parser. No se hizo una llamada live porque toda llamada exige key:
la comprobacion empirica queda como criterio de [F5], despues de [F4], con respuestas
grabadas sin secretos.

**ADR**: integrar TMDb de forma opt-in mediante [F5]. No reemplaza a las tres fuentes
actuales ni a [F2]; complementa campos con la politica fill-only de [Q5]. Esta decision
cierra [F3] y separa correctamente investigacion de implementacion.
2026-08-31.

#### [F4.1] Definir alcance, activacion y ciclo de vida de credenciales externas
La credencial de una fuente pertenece a la **instancia**, no a cada miembro: el owner
acepta los terminos y administra cuota, atribucion y retirada para todos los catalogos
servidos por ese proceso. La configuracion base sigue usando solo fuentes sin secreto;
una fuente con key se registra unicamente cuando su credencial valida esta presente.
Esto evita cuentas obligatorias y garantiza que una instalacion sin TMDb mantenga el
comportamiento actual.

Los secretos viven solo en archivos del servidor y en memoria del proceso. No se
aceptan como valor literal de CLI, variable con el token, formulario web, SQLite,
catalogo, export, fixture o log. La variable de entorno opcional contiene solamente la
ruta al archivo. El estado observable se reduce a `configured`/`not configured`, nunca
devuelve parte de la key.

Quitar la credencial desactiva las llamadas en el siguiente arranque, pero no borra
silenciosamente metadata ya incorporada. [F5] debe marcar toda contribucion persistida
con procedencia `tmdb` y proveer una retirada explicita y auditable. Esa operacion no
puede tocar valores manuales, campos bloqueados ni datos que otra fuente tambien
respalde; desactivar y purgar son decisiones distintas. Con esto quedan resueltas las
decisiones que bloqueaban la implementacion y [F5] puede recibir la credencial por
inyeccion sin conocer archivos ni variables de entorno.
2026-08-31, commit `96f07fb`.

#### [F4.2] Implementar ingreso seguro y opt-in de TMDb por instancia
`ExternalSourceCredentials` mantiene el API Read Access Token fuera del `repr` y de la
igualdad de `ViewerConfig`. `movie-inbox serve` acepta
`--tmdb-read-access-token-file` o la ruta
`MOVIE_INBOX_TMDB_READ_ACCESS_TOKEN_FILE`, limita el archivo a 16 KiB y rechaza vacios,
multilinea o whitespace. El arranque muestra solo si la credencial esta preparada y
aclara que el adaptador pertenece a [F5]; sin archivo queda vacia y no se hace ninguna
llamada.

Docker conserva `compose.yaml` sin TMDb y agrega el overlay explicito
`compose.tmdb.example.yaml`, que monta el archivo como secret de solo lectura. `.env`
guarda solo su ruta y la guia documenta activacion/desactivacion. Cobertura de regresion:
token con newline final, ausencia, vacio, multilinea, tamaño excesivo, `repr` y salida
sin filtraciones, mas contrato del overlay. Verificado junto al gate completo: 494
pruebas unitarias, Ruff, formato, mypy estricto, `compileall` y `git diff --check`.
Docker Compose no estaba instalado en el host de trabajo, por lo que el `config` real
del overlay queda como smoke de [F5.3]/CI antes de usar una credencial voluntaria.
2026-08-31, commit `96f07fb`.

#### [F5.1] Implementar el nucleo opt-in de TMDb
El gateway se configura al crear la app: sin API Read Access Token conserva exactamente
Wikipedia, IMDb, FilmAffinity y Jikan; con token agrega `TmdbAdapter` y su entrada de
health. El secreto queda en memoria del servidor, fuera del `repr`, y se envia solamente
como `Authorization: Bearer`; nunca forma parte de URL, respuesta, cache key o log.

La busqueda usa una sola llamada `/search/multi`, filtra personas y mantiene movie/TV
como `pelicula`/`serie`. Un `tt...` usa `/find?external_source=imdb_id` y conserva el
vinculo IMDb como evidencia para que el ranking no descarte una respuesta sin titulo
parecido al identificador. Una URL TMDb directa se valida por esquema, host exacto y
ruta `/movie|tv/{id}`. El detalle se pide solo al seleccionar y agrupa en una llamada
`append_to_response`: traducciones, titulos alternativos, creditos, IDs externos,
fechas e imagenes. Mapea `tmdb_id`, IMDb/Wikidata, runtime solo de peliculas, pais,
idioma original, generos, direccion, guion, produccion, musica, reparto, poster y
backdrop; ignora deliberadamente `vote_average`/popularidad y nunca toca `rating`.

El corpus sin red cubre `Addio Zio Tom`, `Fanny & Alexander`, `Verano 1993`, `Verano
1993 (2017)`, un homonimo movie/TV, busqueda por IMDb ID y detalle de ambos tipos. En el
camino se corrigio el parser compartido: `Verano 1993 (2017)` dejaba el titulo espurio
`Verano 1993 ()`; ahora conserva `Verano 1993` y separa `2017` para el ranking. El host
publico TMDb y `image.tmdb.org` quedaron en sus allowlists; la materializacion inicial
ya conserva procedencia `tmdb`, mientras las reglas fuertes de conflicto/purga siguen
aisladas en [F5.2].

Contrato contrastado el 2026-08-31 con documentacion oficial:
[autenticacion](https://developer.themoviedb.org/docs/authentication-application),
[multi search](https://developer.themoviedb.org/reference/search-multi),
[find](https://developer.themoviedb.org/docs/finding-data),
[detalle de peliculas](https://developer.themoviedb.org/reference/movie-details) y
[detalle de series](https://developer.themoviedb.org/reference/tv-series-details).
No hubo key ni llamada live: capturas reales, atribucion visual, `429` y smoke del
corpus pertenecen expresamente a [F5.3]. Verificado con 506 pruebas unitarias, Ruff,
formato, mypy estricto, `compileall` y `git diff --check`.
2026-08-31, commit `cbc5dc7`.

#### [F5.2] Integrar identidad, procedencia y retirada de datos TMDb
`tmdb_id`/`tmdb_url` quedan como identidad fuerte de movie/TV en `decide_match`: un ID
compartido con el mismo tipo de medio (movie/tv, inferido de la URL o de `kind`) auto
matchea con confianza 1.0; un ID compartido con tipo distinto o dos IDs TMDb distintos
bloquean el merge automatico, igual que ya hacia `mal_id` para anime. `domain/models.py`
y `infrastructure/schema.py` suman `tmdb_url` como campo portable; el schema JSON sube a
v9 con migracion v8→v9 y SQLite/import-export hacen round-trip completo.

`domain/external_retirement.py` implementa `retire_tmdb_metadata()`: recorre
`METADATA_FIELDS` y solo vacia un campo cuando TMDb es su unico contribuyente
registrado; procedencia compuesta conserva el valor y solo saca `tmdb` de la etiqueta;
`locked_fields` gana siempre. `release_dates` tiene procedencia por fila, asi que sus
filas TMDb se pueden quitar sin tocar fechas de otra fuente. Si la referencia principal
(`url`/`source`) era TMDb, cae al primer enlace restante entre Wikipedia/IMDb/
FilmAffinity/Jikan o queda `local_files`/`retired`.

`application/external_retirement.py` (`TmdbRetirementService`) expone preview
(`preview_id` determinístico por hash del estado "antes"), purga con confirmacion
explicita que rechaza un preview desactualizado o un catalogo de solo lectura, historial
persistente y undo que restaura el estado exacto previo — con rollback si falla el
registro de historial o la escritura de deshacer. `web/routers/integrations.py` expone
las cuatro operaciones solo al owner bajo `/api/integrations/tmdb/retirement/*`.

**Criterio de cierre**: `tests/test_external_retirement.py` cubre preview/purga/
historial/undo sobre catalogo JSON y SQLite, catalogo de solo lectura y preview
desactualizado bloqueando la purga, rollback ante fallo de historial, conservacion de
campos manuales/bloqueados/compartidos y round-trip CSV con procedencia e identidad
TMDb intactas; `tests/test_matching.py` y `tests/test_metadata_authority.py` cubren
conflicto/coincidencia de `tmdb_id` y tipo de medio. Verificado con 533 pruebas
unitarias, Ruff, formato, mypy estricto, `compileall` y `git diff --check`.
2026-09-01, commit `0bc436c`.

#### [F5.3] Exponer TMDb con cumplimiento, resiliencia y validacion real
La estanteria y el health de TMDb quedan condicionados a la misma señal que ya usaba
el backend: `externalHealth.sources.tmdb`, presente unicamente cuando el servidor tiene
el token cargado (heredado de `/api/items` en cada carga de pagina). `catalog-search.js`
suma `isExternalSourceConfigured()`/`configuredExternalSources()` y los usa en
`requestedExternalSources()` (no se pide la fuente sin configurar), `renderManualResults()`
(la seccion ni se renderiza) y el panel admin (`renderDatabaseMenu()` en
`catalog-grid.js` solo agrega la fila TMDb si hay health). Verificado en vivo con dos
instancias reales del servidor: con token, la busqueda de "Heat" muestra la estanteria
TMDb (con error controlado por token invalido, sin crash) y la fila en `Administrar →
Fuentes externas`; sin token, ninguna de las dos aparece — cero estanteria fantasma,
cero fila fantasma. `hasExternalLink()`/`isExternalResult()` suman el host
`themoviedb.org` para que un resultado o item TMDb participe en merge/comparacion igual
que las demas fuentes.

Atribucion: `static/img/tmdb-logo.svg` es el logo oficial "blue_short" descargado de
`themoviedb.org/about/logos-attribution` (asset publico del brand kit de TMDb, pensado
para este uso). Se sirve por `/static/img/*.svg` (nuevo tipo de contenido en
`web/assets.py`, empaquetado via `pyproject.toml`) junto al aviso textual exacto
exigido por los terminos ya investigados en [F3.1]: "Este producto usa TMDb y sus APIs
pero no está avalado, certificado ni aprobado de ninguna forma por TMDb."; se renderiza
siempre que la estanteria TMDb existe, sin condicionar a que haya resultados.

Rate limit/backoff/cooldown y el TTL de cache ya eran genericos en
`external/registry.py` (`_source_error_state()`, cooldowns por `Retry-After`) y cubrian
TMDb automaticamente porque `TmdbAdapter` deja propagar `HTTPError`/`TimeoutError` sin
capturarlos; no hizo falta código nuevo, solo prueba de integracion real:
`test_tmdb_429_with_retry_after_opens_a_real_cooldown` (usa el adapter real via
`default_source_adapters("secret")`, no un fake) y
`test_search_cache_ttl_stays_far_under_the_six_month_retention_cap` (15 min contra el
tope de 6 meses de los terminos). `tests/test_external_tmdb_live_smoke.py` agrega un
smoke opt-in sobre el corpus ya recorded (`Addio Zio Tom`, `Fanny & Alexander`,
`Verano 1993 (2017)`, homonimo `Heat` movie/TV vía `tt0113277`) gateado por la variable
de entorno `MOVIE_INBOX_TMDB_LIVE_SMOKE_TOKEN`; sin ella queda `skipped`, nunca corre en
CI ni afecta el gate. El banner de arranque de `server.py` ("adapter pending F5") quedo
actualizado a texto correcto ahora que el adapter existe.

**Criterio de cierre**: `tests/test_external_tmdb.py` (cooldown real + TTL),
`tests/test_view_http.py::test_tmdb_attribution_logo_is_served_as_svg`,
`tests/test_server_cli.py` (banner actualizado) y verificacion manual en navegador de
ambos estados (configurado/no configurado) para estanteria, atribucion y panel admin.
Verificado con 540 pruebas unitarias (536 activas + 4 skipped del smoke opt-in), Ruff,
formato, mypy estricto, `compileall` y `git diff --check`.
2026-09-01.

#### [Q1] Mantener el contexto al refinar una busqueda de Comparar
`runSearch()` ahora ramifica por `collectionSearchMode` antes de resetear nada: en
`compare` reusa `searchCatalogForMerge(query)` (ya hacia busqueda local pura sin
`incomingResult`, solo no se llamaba desde aca) para refinar unicamente el catalogo
local, sin tocar `selectedManualIndex`/`manualResults` (el resultado externo fijo). En
`link` reusa `searchManual("all")` (ya evitaba `loadLocalSearchResults` fuera de modo
`browse`) para refinar solo fuentes externas, sin tocar `selectedExistingIdForSearch`/
`catalogMergeResults` (la ficha local fija). Cero resultados no saca del modo porque
ninguna de las dos funciones reusadas resetea `collectionSearchMode` por si misma.
`clearManualSearch()` (boton "Volver a la coleccion" y Escape) sigue siendo la unica
salida explicita, sin cambios.

Un segundo punto de reset independiente, no listado en el diagnostico original:
`restoreRoute()` forzaba `browse` en cada `popstate` porque el modo nunca viajaba en
la URL. Se sumaron `mode`/`link_id` a `COLLECTION_ROUTE_KEYS`; en `link` restaura con
fidelidad completa (la ficha local es un id estable); en `compare` restaura el modo y
re-busca localmente por texto, aceptando como limite conocido que el resultado externo
puntual (efimero, no tiene id estable) no se reconstruye cruzando una navegacion real
— documentado en el plan, no una omision.

Verificado con 2 pruebas de navegador nuevas (externo→local conservando el resultado
fijo hasta con cero resultados; local→externo conservando la ficha fija, incluida
navegacion atras real del browser) mas toda la suite existente sin tocar un assert:
15 pruebas de navegador, 334 pruebas unitarias, Ruff, formato, mypy y `compileall`
en verde.
2026-08-26.

#### [Q2] Hacer reproducible el diagnostico multilenguaje por fuente
El contexto `external` de Search Lab nunca ejecutaba codigo real de `external/*.py`
— puntuaba una lista de candidatos ya escrita a mano, sin paso de construccion de
consulta ni fallback. `tests/test_layering.py` prohibe importar `external` desde
`application/`, asi que el mecanismo nuevo (`search_lab/recorded_responses.py`) vive
en `search_lab/`, no ahi: parchea `fetch_text` en dos lugares, no uno —
`external.common.fetch_text` cubre IMDb/Wikipedia/Wikidata (que resuelven `fetch_text`
via los globals de `common.py` en tiempo de llamada), pero FilmAffinity hace
`from ... import fetch_text` y llama el nombre suelto, un binding independiente que
solo se corrige parcheando `external.filmaffinity.fetch_text` tambien — confirmado
leyendo como `test_external_filmaffinity.py` ya lo hace asi, no como el diseño
original del agente de plan asumia.

`search_lab/external_diagnostics.py` corre los adaptadores reales contra las
respuestas grabadas, puntua cada candidato crudo con el mismo `external_result_score`
que ya usa produccion, y distingue "la fuente no la devolvio" de "la descarto por
umbral" de "aceptada fuera del top-k" — sin reimplementar el filtro de
`registry.py::_rank_batch`. `fallback_used` sale de las URLs efectivamente pedidas
(gratis, sin instrumentar los adaptadores): confirmado que Wikipedia tiene su propio
fallback (`_resolve_title`, `redirects=1&titles=`), no solo IMDb con el puente de
Wikidata — hallazgo nuevo, no estaba en el diagnostico original. `evaluate_gate`
(antes `_evaluate_gate`, promovida publica) se reusa tal cual para el nuevo umbral
`recall_at_5`, sin duplicar "pasa si se cumple cada umbral declarado".

Corpus nuevo (`external_diagnostics_v1.json`, separado de `v1.json` — formas
incompatibles, ver el hallazgo de layering) con 3 casos reales verificados en vivo:
Addio zio Tom (dispara el puente de Wikidata solo cuando hace falta — "Goodbye Uncle
Tom" no lo necesita, ya puntua 100 directo), City of God (titulo conocido en ingles
distinto del original), y The Fly 1986 (descarta el original de 1958 y la secuela de
1989 por año, no solo por texto). Fanny & Alexander y "Verano 1993 (2017)" no
necesitaron el harness nuevo — ya pasaban contra candidatos puntuados a mano, sumados
a `v1.json` en la fase 0 de este mismo trabajo, junto con la caracterizacion del
hallazgo de `"Verano 1993"` sin calificar (ver `[Q7]` mas abajo, en el frente de
bibliotecas).

Nuevo subcomando `movie-inbox search-lab external-diagnostics --enforce`, mismo
patron que `run`/`compare`; segundo paso agregado al job `search-lab` ya existente en
CI. Verificado con 12 pruebas nuevas de la logica de diagnostico (incluida una que
parchea `urlopen` para confirmar que "corre sin red" es algo que un test realmente
verifica, no solo cierto por omision), 7 del mecanismo de respuestas grabadas
(concurrencia real via `ThreadPoolExecutor`, restauracion del parche tras una
excepcion, el caso de FilmAffinity que expuso el bug de un solo punto de parche), y 3
de cobertura CLI — mas la suite completa sin tocar un assert existente.
2026-08-26.

#### [Q7] Desambiguar un ano sin calificar dentro del titulo
Sin una referencia de titulos no hay forma de saber de antemano si un token de año
ambiguo (`"Verano 1993"`) desambigua o es parte del titulo, asi que
`parse_search_query` dejo de elegir una sola lectura: `SearchIntent` conserva la
primaria sin cambios (`.title`/`.year`, igual que siempre para "Heat 1995" y para
cualquier consulta con 0 o 2+ tokens de año) y suma `alternate_title`/
`alternate_title_key` — la lectura sin dividir — solo cuando el split fue
genuinamente ambiguo. `external_result_score` (`domain/search.py`) y
`_catalog_search_score` (`application/search_service.py`, la ruta paralela de
Catálogo/Comparar — problema y fix independientes, `_catalog_search_score` no llama a
`external_result_score`) puntúan contra las dos lecturas y toman el máximo, pero solo
si la alternativa alcanza `SearchStrategy.ambiguous_year_alternate_floor` (82.0, el
mismo corte que `text_match_score` ya usa para su nivel "contains") — sin ese piso, la
alternativa podria rescatar un candidato de año equivocado pero titulo parecido
(verificado que no lo hace: `"It 2017"` contra `it-1990` sigue en 25.0).

Criterio de cierre mas modesto que "gana el ranking": la obra real deja de
descartarse por debajo del umbral de aceptacion (13.0 → 100.0 en el caso Verano), no
necesariamente supera a un homonimo con match exacto de titulo+año (ese homonimo
sigue en 112.0, legitimamente — sin señal para preferir uno u otro, los dos quedan
visibles para revision humana, que es la invariante real). Confirmado leyendo
`domain/matching.py`/`application/library_service.py` que ninguno importa
`domain.search` — el gate de auto-match y la clasificacion real de Scanner quedan
fuera del alcance de este fix por completo, no solo en la practica sino en el codigo.

Fix chico adicional, mismo problema en otro lugar: el prefiltro de catalogos grandes
(`_catalog_search_positions`, ≥200 items, sin cobertura de tests hasta ahora) elegia
posiciones por el termino exacto mas raro de un solo pool de terminos: mezclar ahi los
terminos de la lectura alternativa arriesgaba que un termino raro solo-alternativo
(`"1993"`) ganara la seleccion y excluyera candidatos primarios legitimos que no lo
comparten. Se eligen posiciones mas raras por interpretacion por separado y se unen,
protegido con un caso nuevo de 250+ items.

Caso nuevo en el corpus dorado (`external-verano-1993-unqualified-year`, contexto
`external`) protegido por `movie-inbox search-lab run --enforce` (26→29 casos totales,
26→26 estrictos — las 3 fallas estrictas restantes son preexistentes, confirmado
corriendo el gate antes de este cambio: mismos 3 casos de identidad de remakes, sin
relacion con año). Ademas, 2 pruebas de caracterizacion de `tests/test_search.py`
pasaron a afirmar el comportamiento corregido en vez de solo documentarlo, y 2 pruebas
nuevas en `tests/test_search_service.py` (rescate vía catalogo, y el mismo rescate
cruzando el prefiltro de catalogos grandes).
2026-08-28.

#### [Q3] Planificador acotado de consultas multilenguaje
IMDb tenia un puente propio a Wikidata para rescatar resultados de baja puntuacion con
alias confirmados, pero `if (results and ...)` (`imdb.py:71-78`) cortaba en el primer
operando falso — una sugerencia vacia nunca llegaba a llamar
`fetch_wikidata_title_matches`. Wikipedia y FilmAffinity no tenian ningun mecanismo de
respaldo propio fuera del fan-out en/es existente de Wikipedia.

Diseno descartado antes de escribir codigo: una orquestacion nueva en `registry.py`
(segunda ronda de `ThreadPoolExecutor` solo para fuentes debiles). Un agente Plan
encontro 2 problemas reales verificando el codigo real: `_run_adapter` ya actualiza
`self._health` internamente sin relanzar, asi que capturar la excepcion en la ronda
nueva no evita que el estado de salud quede pisado por una race entre variantes
concurrentes de la misma fuente; y el harness de diagnostico de [Q2]
(`search_lab/external_diagnostics.py`) llama a los adaptadores directo, nunca pasa por
`registry.py` — un mecanismo ahi hubiera quedado invisible para su propio gate.

Diseno final: cada adaptador se auto-contiene, mismo patron que IMDb ya tenia.
`registry.py` no cambio en absoluto. IMDb ahora tambien dispara el puente con
sugerencia vacia, sintetizando una fila nueva por cada alias confirmado (antes solo
enriquecia filas que la sugerencia ya habia devuelto) — `fetch_wikidata_title_matches`
(`external/wikidata.py`) gano `year`/`kind` gratis, reusando `wikidata_kind`/
`wikidata_claim_year` contra `claims` ya en memoria, sin llamada de red nueva.
Wikipedia y FilmAffinity ganan un mecanismo compartido nuevo,
`external/query_variants.py::alias_variants()`: hasta 2 alias confirmados por
Wikidata como reintento cuando su propia busqueda vuelve vacia, ordenados por
capacidad de fuente (FilmAffinity prioriza `spanish_title`, Wikipedia prioriza
`original_title` porque ya cubre en/es por si solo) y con un piso de confianza
textual reusado de `EXTERNAL_RELEVANCE_THRESHOLD` — nunca traduce texto libre ni
concatena director/reparto, por construccion. "Idioma preferido de la instancia" es
la constante `PREFERRED_ALIAS_LANGUAGES = ("es", "en")`, decision explicita del owner
tras confirmar que no existe ningun mecanismo de configuracion por instancia en el
proyecto y que ningun criterio de cierre exige que sea editable.

Presupuesto explicito: maximo 2 variantes extra por fuente debil, timeout de 4s para
esas llamadas (mitad del default de 8s). Un fallo de variante nunca invalida las
demas (try/except aislado por intento) ni queda cacheado como vacio valido (la cache
de `registry.py` sigue sin tocar, con su TTL corto de 30s para vacio ya existente).

Verificado con 12 pruebas nuevas contra codigo real (sintesis de IMDb, alias/año/tipo
de Wikidata, reintento de Wikipedia/FilmAffinity, ordenamiento y piso de
`query_variants.py`), 2 pruebas de [Q2] arregladas por el mismo motivo que un gap de
fixture encontrado en esa misma tarea, y ambos gates de Search Lab en verde sin
regresiones (26/29 casos estrictos, mismos 3 preexistentes sin relacion con esta
tarea). Limitacion documentada a proposito: el corpus de diagnostico de [Q2] no gano
casos nuevos para el camino de Wikipedia/FilmAffinity — construir uno contra datos
reales resulto mas dificil de lo esperado (la busqueda de Wikipedia rara vez vuelve
genuinamente vacia contra titulos reales conocidos) y se paro la exploracion en vivo
antes de gastar mas cupo de API publica en algo no critico; la logica queda cubierta
por pruebas unitarias directas contra codigo real, no por el corpus con datos en vivo.
2026-08-29.

#### [Q4] Agregar busqueda por direccion como descubrimiento explicito
`directors: list[str]` ya existia en el modelo (poblado desde Wikidata P57 y
FilmAffinity) pero `_search_values()` lo excluia deliberadamente del buscador
principal. `"director:Jacopetti"` ahora se reconoce como su propio tipo de consulta:
`parse_search_query()` hace un early-return con `director_query`/`director_query_key`
seteados y titulo/año vacios, en vez de leerse como una consulta de titulo vacia.

Hallazgo real durante el diseño, no asumido: el primer diseño agregaba el nombre del
director como un fallback mas en la cadena de cada adaptador dando por sentado que el
resto del pipeline externo seguia funcionando. Un agente Plan verifico que no
alcanzaba: `registry.py::_rank_batch` puntua cada resultado con
`external_result_score()`, que compara texto de consulta contra TITULO — un apellido
de director no aparece en el titulo de una pelicula por diseño, y el caso real
("Jacopetti" contra "Mondo Cane") confirmo que el score cae muy por debajo del umbral
de aceptacion. Sin arreglar esto, la busqueda externa por director hubiera devuelto
cero resultados siempre, en silencio. `external_result_score()` gano un branch
explicito: en modo director, confia en el ranking propio de la fuente para cualquier
candidato con titulo reconocible, en vez de re-puntuar localmente. Localmente,
`search_catalog_items()` delega a `_search_by_director()`, una funcion separada que
nunca toca `_catalog_search_score`/`_search_values` — "nunca mezclarse con el score de
titulo" se cumple por construccion, no por un flag dentro del scoring compartido.
Ambos caminos reusan `text_match_score`/`EXTERNAL_RELEVANCE_THRESHOLD` ya existentes.

Seguridad verificada por lectura directa: `domain/matching.py` no tiene ninguna
referencia a `director`. Confirmado en vivo (servidor real, catalogo sintetico) que
dos obras distintas del mismo director no producen match ni fusion automatica, y que
`rank_catalog_candidates()`/`_candidate_query()` nunca puede emitir `director:...` por
si solo, asi que el flujo automatico de Comparar jamas entra en modo-director. IMDb
contribuye poco o nada para un nombre de director suelto (su endpoint descarta nodos
de persona, el puente de Wikidata exige un IMDb id con forma `tt...`) — documentado
como limite estructural aceptado, no perseguido con logica nueva; Wikipedia si aporta
valor real, confirmado en vivo encontrando y etiquetando la biografia del propio
director.

Toggle nuevo en Coleccion ("Buscar por direccion"), mismo patron que el checkbox
existente de fuentes externas — antepone `director:` al texto ya escrito, asi que
nadie necesita conocer la sintaxis para usarla. Verificado con 17 pruebas nuevas
(parseo, scoring en modo director, `_search_by_director`, fallback en los 3
adaptadores, seguridad de `decide_match`, etiquetado HTTP) mas un servidor real con
catalogo sintetico probado a mano: busqueda local y Wikipedia en vivo, ambas
etiquetando correctamente "coincide por direccion". Sin prueba de navegador
permanente nueva — la verificacion manual (red real, ambos caminos) ya cubrio mas
terreno que una mockeada tipica, y el cambio es un toggle mas una etiqueta, no una
maquina de estados nueva como el trabajo de modo comparar/vincular de [Q1] que
justifico cobertura Playwright nueva ahi. Suite completa, ambos gates de Search Lab,
Ruff y mypy estricto en verde sin regresiones.
2026-08-29.

#### [Q5] Definir autoridad y conflicto campo por campo
`merge_metadata_field()` (`domain/catalog.py:619-644`) es hoy "solo llena vacios" para
todo campo simple (`after = before or incoming_value`, verificado ejecutandolo): una
vez que un campo tiene cualquier valor, ninguna fuente nueva lo cambia jamas, sin
importar cual sea mas confiable — solo `locked_fields` (revisado primero, incluso
sobre un campo vacio) o una edicion manual (que no pasa por esta funcion) pueden
pisarlo. Esto choca con como suena "IMDb es autoridad" en el alcance original de la
tarea, asi que se lo señale al owner antes de diseñar nada. **Decision explicita del
owner (2026-08-29): autoridad = orden de relleno, nunca pisa lo ya completado.** La
matriz de abajo define que fuente se prueba primero cuando un campo esta vacio; el
comportamiento actual de "una vez lleno, queda asi salvo `locked_fields`/edicion
manual" no cambia.

Las 24 `METADATA_FIELDS` en 7 familias (la tarea nombraba 6; sumo "Datos
estructurados" porque duracion/paises/idiomas/genero no encajaban en ninguna de las
otras sin forzarla):
1. **Identidad** (title, original_title, alternative_titles): [F1] → Wikipedia
   (incluye lo que trae de Wikidata; ambos quedan como `source: wikipedia` en
   `metadata_sources`, nunca como `wikidata` — la unica llamada a
   `fetch_wikidata_metadata()` vive adentro de `external/wikipedia.py:316` y hereda su
   `source` — verificado por grep) → IMDb (cliente en vivo) → FilmAffinity.
   `alternative_titles` es list-field (union, nunca pisa nada) y se arma con los akas
   de [F1] filtrados por `region` a mercados hispano/anglofonos (no por `language`: en
   la prueba real contra "Heat" ningun aka tenia `language` poblado, todas se
   distinguian solo por `region`).
   - `spanish_title`/`english_title`: [F1] NO participa (`TitleLookupResult` solo
     expone `primary_title`/`original_title` como escalares) — Wikipedia (label por
     idioma via Wikidata) → FilmAffinity (`spanish_title` unicamente).
2. **Clasificacion** (year, kind): [F1] → Wikipedia → IMDb. FilmAffinity no aporta
   `kind` (confirmado leyendo `filmaffinity.py`: no hay ninguna extraccion de tipo en
   todo el archivo), si aporta `year`. **Regla obligatoria**: el `title_type` crudo de
   IMDb jamas se pasa directo a `incoming["kind"]` — `domain/normalization.py::
   normalize_kind()` tiene su propio vocabulario hardcodeado, separado e incompleto, y
   nunca devuelve "sin opinion": confirme ejecutandolo que `normalize_kind("tvMiniSeries")`
   y `normalize_kind("tvEpisode")` devuelven ambos `"pelicula"` (no un error, un
   default silenciosamente incorrecto). Traduccion antes de tocar `kind`:
   `movie`/`tvMovie`/`short`/`tvShort`/`tvSpecial` → `pelicula`;
   `tvSeries`/`tvMiniSeries` → `serie`; `tvEpisode`/`tvPilot`/`videoGame`/cualquier
   otro → excluido (nunca fija el `kind` de la ficha entera a partir de un episodio
   suelto; este catalogo no trackea episodios individuales). La regla existente de que
   `kind` solo sube de `pelicula` a `{serie,anime,documental}`, nunca baja, no cambia.
3. **Datos estructurados** (duration_minutes, countries, original_languages, genres):
   `duration_minutes` ← [F1] (`runtime_minutes`, rename directo) → Wikipedia. `genres`
   ← [F1] (string separado por comas) → Wikipedia → FilmAffinity — el string de [F1]
   se une sin ningun codigo nuevo, `merge_lists`/`normalize_tags` ya hacen
   `.split(",")` sobre cualquier string crudo (`domain/catalog.py:216-223`, probado en
   vivo). `countries`/`original_languages`: solo Wikipedia hoy, ni FilmAffinity ni [F1]
   los aportan.
4. **Creditos** (producers, composers, directors, writers, cast): `producers`/
   `composers`: solo Wikipedia (FilmAffinity no los aporta, confirmado — su unico mapeo
   de nombres es `{"director": "directors", "actor": "cast"}`). `directors`/`writers`/
   `cast`: Wikipedia → FilmAffinity. [F1] no aporta nada aca (`title.crew`/
   `title.principals` quedan fuera de alcance — las medidas reales de [F1], 8,1 GB para
   2 de 7 datasets posibles, desaconsejan sumarlos sin una razon de mucho peso).
5. **Imagenes** (page_image, backdrop_image): Wikipedia → IMDb. FilmAffinity no aporta
   ninguna imagen hoy. `backdrop_image`/`tmdb_id` no tienen fuente real todavia —
   reservados para si [F3] aprueba TMDb, sin decision pendiente ahora.
6. **Fechas** (release_dates): sin cambios — ya tiene su propio mecanismo
   (`merge_release_dates`) con procedencia por fila y su propio "solo llena lo vacio"
   por subcampo, correcto y suficiente. Solo Wikipedia lo alimenta hoy.
7. **Descripcion** (description, wikipedia_extract): Wikipedia (articulo) → IMDb
   (snippet corto) → FilmAffinity (sinopsis). `wikipedia_extract` es exclusivo de
   Wikipedia por definicion.

**Identificadores cruzados, excluidos de la matriz** (wikipedia_title, wikidata_id,
tmdb_id): cada uno pertenece a una sola fuente por definicion, sin conflicto posible.

Criterio de cierre cumplido con "ADR y fixtures", no una implementacion: este repo no
tiene un formato de ADR separado (confirmado — ningun `docs/adr/` ni archivo `*adr*`
existe; el precedente real de [P1]/[Q3]/[F1] es escribir la decision como esta misma
prosa). `tests/test_metadata_authority.py` (10 tests nuevos) ejercita solo funciones
ya existentes (`merge_metadata_field`, `merge_lists`, `normalize_kind`,
`normalize_item`) con datos sinteticos — cero cambios a `domain/catalog.py` ni a
ningun camino de produccion — cubriendo las 5 categorias del cierre: vacios, listas
(incluido el genero de [F1] uniendose sin codigo nuevo), valores divergentes (la
prueba concreta de la politica elegida), fuente caida (un `incoming` normalizado sin
nada que aportar no toca el valor existente — encontre y arregle un bug real en mi
propio diseño de este fixture antes de escribirlo: llamar `merge_metadata_field` con
un diccionario armado a mano que OMITE una clave en vez de setearla en `""` hace que
`after = "" or None` de `None`, que `!= ""`, y dispara una escritura falsa atribuida a
una fuente que nunca menciono el campo — no pasa en produccion porque
`merge_into_existing` siempre normaliza `incoming` primero, asi que los fixtures
rutean por `normalize_item()` para reflejar esa precondicion real) y dato manual (dos
fixtures: bloquear un campo vacio con `locked_fields` impide incluso su primer
llenado, y el tag `source: "manual"` sobrevive intacto a un merge automatico
posterior). Un fixture extra prueba en vivo la trampa de `normalize_kind()` descrita
arriba. Fuera de alcance, explicito: decidir si una fila de una fuente corresponde a
una ficha dada (eso ya lo gobierna `domain/matching.py` y el invariante de matching
conservador de `CLAUDE.md`); escribir el codigo real que orqueste el orden de esta
matriz (trabajo de quien integre esto al catalogo real, probablemente junto con [Q6]).
2026-08-29.

#### [Q6] Crear una ficha compuesta sin altas manuales duplicadas
`CatalogService.append_item()` (`application/catalog_service.py`) solo evitaba
duplicados con igualdad exacta de id/URL y una heuristica **lexica** de solapamiento
de palabras del titulo (`possible_duplicate_candidates`) — un par entre idiomas sin
ninguna palabra en comun (ej. "El Padrino" vs "The Godfather") no disparaba nada y
creaba dos fichas sin vincular en silencio. El proyecto ya tenia el gate correcto para
esto — `decide_match()` (`domain/matching.py`, cero falsos positivos conocidos, ya
usado para auto-aceptar sin intervencion humana en Scanner y en las herramientas CLI
batch) — pero nunca se llamaba desde `/api/add`; ahi solo rankeaba candidatas para un
humano en "Comparar". `append_item` ahora corre `decide_match` contra los items
existentes antes de caer en la heuristica lexica de siempre: si acepta exactamente
uno, no crea una ficha nueva — la responde como `"strong_match"` y el router
(`web/routers/catalog.py`) la combina en la ficha existente. Todo lo que
`decide_match` no acepta sigue exactamente igual que antes (misma interjeccion
Combinar/Agregar igual/Cancelar, o alta normal).

Hallazgo real durante el diseño, verificado ejecutandolo en un REPL antes de escribir
nada: el unico metodo existente para "item existente + resultado externo"
(`CurationWorkflowService.merge()`) usa `apply_reviewed_merge()`
(`domain/merge_review.py`) — una implementacion de merge separada y distinta de
`merge_metadata_field()` (la que [Q5] ya probo). `_default_choice()` ahi decide "el
lado que tiene valor gana" **antes** de mirar si el campo esta bloqueado: un campo
`locked_fields` pero vacio en el lado sobreviviente queda con `default_choice="right"`,
nunca pide una decision humana, y `apply_reviewed_merge(left, right, "left", {})`
escribe el valor entrante encima de un campo bloqueado en silencio — reproducido tal
cual con datos sinteticos reales. Esto ya afecta `auto_resolve_duplicates()` en
produccion HOY (llama `merge(choices={})` sin ningun humano de por medio),
completamente independiente de esta tarea — quedo anotado aparte para arreglar. Por
eso mismo, el mecanismo nuevo de esta tarea (`CurationWorkflowService.auto_merge_on_add()`)
compone directo `_capture` + `merge_into_existing` + `_commit_operation`, sin pasar
nunca por `apply_reviewed_merge` — hereda historial y deshacer gratis, sin heredar ese
bug. Si el catalogo cambio entre el chequeo y la confirmacion (`CurationConflict`), cae
a un alta normal en vez de reintentar.

Verificado contra datos reales, no solo tests sinteticos: servidor real con una ficha
local "Heat" (1995, sin links), agregar el resultado de Wikipedia en español la
combino en la misma ficha (via `exact_title_year`) trayendo sinopsis completa,
reparto, generos, mas de 60 alias reales en todos los alfabetos y `wikidata_id` en una
sola llamada; agregar despues el resultado de Wikipedia en ingles combino en la MISMA
ficha otra vez (esta vez via `shared_wikidata_id`) sin tocar los campos ya llenos — dos
altas reales, una sola ficha final, sin pedir fusion manual ninguna de las dos veces.
Fuera de alcance, explicito y verificado: no todo par del mismo titulo entre fuentes se
auto-combina, solo lo que `decide_match` ya acepta — FilmAffinity nunca resuelve
`wikidata_id` (confirmado leyendo su parser), asi que un alta de "Calor" despues de
"Heat" sigue la heuristica lexica de siempre, sin cambios; cerrar ese hueco de raiz
pediria mejorar la resolucion de identidad cruzada entre fuentes, alcance mayor a esta
tarea.
455 pruebas (crecio desde 449 al empezar), mypy estricto, Ruff, `compileall` y
`git diff --check` en verde en cada fase — una de mis propias pruebas nuevas hacia una
llamada de red real de ~5s a Wikipedia hasta que la mockee igual que ya hacia la
prueba vecina.
2026-08-29.

### Frente: Tipado y capacidad de entrega

#### [T1] Primera ampliacion estricta: contratos, identidad y privacidad de Application
El gate obligatorio pasa de 18 a 28 modulos estrictos: suma contratos de repositorio y
servicios de autenticacion, miembros y privacidad. La lista queda protegida y
sincronizada entre `pyproject.toml`, PowerShell, shell y CI. El unico defecto del corte
se corrigio en la frontera compartida: `shared_watch_history()` acepta una `Sequence`
covariante en vez de exigir una lista invariante. No se agregaron ignores ni se bajo el
nivel de mypy. El diagnostico amplio de `src` baja de 174 a 173 avisos; los restantes
siguen planificados por capas en [T2-T5]. Verificado con mypy estricto sobre los 28
modulos, 334 pruebas, Ruff, formato, compileall, parser de PowerShell y
`git diff --check`.
2026-08-25, commit `4b0f19e`.

#### [T2] Tipar el resto de Application
Los servicios de catalogo, importacion, scanner, curaduria, home, busqueda y evaluacion
quedaron bajo mypy estricto. Se corrigieron contratos invariantes para aceptar
`Sequence`, se tiparon payloads de decision y procedencia, y se mantuvieron las
dependencias de infraestructura fuera de Application. Verificado sobre los 22 modulos
de la capa y sus pruebas enfocadas.
2026-08-25, commit `2114cf6`.

#### [T3] Tipar Infrastructure y External
Los repositorios, parsers y adaptadores externos quedaron alineados con los contratos
de Application. Las respuestas JSON remotas permanecen como `object` hasta validar su
forma y luego se normalizan con helpers compartidos; IMDb, Wikipedia y Wikidata ya no
suponen listas o diccionarios confiables antes de comprobarlos. Verificado sobre los 27
modulos de ambas capas y sus pruebas de red, esquema y persistencia.
2026-08-25, commit `d0f4b47`.

#### [T4] Tipar Web y CLI
FastAPI, payloads HTTP, seguridad, dependencias, routers y comandos CLI completaron el
gate. `strict = true` queda como regla global de mypy y todo `src/movie_inbox` —103
modulos de producto— pasa sin overrides por paquete ni `ignore_errors`.
2026-08-25, commit `c32c25a`.

#### [T5] Evaluar y cerrar el tipado de tests
El contrato obligatorio ahora ejecuta `mypy src/movie_inbox tests` en PowerShell, shell
y CI, protegido por una prueba de empaquetado. Los fixtures corrigen opcionales,
genericos, falsos protocolos e inputs remotos ambiguos. Los cuerpos de todos los tests
se verifican; solo se permiten helpers sin firma completa cuando imitan callbacks
dinamicos y, dentro de `tests.browser`, `attr-defined` por los recursos que
Playwright/unittest instala en `setUpClass`. No hay `ignore_errors`. Verificado sin
hallazgos sobre 139 archivos.
2026-08-25, commit `07d8850`.

**Nota 2026-12-11 (mypy local).** En la integración de las tandas del 2026-12-10/11, la
caché incremental de mypy 1.20 dio 13 errores falsos en local que desaparecen sin caché.
CI no usa caché, así que el gate no cambia; ante errores raros en local, repetir con
`--no-incremental` (o borrando `.mypy_cache`) antes de corregir código.

### Frente: Privacidad e historial Git

#### [S1] Decidir la purga del catalogo personal del historial
Lucas confirmo la purga tras verificar que `scripts/scripts/catalogv4.json` seguia
alcanzable desde `origin/master` (commits `a21314a` y `ad53ec9`) en un repositorio
publico. Decision: purgar, no conservar la historia.
2026-08-26.

#### [S2] Ejecutar y verificar la purga del historial
`git filter-branch --index-filter 'git rm -r --cached --ignore-unmatch ...'` sobre un
clon espejo aislado (nunca el repositorio de trabajo), sin abrir el archivo en ningun
momento. Backup completo (`git bundle create --all`) guardado antes de reescribir.
Verificado con `git rev-list --objects` contra las referencias reales (rama y tags,
excluyendo los refs de respaldo de `filter-branch`) que el blob queda inalcanzable.
128 commits y 5 tags (`v0.2.0`, `v0.2.1`, `v0.3.0`, `v0.4.0`, `v0.5.0`; `v0.1.0` es
anterior al archivo y no cambio) reescritos con force-push coordinado. El repositorio
de trabajo local se resincronizo (`fetch` + `reset --hard` + retag) sin perder cambios
pendientes reales, que se conservaron con `git stash` durante la resincronizacion.
- **Fuera de alcance, ejecutado aparte**: el archivo sigue en disco, sin tocar, fuera
  de Git — es dato personal real de Lucas.
2026-08-26.

#### [P1] Decidir visibilidad opcional de archivos para miembros
Decision: la regla dura se mantiene para ruta, nombre de archivo, nota y estado
operativo del escaneo — ninguno de los cuatro se expone jamas en una vista compartida,
sin excepcion para el owner, exactamente como ya fija el invariante de `CLAUDE.md`. Se
aprueba un unico carve-out acotado: el admin puede elegir compartir, como una coleccion
de Club mas (mismo mecanismo que ya usan las colecciones seguibles), los titulos que el
escaneo local marca `en_catalogo` — disponibilidad fisica derivada, nunca el archivo o
la ruta que la origino. Contrato exacto para implementar, en [P2].
2026-08-29.

#### [P2] Compartir disponibilidad fisica como coleccion de Club (contrato de [P1])
El admin puede activar, por biblioteca, "compartir disponibilidad" — publica una
coleccion de Club de solo lectura con los titulos confirmados y disponibles de esa
biblioteca, regenerada automaticamente en cada recorrido aplicado. El diseño original
(basado en `AvailabilityService.decorate_items()`, ya usado para decorar el catalogo
personal) se abandono por completo: reproduje yo mismo, con datos sinteticos, que
dejaba pasar `_availability.sources` (con `library_id`/`library_name`) intacto a traves
del allowlist de nivel superior de `normalize_collection_item()`, y que copiar un item
compartido al catalogo personal dejaba un `_availability` obsoleto y contradictorio.

El diseño final evita esa superficie de fuga por construccion en vez de filtrarla
despues: `LibraryRepository.availability_records()` (ya existente, usado hoy solo por
`AvailabilityService`) ya devuelve exactamente lo seguro —
`work_identity(item)` (`domain/libraries.py`, docstring propio: "catalog-independent
evidence that can be shared safely") como `identity`, con `library_id`/`library_name`
como claves **hermanas**, nunca mezcladas adentro. `collection_item_from_availability_record()`
(`domain/collections.py`) arma el item de coleccion solo a partir de `identity` +
`work_key` (id estable entre recorridos), sin tocar jamas `library_id`/`library_name`.
De paso cerre una fuga latente e independiente: `COLLECTION_ITEM_FIELDS` heredaba
`_availability` de `SHARED_CATALOG_FIELDS` (pensado para un llamador distinto y ya
seguro que reconstruye un sub-dict limpio) — cualquier item de catalogo personal con
`_availability` poblado habria pasado ese bloque intacto por cualquier otro camino que
use `normalize_collection_item()`. Ahora excluido explicitamente.

`curated_collections` gana `derived_library_id` (columna nueva anulable, FK a
`media_libraries` con `ON DELETE CASCADE` — confirmado en vivo que borrar la biblioteca
borra en cascada la coleccion derivada y los seguidores de otros usuarios, comportamiento
correcto y ahora cubierto por un test dedicado). `source_kind` sigue siendo `'user'`
para estas: cambiar el CHECK constraint existente habria pedido el "recrear tabla" de
12 pasos que SQLite exige y que este repositorio nunca uso en 9 migraciones — confirmado
en vivo que `ALTER TABLE ... DROP CONSTRAINT` ni siquiera es sintaxis valida. Insertar
`""` (el default del dataclase) en esa columna FK anulable tampoco es lo mismo que
`NULL` — confirmado en vivo que SQLite valida `""` como un valor real y lo rechaza —
asi que todo punto de escritura convierte `"" → None` explicitamente.

Dos bugs reales, no hipoteticos, encontrados durante la implementacion (no en el
diseño) y arreglados antes de escribir un solo test que los cubriera:
1. `library_repository.py::_library(row)` es un constructor explicito campo por campo,
   sin comodin. Sin mapear la columna nueva, toda lectura de una biblioteca volvia con
   el default del dataclase (`False`) sin importar lo que dijera la base — y como
   `update_library()`/`set_active()` cargan-y-reconstruyen via `dataclasses.replace()`,
   **cualquier edicion no relacionada (renombrar, tocar el horario) reiniciaba en
   silencio el flag de compartir a apagado**. Reproducido y arreglado antes de escribir
   el test que lo prueba.
2. El gancho nuevo en `execute_run()` (justo despues de que `complete_run()` termina
   bien, todavia dentro del mismo `try`) tenia que capturar `Exception` ancho, no
   `CollectionRepositoryError` como en el borrador original. Traze que el `except
   Exception` de mas afuera de `execute_run()` llama `_fail_run()` → `complete_run()`
   una segunda vez con la foto vieja (pre-recorrido) de la biblioteca — el `UPDATE
   library_scan_runs` tiene guarda (`WHERE status='running'`, no-op en la segunda
   llamada) pero el `UPDATE media_libraries` que sigue no tiene ninguna, y pisaria sin
   condicion `verified_at`/`last_scan_at`/`status` con los valores viejos, revirtiendo
   un recorrido que ya habia terminado bien. Un test nuevo fuerza una excepcion que NO
   es `CollectionRepositoryError` durante el sync y confirma que el estado de la
   biblioteca sobrevive intacto.

Frontend: los 3 controles (activar/desactivar, titulo, descripcion opcional) viven
juntos dentro de "Opciones avanzadas" — mismo `<details>` que ya aloja las reglas de
exclusion de [L1] — con un unico guardado (`saveLibraryShareSettings`, mismo patron
secuencial que `saveLibraryExclusionRules`). El borrador original separaba un checkbox
en la tarjeta (guardado al toque) de los campos de texto en el dialogo (guardados recien
al enviar) — dos mecanismos de guardado independientes para el mismo estado, con una
ventana real donde uno pisaba al otro; se unifico antes de implementar. Deliberadamente
no anidado en `libraryAutomationControl()`, que se esconde entero para bibliotecas con
`schedule === "manual"` (el caso mas comun de uso personal) porque solo controla la
automatizacion del recorrido, sin relacion con compartir disponibilidad.

Verificado en vivo contra un servidor real, no solo con pruebas unitarias: biblioteca
creada, recorrido de prueba + aplicado, archivo confirmado via la cola del escaner,
"compartir disponibilidad" activado con el campo de titulo en blanco (confirma que cae
al nombre de la biblioteca) — la respuesta real de `/api/collections` contenia
unicamente `title`/`year`/`kind`/`file_count` del item, cero `library_id`, cero
`library_name`, cero ruta, cero nombre de archivo, en ningun lugar del payload.
Desactivar despublica (`visibility: "private"`) sin borrar la coleccion ni sus
seguidores.

Suite completa (477 pruebas, crecio desde 463 al empezar) + mypy estricto + Ruff +
`compileall` + `git diff --check` en verde en cada una de las 4 fases (esquema+dominio,
repositorio, aplicacion, web+frontend). `CLAUDE.md` invariante #4 actualizado con la
excepcion exacta y acotada que aprobo el owner. Fuera de alcance, explicito: editar
titulo/descripcion de cualquier OTRA coleccion (builtin/import) — esta tarea construyo
la primera capacidad de edicion de colecciones del proyecto, deliberadamente acotada a
colecciones derivadas de una biblioteca; exponer `derived_library_id` en cualquier
respuesta HTTP (queda interno); el bug ya reportado aparte de `apply_reviewed_merge`
(no relacionado).
2026-08-31.

### Frente: Enriquecimiento Wikidata

#### [E6] Extraer campos gratis del Wikidata ya descargado
La opción B incorpora los cinco campos acordados: `duration_minutes` desde P2047,
`countries` desde P495, `original_languages` desde P364, `producers` desde P162 y
`composers` desde P86. Duración es un entero positivo opcional en minutos; los otros
cuatro campos son listas multivalor. La extracción reutiliza la entidad y el batch de
labels existentes, respeta rangos preferidos, convierte minutos/segundos/horas y no
entra en la evidencia de identidad ni en el ranking de búsqueda.

Los campos atraviesan `CatalogItem`, procedencia y bloqueos, merge manual/automático,
API, importación y exportación. El contrato portable migra de JSON v6 a v7 con defaults
sin pérdida y SQLite migra de v4 a v5 con una columna nullable para la duración; las
listas reutilizan `metadata_values`. Verificado con 325 pruebas unitarias, 13 pruebas
reales de navegador, Ruff, mypy, compilación y Search Lab en verde.
2026-08-24, commit `9f9ebb2`.

### Frente: Cierre de coherencia de interfaz (v0.5.0)

Los 4 hallazgos que dejo el gate de cierre de Fase 5 (critica del 2026-08-22, 29/40)
tenian un ranking de mas simple a mas dificil. Los 2 mas dificiles (historial/deshacer
de Scanner, desambiguar duplicados) ya estan cerrados — ver `docs/roadmap.md` y las
entradas fechadas 2026-08-22 en `prompt-movie-inbox.md`. Los 2 mas simples y el caso
borde que la fase de desambiguacion dejo explicitamente pendiente quedaron cerrados en
este incremento. Los 4 se agrupan aca como el contenido de v0.5.0 (ver
`docs/roadmap.md`) — un incremento chico a proposito, para probar bien lo construido en
v0.4.0 antes de seguir.

#### [V5-1] `aria-live` en el estado de decision del comparador de fusion
- **Archivos**: `src/movie_inbox/web/static/index.dialogs.html` (lineas 276-289, el
  `<footer class="merge-comparator-footer">` del dialogo de fusion).
- **Que hacer**: envolver el `<div>` de la linea 281 (que contiene `#mergeDecisionStatus`
  y `#mergeDecisionMeta`, ambos actualizados juntos desde `core/merge.js`) con
  `aria-live="polite"` en ese mismo `<div>` — no en cada hijo por separado, para que un
  lector de pantalla anuncie un solo cambio combinado en vez de dos anuncios sueltos.
  Mismo patron que ya usa `#mergeComparatorFeedback` cuatro lineas arriba (linea 277,
  tambien `aria-live="polite"`) — copiar ese criterio, no inventar uno nuevo. Agregar
  ademas `aria-describedby="mergeDecisionStatus"` al boton `#confirmReviewedMerge`
  (linea 287) para que un lector de pantalla enfocado en el boton conozca el estado
  actual de la decision. No hace falta tocar `core/merge.js`: el contenido ya se
  actualiza via `textContent`, alcanza con marcar el contenedor una vez.
- **Depende de**: —
- **Modelo sugerido**: Chico. Dos atributos HTML, patron ya usado 4 lineas arriba en el
  mismo archivo, sin logica nueva.
- **Verificacion**: `scripts\check.ps1` en verde; confirmar a mano en el navegador que
  el atributo sobrevive despues de que `merge.js` reemplaza el `textContent` del `<div>`.
- **Cierre**: el estado combinado usa una unica region `aria-live` y el boton final la
  referencia con `aria-describedby`; cubierto por HTTP y Playwright real.
  2026-08-24, commit `ad53ec9`.

#### [V5-2] Buscador de texto libre en la cola de Curaduria
- **Archivos**: `src/movie_inbox/web/static/index.inbox-curation.html` (nav de tabs,
  lineas 2-18, agregar el input ahi), `src/movie_inbox/web/static/js/core/fields.js`
  (registrar el campo, junto a `curationQueue` en la linea 113),
  `src/movie_inbox/web/static/js/core/bootstrap.js` (wireo, junto a la linea 175),
  `src/movie_inbox/web/static/js/surfaces/inbox-curation.js` (`visibleCurationCases()`
  linea 268, nueva funcion `searchCurationQueue`), `src/movie_inbox/web/static/css/curation.css`.
- **Que hacer**: Scanner ya tiene exactamente este patron resuelto — `#scannerQueueSearch`
  (`index.inbox-scanner.html:27-30`, un `<label class="scanner-queue-search">` con
  `<span class="sr-only">` + `<input type="search">`), el estado `scannerQueueQuery`
  (`inbox-scanner.js:22`), el filtro por texto dentro de `visibleScannerQueue()`
  (`inbox-scanner.js:242-258`, normaliza con `normalizeText` y compara contra
  titulo/año/tipo/nombre de archivo/ruta/biblioteca) y `searchScannerQueue(event)`
  (`inbox-scanner.js:268-271`) wireado en `bootstrap.js:180`. Portar el mismo patron a
  Curaduria 1 a 1: agregar el mismo bloque de input (adaptando la clase a
  `.curation-queue-search` y el id a `curationQueueSearch`) dentro de
  `index.inbox-curation.html`, cerca de la nav de tabs; agregar
  `export let curationQueueQuery = "";` en `inbox-curation.js`; sumar el mismo filtro
  por texto dentro de `visibleCurationCases()` (que hoy solo filtra por
  `curationFilter`, no por texto) usando los campos disponibles de `entry.primary`
  (titulo, año, tipo) — mirar `curationQueueItem()` en la linea 394 para confirmar que
  campos trae cada `entry`; agregar `searchCurationQueue(event)` identica a la de
  Scanner; registrar el campo en `fields.js` y wirear el evento `input` en
  `bootstrap.js`, junto a `handleCurationClick`. En CSS, copiar la regla
  `.scanner-queue-search` de `scanner.css` adaptada a `.curation-queue-search` en
  `curation.css`.
- **Depende de**: —
- **Modelo sugerido**: Medio. Mecanico y con un patron de referencia completo ya
  funcionando, pero toca 5 archivos distintos.
- **Verificacion**: catalogo sintetico con varios casos en Curaduria, confirmar que
  escribir en el buscador filtra la cola igual que en Scanner, incluidos los acentos
  (`normalizeText` ya los maneja). `scripts\check.ps1` en verde.
- **Cierre**: busqueda por titulo, ano y tipo portada desde Scanner, con prueba de
  navegador que encuentra `Akira` al escribir `akira` sin acento.
  2026-08-24, commit `ad53ec9`.

#### [V5-3] Navegacion por flechas del teclado en la cola de Curaduria
- **Archivos**: `src/movie_inbox/web/static/js/surfaces/inbox-curation.js` (nueva
  `moveCurationQueueSelection`, nueva `focusSelectedCurationItem`),
  `src/movie_inbox/web/static/js/core/bootstrap.js` (wireo, junto a la linea 175),
  `src/movie_inbox/web/static/css/curation.css` (confirmar que ya alcanza con el
  `:focus-visible` de `.curation-queue-item` que el pase de `polish` de Fase 5 ya
  agrego — no deberia hacer falta CSS nuevo).
- **Que hacer**: portar `moveScannerQueueSelection`/`focusSelectedScannerItem`
  (`inbox-scanner.js:281-296`) a Curaduria, reusando el estado que ya existe ahi
  (`curationFilter`, `selectedCurationCaseId`, `visibleCurationCases()`,
  `renderCuration()`, `curationHistory` — no hace falta crear ninguno nuevo). Ojo con
  un detalle: la fila de Curaduria marca "seleccionada" con la clase `selected`
  (`curationQueueItem()`, linea 402: `` `curation-queue-item ${selected ? "selected" :
  ""}` ``), **no** `active` como en Scanner — `focusSelectedCurationItem` tiene que
  buscar `.curation-queue-item.selected`; copiar el selector de Scanner tal cual haria
  foco en el elemento equivocado (ninguno, silenciosamente, sin error visible). Igual
  que `moveScannerQueueSelection` resuelve para la pestaña "Actividad"
  (`scannerQueueFilter === "history" ? scannerHistory : visibleScannerQueue()`), la
  version de Curaduria tiene que ramificar sobre `curationFilter === "history"` con
  `curationHistory` — Scanner tuvo un bug real por olvidar esta rama (ver la entrada
  fechada 2026-08-22 en `prompt-movie-inbox.md`), no repetirlo aca. Wirear `keydown`
  sobre `fields.curationQueue` (no sobre `fields.inboxView`, que ya tiene el `click`
  generico) en `bootstrap.js`.
- **Depende de**: — (independiente de [V5-2]; si se resuelven en sesiones distintas,
  avisar de todas formas que ambas tocan `bootstrap.js` y `fields.js` para evitar un
  conflicto de merge chico).
- **Modelo sugerido**: Medio. Sin decisiones de diseño pendientes (ya se decidio aca
  duplicar el patron de Scanner adaptado, no generalizar un helper compartido — la
  cantidad de estado especifico de cada modulo no lo justifica), pero hay que prestar
  atencion a los 2 detalles señalados arriba para no introducir un bug silencioso.
- **Verificacion**: catalogo sintetico con 3+ casos en Curaduria, confirmar que las
  flechas mueven la seleccion igual que en Scanner, incluida la pestaña "Actividad".
  `scripts\check.ps1` en verde.
- **Cierre**: flechas verticales y horizontales recorren circularmente pendientes e
  historial, conservando foco sobre `.curation-queue-item.selected`; verificado en
  ambas ramas con Playwright. 2026-08-24, commit `ad53ec9`.

#### [V5-4] Señal de respaldo cuando archivo, fuente y fecha tambien empatan entre duplicados
- **Archivos**: `src/movie_inbox/web/static/js/surfaces/inbox-curation.js`
  (`curationQueueItem()` linea 394, `curationRecord()` linea 472),
  `src/movie_inbox/web/static/js/core/merge.js` (`renderMergeComparator()` linea 157,
  `mergeEntrySummary()` linea 199).
- **Que hacer**: caso borde dejado pendiente al cerrar la fase de desambiguacion de
  duplicados (ver la entrada fechada 2026-08-22 en `prompt-movie-inbox.md`): cuando dos
  casos duplicados con mismo titulo/año ademas comparten archivo local, fuente y fecha
  de alta, las 3 señales que ya se muestran no alcanzan para diferenciarlos. Si ademas
  todos los campos personales coincidieran, "Resolver duplicados claros" ya los
  fusiona solos sin que el usuario los vea — asi que este caso solo aparece cuando hay
  un conflicto real de datos personales (ej. dos puntajes distintos) y el usuario
  necesita alguna forma de saber cual fila es cual. Resolucion propuesta: cuando las 3
  señales existentes coinciden por completo entre los dos lados de un caso, agregar un
  ultimo recurso puramente posicional — "Duplicado 1 de 2" / "Duplicado 2 de 2" (o
  redaccion similar), calculado en el momento segun el orden en que ya llegan
  agrupados, sin necesidad de guardar ningun id nuevo. Mostrar esta numeracion
  unicamente cuando las 3 señales coinciden por completo — si al menos una difiere, no
  hace falta.
- **Depende de**: —
- **Modelo sugerido**: Medio. Toca los mismos 4 puntos de renderizado que la fase 1 de
  desambiguacion (mismo patron, mismo estilo de cambio aditivo), pero la regla de
  producto ya esta decidida aca.
- **Verificacion**: catalogo sintetico con 2 "Heat" identicas en archivo/fuente/fecha
  pero con rating distinto (9 y 3) — confirmar que la cola y el comparador muestran
  ahora una numeracion en vez de dos filas indistinguibles. `scripts\check.ps1` en
  verde.
- **Cierre**: el fallback `Duplicado 1 de 2` / `Duplicado 2 de 2` aparece unicamente
  cuando empatan las tres senales, en cola, detalle, titulo y resumen del comparador;
  verificado con un par sintetico de `Heat`. 2026-08-24, commit `ad53ec9`.

---

### Frente: Higiene de repositorio

Encontrado al mover `scripts/` a `codigoLegacy/` en la sesion del 2026-08-22 (ver
`prompt-movie-inbox.md`), marcado pero no tocado en su momento por estar fuera del
pedido puntual de esa sesion. Las 3 tareas son independientes entre si.

#### [H1] Borrar `check-output.txt` (salida de instalacion vieja, trackeada por error)
- **Archivos**: `check-output.txt` (raiz del repo, ~770 KB), `.gitignore`.
- **Que hacer**: confirmado leyendo el contenido — es la salida cruda de una corrida
  vieja de instalacion/tests (lineas de `pip install`, no datos personales),
  commiteada por accidente el 2026-08-10 (commit visible en `origin/master`).
  `git rm check-output.txt`; agregar `/check-output.txt` a `.gitignore` para que una
  futura corrida de `scripts\check.ps1`/`check.sh` que alguien redirija a ese nombre no
  lo vuelva a trackear.
- **Depende de**: —
- **Modelo sugerido**: Chico.
- **Nota**: ya esta en `origin/master`; borrarlo solo lo saca de commits futuros, sigue
  recuperable del historial si hiciera falta. No requiere reescribir historia.
- **Cierre**: archivo eliminado y `/check-output.txt` agregado a `.gitignore`.
  2026-08-24, commit `ad53ec9`.

#### [H2] Borrar `scripts/LICENSE` (duplicado exacto de `LICENSE`)
- **Archivos**: `scripts/LICENSE`.
- **Que hacer**: confirmado byte a byte identico a la `LICENSE` GPLv3 de la raiz
  (`diff` sin salida). Buscar primero si algo referencia esta ruta (`grep -r
  "scripts/LICENSE"` sobre el repo) — no deberia haber nada, pero confirmarlo antes de
  borrar. `git rm scripts/LICENSE`.
- **Depende de**: —
- **Modelo sugerido**: Chico.
- **Cierre**: hash identico confirmado, referencias revisadas y copia eliminada.
  2026-08-24, commit `ad53ec9`.

#### [H3] Cerrar el hueco de `.gitignore` que dejo trackeado un catalogo personal anidado
- **Archivos**: `.gitignore` (patrones `/scripts/*.json`, `/scripts/*.csv`,
  `/scripts/*.txt`).
- **Que hacer**: estos 3 patrones no alcanzan una subcarpeta anidada como
  `scripts/scripts/`, asi que `scripts/scripts/catalogv4.json` (catalogo personal
  real) quedo trackeado desde el commit `a21314a` (2026-08-01) y ya esta en
  `origin/master`. Cambiar los 3 patrones a su forma recursiva (`scripts/**/*.json`,
  `scripts/**/*.csv`, `scripts/**/*.txt`, sin la barra inicial, para que apliquen a
  cualquier profundidad) y correr `git rm --cached scripts/scripts/catalogv4.json`
  (sin `-f`, **sin abrir ni leer el archivo** — es dato personal real, la regla de
  `CLAUDE.md` aplica igual aca; el archivo sigue en disco, solo deja de trackearse).
  Revisar con `git ls-files scripts/` si este mismo hueco dejo pasar algun otro
  archivo personal anidado antes de dar la tarea por cerrada.
- **Depende de**: —
- **Modelo sugerido**: Chico — cambio de patron + `git rm --cached`, sin necesidad de
  abrir el archivo.
- **Importante, fuera del alcance de esta tarea**: esto solo detiene el tracking hacia
  adelante. El archivo sigue en el historial de git y ya llego a `origin/master` desde
  2026-08-01 — purgarlo de la historia (`git filter-repo` o similar) requiere reescribir
  historia y probablemente un force-push a un repo con datos personales ya expuestos en
  el remoto. Es una decision de Lucas, no de esta tarea — ver `docs/roadmap.md`.
- **Cierre**: patrones recursivos aplicados y el unico catalogo anidado que habia
  escapado dejo de estar trackeado sin abrirse ni borrarse del disco. La purga del
  historial sigue deliberadamente fuera de alcance. 2026-08-24, commit `ad53ec9`.

---

### Frente: Bibliotecas y curaduria

#### [L1] Reglas de exclusion configurables por biblioteca
`scan_media_files()` (`infrastructure/library_scanner.py`) ya aceptaba un parametro
`excluded_dirs` ademas de los defaults seguros (`extras`/`sample`/etc.), pero
`ManagedLibraryService.execute_run()` nunca se lo pasaba — el punto de extension existia
sin nada conectado a una biblioteca real. Un agente Plan encontro una violacion de
layering real en el primer diseño: la validacion de patrones y el predicado de
coincidencia no podian vivir en `infrastructure/library_scanner.py` si
`application/library_service.py` necesitaba reusarlos para calcular que inventario
existente quedaria oculto por una regla nueva (`tests/test_layering.py` prohibe ese
import por AST) — fueron a `domain/libraries.py`, junto a
`normalize_library_name`/`normalize_missing_ratio` que ya vivian ahi.

`domain/libraries.py` gano `validate_exclusion_pattern` (normaliza NFC, recorta,
rechaza vacio/demasiado largo/con `/` o `\`/solo asteriscos), `matches_excluded_pattern`
(NFC + casefold + `fnmatch.fnmatchcase`, nunca compila regex) y
`path_matches_excluded_pattern` (solo componentes de directorio del path relativo,
nunca el nombre de archivo) — mas `ManagedLibrary.exclusion_patterns` y
`LibraryScanRun.newly_excluded`. `library_scanner.py` cambio una sola linea (coincidencia
exacta por `matches_excluded_pattern`): como ningun nombre de `DEFAULT_EXCLUDED_DIRS`
tiene caracteres especiales de fnmatch, es un superset estricto sin cambio de
comportamiento para los defaults actuales.

Persistencia nueva: tabla `library_exclusion_rules` (schema v9, mismo patron de script
completo que v5, no el `ALTER TABLE` con branch propio de v8) con `ON DELETE CASCADE`
contra `media_libraries`, mas `library_scan_runs.newly_excluded_json`.
`replace_exclusion_rules()` (`library_repository.py`) reemplaza el conjunto completo de
forma atomica (`BEGIN IMMEDIATE`) y recibe `created_at` del llamador en vez de leer el
reloj el mismo, siguiendo la convencion ya existente en ese repositorio — encontrado por
grep antes de correr nada: un `_utc_now()` que se asumio existente ahi en realidad solo
existe en otros archivos.

El hueco de producto real que cierra esta tarea, no un simple rename: un archivo que
deja de aparecer por una regla nueva y uno borrado del disco producian exactamente el
mismo `available = 0`, sin ninguna señal que los distinga. `_classify_scan()`
(`library_service.py`) ahora separa, dentro de los items previamente disponibles no
reclamados por la corrida, cuales coinciden con una regla de exclusion vigente
(`path_matches_excluded_pattern`) — esos salen en un preview propio
(`run.newly_excluded`, mismo `PREVIEW_LIMIT` que ya usa el preview de descubiertos) en
vez de contarse en silencio como "missing" generico. Visible en el mismo dry run ya
obligatorio antes de aplicar (`queue_scan` ya bloqueaba `apply` sin una prueba exitosa
previa — reusado tal cual, sin una segunda pasada de seguridad nueva).

Endpoint nuevo `POST /api/libraries/{id}/exclusion-rules`, con forma de error propia
(`{"ok": false, "reason": "invalid_patterns", "errors": [{"pattern", "reason"}, ...]}`)
en vez de la string unica de `error_response()` — `admin-libraries.js` no podia mostrar
cual patron especifico fallo con el mecanismo existente. Frontend dentro del slot de
"Opciones avanzadas" que ya existia: alta/baja de filas, guardado como reemplazo
atomico del conjunto completo (nunca alta/baja individual contra el servidor), con
`libraryExclusionRulesErrorMessage()` leyendo el array estructurado. Verificado en
servidor real, no solo con pruebas unitarias: crear una biblioteca con una regla nueva
a la vez que se crea (el id todavia no existe hasta que responde el POST principal);
guardado persiste y una reapertura del dialogo la precarga; quitar la regla y
re-escanear recupera el archivo; volver a agregarla muestra "1 archivo ya registrado
quedo excluido por una regla" en vez de mezclarse con "missing"; un patron invalido
(`"a/b"`) se rechaza con el motivo especifico sin cerrar el dialogo ni descartar el
resto del formulario.

398 pruebas (crecio desde 393 al empezar, en 2 fases con esa cobertura nueva), mypy
estricto, Ruff (lint y formato), `compileall` y `git diff --check` en verde en cada
fase. Fuera de alcance, explicito desde el diseño: reglas a nivel de archivo individual
(solo carpetas, mismo alcance que los defaults ya tienen), alta/baja individual de
reglas por endpoints separados, un endpoint de preview sincrono aparte del dry run
existente, y una prueba de navegador Playwright nueva para este dialogo (no tenia
cobertura de ese tipo antes tampoco; verificacion manual con servidor real, mismo
criterio que [Q4]).
2026-08-29.

#### [C1] Disenar el contrato para grupos de 3+ duplicados
Hoy `build_curation_payload`/`_duplicate_cases` (`application/curation_service.py:20-76`)
descompone cualquier grupo de duplicados que ya arma `annotate_duplicate_items`
(union-find real y transitivo sobre claves `url:`/`title-year:`,
`domain/catalog.py:493-575`) en C(n,2) casos independientes por par. Un trio identico
sin ningun dato produce hoy 3 casos `duplicate` (`counts.duplicates: 3`), verificado
ejecutandolo, en vez de mostrarle al humano una sola decision.

No es solo una molestia de UX. `CurationWorkflowService.auto_resolve_duplicates()`
(`application/curation_workflow.py:191-229`) consume esa misma lista estatica de pares
y la procesa en orden con `merge(choices={})`. Traze un grupo real de 4 (dos sin dato,
`rating=9` y `rating=4` en los otros dos) par por par: heat-a+heat-b y heat-a+heat-c
fusionan sin problema (heat-a termina con `rating=9`); heat-a+heat-d es un conflicto
real (`MergeReviewError: Missing decision for protected field: rating`, 9 contra 4);
los 3 pares restantes (heat-b+heat-c, heat-b+heat-d, heat-c+heat-d) fallan con
`CurationItemNotFound` porque heat-b y heat-c ya no existen — se fusionaron en pasos
anteriores del mismo lote. Resultado: `{"resolved": 2, "needs_review": 4}`, pero de
esos 4 "needs_review" **solo 1 es un conflicto real**; los otros 3 son ruido de
referencias obsoletas. Para un grupo totalmente limpio de N la formula deterministica
(verificada ejecutando el codigo real para N=3 y N=4) es `resolved = N-1`,
`needs_review = C(N,2)-(N-1)` — coincide con el test ya existente
`test_auto_resolve_merges_an_identical_trio_down_to_one_survivor` (N=3:
`resolved=2, needs_review=1`) y con el nuevo `test_auto_resolve_on_a_quartet_with_
one_conflict_leaves_mostly_stale_reference_noise` (N=4 con un conflicto real:
`resolved=2, needs_review=4`, con la tabla completa arriba). Cuanto mas grande el
grupo, mas ruido fantasma tapa el conflicto real — y en un grupo de 3+, un campo con
valores distintos puede terminar descartado por orden de procesamiento sin que ningun
humano lo vea, en tension directa con "coincidencia dudosa = revision humana" de
`CLAUDE.md`. Ya afecta produccion hoy; esta tarea documenta el problema con precision,
no lo corrige (eso es [C2]).

**Contrato nuevo**: un caso `duplicate` deja de representar un par y pasa a representar
una **componente conexa** del grafo de aristas `pending`/`deferred` que ya calcula
`annotate_duplicate_items` en cada item (`_duplicate_refs`/`_duplicate_deferred_refs`) —
no el grupo crudo de union-find (nunca se achica) ni una lista estatica de pares.
Forma: `{id, type: "duplicate", status, reason, evidence, members: [...]}`, con
`members` (2+) reemplazando `primary`/`secondary`. Verificado con un prototipo Python
descartable (no comiteado; usa sin modificarlas las funciones reales
`curation_item_reference`, `_duplicate_evidence`, `_item_summary`, `_case_digest`) en 5
escenarios: (1) trio limpio sin decisiones, hoy 3 casos por par → nuevo 1 caso de 3
miembros; (2) grupo de 4 con 1 conflicto real pero sin decisiones aun (vista de cola,
no de auto-resolve) → sigue siendo 1 caso de 4 miembros, sigue pidiendo revision humana
porque nada se fusiono todavia; (3) cortar solo la arista A-B de un trio (una decision
`not_duplicate`) → sigue siendo 1 caso de 3 miembros, A y B quedan unidos igual via C
transitivamente — confirmado tambien con codigo real, no solo el prototipo, en
`tests/test_curation.py::test_not_duplicate_on_one_edge_of_a_trio_still_leaves_a_
connected_path`; (4) cortar las 2 aristas que tocan A → recien ahi A queda aislado y
B-C forma su propio caso de 2; (5) grupo entre archivos (mismo id crudo, `_source_file`
distinto) ya funciona hoy sin cambios a nivel de pares — confirmado con codigo real en
`tests/test_curation.py::test_cross_file_group_with_colliding_ids_is_disambiguated_by_
source_file` (3 casos por par con `ref` compuesto correctamente disambiguado hoy;
bajo el contrato nuevo colapsan a 1 caso de 3 miembros). `load_items()` ya aplana todos
los catalogos antes de anotar duplicados, asi que un grupo entre archivos ya es el caso
normal, no una excepcion a disenar aparte.

Las 2 decisiones que quedaban abiertas, resueltas aca y no delegadas a [C2]:
**evidencia** de un caso-grupo = union deduplicada (orden de primera aparicion) de
`_duplicate_evidence(a, b)` para cada arista que sigue conectando directamente a dos
miembros — un grupo de 2 da la misma lista de hoy, uno heterogeneo muestra todas las
razones en vez de una elegida al azar; **orden de la cola** (`_case_sort_key`, hoy lee
`case["primary"]["title"]`) = titulo (casefold) mas chico alfabeticamente entre todos
los miembros, generalizacion directa sin criterio nuevo.

**Correccion de encuadre**: `_case_digest(*values)` ya es variadico y ya se llama hoy
con un par pre-ordenado alfabeticamente — ya es insensible al orden, hoy, para 2
elementos, sin cambios de codigo. El id de un caso-grupo
(`_case_digest(*sorted(member_refs))`) extiende ese mismo patron a N, no inventa nada.
Esto es distinto de `merge_review_id` (`domain/merge_review.py:154-161`), que serializa
`[snapshot(left), snapshot(right)]` como arreglo — `sort_keys` ordena las claves
*dentro* de cada snapshot pero no el orden del arreglo, asi que
`merge_review_id(left, right) != merge_review_id(right, left)` en general (verificado:
dos hashes distintos con los mismos snapshots invertidos). Un borrador anterior de este
diseño asumia que un futuro "id de revision de grupo" generalizaria `merge_review_id`
— es incorrecto decirlo asi: ese hash es de **contenido** (concurrencia optimista
dentro de `merge()`, que esta tarea no toca), el id del caso-grupo es de **identidad**
(que referencias componen el caso). Si [C2] necesita un chequeo de staleness N-a-1, es
una decision propia de [C2], no algo que este diseño resuelva de antemano.

**Conexion con la tarea de fondo `task_47d7cd43`** (bug de
`apply_reviewed_merge`/`_default_choice` en `domain/merge_review.py`, encontrado
durante [Q6]: un campo bloqueado pero vacio puede quedar pisado porque el chequeo de
"que lado tiene valor" corre antes que el de `protected`/`locked_fields`):
`auto_resolve_duplicates` ya pasa por ese mismo camino hoy. Si [C2] resuelve un grupo
de N encadenando fusiones de a pares (una de las formas de implementacion que este
diseño deja abiertas), ese bug se dispara potencialmente varias veces por grupo — se
nombra aca explicitamente para que [C2] decida con conocimiento: esperar el arreglo, o
asegurarse de que su propio mecanismo de eleccion de campo para N vias no herede el
mismo orden de chequeos, igual que [Q6] evito este camino componiendo
`merge_into_existing` directo en vez de reusar `apply_reviewed_merge`.

**Cambio de contrato visible**: `counts.duplicates` pasa de contar pares a contar
grupos — con los mismos datos, un trio hoy reporta 3 y con el contrato nuevo reporta 1.
No es una regresion ni perdida de datos, es la consecuencia directa de no mostrar la
misma decision tres veces; vale una linea en el CHANGELOG cuando [C2] lo implemente.

Cumple el criterio de cierre con ADR y fixtures, no una implementacion — mismo alcance
que [Q5], sin formato de ADR separado en este repo (ver precedente citado ahi): cero
cambios a `curation_service.py`/`curation_workflow.py`/al frontend. 3 tests nuevos
sobre codigo ya existente sin ningun prototipo comiteado: el de la tabla de 4 items
arriba (`tests/test_curation_workflow.py`) y los 2 de conectividad/cross-file citados
arriba (`tests/test_curation.py`). El caso de trio limpio N=3 no se reimplementa, ya
esta cubierto por el test existente citado arriba. Fuera de alcance, explicito: la
implementacion real del contrato de grupo, el arreglo de `auto_resolve_duplicates` o de
`task_47d7cd43`, y el frontend (`inbox-curation.js`/`merge.js`) que hoy asume
literalmente 2 items ("Entrada A"/"Entrada B") — todo eso es [C2].
2026-08-30.

#### [C2] Implementar resolucion N-a-1 de duplicados
`application/curation_service.py` aplica el contrato de [C1]: cada componente conexa
de aristas pendientes/pospuestas produce un unico caso `duplicate` con `members` (2+),
ID estable por referencias ordenadas, evidencia deduplicada de todas las aristas y
orden alfabetico por el menor titulo del grupo. `counts.duplicates` cuenta decisiones
reales, no `C(n,2)` pares repetidos.

`domain/merge_review.py` suma una revision N-vias: cada campo expone el valor de todos
los miembros, permite elegir la ficha superviviente y combina listas, fechas, archivos
y disponibilidad sin escrituras intermedias. Los campos personales con valores en
conflicto siguen siendo obligatorios. En el mismo cambio se cerro `task_47d7cd43`: si un
campo vacio esta en `locked_fields`, su vacio queda como eleccion segura en vez de ser
rellenado silenciosamente por otro miembro; dos valores bloqueados distintos exigen una
decision humana.

`CurationWorkflowService.merge_group()` captura todos los miembros, valida un
`review_id` de contenido, calcula el resultado completo en memoria y recien entonces
aplica una unica transicion multi-catalogo. El historial registra `merge_group` como una
sola operacion; un fallo al escribirlo revierte todos los catalogos y Deshacer restaura
cada miembro en su posicion. Una edicion concurrente invalida la revision sin cambios
parciales. `auto_resolve_duplicates()` usa este mismo camino: un grupo limpio cuenta
como un caso resuelto y un unico conflicto deja el grupo entero intacto con
`needs_review: 1`, eliminando el ruido de referencias ya borradas de [C1]. Las decisiones
grupales (`pending`/`deferred`/`not_duplicate`) tambien son atomicas y reversibles.

La API acepta entre 2 y 50 referencias, valida su pertenencia y conserva tanto la
referencia publica (`source-N`) como la interna para no filtrar rutas ni perder
decisiones al volver a cargar la cola. `inbox-curation.js` muestra todas las fichas y
busca sobre cualquiera de ellas; `merge.js` genera selectores de superviviente y de
campo para N entradas, con estados de carga/error, foco visible, `aria-live`, textos
largos y composicion responsive. La prueba Playwright recorre un grupo de tres, cambia
el superviviente, resuelve un puntaje protegido y verifica el POST grupal.

**Cierre**: pruebas de dominio, workflow, HTTP y navegador cubren trio identico,
cuarteto con conflicto real, catalogos cruzados, rollback de historial, revision
desactualizada, decision grupal, undo y campo bloqueado vacio. Verificado con 546
pruebas (`4` omisiones opcionales), Ruff, formato, mypy estricto, sintaxis JavaScript,
detector Impeccable y `git diff --check`. 2026-09-01, commit `1d5ebc8`.

---

### Frente: Fuentes externas y especializacion de anime

La epica [F2] quedo cerrada en tres entregas: contrato de composicion [F2.1], fuente
en vivo [F2.2] e indice/fallback [F2.3]. La evaluacion [F3] se dividio
en terminos/operacion [F3.1] y matriz/decision [F3.2], ambas cerradas; su implementacion
queda aislada en [F5]. [F4] se dividio en contrato de secretos/ciclo de vida [F4.1] e
ingreso operativo seguro [F4.2], ambas cerradas. La numeracion decimal expresa partes
de una epica, no una fase adicional del roadmap. [F5] queda dividido en nucleo de
consulta [F5.1], identidad/retirada [F5.2] y cumplimiento/UX [F5.3] (las tres cerradas).
[F5] queda completo.

#### [F1] Prototipo del indice no comercial de IMDb
Comando nuevo `movie-inbox imdb-dataset sync/stats/lookup` que descarga
`title.basics.tsv.gz`/`title.akas.tsv.gz` desde `datasets.imdbws.com` y los indexa en
un `.db` SQLite propio, separado de `catalog.db` e `instance.db` — deliberadamente
desconectado del catalogo real: no toca `domain/catalog.py`, `metadata_sources` ni
ningun merge, eso es trabajo de [Q5]. Un agente Plan encontro una violacion de
layering real en el primer diseño (`application/` importando `infrastructure`/
`external` directo) — se elimino la capa `application/` por completo, siguiendo el
mismo patron que `cli/database.py`/`cli/backup.py` ya usan para herramientas sin nada
mas que inyectar. Tambien encontro que cada `sync` reconstruye el indice entero desde
cero, asi que no hace falta una tabla de migraciones — un `PRAGMA user_version` simple
alcanza (`stats`/`lookup` piden re-correr `sync` si no coincide, en vez de migrar en
el lugar), y que la descarga en si (no solo el build del indice) necesitaba el mismo
patron atomico de archivo temporal + `os.replace()` que ya usan `schema.py`/
`image_proxy.py`/`backup.py`, para que una conexion cortada a mitad de descarga no
deje un `.tsv.gz` truncado en la ruta final.

Verifique yo mismo los terminos reales de IMDb contra su Help Center (no asumidos):
la atribucion exigida es el string exacto "Information courtesy of IMDb
(https://www.imdb.com). Used with permission." — aparece en la salida de `sync` y de
`lookup` cada vez que se muestran datos reales. El uso personal para armar un indice
offline propio esta explicitamente permitido ("except for individual personal use").

Dos bugs reales que ningun test sintetico iba a encontrar, solo la corrida real contra
datos reales los mostro: (1) la cadena de certificados de CloudFront de
`datasets.imdbws.com` tiene un CA intermedio sin "Basic Constraints" marcado como
critico — Python 3.13+ activa `VERIFY_X509_STRICT` por defecto y rechaza el
handshake (confirmado que curl acepta el mismo sitio sin problema); se relaja
unicamente esa bandera, solo para este host, sin tocar cadena de confianza ni
verificacion de hostname. (2) `lookup` reventaba con `UnicodeEncodeError` imprimiendo
el primer aka fuera de cp1252 (la codepage por defecto de consola en Windows) —
`title.akas` tiene titulos en todos los alfabetos que IMDb rastrea; `main()` ahora
reconfigura `stdout` a UTF-8 antes de imprimir. Test de regresion nuevo que reproduce
el crash con un `TextIOWrapper` real en cp1252, sin depender de una consola real.

Medidas reales obtenidas (permiso explicito del owner antes de descargar, dado que el
tamaño exacto era justamente lo que faltaba medir): `title.basics.tsv.gz` 215.6 MB en
2.6s, `title.akas.tsv.gz` 488.4 MB en 5.2s — la descarga en si es rapida y barata.
12.749.320 titulos y 59.128.959 alias indexados; el build del indice tardo 1433.8s
(~24 minutos) y el `.db` resultante ocupa 8102.6 MB en disco — bastante mas grande que
los ~704 MB descargados, por el texto descomprimido mas los indices sobre ~72 millones
de filas. Verificado con `lookup --title "Heat" --year 1995` contra el indice real:
encuentra la pelicula y un episodio de TV homonimo de 1995 por separado, con docenas
de alias reales en cirilico/CJK/griego/etc. renderizando correctamente tras el fix de
codificacion.

435 pruebas (crecio desde 421 al empezar, en 3 fases mas los 2 fixes), mypy estricto,
Ruff, `compileall` y `git diff --check` en verde en cada fase — todas con datasets
sinteticos chicos, sin tocar la red; ningun test real descarga nada. Fuera de alcance,
explicito desde el diseño: tocar el catalogo real o `metadata_sources` (es [Q5]),
`title.crew`/`title.principals`/`name.basics` (solo si esta base demuestra que la
instancia los sostiene), actualizacion incremental real (cada `sync` reconstruye
entero a proposito, para medir si eso es viable a diario — 24 minutos de CPU sugiere
que en produccion conviene correrlo en un horario programado, no bajo demanda), y
locking entre procesos para `sync` corriendo a la vez que `lookup`/`stats` (riesgo
real mencionado por el agente Plan — puede fallar con `PermissionError` en Windows,
sin riesgo de corrupcion; documentado como restriccion de uso).
2026-08-29.

---

### Cerrado en sesiones anteriores

#### [E3] Reportar cobertura en `movie-inbox db info`
`show_info()` en `cli/database.py` suma 5 líneas nuevas usando `linked_sources()`/
`external_link_coverage()` de [E1]: con Wikipedia, con IMDb, con FilmAffinity, con
los 3, sin ninguno. Test nuevo en `tests/test_sqlite_repository.py` con un catálogo
sintético de 4 ítems (0/1/2/3 fuentes) que verifica las 5 líneas.
2026-08-19, commit `062f69b`.

#### [E4] Exponer cobertura en Curaduría y en `/api/items`
`build_curation_payload()` suma un bucket `partial_link` (ítems con 1 o 2 de 3
fuentes, vía `external_link_coverage()`), separado de `missing_link` (0 fuentes,
sin cambios). El router de `/api/items` ya calculaba `with_link`/`without_link`
para el log de la línea 84 pero no los incluía en la respuesta; ahora viajan bajo
una clave `links` nueva en el JSON. Test nuevo de `partial_link` en
`tests/test_curation.py` (4 ítems, 0/1/2/3 fuentes) y test HTTP nuevo en
`tests/test_view_http.py` para la clave `links` de `/api/items`.
2026-08-19, commit `062f69b`.

#### [E8] Unificar el gate de Wikipedia por título en `decide_match`
`fetch_wikipedia_by_title()`/`fetch_wikipedia_by_wikidata_title()` en
`external/wikipedia.py` pasaron de `wikipedia_match_score() >= 3` a juntar
candidatas y decidir con `decide_match` (mismo gate conservador que
`match_external_links.py`). Los 3 llamadores reales (`enrich`, `import`, el
auto-enrich en vivo de la webapp) heredan el fix sin cambios propios.
`wikipedia_match_score`/`normalize_match_text`/`strip_html` quedaron sin uso
y se borraron. 4 tests nuevos en `tests/test_external_metadata.py`.
2026-08-18, commit `d29b3bb`.

#### [E7] FilmAffinity: fetch de metadata dedicado
`fetch_filmaffinity_metadata(url)` nuevo en `external/filmaffinity.py` lee
el microdata schema.org de la ficha (género, reparto, dirección, guion,
sinopsis, título original), verificado contra una página real
(`film267267.html`, Heat 1995) capturada en vivo, no markup asumido.
Conectado en `fetch_metadata()`. La nota media del sitio está disponible en
el HTML (`content="7.5"`) pero deliberadamente no se trae: `CatalogItem.rating`
es el puntaje personal 0-10, no hay campo de "nota externa" en el schema
todavía. Primer fixture y primeros tests del archivo, en
`tests/test_external_filmaffinity.py`.
2026-08-18, commit `8176477`.

#### [S0-a..d] Search Lab: ranking intercambiable (candidato vs. baseline) — frente cerrado
Las 4 tareas planificadas en la sesión anterior se implementaron en orden en
esta sesión, cada una verificada con `scripts\check.ps1` completo (284 tests
al cierre) antes de pasar a la siguiente. `domain/search_strategy.py` nuevo:
`SearchStrategy` (dataclass congelado, 9 umbrales con nombre) +
`PRODUCTION_BASELINE`, enhebrado como parámetro opcional por
`domain/search.py`, `domain/matching.py`, `application/search_service.py` y
`application/search_evaluation.py` — comportamiento default intacto,
verificado por la suite completa sin tocar un assert. El Scanner real
(`ManagedLibraryService._classification`) también acepta estrategia, sin
cambio de comportamiento para el Scanner en producción.
`movie-inbox search-lab compare --candidate ruta.json` nuevo, con reporte
JSON y HTML de 2 columnas; probado en vivo contra el corpus dorado, no solo
con tests.

Dos correcciones reales a la especificación original del tablero, encontradas
al implementar: `SearchStrategy` tenía que ir en `domain/`, no en
`application/` como decía la tarea — `domain/matching.py` lo necesita, y
`domain/` no puede importar `application/`. Y la lógica de comparar
(`compare_search_strategies`) fue a `application/search_evaluation.py`, no a
`cli/search_lab.py`, siguiendo el mismo patrón que ya usan
`evaluate_search_corpus`/`inspect_catalog_search`. También apareció una
tercera copia del `0.72` del Scanner (en `library_service.py::review_file`,
la confirmación manual de un candidato) que la investigación original no
había visto — quedó sincronizada contra
`PRODUCTION_BASELINE.scanner_review_floor`.
2026-08-19, commits `6ddab22` (S0-a), `7f67759` (S0-b), `2dabde9` (S0-c),
`37fe6bb` (S0-d).

#### [E1] Función real de cobertura 0–3 (no booleana)
`linked_sources(item)`/`external_link_coverage(item)` nuevos en
`domain/catalog.py`, reusando `KNOWN_LINK_HOSTS`/`source_url_field`/
`trusted_external_url` ya existentes en vez de hardcodear la lista de
fuentes aparte. 3 tests en `tests/test_matching.py`.
2026-08-19, commit `362c02c`.

#### [E2] Arreglar el gate de enlaces múltiples en `match_external_links.py`
Los dos bugs descritos eran reales: el loop pasó de `has_external_link`
(salta apenas hay 1 link) a `external_link_coverage(item) >=
args.target_coverage` (flag nuevo, default 3). Y
`merge_best_candidate_per_missing_source()` reemplazó el merge de solo
`candidates[0]` — ahora agrupa candidatas aceptadas por fuente y mergea la
mejor de cada fuente que todavía falta. Primer test de extremo a extremo del
archivo: un ítem sin links con Wikipedia e IMDb aceptados en la misma
corrida termina con ambos `wikipedia_url` e `imdb_url` (antes solo uno
sobrevivía). 5 tests en `tests/test_match_external_links.py` (nuevo).
2026-08-19, commit `c56aba6`.

#### [E5] Extraer sinopsis completa de Wikipedia
El endpoint REST summary que se probaba primero no puede devolver el
artículo completo bajo ningún parámetro — es estructuralmente un resumen.
`fetch_wikipedia_metadata()` unificado para usar `action=query` con el
artículo completo como único mecanismo (sigue siendo una sola llamada de
red). `_split_wikipedia_sections()`/`_find_synopsis_section()` nuevos en
`external/wikipedia.py` ubican la sección "Argumento"/"Plot"/"Sinopsis"
aprovechando que `explaintext=1` sin `exintro=1` conserva los marcadores
`== Título ==` como texto plano — incluye el caso de subsección anidada
(`===` dentro de una `==`), confirmado en vivo contra los artículos reales
de "Heat" y "El padrino". `infer_kind_from_text`/`infer_year` siguen
recibiendo solo la intro, no la sinopsis completa, para no arriesgar una
clasificación de tipo equivocada por una mención tardía ajena al género
real de la obra. Sin cambios de frontend — cada consumidor de
`wikipedia_extract` ya trunca o es una vista de detalle que se beneficia
directamente de una sinopsis más completa. 6 tests en
`tests/test_external_metadata.py`.
2026-08-19, commit `85ed572`.

*(mover acá con fecha y commit al cerrar)*

### Frente: Inicio, búsqueda de alta y Club por personas (análisis 2026-10-21)

**Estado:** IP1 e IP2 con dirección elegida el 2026-10-26 (concepto B, mostrador con un
solo póster), implementados el 2026-10-27 (commits `413832f`, `c67f65e`, `41fdd93`, `3f88308`, `ff89435`, `2c8c3e6`). IP3 a IP8 cerrados el 2026-12-10/11 (ver «Tandas de revisión 2026-12-10/11» al principio de `Hecho`); sólo IP9 sigue abierta. IP7 a IP9 (temas de FilmAffinity): análisis en [`docs/analisis/filmaffinity-topics-2026-10-27.md`](docs/analisis/filmaffinity-topics-2026-10-27.md), con preguntas abiertas.
Análisis: [`docs/analisis/inicio-busqueda-club-personas-2026-10-21.md`](docs/analisis/inicio-busqueda-club-personas-2026-10-21.md).
Brief de IP1/IP2: [`docs/briefs/home-search-desk-v1.md`](docs/briefs/home-search-desk-v1.md); reemplaza §2.1 y §2.2 del análisis.
Implementación en `feature/home-search-desk`: prompt por tareas y olas en [`docs/briefs/home-search-desk-v1-prompt.md`](docs/briefs/home-search-desk-v1-prompt.md). Recientes provisorios en `localStorage` (contrato C2).
Prefijo `[IP]` (Inicio y Personas). IP1 e IP2 no dependen del modelo de personas.

- [x] **[IP1] Inicio como mostrador con un solo póster.** Cierre: sin carrusel izquierdo, sin autoplay y sin tabla de programación tipo Winamp; buscador a la izquierda y un único póster a la derecha (sugerencia del día, Al azar U8 y consultas de Club/VHS); estante VHS en la mitad inferior; la programación diaria queda sólo como fuente de sugerencias y las instantáneas de Hoy/Ayer se conservan sin migrar; PRODUCT.md y DESIGN.md actualizados; pruebas JS y de navegador de Inicio actualizadas y en verde.
- [x] **[IP2] Buscador de Inicio con desplegable y ampliación.** Cierre: con foco y campo vacío muestra recientes (5, borrables) y sugerencias (3 a 5); al escribir agrupa «En tu colección» y «Para agregar» (3 externos, desde 3 caracteres) usando el endpoint de U12, sin matching propio; estados «Ya la tenés», «+ Pendiente» (sólo exacta, sin duplicados posibles) y «Revisar» (nunca agrega desde Inicio); el póster sigue la fila resaltada; Enter sin selección amplía a `?view=catalog&mode=add&q=` y Atrás vuelve con la consulta; pegar un enlace reconocido devuelve un único resultado por id; `/` enfoca el buscador; pruebas de navegador de esos casos y revisión visual a 390/1280/1440/1920.
- [x] **[IP3] Modelo de persona por QID de Wikidata (backend).** 2026-12-10, `172395a`: identidad por Wikidata o TMDb e `instance.db` v27 (el v26 lo tomó [S1]); ver «Tandas de revisión 2026-12-10/11». Cierre: `instance.db` v26 con `people` y `derived_person_id`/`role`; los homónimos devuelven varios candidatos sin elegir; `domain/matching.py` sigue sin personas (prueba AST).
- [x] **[IP4] Filmografía como colección de Club.** 2026-12-10, `a02d3db`. Cierre: crear, seguir y refrescar sin mover ids de ítem; pertenencia por `catalog_membership`, nunca por créditos; payload sin `en_catalogo`, `_availability`, creador ni seguidores.
- [x] **[IP5] UI de personas (Obra | Persona, elección de homónimo, tarjeta en Club).** 2026-12-11, `4a23e98`; la mejora visual sigue en [IP5.1] (`Backlog`, 0.12.0). Cierre: prueba de navegador con dos homónimos que obligan a elegir, y mismo QID que reusa la colección existente.
- [x] **[IP6] Bajas, API v1 y Charadas.** 2026-12-10, `1012e0f`; interruptor por colección en `467568e` (2026-12-11). Cierre: prueba de que dejar de seguir no toca el catálogo, `en_catalogo` ni las copias (casos a–d); `kind`/`person` en el OpenAPI; Charadas excluye personas; el backup incluye `people`.
- [x] **[IP7] Vista previa de un tema de FilmAffinity al pegar su URL.** 2026-12-10, `aa90477` y `3160215`. Cierre: pegar una URL `movietopic.php?topic=ID` en el buscador de Inicio muestra una tarjeta de tema con título, cantidad listable y hasta 30 filas (título, año, director) con «Ya la tenés», «Te falta» o «Revisar» calculados con `catalog_membership` y el índice de U12, sin escribir catálogo ni colecciones; «Ver más» pide la página siguiente con tope de 90 fichas; un pedido por página con caché de 15 minutos y 429 anotado; el tema, su nombre y sus etiquetas no entran al matching; el parser vive en `external/filmaffinity.py` y falla con mensaje claro (formato cambiado, desafío, 429) en vez de devolver una lista vacía; `test_layering` verde; pruebas con respuestas grabadas (índice, página 1, página 2, vacío, 303, 429, formato roto) sin red real; la URL de `topics.php` y la de un tema se reconocen como «tema de FilmAffinity, no una obra» con enlace externo; PRODUCT.md y CHANGELOG actualizados.
- [x] **[IP8] Importar un tema de FilmAffinity como colección privada.** 2026-12-10, `87587a7`. Cierre: desde la vista previa, el owner crea un borrador de importación de hasta 90 fichas (máximo 150) con ítems `filmaffinity:filmNNN` (título, año, `filmaffinity_url`), sin pósters, notas medias ni sinopsis; el borrador reutiliza vista previa, clasificación y «crear colección local privada»/«copiar faltantes» existentes; la colección declara el origen y la incompletitud («sin documentales ni obras sin nota») y enlaza al tema; nunca lleva `en_catalogo` ni `_availability`; una obra del catálogo con el mismo director y otro título queda `missing`; reimportar el mismo tema avisa y no fusiona; un 429 a mitad deja un borrador parcial marcado; publicarla en Club requiere acción explícita; pruebas sin red; CHANGELOG actualizado. Depende de IP7 y de las preguntas 1 a 4 del análisis.
- [ ] **[IP9] Índice de temas de FilmAffinity como sugerencias (opcional).** Cierre: un estante con temas tomados de `topics.php` (un pedido, caché de 24 h) enlaza a la vista previa de IP7; sin copia estática de los 489 temas en el repo; el nombre de un tema nunca decide identidad; fixture del índice grabado sin red. Depende de IP7 y de la pregunta 9.

Decisiones del owner del 2026-10-26: se quita el carrusel izquierdo y queda sólo «Tu
selección»; la tabla de programación desaparece (ya no aplica la propuesta de 12 obras);
en reposo, recientes y sugerencias arriba y el estante VHS en la mitad inferior; desde el
desplegable sólo se agrega lo exacto.

Abiertas en IP2, no bloquean (ver brief): dónde se guardan los recientes (servidor por
usuario o `localStorage`), costo de fuentes externas mientras se escribe, y rol de los
botones «Buscar»/«Agregar» de la cabecera global.

Preguntas del owner que bloqueaban IP3, respondidas por decisión del owner del 2026-12-10: cualquier miembro activo puede agregar personas y la colección no muestra quién la agregó; la identidad es Wikidata **o** TMDb, nunca el nombre.

- (bloquea IP3) ¿Quién agrega personas: cualquier miembro o sólo el owner? ¿Se oculta quién la agregó?
- (bloquea IP3) ¿Wikidata (QID) es la única identidad de persona, con TMDb vinculado sólo vía P4985?
