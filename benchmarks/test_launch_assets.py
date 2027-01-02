"""Keep the launch chart consistent with its accessible text equivalent."""
from pathlib import Path
import json
import re
import subprocess
import sys
import unittest
from xml.etree import ElementTree as ET


class LaunchAssets(unittest.TestCase):
    def test_support_matrix(self):
        repo = Path(__file__).resolve().parents[1]
        subprocess.run([sys.executable, "-B", repo / "scripts/readme_matrix.py", "--check"], check=True)

    def test_preview_measurements(self):
        repo = Path(__file__).resolve().parents[1]
        subprocess.run([sys.executable, "-B", repo / "scripts/readme_preview.py", "--check"], check=True)

        matrix = (repo / "docs/assets/support.svg").read_text()
        self.assertIn("0.1.0-alpha.2", matrix)
        self.assertIn("Source tested only", matrix)
        self.assertEqual(matrix.count(">3/3<"), 39)
        self.assertEqual(matrix.count(">1/3<"), 1)
        chart = ET.parse(repo / "docs/assets/preview.svg")
        values = [t.text for t in chart.iterfind(".//{*}text") if re.fullmatch(r"[+-][0-9.]+%", t.text)]
        guide = (repo / "README.md").read_text()
        block = guide.split("<summary>Compare the four pairs per snapshot</summary>")[1].split("</details>")[0]
        self.assertEqual(len(values), 9)
        self.assertEqual(values, re.findall(r"[+-][0-9.]+%", block))

    def test_graphics_are_self_contained_and_motion_is_optional(self):
        repo = Path(__file__).resolve().parents[1]
        guide = (repo / "README.md").read_text()
        for name in ("bloodgraph", "launch", "preview", "features", "support"):
            path = f"docs/assets/{name}.svg"
            self.assertTrue(f"]({path})" in guide or f'src="{path}"' in guide)
            source = (repo / path).read_text()
            svg = ET.fromstring(source)
            self.assertTrue(svg.findtext("{*}title"))
            self.assertTrue(svg.findtext("{*}desc"))
            self.assertIsNone(svg.find(".//{*}script"))
            for node in svg.iter():
                if "href" in node.attrib:
                    self.assertTrue(node.attrib["href"].startswith("#"))
            if name == "bloodgraph":
                links = svg.find('.//*[@class="links"]')
                self.assertEqual(links.get("fill"), "none")
                self.assertEqual(links.get("stroke"), "#ed1036")
                self.assertEqual(svg.find('.//*[@class="hollow"]').get("fill"), "#120c0d")
            if name in ("bloodgraph", "launch", "preview"):
                self.assertIn("prefers-reduced-motion: reduce", source)
                self.assertIn(f'srcset="docs/assets/{name}-still.svg"', guide)
                self.assertIn('repeatCount="indefinite"', source)
                still = (repo / f"docs/assets/{name}-still.svg").read_text()
                self.assertNotIn("<animate", still)
                for group in list(svg.iter()):
                    for child in list(group):
                        if child.get("class") == "motion" or child.tag.endswith("}style"):
                            group.remove(child)
                def shape(root):
                    return [(n.tag, n.attrib, (n.text or "").strip()) for n in root.iter()
                            if not n.tag.endswith("}desc")]
                self.assertEqual(shape(svg), shape(ET.fromstring(still)))
            if name == "launch":
                values = [t.text for t in svg.iterfind(".//{*}text") if re.fullmatch(r"[\d,.]+", t.text)]
                self.assertEqual(len(values), 9)
                rows = guide.split("<summary>Launch measurements in plain text</summary>")[1].split("</details>")[0]
                self.assertEqual(values, re.findall(r"\b[\d,.]+(?= (?:s|MiB|ms) )", rows))
                html = (repo / "benchmarks/launch.html").read_text()
                self.assertEqual([v.replace(",", "") for v in values], re.findall(r"<td>([0-9.]+)</td>", html))
                for i, peer in enumerate(("Codebase Memory", "CodeGraph"), 1):
                    block = guide.split(f"<summary>Compare with {peer}</summary>")[1].split("</details>")[0]
                    numbers = [float(v.replace(",", "")) for v in values]
                    calculated = [f"{100*(1-numbers[j]/numbers[3*i+j]):.1f}%" for j in range(3)]
                    self.assertEqual(calculated, re.findall(r"[0-9.]+%", block))

    def test_homepage_pins_the_evidence_but_preserves_the_main_guide(self):
        repo = Path(__file__).resolve().parents[1]
        sys.path.insert(0, str(repo / "scripts"))
        try:
            from readme_home import LEGACY, render
        finally:
            sys.path.pop(0)
        source = (repo / "README.md").read_text()
        rev = "f" * 40
        guide = LEGACY + "\n\nSource guide (format 57).\n"
        page = render("prior overview\n" + guide, source, rev)
        self.assertTrue(page.endswith(guide))
        self.assertEqual(page, render(page, source, rev))
        self.assertIn(f"/{rev}/benchmarks/Bloodgraph-Benchmark.zip", page)
        self.assertIn(f"/{rev}/benchmarks/DEPTH.md", page)
        self.assertIn(f"git switch --detach {rev}", page)
        version = json.loads((repo / "sdk/node/package.json").read_text())["version"]
        self.assertIn(f"**Source preview: `{version}`**", page)
        self.assertIn("./dist/bloodgraph --version", page)
        self.assertIn("Compare with CodeGraph", page)
        self.assertEqual(page.count("<picture>"), 3)
        for asset in ["bloodgraph", "launch", "preview"]:
            for suffix in ("", "-still"):
                self.assertIn(f'/raw/{rev}/docs/assets/{asset}{suffix}.svg"', page)
        self.assertNotIn('src="docs/assets/', page)
        with self.assertRaises(ValueError):
            render("unknown source", source, rev)
