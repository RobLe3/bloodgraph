"""Keep the launch chart consistent with its accessible text equivalent."""
from pathlib import Path
import re
import unittest
from xml.etree import ElementTree as ET


class LaunchAssets(unittest.TestCase):
    def test_graphics_are_self_contained_and_motion_is_optional(self):
        repo = Path(__file__).resolve().parents[1]
        guide = (repo / "README.md").read_text()
        for name in ("bloodgraph", "launch"):
            path = f"docs/assets/{name}.svg"
            self.assertIn(f"]({path})", guide)
            source = (repo / path).read_text()
            svg = ET.fromstring(source)
            self.assertTrue(svg.findtext("{*}title"))
            self.assertTrue(svg.findtext("{*}desc"))
            self.assertIsNone(svg.find(".//{*}script"))
            for node in svg.iter():
                if "href" in node.attrib:
                    self.assertTrue(node.attrib["href"].startswith("#"))
            if name == "bloodgraph":
                self.assertIn("prefers-reduced-motion: no-preference", source)
                self.assertIn(".trace { visibility:hidden }", source)
            else:
                self.assertNotIn("animation", source)
                values = [t.text for t in svg.iterfind(".//{*}text") if re.fullmatch(r"[\d,.]+", t.text)]
                self.assertEqual(len(values), 9)
                rows = guide.split("<summary>Launch measurements in plain text</summary>")[1].split("</details>")[0]
                self.assertEqual(values, re.findall(r"\b[\d,.]+(?= (?:s|MiB|ms) )", rows))
