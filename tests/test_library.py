import copy, unittest
from opendiscovery import library as lib, publish, research
from test_research import fixture


def result(pr, *claims, level="Checked", relationships=(), state="open"):
    rows = [{"paper": p, "subject": a, "predicate": v, "object": b, "context": "synthetic", "locator": "1"} for p, a, v, b in claims]
    papers = [{"key": p, "title": "Synthetic " + p, "year": 2020} for p in dict.fromkeys(c[0] for c in claims)]
    return {"pr": pr, "level": level, "state": state, "author": "a", "category": "hypothesis", "claim": "c", "discipline": "medicine", "papers": papers, "claims": rows, "audits": [], "relationships": list(relationships)}


def shelf(*rows):
    return {"schema": 1, "results": {str(r["pr"]): r for r in rows}}


class Library(unittest.TestCase):
    def test_same_paper_same_key(self):
        for group in (
            ("10.1000/ABC.1", "https://doi.org/10.1000/abc.1", "doi:10.1000/abc.1.", "https://dx.doi.org/10.1000%2Fabc.1"),
            ("arXiv:2101.00001v3", "https://arxiv.org/pdf/2101.00001v1", "https://doi.org/10.48550/arXiv.2101.00001"),
            ("PMID: 123", "https://pubmed.ncbi.nlm.nih.gov/123/"),
            ("https://www.example.org/a/", "http://example.org/a"),
        ):
            self.assertEqual(len({lib.identify(x) for x in group}), 1, group)
        self.assertIsNone(lib.identify("some title"))
        self.assertEqual(lib.paper_key({"url": "https://publisher.example/x", "doi": "10.1000/z"}), "doi:10.1000/z")

    # Swanson's 1986 example, simplified: fish oil and Raynaud's were linked only through blood viscosity.
    A = ("p1", "Fish oil", "reduces", "blood viscosity")
    B = ("p2", "Raynaud disease", "involves", "Blood-Viscosity")

    def test_hidden_link(self):
        found = lib.hidden_links(shelf(result(1, self.A), result(2, self.B)))
        self.assertEqual([{x["one"], x["other"]} for x in found], [{"Fish oil", "Raynaud disease"}])
        self.assertEqual(found[0]["through"][0]["papers_one"], ["p1"])
        self.assertEqual(lib.hidden_links(shelf(result(1, self.A), result(2, self.B)), "raynaud"), found)
        self.assertEqual(lib.hidden_links(shelf(result(1, self.A), result(2, self.B)), "unrelated"), [])

    def test_no_link_when_known_or_doubtful(self):
        known = result(3, ("p3", "fish oil", "treats", "raynaud disease"))
        together = result(3, ("p3", "fish oil", "affects", "clotting"), ("p3", "raynaud disease", "affects", "cold hands"))
        for third in (known, together):
            pairs = [{x["one"].lower(), x["other"].lower()} for x in lib.hidden_links(shelf(result(1, self.A), result(2, self.B), third))]
            self.assertNotIn({"fish oil", "raynaud disease"}, pairs)
        same_paper = result(1, self.A, ("p1", *self.B[1:]))
        self.assertEqual(lib.hidden_links(shelf(same_paper)), [])
        for doubt in ({"level": "Disputed"}, {"level": "Retracted"}, {"state": "closed"}):
            self.assertEqual(lib.hidden_links(shelf(result(1, self.A), result(2, self.B, **doubt))), [], doubt)

    def test_page_is_inert(self):
        bad = ("p1", "[x](https://evil.example)", "<script>", "@someone | y")
        page = publish.library_page(shelf(result(1, bad, ("p2", "z", "is", "@someone | y"), relationships=[{"source": 0, "target": 1, "relation": "contradicts", "rationale": "r"}])))
        self.assertIn("## Contradictions", page)
        for text in ("](https://evil", "<script>", "@someone"):
            self.assertNotIn(text, page)

    def test_board_fits_in_an_issue(self):
        rows = [dict(result(i), claim="*" * 600) for i in range(300)]
        self.assertLess(len(publish.leads_body(shelf(*rows))), 65_000)

    def test_audits_need_the_paper_itself(self):
        good = {"paper_index": 0, "checked": ["numbers"], "outcome": "possible_problem", "summary": "Synthetic audit summary.", "evidence": [0]}
        b = fixture()
        b["result"]["audits"] = [good]
        research.seal(b)
        for bad in ([good, good], [{**good, "paper_index": 1}], [{**good, "checked": []}], [{**good, "checked": ["vibes"]}], [{**good, "evidence": []}], [{**good, "evidence": [4]}], [{**good, "outcome": "wrong"}], [{**good, "extra": 1}]):
            b["result"]["audits"] = bad
            with self.assertRaises(ValueError, msg=bad):
                research.seal(b)
        b["result"].update(category="negative_result", audits=[good])
        b["result"]["self_verification"].update(disposition="negative")
        b["result"]["self_verification"]["evidence_checks"][0]["access"] = "abstract"
        with self.assertRaisesRegex(ValueError, "full text"):
            research.seal(b)
        b["result"]["audits"] = [{**good, "outcome": "could_not_check", "checked": [], "evidence": []}]
        research.seal(b)
