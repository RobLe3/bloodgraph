"""Render the documentation-only GitHub landing page to stdout. Never push or switch branches."""
from pathlib import Path
import re
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
REPO = "https://github.com/RobLe3/bloodgraph"
LEGACY = "## Working with the older source on main"


def render(old, source, rev):
    if not re.fullmatch(r"[a-f0-9]{40}", rev):
        raise ValueError("use a full verified checkpoint SHA")
    if old.count(LEGACY) != 1 or "(format 57)" not in old.split(LEGACY)[1]:
        raise ValueError("main has changed: review the source-specific guide before updating")
    fmt, = re.findall(r"\(format (\d+)\)", source)

    def pin(match):
        link = match.group(1)
        if link.startswith(("https://", "docs/assets/")):
            return match.group(0)
        if link.startswith("#"):
            link = "README.md" + link
        if not (ROOT / link.partition("#")[0]).is_file():
            raise ValueError(f"unknown link: {link}")
        base = f"{REPO}/blob/{rev}"
        if link.endswith((".zip", ".sha256")):
            base = f"https://raw.githubusercontent.com/RobLe3/bloodgraph/{rev}"
        return f"]({base}/{link})"

    def part(start, end):
        body = source.split(start, 1)[1].split(end, 1)[0].strip()
        return re.sub(r"\]\(([^)]+)\)", pin, body)

    preview, = re.findall(r"^\*\*Source preview: `([^`]+)`\*\*", source, re.M)
    intro = source.split("[Build and test]", 1)[0]
    features = part("## Development highlights", "## Build and test")
    benchmarks = part("## Benchmarks", "## Language coverage")
    landing = intro + f"""[Latest build]({REPO}/tree/checkpoints/latest) · [Features](#development-highlights) · [Support matrix](#support-matrix) · [Benchmarks](#benchmarks) · [Language guide]({REPO}/blob/{rev}/README.md#language-coverage) · [Progress]({REPO}/blob/{rev}/PROGRESS.md)

> **Experimental. Keep CodeGraph installed.** The source on `main` is an older snapshot. The features and test results below describe [development format {fmt}]({REPO}/tree/{rev}). An empty caller list does not prove that a symbol is unused.

## Try the latest build

**Source preview: `{preview}`** · Not a stable release. Use the checkpoint branch below, not the older default checkout.

Use a fresh directory, a disposable workspace and the [build prerequisites]({REPO}/blob/{rev}/README.md#build-and-test). Keep the launcher and worker from the same build. Neither should open a CodeGraph index.

```sh
git clone --branch checkpoints/latest --single-branch https://github.com/RobLe3/bloodgraph.git bloodgraph-latest
cd bloodgraph-latest
git rev-parse HEAD
make preview
./dist/bloodgraph --version
```

Record the full commit for comparisons. To reproduce this exact format {fmt} revision, run `git switch --detach {rev}` in the fresh clone before building. The first checkpoint of a format can have an older SDK. See the [CLI examples]({REPO}/blob/{rev}/README.md#query-a-workspace), [MCP setup]({REPO}/blob/{rev}/README.md#use-alongside-codegraph) and [Node SDK]({REPO}/blob/{rev}/sdk/node/README.md).

## Development highlights

{features}

## Benchmarks

{benchmarks}

[Open blockers]({REPO}/blob/{rev}/docs/BLOCKERS.md) include graph completeness and release qualification.

{LEGACY}""" + old.split(LEGACY)[1]

    # GitHub's branch-based raw URLs can serve the old graphic after a
    # README update. Pin both motion choices to the exact tested assets.
    return re.sub(r'(src|srcset)="docs/assets/', rf'\1="{REPO}/raw/{rev}/docs/assets/', landing)


if __name__ == "__main__":
    revision = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    source = subprocess.check_output(["git", "show", "HEAD:README.md"], cwd=ROOT, text=True)
    sys.stdout.write(render(Path(sys.argv[1]).read_text(), source, revision))
