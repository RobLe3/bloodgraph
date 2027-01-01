"""Check the same PHP import through CLI, MCP and a live SDK reader."""
import argparse
import json
import os
from pathlib import Path
import subprocess as sp
from tempfile import TemporaryDirectory

from coexist import BG, client


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--node", required=True, type=Path)
    node = parser.parse_args().node.resolve()
    with TemporaryDirectory() as tmp:
        root = Path(tmp).resolve() / "project"
        root.mkdir()
        (root / "app.php").write_text("""<?php
require_once __DIR__ . '/real.php';
use function Pricing\\cost as price;
function quote() { return price(); }
""")
        provider = root / "real.php"
        body = "<?php namespace Pricing; function cost() { return 7; }"
        provider.write_text(body)
        (root / "other.php").write_text(body.replace("Pricing", "Another"))
        env = dict(os.environ, HOME=tmp, PATH="")

        def cli(*args):
            return json.loads(sp.check_output([BG, *args, "--json"], env=env, cwd=root, timeout=15))

        assert cli("index")["incomplete"] == 0
        with client([BG, "serve", "--mcp"], root, env, native=True) as send:
            def check(seq, present):
                rows = cli("callees", "quote")
                assert [(r["path"], r["name"]) for r in rows] == ([("real.php", "cost")] if present else [])
                reply = send("tools/call", {"name": "bloodgraph_callees",
                                            "arguments": {"symbol": "quote"}}, seq)
                assert not reply.get("isError"), reply
                text = reply["content"][0]["text"]
                if present:
                    assert "real.php" in text and "cost" in text and "other.php" not in text, text
                else:
                    assert text.strip() == "No matches.", text

            check(3, True)
            sp.run([node, "--no-warnings", Path(__file__).with_suffix(".cjs")],
                   cwd=root, env=env, check=True, timeout=20)
            check(4, False)
            provider.write_text(body)
            cli("sync")
            check(5, True)
        print("PHP import, collision, removal and restoration passed")


if __name__ == "__main__":
    main()
