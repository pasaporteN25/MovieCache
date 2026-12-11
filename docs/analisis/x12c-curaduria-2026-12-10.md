# X12 C — lo que faltaba de Curaduría (C3–C6) — 2026-12-10

Rama `feature/x12c-curation`. C3, C5 y C6 quedaron implementados del lado del servidor
(un commit por punto). C4 necesitaba que el owner eligiera un diseño, porque tal como
estaba planteado chocaba con la invariante 2. Abajo está la propuesta. Al final quedan
las decisiones que se tomaron por defecto en C3, C5 y C6, para que el owner las confirme.

**Actualización 2026-12-10:** el owner decidió C4 (opción A ahora y B después) y C5
(las dos lecturas). C4-A y C5-bis ya están implementados. El detalle está en cada
sección, bajo «Decidido por el owner 2026-12-10».

## C4. Dos copias o idiomas en la biblioteca: propuesta

### El problema

La misma obra aparece dos veces en Curaduría porque hay dos archivos, por ejemplo
`Kingdom of Heaven (2005) [ES].mkv` y `Kingdom of Heaven (2005) [EN].mkv`. El pedido es
que eso no se trate como «un duplicado a unir», sino como «copias de la misma obra»,
ligado a `en_catalogo`/disponibilidad física y sin mezclarlo con `to_watch`/`watched`.

### Qué hace hoy el sistema (verificado en el código y en los tests)

- **Biblioteca administrada:** los archivos se emparejan con una *identidad de obra*,
  no con una ficha. Dos archivos de la misma obra ya se cuentan como dos copias:
  `_availability.file_count = 2` en la ficha (`AvailabilityService.decorate_items`).
  Ahí no aparece ningún caso de Curaduría.
- **Fichas con `local_files` (scanner heredado o importación):** si quedaron dos fichas,
  la unión revisada (`merge_review`) ya **combina siempre** los archivos (`local_files`
  usa la estrategia forzada `combine`) y `en_catalogo` (OR). Si las dos fichas difieren
  en `status`, la unión exige elegir a mano (`required`, sin opción por defecto). Lo
  prueba `test_reviewed_merge_preserves_identity_and_can_restore_both_items`. Al unir no
  se pierde ninguna copia.
- **Lo que falta:** un archivo no sabe de qué idioma o edición es. `localFile` en
  `catalog.schema.json` tiene `additionalProperties: false` y no tiene ningún campo para
  eso.

### Por qué no se implementó «marcar como copias» como relación entre dos fichas

Si quedan dos fichas enlazadas como «copias», cada una conserva su propio `status`,
`rating` y `watched_at`. Ver la copia en español no marcaría como vista la copia en
inglés, y Colección, Inicio y Club mostrarían la obra dos veces. Eso mezcla la
disponibilidad física (cuántas copias tengo) con el estado personal (si la vi), que es
justo lo que prohíbe la invariante 2. Una obra tiene que ser una sola ficha.

### Opciones

| | Qué es | Cambia el esquema | A favor | En contra |
| --- | --- | --- | --- | --- |
| **A** | «Unir conservando las copias»: es la unión de siempre, con un rótulo distinto y la garantía explícita de que los archivos se suman. Sin datos nuevos. | No | Ya funciona; sólo hay que cambiar la presentación (pantalla) y, si se quiere, sumar una pista en el caso (`copies: N`). | No guarda el idioma de cada copia. |
| **B** | A + un campo opcional por archivo: `local_files[].label` (texto libre corto, por ejemplo «ES», «EN», «Director's cut») o `local_files[].languages` (lista de códigos ISO 639-1). | JSON v11→v12 y SQLite `local_files` + columna | La ficha puede decir «2 copias: ES · EN». El scanner podría proponerlo a partir de `[ES]`/`.es.` en el nombre (sólo proponerlo). | Hay que migrar. Si se infiere del nombre del archivo, es heurística y tiene que quedar como sugerencia. |
| **C** | Relación «copias» entre dos fichas distintas (como C5, con `relation: "copies"`). | JSON + SQLite (como C5) | Es lo más parecido a lo que se pidió al pie de la letra. | Rompe la invariante 2, por lo que se explicó arriba. **No se recomienda.** |

**Recomendación: A ahora y B después**, si el owner quiere ver el idioma de cada copia.
Para A no hace falta tocar el servidor: el frente visual puede, en un caso donde cada
ficha tiene su propio archivo, ofrecer «Son copias de la misma obra → unir conservando
los N archivos» (es la misma llamada a `/api/curation/compare` y `/api/curation/merge`)
y dejar claro que el estado vista/por ver se elige una sola vez. Si el owner elige B,
conviene diseñarlo junto con la próxima subida de esquema, para no volver a cambiar el
formato de los catálogos en la misma release.

**Preguntas que tenía el owner** (la primera ya tiene respuesta; las otras dos siguen
abiertas para B):

1. ¿Alcanza con A, o hace falta guardar el idioma o la edición de cada copia (B)?
2. Si es B: ¿texto libre (`label`) o una lista cerrada de idiomas (`languages`)?
3. ¿El scanner tiene que proponer el idioma a partir del nombre del archivo, o sólo se
   carga a mano?

### Decidido por el owner 2026-12-10

- **A ahora.** Ya está implementado. En un caso donde cada ficha trae su propio archivo
  (ninguno compartido), Curaduría ofrece «Son copias de la misma obra: unir conservando
  los N archivos». Es la misma unión revisada (`/api/curation/compare` y `/merge`) y no
  guarda datos nuevos. Antes de confirmar, el comparador avisa que vista/por ver se
  elige una sola vez para la obra y que `en_catalogo` queda en sí si alguna copia lo
  estaba (OR). Para saber cuándo ofrecerlo, el caso trae `file_join.copies` y
  `file_join.file_count`. No es un campo del catálogo.
- **B después**, junto con la próxima subida de esquema. B es el idioma o la edición
  de cada copia (`local_files[].label` o `languages`). No entra en la 0.11.0, para no
  cambiar dos veces el formato de los catálogos en la misma release. Las preguntas 2 y 3
  siguen abiertas para ese momento.
- C (relación «copias» entre fichas) queda descartada.

## C5. Unir como partes: las dos lecturas

Lo implementado sigue lo que pidió el coordinador: es una **relación entre fichas
distintas, no una fusión**. Una decisión de Curaduría `related` lleva `relation` ∈
{`parts`, `seasons`, `cuts`} y se guarda por par en `duplicate_decisions`, igual que
`not_duplicate`. Por eso viaja en la exportación JSON, sobrevive a las uniones y se
deshace desde el historial. Requirió el esquema JSON v11 y SQLite v7.

**Otra lectura posible, que el owner tiene que descartar o confirmar:** en este código,
«parte» ya significa otra cosa: `local_files[].part`, es decir, CD1/CD2 de **una sola
copia** (ver `detect_media_part` y `_propagate_multipart_identity`). Si «unir como
partes» quería decir «estas dos fichas son el CD1 y el CD2 de la misma película»,
entonces lo correcto es **unir** las fichas y marcar los archivos como partes 1 y 2, no
relacionarlas. Eso sería un C5-bis: una variante de la unión revisada que escribe
`part` en cada archivo. No cambia el esquema, porque `part` ya existe.

**Lo que quedó afuera de C5 a propósito:**

- No hay orden dentro de la relación (parte 1 antes que parte 2): las decisiones se
  guardan por par y no tienen posición. Si hace falta, se agrega un campo `position`
  en una subida de esquema futura.
- El vocabulario es cerrado (`parts`, `seasons`, `cuts`). Agregar otro tipo de relación
  obliga a subir el esquema.
- Ninguna pantalla consume la relación fuera de Curaduría: la ficha, Colección y Club no
  la muestran. Mostrar «Partes relacionadas» en la ficha queda para el frente visual,
  si el owner lo quiere.

### Decidido por el owner 2026-12-10

- **Las dos lecturas.** La relación entre obras distintas (`related` con `parts`,
  `seasons` o `cuts`) se queda. La subida de formato que trae (JSON v11 y SQLite v7)
  está aceptada para la 0.11.0, con backup recomendado antes de actualizar (CHANGELOG,
  «Antes de actualizar», y `docs/docker.md`, «Actualizacion»).
- **C5-bis, implementado.** «Unir como partes de la misma obra (CD1/CD2)» es la unión
  revisada (`merge_review`) que además escribe `local_files[].part` = 1, 2… en el
  archivo de cada ficha, en el orden que elige la persona. Por defecto, el orden es el
  que dicen los nombres (`detect_media_part`: `CD1`, `disc 2`, `part 3`), si todos lo
  dicen y ningún número se repite. Si no, es el orden del caso. `/api/curation/merge`
  acepta `parts` (las referencias en orden). La operación queda en el historial como
  `merge_parts` y se deshace como cualquier unión. El estado personal distinto se sigue
  eligiendo a mano y los `locked_fields` se respetan como en toda unión. No cambia el
  esquema.
- Decisión por defecto (a confirmar): «partes» sólo se ofrece si **cada ficha trae
  exactamente un archivo propio**. Si una ficha trae dos archivos, no se sabe si son
  copias o partes. En ese caso sólo se ofrece «son copias», y el servidor rechaza
  `parts` con 400. `local_files` no es un campo bloqueable, así que escribir `part` no
  pisa ningún bloqueo.

## Decisiones tomadas por defecto (a confirmar)

### C3, búsqueda de referencia en el caso

- Es **sólo lectura**. Aplicar una referencia reutiliza `compare`/`merge` con
  `incoming`, que ya existían. No se agregó ningún «aplicar directo».
- La consulta por defecto es el título y el año de la primera ficha con título. La
  persona puede escribir otra.
- Los resultados **no** se enriquecen: eso sería un pedido de red por resultado. Los
  veredictos se calculan con lo que trae la búsqueda. Por eso un resultado sin año ni
  ids suele salir `none` aunque sea la obra correcta. El comparador, que sí enriquece,
  es el que termina de confirmar.
- Orden: primero lo que coincide por id externo, después por título y año, después
  `possible`, después `conflict` y al final `none`. Dentro de cada grupo se respeta el
  orden de las fuentes.

### C6, anime directo a Jikan

- Una ficha es anime si `kind == "anime"` o si ya tiene id de MyAnimeList.
- Si todas las fichas del caso son anime, se consulta **sólo** Jikan. Las demás fuentes
  se consultan únicamente si Jikan devuelve cero resultados. Si el caso mezcla anime con
  película o serie, se consulta Jikan primero y después el resto.
- C6 se aplicó **sólo** a la búsqueda de referencia de Curaduría. El completado de
  identidades en segundo plano (X12 B, Wikidata) y la búsqueda general no cambian: que
  un proceso automático escriba `mal_id` a partir de una búsqueda por título sería
  emparejamiento automático, y eso lo prohíbe la invariante 3.

### Formato de los catálogos

- C5 sube el **JSON portable a v11** y el **SQLite de catálogo a v7**. Hasta ahora la
  release 0.11.0 decía que los catálogos no cambiaban de formato. Ahora sí cambian, y
  la 0.10.0 no puede abrirlos después de actualizar. El owner lo aceptó el 2026-12-10.
  El pedido de backup está en el CHANGELOG («Antes de actualizar»), en `docs/docker.md`
  («Actualizacion»), en `docs/release-0.11.0-status.md` y en
  `docs/release-0.11.0-pr-description.md`.
- Si otra tarea de esta tanda también sube `SCHEMA_VERSION` o
  `DATABASE_SCHEMA_VERSION`, al integrar va a haber un conflicto de números. Hay que
  renumerar una de las dos, no fusionarlas a ciegas.
