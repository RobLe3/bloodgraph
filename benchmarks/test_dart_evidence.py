"""Analyzer evidence must cover every possible expression in a pair."""
from collections import Counter
import csv
from pathlib import Path
import unittest

from dart_evidence import highlighted
from dart_qualifiers import unbound_root


class DartEvidence(unittest.TestCase):
    def test_exact_utf16_span_not_partial_or_unmarked_homonym(self):
        text = "😀 foo foo_ xfoo foo"
        first = {(4, 3): {"UNDEFINED_METHOD"}}
        self.assertEqual(highlighted(text, "foo", first), [])
        self.assertEqual(highlighted(text, "foo", {**first, (18, 3): {"UNUSED_ELEMENT"}}), [])
        self.assertEqual(highlighted(text, "foo", {**first, (18, 2): {"UNDEFINED_METHOD"}}), [])
        self.assertEqual(highlighted(text, "foo", {**first, (18, 3): {"UNDEFINED_METHOD"}}),
                         ["4:UNDEFINED_METHOD", "18:UNDEFINED_METHOD"])

    def test_value_references_are_not_calls_or_outer_owner_duplicates(self):
        def read(name):
            with Path(__file__).with_name(name).open() as f:
                return list(csv.DictReader(f))

        spans = read("dart-values-v99.csv")
        self.assertEqual(len(spans), 19)
        self.assertEqual(len({(r["source"], r["line"], r["column"]) for r in spans}), 19)
        self.assertEqual(len({(r["source_id"], r["target_id"]) for r in spans}), 14)
        roles = read("dart-roles-v99.csv")
        ledger = [r for r in read("depth-reviews.csv") if "dart-roles-v99.csv" in r["evidence"]]
        for pin in ("release", "development"):
            reviewed = [r for r in ledger if r["reference"] == pin]
            self.assertEqual(len(reviewed), 12)
            for pair in reviewed:
                (site,) = [r for r in roles if r["engine"] == pair["only"]
                           and r["relation"] == "references" and r["source_id"] == pair["source_id"]
                           and r["target_id"] == pair["target_id"]]
                self.assertEqual(site["occurrences"], "1")
                same = [r for r in roles if r["target_id"] == site["target_id"]
                        and r["line"] == site["line"] and r["path"] == site["path"]]
                if pair["only"] == "bloodgraph":
                    self.assertEqual(pair["classification"], "CodeGraph defect")
                    self.assertEqual(same, [site])
                    self.assertIn(site["name"], ("onlyNamed", "otherFn"))
                    self.assertTrue(any(r["source_id"] == site["source_id"]
                                        and r["target_id"] == site["target_id"]
                                        and r["line"] == site["line"] for r in spans))
                else:
                    self.assertEqual(pair["classification"], "Legitimate semantic difference")
                    if Path(site["path"]).name == "TortureInitializers.dart":
                        matching = [r for r in same if r["relation"] == "calls"
                                    and r["source_id"] == site["source_id"]]
                    else:
                        self.assertEqual(pair["source_kind"], "file")
                        matching = [r for r in same if r["relation"] == "references"
                                    and r["source_id"].startswith("function:")]
                    self.assertCountEqual([r["engine"] for r in matching],
                                          ["bloodgraph", "release", "development"])
                    self.assertEqual(len({r["source_id"] for r in matching}), 1)

    def test_alias_prefixes_do_not_bind_unrelated_classes(self):
        with Path(__file__).with_name("dart-aliases-v100.csv").open() as f:
            sites = list(csv.DictReader(f))
        with Path(__file__).with_name("depth-reviews.csv").open() as f:
            ledger = [r for r in csv.DictReader(f) if "dart-aliases-v100.csv" in r["evidence"]]
        for engine in ("bloodgraph", "release", "development"):
            selected = [r for r in sites if r["engine"] == engine]
            aliases = [r for r in selected if int(r["line"]) in (35, 36, 37, 52)]
            agreed = [r for r in selected if r not in aliases]
            self.assertCountEqual([(int(r["line"]), int(r["occurrences"])) for r in agreed],
                                  [(44, 1), (51, 2), (53, 2), (58, 2), (66, 2), (68, 2)])
            if engine == "bloodgraph":
                self.assertEqual(aliases, [])
                continue
            self.assertEqual(len(aliases), 5)
            self.assertEqual(sum(int(r["occurrences"]) for r in aliases), 6)
            reviewed = [r for r in ledger if r["reference"] == engine]
            self.assertCountEqual([(r["source_id"], r["target_id"]) for r in aliases],
                                  [(r["source_id"], r["target_id"]) for r in reviewed])
            self.assertTrue(all(r["classification"] == "CodeGraph defect" for r in reviewed))

    def test_member_occurrences_not_just_distinct_edges(self):
        with Path(__file__).with_name("dart-members-v101.csv").open() as f:
            rows = list(csv.DictReader(f))

        def sites(engine):
            result = Counter()
            for r in rows:
                if r["engine"] == engine:
                    key = (r["source_id"], r["target_id"], r["name"], r["relation"], int(r["line"]))
                    result[key] += int(r["occurrences"])
            return result

        old, new = sites("format100"), sites("bloodgraph")
        self.assertFalse(old - new)
        self.assertEqual(list(old.values()), [1])
        self.assertEqual([k[2:] for k, count in new.items() if count == 2],
                         [("ProviderT", "references", 41)])
        added = new - old
        self.assertEqual(Counter(k[3] for k in added.elements()), {"calls": 15, "references": 15})
        self.assertEqual(len({k[:2] for k in new} - {k[:2] for k in old}), 21)
        self.assertCountEqual([k[4] for k in added if k[2] == "create"], [44, 47])
        self.assertCountEqual([k[4] for k in added if k[2] == "FactoryT"], [44, 46])
        for pin in ("release", "development"):
            peer = sites(pin)
            self.assertFalse(new - peer)
            self.assertCountEqual([k[2:] for k in (peer - new).elements()],
                                  [("ConfigT", "references", 63), ("ConfigT", "references", 67)])

    def test_static_reads_match_analyzer_positions_without_legacy_duplicates(self):
        with Path(__file__).with_name("dart-reads-v102.csv").open() as f:
            sites = list(csv.DictReader(f))
        with Path(__file__).with_name("depth-reviews.csv").open() as f:
            decisions = [r for r in csv.DictReader(f) if "dart-reads-v102.csv" in r["evidence"]]

        def items(engine):
            return Counter((r["source_id"], r["target_id"], r["name"], r["relation"],
                            r["line"] if r["name"] != "COL_LIMIT" else "normalized")
                           for r in sites if r["engine"] == engine
                           for _ in range(int(r["occurrences"])))

        new = items("bloodgraph")
        self.assertFalse(items("format101") - new)
        self.assertEqual(sum(new.values()), 15)
        self.assertEqual([r["line"] for r in sites if r["engine"] == "bloodgraph"
                          and r["name"] == "COL_LIMIT"], ["13"])
        self.assertCountEqual([k[4] for k in new.elements() if k[3] == "calls"], ["87", "92"])
        self.assertCountEqual([k[4] for k in new.elements() if k[2] == "ConfigT"],
                              ["23", "63", "65", "67"])
        for pin in ("release", "development"):
            peer = items(pin)
            self.assertFalse(peer - new)
            extra = new - peer
            self.assertCountEqual([(k[2], k[3], k[4]) for k in extra.elements()],
                                  [(name, "references", line) for name, line in (
                                      ("instance", "24"), ("instance", "64"),
                                      ("instance", "67"), ("retries", "65"))])
            self.assertCountEqual([(r["source_id"], r["target_id"]) for r in decisions
                                   if r["reference"] == pin], {k[:2] for k in extra})
        self.assertEqual(len(decisions), 6)
        self.assertTrue(all(r["classification"] == "Legitimate semantic difference" for r in decisions))

    def test_require_exact_unknown_qualifier_in_a_unique_chain(self):
        text = "FactoryT.create().run();"
        errors = {(1, 8, "UNDEFINED_IDENTIFIER")}
        for name in ("create", "run"):
            self.assertEqual(unbound_root(text, name, errors), ("FactoryT", 1))
            self.assertIsNone(unbound_root(text, name, {(1, 7, "UNDEFINED_IDENTIFIER")}))
            self.assertIsNone(unbound_root(text, name, {(1, 8, "UNDEFINED_METHOD")}))
            self.assertIsNone(unbound_root(text + " " + text, name, errors))
            self.assertIsNone(unbound_root("other." + text, name, {(7, 8, "UNDEFINED_IDENTIFIER")}))
            self.assertIsNone(unbound_root("// " + text, name, {(4, 8, "UNDEFINED_IDENTIFIER")}))
            self.assertEqual(unbound_root("😀 " + text, name, {(4, 8, "UNDEFINED_IDENTIFIER")}),
                             ("FactoryT", 4))

    def test_unbound_qualifiers_cover_only_reviewed_foreign_targets(self):
        with Path(__file__).with_name("dart-qualifiers-v102.csv").open() as f:
            sites = list(csv.DictReader(f))
        with Path(__file__).with_name("depth-reviews.csv").open() as f:
            ledger = [r for r in csv.DictReader(f) if "dart-qualifiers-v102.csv" in r["evidence"]]
        for pin in ("release", "development"):
            subset = [r for r in sites if r["reference"] == pin]
            self.assertEqual(len(subset), 9)
            self.assertEqual(len({(r["source"], r["line"]) for r in subset}), 8)
            for site in subset:
                (item,) = [r for r in ledger if r["reference"] == pin and
                           (r["source_id"], r["target_id"]) == (site["source_id"], site["target_id"])]
                self.assertEqual((item["only"], item["relation"], item["classification"]),
                                 (pin, "calls", "CodeGraph defect"))
                self.assertEqual(Path(item["target_file"]).name, site["destination"])
                self.assertEqual(item["target_line"], site["declaration"])
                self.assertIn(f'{site["source"]}:{site["line"]}:{site["column"]}', item["evidence"])
                self.assertNotEqual(site["source"], site["destination"])

    def test_decisions_match_both_pins_and_exclude_syntax_errors(self):
        with Path(__file__).with_name("dart-spans-v92.csv").open() as f:
            spans = list(csv.DictReader(f))
        with Path(__file__).with_name("depth-reviews.csv").open() as f:
            reviewed = [r for r in csv.DictReader(f) if "dart-spans-v92.csv" in r["evidence"]]

        def key(row):
            return row["reference"], row["source_id"], row["target_id"], row["relation"]

        rejected = {"TortureSigs.dart", "TortureGenericCalls.dart", "broken-shapes.dart"}
        evidence = {key(r): r for r in spans if r["source"] not in rejected}
        for pin in ("release", "development"):
            self.assertEqual(sum(r["reference"] == pin for r in spans), 57)
            self.assertEqual(sum(r["reference"] == pin for r in reviewed), 51)
        self.assertCountEqual([key(r) for r in reviewed], list(evidence))
        for r in reviewed:
            item = evidence[key(r)]
            self.assertEqual(r["only"], item["engine"])
            self.assertEqual(Path(r["source_file"]).name, item["source"])
            self.assertEqual(Path(r["target_file"]).name, item["destination"])
            self.assertIn(item["diagnostics"], r["evidence"])
            self.assertEqual(r["classification"], "CodeGraph defect")


if __name__ == "__main__":
    unittest.main()
