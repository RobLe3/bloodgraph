"""Export a disposable graph. Optionally exercise its local controls in Chromium."""

import argparse
import base64
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess as sp
from tempfile import TemporaryDirectory

from coexist import BG


def digest(body):
    return "sha256-" + base64.b64encode(hashlib.sha256(body.encode()).digest()).decode()


def unpack(page):
    assert page.startswith("<!doctype html>")
    for tag in ("script", "style"):
        text = page.split(f"<{tag}>")[1].split(f"</{tag}>")[0]
        assert f"{tag}-src '{digest(text)}'" in page
    assert "default-src 'none'" in page
    assert page.count("</script>") == 2
    data = page.split('type="application/json">')[1].split("</script>")[0]
    assert "<" not in data
    return json.loads(data)


def browser(chrome, folder, page):
    out = folder / "snapshot.html"
    cmd = [
        chrome,
        "--headless",
        "--no-first-run",
        "--no-default-browser-check",
        "--disable-background-networking",
        "--disable-sync",
        "--disable-extensions",
        f"--user-data-dir={folder / 'browser'}",
        "--dump-dom",
        out.as_uri(),
    ]

    def render(html):
        out.write_text(html)
        return sp.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=30,
            cwd=folder,
            env=dict(os.environ, HOME=str(folder)),
            check=True,
        ).stdout

    # Render the exact output first, without a test harness.
    dom = render(page)
    assert 'id="inTitle">Callers · 1' in dom
    assert 'id="outTitle">Callees · 1' in dom
    assert "&lt;/script&gt;" in dom and "READ_ONLY_🐝" in dom
    assert "<img " not in dom
    # In a disposable copy authorize one additional fixed test script.
    exercise = """
const get = id => document.getElementById(id);
const seen = [];
get('outgoing').querySelector('button').click();
seen.push(get('name').textContent);
get('incoming').querySelector('button').click();
seen.push(get('name').textContent);
document.dispatchEvent(new KeyboardEvent('keydown', {key:'/'}));
seen.push(document.activeElement.id);
get('filter').value = 'bootstrap';
get('filter').dispatchEvent(new Event('input'));
seen.push(get('symbols').childElementCount);
get('filter').dispatchEvent(new KeyboardEvent('keydown', {key:'Enter', bubbles:true}));
seen.push(get('name').textContent);
document.body.setAttribute('data-exercise', seen.join('/'));
"""
    instrumented = page.replace(
        "script-src ", f"script-src '{digest(exercise)}' ", 1
    ).replace("</body>", f"<script>{exercise}</script></body>")
    assert re.search(
        'data-exercise="[^/]*renderTitle/[^/]*updateView/filter/1/[^/]*bootstrap"',
        render(instrumented),
    )


def main(chrome):
    with TemporaryDirectory() as tmp:
        folder = Path(tmp).resolve()
        work = folder / "sample"
        work.mkdir()
        target = work / "screen.ts"
        target.write_text(
            'export function renderTitle(){return "Title"}\n'
            'export function updateView(){const text = "READ_ONLY_🐝</script><img src=x>";return renderTitle()+text}\n'
            "export function bootstrap(){return updateView()}\n"
        )

        def run(*args, expected=0):
            p = sp.run(
                [BG, *args],
                cwd=work,
                text=True,
                capture_output=True,
                timeout=10,
                env={"PATH": "", "HOME": str(folder)},
            )
            assert p.returncode == expected, (args, p.returncode, p.stderr)
            if expected:
                assert not p.stdout
            return p.stdout

        run("index")
        run("ui", "updateView", expected=2)
        run("web", "--html", "--port", "4000", "updateView", expected=2)
        run("context", "updateView", "--html", expected=2)
        run("ui", "updateView", "--html", "-n", "101", expected=2)
        args = ["updateView", "--html"]
        page = run("ui", *args)
        assert page == run("web", *args) and "READ_ONLY" not in page
        name, code, graph = unpack(page)
        assert name == "updateView" and code is False and graph["blocks"] == []
        assert len(graph["nodes"]) == 3 and len(graph["edges"]) == 2
        limited = unpack(run("ui", *args, "-n", "1"))[2]
        assert limited["more"] and len(limited["nodes"]) == 1 and not limited["edges"]
        assert not unpack(run("ui", "zzNoSuchName", "--html"))[2]["nodes"]
        query = "</script><img src=x>"
        assert unpack(run("ui", query, "--html"))[0] == query
        full = run("ui", *args, "--include-code")
        _, code, graph = unpack(full)
        assert code and "READ_ONLY_🐝</script>" in graph["blocks"][0]["content"]
        for i, block in zip(graph["blockIndices"], graph["blocks"], strict=True):
            assert block["nodeName"] == graph["nodes"][i]["name"]
        target.write_text("export function updateView() {}")
        run("ui", *args, "--include-code", expected=1)
        assert run("ui", *args) == page
        if chrome:
            browser(chrome, folder, full)
        print("Snapshot export OK; browser:", "passed" if chrome else "not exercised")


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--chrome", type=Path)
    main(parser.parse_args().chrome)
