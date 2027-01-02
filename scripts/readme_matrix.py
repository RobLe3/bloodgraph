"""Render the verified Quickcheck rows and the platform qualification table."""
import argparse
import csv
from pathlib import Path
from xml.sax.saxutils import escape

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "docs/assets/support.svg"


def matrix():
    with (ROOT / "benchmarks/breadth-v148.csv").open() as f:
        rows = list(csv.DictReader(f))
    scores = {}
    for row in rows:
        key = row.pop("language")
        layout = row.pop("variant")
        group = scores.setdefault(key, {})
        if layout in group:
            raise ValueError(f"duplicate {key} {layout}")
        group[layout] = row
    if len(scores) != 40:
        raise ValueError("update layout for a changed sample")
    svg = ['<svg xmlns="http://www.w3.org/2000/svg" width="1040" height="680" viewBox="0 0 1040 680" role="img" aria-labelledby="title description">',
           '  <title id="title">Language checks and release platform status</title>',
           '  <desc id="description">Quickcheck measures three calls per language in each of two layouts. Platform status refers to distribution qualification.</desc>',
           '  <rect width="1040" height="680" fill="#120c0d"/>',
           '  <g font-family="Arial, Helvetica, sans-serif" font-size="18" fill="#efe9ea">',
           '    <g fill="#ff4965" font-size="19" font-weight="bold" letter-spacing="2">',
           '      <text x="30" y="42">LANGUAGE CHECKS</text>',
           '      <text x="30" y="495">RELEASE PLATFORMS</text>',
           '      <text x="1010" y="495" text-anchor="end" letter-spacing="0" font-weight="normal" fill="#c6bdc0">No distribution qualified</text>',
           '    </g>',
           '    <text x="1010" y="42" text-anchor="end" fill="#c6bdc0">0.1.0-alpha.2 · Exact calls per project · both layouts</text>',
           '    <path d="M30 65H1010M30 451H1010M30 518H1010M30 568H1010M30 618H1010" stroke="#483136"/>']
    for i, (lang, group) in enumerate(sorted(scores.items())):
        row = group["duplicate"]
        if group["distinct"] != row or row["definitions"] != "8" or row["noncall"] != "clear":
            raise ValueError(f"report {lang} separately")
        x, y = 30 + 251 * (i // 10), 98 + 36 * (i % 10)
        value = row["exact_calls"]
        color = "#ff5773" if value != "3" else "#c6bdc0"
        svg.append(f'    <text x="{x}" y="{y}">{escape(lang)}</text>')
        svg.append(f'    <text x="{x+212}" y="{y}" text-anchor="end" fill="{color}" font-weight="bold">{value}/3</text>')
    support = (ROOT / "docs/SUPPORT.md").read_text().split("For **each cell**")[0]
    labels = {"Source build and local tests only": "Local tests only", "No independent run": "Not qualified",
              "Independent source test only": "Source tested only"}
    for i, line in enumerate(["Platform", "ARM64", "x64"]):
        svg.append(f'    <text x="30" y="{550+50*i}" fill="#ff5773" font-weight="bold">{line}</text>')
    for x, system in zip((320, 572, 824), ("macOS", "Linux", "Windows"), strict=True):
        line, = [s for s in support.splitlines() if s.startswith("| " + system + " |")]
        _, arm, x64 = line.strip("| ").split(" | ")
        for y, value in zip((550, 600, 650), (system, labels[arm], labels[x64]), strict=True):
            svg.append(f'    <text x="{x}" y="{y}">{value}</text>')
    return "\n".join([*svg, "  </g>", "</svg>", ""])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    if parser.parse_args().check:
        if OUT.read_text() != matrix():
            raise SystemExit("stale support.svg")
    else:
        OUT.write_text(matrix())
