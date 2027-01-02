"""Reconcile actual references separately from ambiguous declaration policies."""
from collections import Counter
import csv
from pathlib import Path
import unittest


def records(name):
    with Path(__file__).with_name(name).open() as f:
        return list(csv.DictReader(f))


class TerraformReferences(unittest.TestCase):
    def setUp(self):
        self.sites = records("terraform-sites-v96.csv")

    def test_recovered_occurrences_match_both_pins(self):
        changes = records("terraform-resolved-v96.csv")
        for peer in ("release", "development"):
            pairs = {(r["source_id"], r["target_id"]) for r in changes if r["reference"] == peer}
            self.assertEqual(len(pairs), 3)

            def hits(engine):
                return Counter((r["source_id"], r["target_id"], r["line"], r["address"],
                                r["path"], r["occurrences"]) for r in self.sites
                               if r["engine"] == engine and (r["source_id"], r["target_id"]) in pairs)

            actual = hits("bloodgraph")
            self.assertEqual(actual, hits(peer))
            self.assertEqual({key[:2] for key in actual}, pairs)
            self.assertCountEqual([(int(key[2]), key[3], key[5]) for key in actual.elements()],
                                  [(94, "module.db", "1"), (135, "module.db", "1"),
                                   (189, "data.http.probe", "1")])

    def test_damaged_resource_does_not_own_the_following_output(self):
        sites = records("terraform-recovery-v97.csv")
        warnings = records("terraform-diagnostics-v97.csv")
        self.assertEqual(len(warnings), 4)
        self.assertTrue(all(r["bg_warning"] == "1" for r in warnings))
        for engine in ("bloodgraph", "release", "development"):
            rows = [r for r in sites if r["engine"] == engine and
                    r["target_path"].endswith("/broken-wide.tf")]
            (link,) = [r for r in rows if r["source_id"]]
            self.assertEqual((link["address"], link["declaration"], link["line"],
                              link["occurrences"]), ("aws_s3_bucket.b", "6", "14", "1"))
            if engine == "bloodgraph":
                (output,) = [r for r in rows if r["address"] == "output.größe"]
                self.assertEqual(output["declaration"], "13")
                self.assertEqual(link["source_id"], output["target_id"])
                self.assertNotEqual(link["source_id"], link["target_id"])
            else:
                self.assertEqual(link["source_id"], link["target_id"])

    def test_provider_disagreements_are_not_valid_unambiguous_links(self):
        sites = records("terraform-providers-v98.csv")
        decisions = records("depth-reviews.csv")
        bg = [r for r in sites if r["engine"] == "bloodgraph"]
        self.assertFalse(any(int(r["occurrences"]) for r in bg))
        self.assertEqual({(Path(r["target_path"]).name, int(r["declaration"])) for r in bg
                          if r["address"] == "provider.aws.east"},
                         {("broken-shapes.tf", 7), ("torture.tf", 18)})
        targets = {r["target_id"] for r in bg}
        for engine in ("release", "development"):
            peer = [r for r in sites if r["engine"] == engine]
            self.assertEqual(targets, {r["target_id"] for r in peer})
            edges = [r for r in peer if r["source_id"]]
            self.assertCountEqual([(int(r["line"]), int(r["declaration"])) for r in edges],
                                  [(19, 7), (44, 7), (73, 7), (130, 7), (286, 7),
                                   (110, 23), (92, 28), (131, 12)])
            reviewed = [r for r in decisions if r["reference"] == engine
                        and "terraform-providers-v98.csv" in r["evidence"]]
            self.assertCountEqual([(r["source_id"], r["target_id"]) for r in edges],
                                  [(r["source_id"], r["target_id"]) for r in reviewed])
            self.assertEqual(Counter(r["classification"] for r in reviewed),
                             {"CodeGraph defect": 2, "Legitimate semantic difference": 6})

    def test_duplicates_are_not_recovered_references(self):
        decisions = records("depth-reviews.csv")
        for peer in ("release", "development"):
            reviewed = [r for r in decisions if r["reference"] == peer
                        and "terraform-sites-v96.csv" in r["evidence"]]
            self.assertEqual(len(reviewed), 27)
            self.assertTrue(all(r["classification"] == "Legitimate semantic difference"
                                for r in reviewed))
            keys = {(r["source_id"], r["target_id"]) for r in reviewed}
            sites = [r for r in self.sites if r["engine"] == peer and
                     (r["source_id"], r["target_id"]) in keys]
            self.assertEqual({(r["source_id"], r["target_id"]) for r in sites}, keys)
            self.assertEqual(sum(int(r["occurrences"]) for r in sites), 28)
            addresses = {r["address"] for r in sites}
            self.assertEqual(addresses, {"var.region", "local.name", "module.vpc",
                                         "aws_instance.web", "aws_s3_bucket.logs", "data.aws_ami.ubuntu"})
            for address in addresses:
                rows = [r for r in self.sites if r["address"] == address]

                def declarations(engine):
                    return {(r["target_id"], r["target_path"], r["declaration"])
                            for r in rows if r["engine"] == engine}

                candidates = declarations("bloodgraph")
                self.assertEqual(candidates, declarations(peer))
                self.assertEqual(len(candidates), 2)
                self.assertEqual({Path(path).name for _, path, _ in candidates},
                                 {"broken-shapes.tf", "torture.tf"})
                self.assertFalse(any(int(r["occurrences"]) for r in rows
                                     if r["engine"] == "bloodgraph"))


if __name__ == "__main__":
    unittest.main()
