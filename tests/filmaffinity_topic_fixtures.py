"""[IP7] Hand-written FilmAffinity topic pages, no network.

Not downloaded copies: minimal HTML written by hand to the shape of the live
pages as read on 2026-10-27 and 2026-12-10 (`topics.php` and
`movietopic.php?topic=149274&orderby=avg-desc&chv=list&nodoc`, see
docs/analisis/filmaffinity-topics-2026-10-27.md). Only the elements the parser
reads are kept, plus some of the noise around them (posters, cast, ratings,
related topics) so the parser is shown to skip it. Titles and ids are real
FilmAffinity facts; nothing else of the pages is reproduced.
"""

from __future__ import annotations

TOPIC_ID = "149274"
PAGE_1_URL = (
    "https://www.filmaffinity.com/es/movietopic.php?topic=149274&orderby=avg-desc&chv=list&nodoc"
)
PAGE_2_URL = f"{PAGE_1_URL}&p=2"
PAGE_3_URL = f"{PAGE_1_URL}&p=3"
INDEX_URL = "https://www.filmaffinity.com/es/topics.php"


def _card(
    film_id: str,
    title: str,
    year: str = "",
    directors: tuple[str, ...] = (),
    types: tuple[str, ...] = (),
) -> str:
    type_spans = "".join(f'<span class="type">{kind}</span>' for kind in types)
    year_span = f'<span class="mc-year ms-1">{year}</span>' if year else ""
    director_links = ", ".join(
        f'<span class="nb"><a href="https://www.filmaffinity.com/es/name.php?name-id=1"'
        f' title="{name}">{name}</a></span>'
        for name in directors
    )
    href = f"https://www.filmaffinity.com/es/film{film_id}.html"
    return f"""
<li class="list-group-item">
  <div class="col-1 px-0 count"><div class="fa-list-position fs-3">?</div></div>
  <div class="fa-card">
    <div class="row movie-card movie-card-0" data-movie-id="{film_id}">
      <div class="col-3 poster-col"><a href="{href}"><div class="mc-poster">
        <img src="/images/empty.gif" alt="{title}"></div></a></div>
      <div class="card-body">
        <div class="fs-6 mc-title">
          <a class="d-none d-md-inline-block" href="{href}">{title}</a>
          <a class="d-md-none stretched-link" href="{href}">{title}</a>
        </div>
        <div class="d-flex">
          <div class="types-wrapper">{type_spans}</div>
          <div class="mt-2"><img class="nflag" src="/x.png" alt="Suecia">{year_span}</div>
        </div>
        <div class="mt-2 mc-director"><div class="credits">{director_links}</div></div>
        <div class="mt-2 mc-cast"><div class="credits"><span class="nb">
          <a href="https://www.filmaffinity.com/es/name.php?name-id=2" title="Max von Sydow">
          Max von Sydow</a></span></div></div>
      </div>
    </div>
  </div>
  <div class="rating"><div class="avg">8,08</div></div>
  <div class="related-topics">
    <a href="movietopic.php?topic=945094&orderby=avg-desc&chv=list&nodoc">Siglo XIV</a>
    <a class="active" href="movietopic.php?topic=149274&orderby=avg-desc&chv=list&nodoc">Ajedrez</a>
  </div>
</li>"""


def _pager(current: int, last: int) -> str:
    links = []
    for number in range(1, last + 1):
        if number == current:
            links.append(
                f'<li class="page-item active"><span class="page-link">{number}</span></li>'
            )
        else:
            links.append(
                f'<li class="page-item"><a class="page-link" href="movietopic.php?topic=149274'
                f'&orderby=avg-desc&chv=list&nodoc&p={number}">{number}</a></li>'
            )
    return (
        '<div class="my-5"><nav class="d-inline-block pager-bs"><ul class="pagination">'
        + " ".join(links)
        + "</ul></nav></div>"
    )


def topic_page(
    cards: str, *, count: str = "63 / 136", pager: str = "", name: str = "Ajedrez"
) -> str:
    count_block = (
        f"""
  <div class="applied-sort"><div class="content"><div>
    <div class="active-filter">
      <span class="text">Total</span>
      <span class="count">
        {count}      </span>
    </div>
    <div class="active-orderby">ordenadas por nota media (desc.)</div>
  </div></div></div>"""
        if count
        else ""
    )
    return f"""<!DOCTYPE html>
<html lang="es"><head><title>Topic: {name} - FilmAffinity</title>
<meta property="og:type" content="website"></head>
<body>
  <ul class="pagination choose-view view-options-template">
    <li class="page-item"><a class="page-link list-view active" data-key-option="list"
      href="https://www.filmaffinity.com/es/movietopic.php?topic=149274&chv=list&nodoc">l</a></li>
  </ul>
  <h1 id="main-title">
Topic: {name}    </h1>
  {count_block}
  <div class="filter-resume">Fichas con el topic "{name}". Se excluyen Documentales.
    Consideradas únicamente fichas con nota media</div>
  <ul class="list-group">{cards}</ul>
  {pager}
  <div class="bottom-links"><div class="fs-5">Otros topics relacionados</div>
    <a class="title" href="movietopic.php?topic=280405&orderby=avg-desc&chv=list&nodoc"
      title="Cortometraje">Cortometraje</a></div>
</body></html>"""


PAGE_1_HTML = topic_page(
    _card("723978", "El séptimo sello", "1957", ("Ingmar Bergman",))
    + _card(
        "634805",
        "Gambito de dama",
        "2020",
        ("Scott Frank", "Allan Scott", "Scott Frank"),
        ("Miniserie",),
    )
    + _card("391607", "El juego de Geri", "1997", ("Jan Pinkava",), ("Cortometraje", "Animación"))
    + _card("100001", "Ficha sin año", "", ()),
    pager=_pager(1, 3),
)

PAGE_2_HTML = topic_page(
    _card("885153", "Rondó", "1966", ("Zvonimir Berkovic",))
    + _card("852138", "Los jugadores de ajedrez", "1977", ("Satyajit Ray",)),
    pager=_pager(2, 3),
)

LAST_PAGE_HTML = topic_page(
    _card("358755", "Fresh", "1994", ("Boaz Yakin",)),
    count="61 / 136",
    pager=_pager(3, 3),
)

EMPTY_TOPIC_HTML = topic_page("", count="0 / 12", name="Tema sin fichas listables")

# The page answered, but with none of what the parser reads: a redesign.
BROKEN_FORMAT_HTML = """<!DOCTYPE html><html><body>
<h1 id="main-title">Topic: Ajedrez</h1>
<section class="film-grid">
  <article data-film="723978"><h3>El séptimo sello</h3><time>1957</time></article>
</section></body></html>"""

# Cards are there, but their titles moved somewhere the parser no longer looks.
CARDS_WITHOUT_TITLES_HTML = topic_page(
    '<div class="row movie-card" data-movie-id="723978"><div class="card-body">'
    "<h3>El séptimo sello</h3></div></div>"
)

CHALLENGE_HTML = """<!DOCTYPE html><html><head><title>Just a moment...</title></head>
<body><div id="challenge-stage"></div>
<script src="/cdn-cgi/challenge-platform/h/b/orchestrate/chl_page/v1"></script>
</body></html>"""


def _topic_link(topic_id: str, name: str, count: str) -> str:
    return (
        '<a class="btn btn-sm btn-outline-secondary me-md-2 mb-2 topic" '
        f'href="https://www.filmaffinity.com/es/movietopic.php?topic={topic_id}&nodoc">\n'
        f'    {name} <span class="badge text-bg-light">{count}</span>\n</a>'
    )


INDEX_HTML = f"""<!DOCTYPE html><html><body>
<h1 id="main-title">Topics - Filmaffinity</h1>
<div class="m-page mt-3 all-topics">
  <div class="text-center">
    <a class="btn btn-sm btn-outline-primary mb-1 me-1" href="#topic_#">#</a>
    <a class="btn btn-sm btn-outline-primary mb-1 me-1" href="#topic_A">A</a>
  </div>
  <div class="mt-4">
    <div class="mt-3 fs-4" id="topic_#"><strong>#</strong></div>
    {_topic_link("928351", "11-S", "144")}
    <div class="mt-3 fs-4" id="topic_A"><strong>A</strong></div>
    {_topic_link("791958", "Acoso escolar / Bullying", "389")}
    {_topic_link("746104", "Adolescencia", "4.794")}
    {_topic_link("149274", "Ajedrez", "136")}
    {_topic_link("644424", "África", "1.158")}
  </div>
</div></body></html>"""
