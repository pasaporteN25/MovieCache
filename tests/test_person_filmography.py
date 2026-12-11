"""[IP4] A filmography stays the same list across refreshes and source changes."""

from __future__ import annotations

import unittest
from typing import Any

from movie_inbox.domain.collections import CollectionItem
from movie_inbox.domain.person_filmography import (
    absorb_items,
    combine_filmographies,
    merge_refreshed_filmography,
)
from movie_inbox.external.tmdb_people import tmdb_person_filmography
from movie_inbox.external.wikidata_people import wikidata_filmography


def wikidata_work(qid: str, title: str, year: str, tmdb: str = "") -> dict[str, Any]:
    item: dict[str, Any] = {
        "id": f"wikidata:{qid}",
        "source": "wikidata",
        "wikidata_id": qid,
        "title": title,
        "year": year,
        "kind": "pelicula",
    }
    if tmdb:
        item["tmdb_id"] = tmdb
        item["tmdb_url"] = f"https://www.themoviedb.org/movie/{tmdb}"
    return item


def tmdb_work(tmdb: str, title: str, year: str) -> dict[str, Any]:
    url = f"https://www.themoviedb.org/movie/{tmdb}"
    return {
        "id": f"tmdb:movie:{tmdb}",
        "source": "tmdb",
        "url": url,
        "tmdb_url": url,
        "tmdb_id": tmdb,
        "title": title,
        "year": year,
        "kind": "pelicula",
        "page_image": f"https://image.tmdb.org/t/p/w500/{tmdb}.jpg",
    }


def stored(items: list[dict[str, Any]]) -> tuple[CollectionItem, ...]:
    return merge_refreshed_filmography((), items, now="t0").items


class CombineFilmographiesTests(unittest.TestCase):
    def test_tmdb_fills_a_wikidata_row_only_when_wikidata_declares_its_id(self) -> None:
        rows = combine_filmographies(
            [wikidata_work("Q1", "Ran", "1985", tmdb="11645")],
            [tmdb_work("11645", "Ran", "1985"), tmdb_work("999", "Ran", "1985")],
        )

        self.assertEqual([row["id"] for row in rows], ["wikidata:Q1", "tmdb:movie:999"])
        # Filled in, not overwritten.
        self.assertEqual(rows[0]["page_image"], "https://image.tmdb.org/t/p/w500/11645.jpg")
        self.assertEqual(rows[0]["source"], "wikidata")


class RefreshMergeTests(unittest.TestCase):
    def test_a_refresh_with_the_same_answer_changes_nothing(self) -> None:
        items = [wikidata_work("Q1", "Ran", "1985"), wikidata_work("Q2", "Kagemusha", "1980")]
        first = stored(items)

        again = merge_refreshed_filmography(first, items, now="t1")

        self.assertFalse(again.changed)
        self.assertEqual([entry.id for entry in again.items], ["wikidata:Q2", "wikidata:Q1"])

    def test_a_work_the_source_drops_stays_flagged_and_comes_back_unflagged(self) -> None:
        first = stored([wikidata_work("Q1", "Ran", "1985"), wikidata_work("Q2", "Dodes", "1970")])

        dropped = merge_refreshed_filmography(first, [wikidata_work("Q1", "Ran", "1985")], now="t1")

        self.assertEqual(len(dropped.items), 2)
        self.assertEqual(dropped.missing, 1)
        flagged = {entry.id: entry.upstream_missing_since for entry in dropped.items}
        self.assertEqual(flagged, {"wikidata:Q2": "t1", "wikidata:Q1": ""})
        # Still missing a week later: the first date is kept.
        later = merge_refreshed_filmography(
            dropped.items, [wikidata_work("Q1", "Ran", "1985")], now="t2"
        )
        self.assertFalse(later.changed)
        back = merge_refreshed_filmography(
            later.items,
            [wikidata_work("Q1", "Ran", "1985"), wikidata_work("Q2", "Dodes", "1970")],
            now="t3",
        )
        self.assertEqual(back.restored, 1)
        self.assertTrue(all(not entry.upstream_missing_since for entry in back.items))

    def test_ids_survive_a_switch_from_tmdb_to_wikidata(self) -> None:
        first = stored([tmdb_work("11645", "Ran", "1985"), tmdb_work("700", "Obscura", "1990")])

        switched = merge_refreshed_filmography(
            first,
            [
                wikidata_work("Q1", "Ran", "1985", tmdb="11645"),
                wikidata_work("Q3", "Nueva", "2001"),
            ],
            now="t1",
        )

        ids = {entry.id: entry for entry in switched.items}
        self.assertEqual(set(ids), {"tmdb:movie:11645", "tmdb:movie:700", "wikidata:Q3"})
        self.assertEqual(ids["tmdb:movie:11645"].item["wikidata_id"], "Q1")
        self.assertEqual(ids["tmdb:movie:11645"].item["id"], "tmdb:movie:11645")
        self.assertEqual(ids["tmdb:movie:700"].upstream_missing_since, "t1")
        self.assertEqual(switched.added, 1)

    def test_the_same_title_and_year_is_not_the_same_work(self) -> None:
        first = stored([wikidata_work("Q1", "Ran", "1985")])

        merged = merge_refreshed_filmography(
            first,
            [wikidata_work("Q1", "Ran", "1985"), wikidata_work("Q9", "Ran", "1985")],
            now="t1",
        )

        self.assertEqual(sorted(entry.id for entry in merged.items), ["wikidata:Q1", "wikidata:Q9"])

    def test_the_list_is_capped_without_dropping_what_was_there(self) -> None:
        first = stored([wikidata_work(f"Q{n}", f"Obra {n}", "1990") for n in range(1, 4)])

        merged = merge_refreshed_filmography(
            first,
            [wikidata_work(f"Q{n}", f"Obra {n}", "1990") for n in range(1, 8)],
            now="t1",
            limit=5,
        )

        self.assertEqual(len(merged.items), 5)
        self.assertTrue(merged.truncated)
        self.assertTrue(
            {"wikidata:Q1", "wikidata:Q2", "wikidata:Q3"} <= {e.id for e in merged.items}
        )

    def test_absorbing_keeps_both_lists_ids_and_one_row_per_declared_work(self) -> None:
        keep = stored([wikidata_work("Q1", "Ran", "1985", tmdb="11645")])
        extra = stored([tmdb_work("11645", "Ran", "1985"), tmdb_work("700", "Obscura", "1990")])

        rows = absorb_items(keep, extra)

        self.assertEqual([entry.id for entry in rows], ["wikidata:Q1", "tmdb:movie:700"])


class FilmographyParserTests(unittest.TestCase):
    def test_wikidata_rows_become_one_item_per_work(self) -> None:
        def row(work: str, kind: str, **extra: str) -> dict[str, Any]:
            values = {"work": f"http://www.wikidata.org/entity/{work}", "kind": kind, **extra}
            return {name: {"value": value} for name, value in values.items()}

        raw = {
            "results": {
                "bindings": [
                    row(
                        "Q1", "pelicula", es="Ran", date="+1985-06-01T00:00:00Z", tmdbMovie="11645"
                    ),
                    # Same work again, through another type and a later date.
                    row("Q1", "documental", es="Ran", date="+1986-01-01T00:00:00Z"),
                    row("Q2", "pelicula", en="Two TMDb ids", tmdbMovie="1", tmdbTv="2"),
                    row("Q3", "pelicula", imdb="tt0089881"),  # no label at all: skipped
                ]
            }
        }

        items = {item["id"]: item for item in wikidata_filmography(raw)}

        self.assertEqual(set(items), {"wikidata:Q1", "wikidata:Q2"})
        self.assertEqual(items["wikidata:Q1"]["year"], "1985")
        self.assertEqual(items["wikidata:Q1"]["kind"], "documental")
        self.assertEqual(items["wikidata:Q1"]["tmdb_url"], "https://www.themoviedb.org/movie/11645")
        self.assertNotIn("tmdb_id", items["wikidata:Q2"])

    def test_tmdb_credits_by_role_without_talk_shows(self) -> None:
        raw = {
            "cast": [
                {"media_type": "movie", "id": 1, "title": "Película", "release_date": "1999-01-01"},
                {"media_type": "tv", "id": 2, "name": "Talk show", "genre_ids": [10767]},
                {"media_type": "movie", "id": 3, "title": "Doc", "genre_ids": [99]},
                {"media_type": "movie", "id": 1, "title": "Película"},  # second credit
            ],
            "crew": [
                {"media_type": "movie", "id": 4, "title": "Dirigida", "job": "Director"},
                {"media_type": "movie", "id": 5, "title": "Producida", "job": "Producer"},
            ],
        }

        cast = tmdb_person_filmography(raw, "cast")
        directed = tmdb_person_filmography(raw, "director")

        self.assertEqual([item["id"] for item in cast], ["tmdb:movie:1", "tmdb:movie:3"])
        self.assertEqual(cast[1]["kind"], "documental")
        self.assertEqual([item["id"] for item in directed], ["tmdb:movie:4"])


if __name__ == "__main__":
    unittest.main()
