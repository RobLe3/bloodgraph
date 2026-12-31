"""Fresh method scope and sync checks for a Ruby append mistaken for a heredoc."""

from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from test_contracts import canonical, cli


class RubyScope(unittest.TestCase):
    def test_heredoc_and_append_in_one_method(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            (root / "journal.rb").write_text("""class Journal
  def record
    buffer = ""
    buffer <<"line"
    puts <<"BLOCK"
def phantom; never(); end
BLOCK
    commit()
  end
end
""")
            self.assertEqual(cli(root, "index")["incomplete"], 0)
            rows = canonical(root)
            self.assertEqual(
                [s[3] for s in rows["symbols"] if s[2] == "method"], ["record"]
            )
            self.assertEqual(
                sorted(r[2] for r in rows["refs"] if r[3] == "calls"),
                ["commit", "puts"],
            )

    def test_foreign_assignment_does_not_expose_unterminated_heredoc(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            (root / "damaged.rb").write_text("""class Journal
  def earlier
    emit = ""
  end
  def record
    emit <<"TEXT"
    hidden()
  end
  def phantom
    never()
  end
end
""")
            cli(root, "index")
            rows = canonical(root)
            self.assertNotIn("phantom", [s[3] for s in rows["symbols"]])
            self.assertFalse({"hidden", "never"} & {r[2] for r in rows["refs"]})

    def test_append_and_real_heredoc_alternate_without_stale_calls(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            buf = root / "logger.rb"
            for index, (expr, rows) in enumerate(
                (
                    ('buffer <<"rest"', ["ship", "flush"]),
                    (
                        'puts <<"LOG"\ndef phantom; skip(); end\nLOG',
                        ["puts", "ship", "flush"],
                    ),
                    ("buffer <<'line'", ["ship", "flush"]),
                    ('buffer <<"a"\n    buffer <<"b"', ["ship", "flush"]),
                )
            ):
                with self.subTest(expr=expr):
                    buf.write_text(f"""class Logger
  def collect
    buffer = ""
    {expr}
    ship()
  end
  def finish
    flush()
  end
end
""")
                    original = buf.read_bytes()
                    self.assertEqual(
                        cli(root, "index" if index == 0 else "sync")["incomplete"], 0
                    )
                    snapshot = canonical(root)
                    owners = {
                        s[0]: s[3] for s in snapshot["symbols"] if s[2] == "method"
                    }
                    self.assertEqual(sorted(owners.values()), ["collect", "finish"])
                    refs = sorted(
                        (line, owners.get(src), name)
                        for _, src, name, kind, line in snapshot["refs"]
                        if kind == "calls"
                    )
                    self.assertEqual(
                        [(o, n) for _, o, n in refs],
                        [("finish" if n == "flush" else "collect", n) for n in rows],
                    )
                    self.assertEqual(buf.read_bytes(), original)
                    cli(root, "index")
                    self.assertEqual(snapshot, canonical(root))


if __name__ == "__main__":
    unittest.main()
