"""Small executable checks on guarded kernel routes, not language qualification."""

import unittest
import test_contracts as common
from test_contracts import canonical, cli


class LanguageRoutes(unittest.TestCase):
    setUp = common.Contract.setUp
    put = common.Contract.put

    def test_rust_impl_same_distance_and_last_line(self):
        # The timed upstream check changed to hold lookup distance fixed.
        # This is a correctness guard, not a timing equivalence claim.
        for lines in (500, 2000, 8000, 32000):
            last_block = lines // 16 * 16
            rows = ["struct Item;"] + [""] * (last_block - 17)
            rows.extend(["impl Item {"] + [""] * 14 + ["fn at_end(&self) {} }"])
            if lines > last_block:
                rows.extend(
                    ["impl Item {"]
                    + [""] * (lines - last_block - 2)
                    + ["fn partial(&self) {} }"]
                )
            self.assertEqual(len(rows), lines)
            self.put("src/lib.rs", "\n".join(rows))
            cli(self.root, "index")
            self.assertEqual(
                cli(self.root, "node", "Item::at_end")[0]["first"], last_block
            )
            if lines > last_block:
                self.assertEqual(
                    cli(self.root, "node", "Item::partial")[0]["first"], lines
                )

    def test_unicode_recovery_keeps_declarations_and_spans(self):
        for suffix in ("ts", "tsx", "js", "jsx"):
            self.put(
                "page." + suffix,
                "// α 🤝\r\nfunction render"
                + suffix
                + "() {return 'λ'}\r\nconst broken = ;",
            )
        report = cli(self.root, "index")
        self.assertEqual(report["incomplete"], 0, cli(self.root, "files"))
        for suffix in ("ts", "tsx", "js", "jsx"):
            rows = cli(self.root, "node", "render" + suffix)
            self.assertEqual(len(rows), 1)
            self.assertEqual(
                rows[0]["body"], "function render" + suffix + "() {return 'λ'}"
            )

    def test_header_routing(self):
        self.put("plain.h", "/* namespace sample {} */\nint run(int);")
        self.put("header.h", "namespace sample { class Item {}; }")
        self.put("widget.h", "@interface Example : NSObject\n@end")
        cli(self.root, "index")
        self.assertEqual(
            {x["path"]: x["language"] for x in cli(self.root, "files")},
            {"plain.h": "c", "header.h": "cpp", "widget.h": "objc"},
        )
        self.put("widget.h", "int run(int);")
        cli(self.root, "sync")
        self.assertEqual(
            [x["language"] for x in cli(self.root, "files") if x["path"] == "widget.h"],
            ["c"],
        )

    def test_native_declarations_and_templates(self):
        samples = {
            "task.py": ("def pythonMarker():\n    return 17\n", "pythonMarker"),
            "task.go": ("package task\nfunc GoMarker() int {return 1}\n", "GoMarker"),
            "Task.java": ("class JavaMarker { void work() {} }", "JavaMarker"),
            "lib.cpp": ("int cppMarker(){return 1;}", "cppMarker"),
            "panel.vue": (
                '<script lang="ts">\nexport function vueMarker(){return 2}\n</script>\n',
                "vueMarker",
            ),
            "counter.svelte": (
                "<script>\nfunction svelteMarker(){return 2}\n</script>",
                "svelteMarker",
            ),
            "view.astro": (
                "---\nfunction astroMarker(){return 2}\n---\n<section>Hello</section>",
                "astroMarker",
            ),
            "module.kt": ("fun kotlinMarker(): Int { return 1 }", "kotlinMarker"),
            "my.dart": ("int dartMarker(){return 1;}", "dartMarker"),
        }
        for file, (src, _) in samples.items():
            self.put(file, src)
        report = cli(self.root, "index")
        self.assertEqual(report["files"], len(samples))
        self.assertEqual(report["incomplete"], 0, cli(self.root, "files"))
        for file, (_, marker) in samples.items():
            with self.subTest(file=file):
                matched = cli(self.root, "node", marker)
                self.assertEqual([x["path"] for x in matched], [file])
                self.assertIn(marker, matched[0]["body"])
        (self.root / "panel.vue").unlink()
        self.put("task.py", "def renamed():\n    return 18\n")
        cli(self.root, "sync")
        self.assertFalse(cli(self.root, "node", "vueMarker"))
        self.assertFalse(cli(self.root, "node", "pythonMarker"))
        updated = canonical(self.root)
        cli(self.root, "index")
        self.assertEqual(updated, canonical(self.root))


if __name__ == "__main__":
    unittest.main()
