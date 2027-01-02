"""Generate preview charts from reviewed Linux pairs, never from launch timings."""
import argparse
import csv
from html import escape
from pathlib import Path
from statistics import median
import math

ROOT = Path(__file__).resolve().parents[1]
PROJECTS = {"codegraph": ("CodeGraph", 362), "excalidraw": ("Excalidraw", 550),
            "typescript": ("TypeScript", 321)}
METRICS = {"wall": ("Elapsed", "s", 1000), "cpu": ("CPU time", "s", 1000),
           "rss_kib": ("Peak RSS", "MiB", 1024)}


def measure():
    with (ROOT / "benchmarks/preview-linux-v148.csv").open() as stream:
        rows = list(csv.DictReader(stream))
    if len(rows) != 24:
        raise ValueError("expected 24 measurements")
    for project, (label, files) in PROJECTS.items():
        subset = [r for r in rows if r["project"] == project]
        order = [(i, pos, first if pos == 1 else 295 - first)
                 for i, first in enumerate((147, 148, 148, 147), 1) for pos in (1, 2)]
        if [(int(r["round"]), int(r["position"]), int(r["version"])) for r in subset] != order:
            raise ValueError(f"{label}: missing pair or changed starting order")
        if any(int(r["files"]) != files or int(r["changed"]) != files or int(r["incomplete"])
               for r in subset) or len({(r["symbols"], r["calls"]) for r in subset}) != 1:
            raise ValueError(f"{label}: changed input or report")
        data = []
        for key, (_, unit, scale) in METRICS.items():
            values = [float(r[key]) for r in subset]
            if not all(math.isfinite(v) and v > 0 for v in values):
                raise ValueError(f"{label}: invalid {key}")
            a, b = [median(v for v, r in zip(values, subset) if r["version"] == rev) / scale
                    for rev in ("147", "148")]
            delta = 100 * (b / a - 1)
            if abs(delta) > 20:
                raise ValueError("review chart scale")
            data.append((a, b, unit, delta))
        yield label, files, data


def chart(rows, motion):
    lines = ['<svg xmlns="http://www.w3.org/2000/svg" width="1040" height="382" viewBox="0 0 1040 382" role="img" aria-labelledby="title description">',
             '<title id="title">Bloodgraph 0.1.0-alpha.2 · Linux indexing</title>',
             '<desc id="description">Median change from format 147 r2 to 148 r2. Elapsed time fell, CPU time and peak resident memory rose on all three projects. Lower is better.</desc>']
    if motion:
        lines.append('<style>@media (prefers-reduced-motion: reduce) { .motion { display: none } }</style>')
    lines.extend(['<rect width="1040" height="382" fill="#120c0d"/>',
                  '<g font-family="Arial, Helvetica, sans-serif" fill="#f3edef" font-size="18">',
                  '<text x="32" y="40" fill="#ff4965" font-size="19" font-weight="bold" letter-spacing="2">BLOODGRAPH / 0.1.0-alpha.2</text>',
                  '<text x="1008" y="40" text-anchor="end" fill="#d2c9cb">Linux x64 · 147 r2 → 148 r2</text>',
                  '<path d="M32 61H1008M32 108H1008M32 182H1008M32 256H1008M32 330H1008" stroke="#483136"/>',
                  '<text x="32" y="92" font-weight="bold">Source snapshot</text>'])
    for j, (metric, _, _) in enumerate(METRICS.values()):
        lines.append(f'<text x="{358+j*253}" y="92" text-anchor="middle" font-weight="bold">{metric}</text>')
    for i, (project, files, data) in enumerate(rows):
        y = 145 + i * 74
        lines.append(f'<text x="32" y="{y-1}" font-size="21" font-weight="bold">{escape(project)}</text>')
        lines.append(f'<text x="32" y="{y+22}" fill="#bbaeb3" font-size="16">{files} files</text>')
        for j, (_, _, _, delta) in enumerate(data):
            x = 358 + j * 253
            w = abs(delta) * 5
            color = "#f4e3e7" if delta < 0 else "#ff4160"
            left = x-w if delta < 0 else x
            lines.append(f'<text x="{x}" y="{y-2}" text-anchor="middle" fill="{color}" font-size="21" font-weight="bold">{delta:+.1f}%</text>')
            lines.append(f'<path d="M{x-100} {y+15}h200" stroke="#462930" stroke-width="8"/>')
            lines.append(f'<rect x="{left:.3f}" y="{y+11}" width="{w:.3f}" height="8" fill="{color}"/>')
            lines.append(f'<path d="M{x} {y+7}v16" stroke="#f3edef"/>')
            if motion:
                end = x + delta * 5
                lines.append(f'<circle class="motion" cx="{end:.3f}" cy="{y+15}" r="5" fill="#fff" opacity="0"><animate attributeName="cx" values="{x};{end:.3f};{end:.3f}" keyTimes="0;.28;1" dur="6s" repeatCount="indefinite"/><animate attributeName="opacity" values="0;1;1;0;0" keyTimes="0;.04;.24;.32;1" dur="6s" repeatCount="indefinite"/></circle>')
    lines.append('<text x="32" y="362" fill="#d2c9cb" font-size="17">Four pairs per snapshot · Change in medians · Lower is better</text>')
    lines.append('<text x="1008" y="362" text-anchor="end" fill="#d2c9cb" font-size="17">−20% ← 0 → +20%</text>')
    return "\n".join([*lines, "</g>", "</svg>", ""])


def explorer(rows):
    parts = ['<!doctype html><html lang="en"><meta charset="utf-8">',
             '<meta name="viewport" content="width=device-width,initial-scale=1">',
             '<title>Bloodgraph · Preview comparisons</title>',
             '<style>body{background:#120c0d;color:#f3edef;max-width:62rem;margin:auto;padding:2vw;font:1rem/1.5 system-ui}h1,summary{color:#ff5773}summary{cursor:pointer;padding:.6em 0}table{width:100%;border-collapse:collapse;font-variant-numeric:tabular-nums}th,td{text-align:right;border-bottom:1px solid #69494e;padding:.55em .2em}th:first-child{text-align:left}svg{width:100%;height:auto}details{overflow:auto}</style>',
             '<h1>Bloodgraph · Preview indexing</h1>', chart(rows, True),
             '<p>Expand a metric for absolute medians. These are two Bloodgraph revisions, not competing tools. Each row uses four counterbalanced pairs on Linux x64.</p>']
    for i, (metric, unit, _) in enumerate(METRICS.values()):
        parts.append(f'<details><summary>{metric} ({unit})</summary><table><thead><tr><th>Project</th><th>147 r2</th><th>148 r2</th><th>Change</th></tr></thead><tbody>')
        for project, _, data in rows:
            a, b, _, delta = data[i]
            parts.append(f'<tr><th>{project}</th><td>{a:.3f}</td><td>{b:.3f}</td><td>{delta:+.1f}%</td></tr>')
        parts.append('</tbody></table></details>')
    return "\n".join([*parts, '</html>', ''])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true")
    args = parser.parse_args()
    rows = list(measure())
    for name, body in (("docs/assets/preview.svg", chart(rows, True)),
                       ("docs/assets/preview-still.svg", chart(rows, False)),
                       ("benchmarks/preview.html", explorer(rows))):
        target = ROOT / name
        if args.check:
            if target.read_text() != body:
                raise SystemExit(f"stale {name}")
        else:
            target.write_text(body)
