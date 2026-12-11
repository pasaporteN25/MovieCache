"""[IP3] The people search and the owner's identity cases over HTTP."""

from __future__ import annotations

import unittest

from tests.people_api_base import PeopleApiCase


class PeopleSearchApiTests(PeopleApiCase):
    def test_any_member_searches_and_every_homonym_comes_back(self) -> None:
        self.wikidata.add("Q1", "Kim Ki-duk", description="director (1960-2020)")
        self.wikidata.add("Q2", "Kim Ki-duk", description="director (1934-2017)")
        self.wikidata.searches["Kim Ki-duk"] = ["Q1", "Q2"]

        response = self.get(self.member, "/api/people/search?q=Kim%20Ki-duk&role=director")

        self.assertEqual(response.status_code, 200, response.content)
        payload = response.json()
        self.assertEqual(
            [row["person_ref"] for row in payload["candidates"]], ["wikidata:Q1", "wikidata:Q2"]
        )
        self.assertIsNone(payload["chosen"])
        self.assertNotIn("attribution", payload)

    def test_tmdb_rows_carry_the_attribution(self) -> None:
        self.tmdb.add("5026", "Akira Kurosawa")
        self.tmdb.searches["Kurosawa"] = ["5026"]

        payload = self.get(self.member, "/api/people/search?q=Kurosawa").json()

        self.assertEqual(payload["candidates"][0]["sources"], ["tmdb"])
        self.assertIn("TMDb", payload["attribution"])

    def test_the_search_needs_the_api_token_and_a_valid_query(self) -> None:
        self.assertEqual(self.member.get("/api/people/search?q=Kurosawa").status_code, 403)
        self.assertEqual(self.get(self.member, "/api/people/search?q=K").status_code, 400)
        self.assertEqual(
            self.get(self.member, "/api/people/search?q=Kurosawa&role=writer").status_code, 400
        )

    def test_identity_cases_are_the_owner_s(self) -> None:
        self.assertEqual(self.get(self.member, "/api/people/cases").status_code, 403)
        response = self.get(self.owner, "/api/people/cases")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {"cases": []})
        self.assertEqual(
            self.post(self.owner, "/api/people/cases/nope/keep-separate").status_code, 404
        )
        self.assertEqual(
            self.post(self.member, "/api/people/cases/nope/keep-separate").status_code, 403
        )


if __name__ == "__main__":
    unittest.main()
