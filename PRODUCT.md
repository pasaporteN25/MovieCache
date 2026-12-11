# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

Movie Inbox sirve hoy a una persona que administra su propia biblioteca audiovisual
desde una computadora o un servidor personal. El usuario necesita distinguir lo que
posee, lo que quiere ver y lo que ya vio, y conservar una memoria propia de cada obra.

El producto comienza con una instancia self-hosted privada: el administrador crea
cuentas y no existe registro publico. Cada usuario tiene un catalogo personal; las
obras agregadas por una persona no entran automaticamente en catalogos ajenos.

## Product Purpose

Movie Inbox es la fuente personal unificada para registrar peliculas, series, anime y
documentales. Conecta la disponibilidad fisica de una obra con su estado personal:
pendiente, vista, puntaje, review y recuerdo asociado.

El producto debe permitir guardar tanto obras presentes en discos locales como obras
que el usuario desea conseguir, quiza consiga en el futuro o simplemente quiere
recordar despues de haberlas visto. El exito consiste en que esa historia personal y
la biblioteca real puedan consultarse y mantenerse desde un unico lugar.

## Positioning

Movie Inbox combina dos dimensiones que normalmente viven separadas: la gestion de
archivos disponibles en una biblioteca local y el registro personal de descubrimiento,
visualizacion y memoria. Las fuentes externas enriquecen y enlazan las entradas, pero
el catalogo propio sigue siendo la autoridad y permanece bajo control del usuario.

## Operating Context

- Se ejecuta como aplicacion web local o self-hosted y se administra desde el navegador.
- Puede importar titulos y enlaces desde TXT, CSV y JSON.
- Un scanner incremental sincroniza archivos de video desde discos y subdirectorios.
- Wikipedia, Wikidata, IMDb y FilmAffinity aportan enlaces y metadata externa.
- Una extension de Chrome puede capturar obras descubiertas durante la navegacion.
- JSON funciona como formato legible de intercambio y backup; SQLite ofrece
  almacenamiento transaccional y consultas estructuradas.
- La curacion incluye busqueda, matching asistido, deduplicacion y revision manual de
  coincidencias ambiguas.
- La busqueda local consulta titulos multilenguaje, aliases, archivos e identificadores
  desde el servidor. Las fuentes externas se presentan por separado y usan el mismo
  matching conservador antes de escribir.

## Capabilities and Constraints

- `en_catalogo` representa disponibilidad fisica y es independiente de `to_watch` o
  `watched`.
- El registro personal incluye fecha de visualizacion, puntaje de 0 a 10 y review.
- El matching automatico debe ser conservador: una coincidencia dudosa requiere
  revision humana antes de combinar entradas.
- Las correcciones manuales y los campos bloqueados deben sobrevivir al enriquecimiento
  posterior.
- El esquema admite peliculas, series, anime y documentales. Temporadas y episodios
  estan reservados para una fase futura.
- SQLite es la direccion preferida como fuente de verdad; JSON debe mantenerse como
  formato portable de importacion, exportacion y backup.
- La aplicacion web es la interfaz principal actual.
- Un cliente Kotlin es una integracion futura importante, pero no forma parte de la
  siguiente etapa inmediata.
- La identidad usa owner local, miembros creados por invitacion, sesiones seguras y
  un catalogo personal creado o adoptado para cada cuenta.
- Cada catalogo es privado por defecto y puede compartirse en modo lectura solamente
  con las cuentas activas de la misma instancia.
- `status`, `watched_at` e historial tienen visibilidad general por usuario; rating y
  review tienen defaults independientes y overrides por obra.
- Las vistas compartidas nunca publican rutas, archivos locales, notas ni estado
  operativo. El owner no obtiene una excepcion a estas reglas de privacidad.
- Las colecciones curadas viven separadas de los catalogos personales. Seguir una
  coleccion local no copia obras; cada copia es explicita, neutraliza los campos
  personales y pasa por el matching conservador del catalogo de destino.
- `Club` distingue catalogos compartidos por miembros de colecciones publicadas por
  el administrador. La instancia incluye una coleccion inicial de Akira Kurosawa que
  no se sigue automaticamente.
- Compartir entre instalaciones, perfiles accesibles sin cuenta y registro abierto
  quedan para fases posteriores. No existe federacion entre homeservers.
- La interfaz importa TXT, CSV y JSON no confiables mediante borradores privados de
  48 horas. Antes de escribir permite previsualizar y clasificar filas, copiar obras
  al catalogo personal o crear una coleccion local privada. Todavia no incorpora filas
  a colecciones existentes ni ejecuta enriquecimiento externo durante la importacion.
- El scanner incremental puede ejecutarse por CLI o administrarse desde la web. Las
  rutas estan limitadas por configuracion del servidor; el owner prueba sin escribir,
  aplica el inventario y recien entonces puede automatizar recorridos horarios o
  diarios. Las identidades dudosas se resuelven desde la Bandeja.
- El owner puede recorrer graficamente solamente las raices autorizadas y comprobar
  lectura antes de registrar una biblioteca. `extras` y `sample` se omiten por defecto;
  discos multipartes comparten identidad y decision sin perder sus archivos fisicos.
- En la cola del Scanner, una candidata confirma solamente la identidad fisica. Un caso
  sin coincidencias puede crear una obra pendiente en el catalogo personal del owner y
  vincularla. Una coincidencia revisable, incluso un titulo exacto con otro ano, bloquea
  la creacion desde Scanner; una obra realmente distinta se agrega primero mediante el
  flujo general del catalogo.
- El inventario fisico pertenece a la instancia y aporta disponibilidad verificada a
  todos los catalogos sin exponer rutas a miembros. La declaracion manual permanece
  como una senal separada.
- Docker Compose soporta una instancia nueva con estado persistente y hasta ocho
  raices fisicas de solo lectura. La relocalizacion de un `instance.db` existente
  queda para un incremento posterior; systemd y Nginx siguen soportados.
- Las portadas se cargan progresivamente despues del primer acceso a cada catalogo o
  coleccion y quedan en el almacenamiento persistente de la instancia. La navegacion
  visible tiene prioridad y nunca espera a que termine la cola global.
- Una instancia Docker puede producir backups completos verificados fuera de su volumen,
  omitiendo el cache reproducible y conservando catalogos, cuentas, privacidad,
  colecciones e inventario. La programacion pertenece al host y detiene brevemente la
  aplicacion para obtener un estado coherente de SQLite.
- `Inicio` es un mostrador de busqueda: a la izquierda un buscador con desplegable
  (recientes y sugerencias con el campo vacio; `En tu coleccion` y `Para agregar` al
  escribir) y a la derecha un unico poster que sigue a la fila resaltada y abre la ficha
  (no hay consola inferior: sinopsis y edicion se alcanzan desde la ficha). Al elegir un
  VHS, un panel `Seccion seleccionada` bajo el campo ofrece `Ver coleccion` y
  `Volver a la sugerencia`. Desde el
  desplegable solo se agrega lo exacto (`+ Pendiente`); una coincidencia dudosa pasa a
  `Revisar` y nunca escribe, y una obra ya presente abre la ficha local. Enter sin fila
  amplia a `Coleccion` en modo agregar con la consulta. La programacion editorial diaria
  sigue existiendo pero solo alimenta las sugerencias (usa exclusivamente datos locales,
  evita repetir obras y no reemplaza la accion separada `Random`).
- Un tema de FilmAffinity (`movietopic.php?topic=ID`) o su indice (`topics.php`) es un
  listado, no una obra: pegarlo en el buscador no se resuelve como obra, se anuncia como
  tema [IP7]. Su vista previa lee FilmAffinity solo a pedido (una pagina de 30 fichas por
  pedido, guardada 15 minutos, hasta 90 fichas) y marca cada ficha como `Ya la tenes`,
  `Te falta` o `Revisar` con la misma regla de pertenencia que las colecciones: solo
  cuentan titulo, ano y el enlace de la ficha; el nombre del tema, sus etiquetas, el
  director y el tipo (serie, corto) se muestran pero nunca deciden identidad. No escribe
  catalogo ni colecciones. La lista es incompleta por decision de FilmAffinity (excluye
  documentales y fichas sin nota media) y se avisa. Si FilmAffinity limita (429), pide una
  verificacion anti-bot o cambia el formato de la pagina, se dice eso; nunca se muestra
  como un tema vacio.
- Solo el owner puede importar un tema de FilmAffinity como coleccion [IP8]: hasta 90
  fichas por defecto, 150 como maximo, a un borrador de importacion que se revisa en la
  Bandeja como cualquier otro. Cada obra guarda solo titulo, ano, tipo y enlace a su
  ficha (nada de posters, notas medias ni sinopsis); una ficha sin ano queda en
  `Revisar`. La coleccion nace privada, ordenada por ano, y su descripcion declara que
  es una seleccion de FilmAffinity, incompleta. Reimportar crea otra coleccion y avisa;
  nunca fusiona. Si FilmAffinity corta la lectura a mitad, el borrador queda marcado
  como parcial. Publicarla en el Club exige que el owner lo haga a proposito y acepte el
  aviso de origen; la version publicada muestra solo lo que ya muestra una coleccion
  (sin rutas, archivos, notas ni disponibilidad).
- Las colecciones de personas y de temas de FilmAffinity no alimentan Charadas ni la API
  del telefono por defecto, aunque se sigan [IP6/IP8]. El owner puede incluir cada una
  por separado, y volver a sacarla: apagada, el telefono deja de verla.
- La cartelera conserva para cada usuario su seleccion destacada de hoy y ayer. Cambiar
  de jornada reemplaza la misma marquesina; no duplica obras ni altera el catalogo.
  Las efemerides se presentan al final de la programacion editorial por su menor densidad.
- Los accesos editoriales hacia `Coleccion` conservan su criterio mediante filtros
  enlazables. Distintas facetas se combinan por interseccion y varios valores de una
  misma faceta por union; la URL, los chips y Atras/Adelante representan el mismo estado.
- Las fechas de estreno se conservan con precision, pais, tipo y fuente. Una fecha
  completa puede alimentar efemerides; un dato anual o mensual nunca se presenta como
  si conocieramos el dia exacto.
- Sonarr, Radarr, Letterboxd y otras fuentes son integraciones posibles. Su orden y el
  alcance de la sincronizacion siguen abiertos.
- El despliegue debe poder vivir en un servidor personal y leer bibliotecas distribuidas
  en varios discos.

### Colección unificada (U10, 2026-09-28)

Colección ofrece búsqueda y exploración en una sola grilla con consulta siempre
visible. Agregar es una tarea explícita que conserva la consulta y permite regresar
al archivo con sus filtros, orden y cantidad visible. Los enlaces antiguos de
búsqueda siguen funcionando. La grilla carga 30 obras y suma bloques de 30 sin
reemplazar las portadas ya presentes; el historial conserva cantidad, foco y posición.
Las fuentes externas mantienen su procedencia y un acceso directo junto al conteo.
Comparar/vincular y el matching conservador conservan sus reglas.

## Brand Commitments

El nombre del producto es **Movie Inbox**. La terminologia debe conservar la diferencia
entre coleccion fisica, pendientes, obras vistas y memoria personal; ninguna de esas
dimensiones debe presentarse como sustituta de las otras.

## Evidence on Hand

- El paquete instalable y la CLI viven en `src/movie_inbox/`.
- La interfaz web funcional vive en `src/movie_inbox/web/`.
- El contrato de intercambio esta versionado en `catalog.schema.json`.
- Existen repositorios JSON y SQLite, importadores, enriquecimiento externo, matching,
  cache de imagenes y scanner incremental.
- La extension existente vive en `chrome-extension/`.
- Los catalogos personales, bases, caches, reportes y backups no forman parte del
  repositorio y no deben usarse como contenido publico o prueba comercial.
- No existen testimonios, clientes, metricas de adopcion ni afirmaciones comerciales
  que futuras superficies deban inventar.

## Product Principles

1. El usuario conserva la propiedad y portabilidad de su catalogo.
2. Disponibilidad fisica, intencion de ver y memoria personal son estados distintos.
3. La automatizacion propone y enriquece; las decisiones ambiguas permanecen bajo
   control humano.
4. Las integraciones amplian el producto sin convertir servicios externos en su fuente
   de verdad.
5. La evolucion hacia multiples usuarios y clientes adicionales debe preservar una
   experiencia personal, confiable y recuperable.


### Consulta y edición de obras — decisión 2026-09-29
En Colección, abrir una obra consulta su contratapa VHS. El sticker Movie Inbox lleva
al editor personal organizado por tareas. Los borradores se conservan al cambiar de
sección y el guardado reúne los cambios pendientes; salir requiere guardar o descartar.
Durante el guardado se bloquea cambiar de obra. Las fichas ajenas del Club conservan
sus permisos de consulta. El estado vista/pendiente mantiene su acción inmediata,
explicada al lado del control. Fondo fotográfico del editor pendiente, no bloqueante.
