"""Read 70 reviewed declarations from pinned Git blobs. Never run project code."""

from argparse import ArgumentParser
from collections import Counter
import csv
import json
from hashlib import sha256
from pathlib import Path
import re
import subprocess as sp
import sys
from tempfile import TemporaryDirectory

from language_cells import EXTENSIONS
from language_queries import summarize
from m1 import ROOT, references
from semantic import run

PINS = {
    "radix-ui/primitives": "c86dc05ec93f24ef1a1475d551124abd7335365a",
    "preactjs/preact": "c3867676f183b86c6e7f5cf29ba3ca8a3a9d34d5",
    "reactjs/react-tabs": "a04acb80abddee89bc2e15a947af2175a8031e76",
    "ruby/rake": "09a299d8f43047b7685a65e1862163a23581346a",
    "rust-lang/regex": "fde4946d4a3cb367338a21493ec91ec7106a12b4",
    "anomalyco/blood": "c3b7430d145ebedb7248e0b92a86780d14c8c211",
}
# One-based keyword lines. The first audit mistook a commented example at
# interpolate.rs:130 for a declaration. Use the live function on line 276.
# Blood source starts at the attached attribute, as reported by its compiler.
ANCHORS = {
    "primitives/packages/core/utils/src/array.ts": "1:arrayRemove 10:arrayInsert 18:wrapArray",
    "primitives/packages/core/utils/src/aria.ts": "1:concatAriaDescribedby",
    "primitives/packages/core/utils/src/aria-hidden.ts": "66:notifyExcludedElementMounted 81:notifyExcludedElementUnmounting 98:getNativeDomMembers 122:getNativeDom 127:isElement 131:getParentNode",
    "primitives/packages/react/announce/src/announce.tsx": "196:buildLiveRegionElement 218:buildSelector 230:getLiveRegionPartDataAttr",
    "primitives/packages/react/avatar/src/avatar.tsx": "149:useImageLoadingStatus 195:getImageLoadingStatus 208:useImageCount 228:useUpdateImageCount",
    "primitives/packages/react/checkbox/src/checkbox.tsx": "67:CheckboxProvider 469:isFunction 473:isIndeterminate",
    "preact/src/component.js": "20:BaseComponent 96:getDomSibling 132:resetRenderCount 140:enqueueRender 160:process",
    "preact/src/create-element.js": "16:createElement 44:cloneElement 81:createVNode 107:createRef 111:Fragment",
    "react-tabs/src/components/Tab.jsx": "37:Tab",
    "react-tabs/src/components/TabList.jsx": "18:TabList",
    "react-tabs/src/components/TabPanel.jsx": "26:TabPanel",
    "react-tabs/src/components/Tabs.jsx": "48:getModeFromProps 52:checkForIllegalModeChange 72:Tabs",
    "react-tabs/src/components/UncontrolledTabs.jsx": "9:isNode 14:isTabNode 19:isTabDisabled 25:determineCanUseActiveElement",
    "rake/lib/rake/file_list.rb": "116:include 150:exclude 164:clear_exclude 176:to_a 182:to_ary",
    "rake/lib/rake/task.rb": "52:sources 61:prerequisite_tasks 77:all_prerequisite_tasks 93:source 115:enhance",
    "regex/regex-syntax/src/lib.rs": "203:escape 213:escape_into 262:is_meta_character 305:is_escapeable_character 350:is_word_character 368:try_is_word_character 378:is_word_byte",
    "regex/regex-syntax/src/parser.rs": "13:parse",
    "regex/regex-lite/src/interpolate.rs": "67:string 276:is_valid_cap_letter",
    "blood/std/arena.blood": "30:narrow_u8 36:narrow_u16 42:narrow_u32 48:check_ordinal_bound",
    "blood/std/fs_ops.blood": "10:ensure_parent 32:write_atomic",
    "blood/std/hot.blood": "183:box_new 197:try_box_new 207:box_new_shared 222:try_box_new_shared",
}


def fetch(cache):
    for remote, pin in PINS.items():
        dest = cache / Path(remote).name
        dest.mkdir(parents=True, exist_ok=False)
        sp.run(["git", "-C", dest, "init", "-q"], check=True)
        sp.run(
            [
                "git",
                "-C",
                dest,
                "fetch",
                "--depth",
                "1",
                "https://github.com/" + remote + ".git",
                pin,
            ],
            check=True,
        )


def anchor(text, file, line, name):
    lines = text.splitlines(keepends=True)
    if not 1 <= line <= len(lines):
        raise ValueError("invalid declaration line")
    raw = lines[line - 1].rstrip("\r\n")
    needle = raw.lstrip()
    if not re.match(
        r"(?:(?:export|pub) )?(?:fn|def|const|function) " + re.escape(name) + r"\b",
        needle,
    ):
        raise ValueError(f"not a declaration: {file}:{line} {name}")

    def units(s):
        return len(s.encode("utf-16-le")) // 2

    col = units(raw) - units(needle)
    if file.endswith(".blood") and line > 1 and lines[line - 2].startswith("@"):
        line -= 1
        needle = lines[line - 1] + raw
        col = 0
    return dict(
        name=name,
        file=file,
        line=line,
        col=col,
        offset=units("".join(lines[: line - 1])) + col,
        length=units(needle),
        hash=sha256(needle.encode()).hexdigest(),
    )


def check_blood(text, file, case):
    ns = re.search(r"^namespace ([a-z0-9_.]+);", text, re.M)[1]
    command = ["blood", "show", "--json", ns + "." + case["name"]]
    result = json.loads(sp.check_output(command, cwd=ROOT, timeout=30))
    start = case["line"] - 1
    lines = text.splitlines()
    expected = "\n".join(
        lines[start : start + (2 if lines[start].startswith("@") else 1)]
    )
    if not result.get("ok") or expected not in result["text"]:
        raise ValueError(f"unverified compiler source: {file} {case['name']}")


def prepare(root, cache, group):
    pins = {Path(k).name: v for k, v in PINS.items()}
    cases = []
    for rel, items in ANCHORS.items():
        proj, source = rel.split("/", 1)
        data = sp.check_output(
            ["git", "-C", cache / proj, "cat-file", "blob", pins[proj] + ":" + source]
        )
        file = group + "/" + rel
        dest = root / file
        dest.parent.mkdir(parents=True, exist_ok=True)
        dest.write_bytes(data)
        for item in items.split():
            line, name = item.split(":")
            case = anchor(data.decode("utf8"), file, int(line), name)
            if group == "src" and file.endswith(".blood"):
                check_blood(data.decode("utf8"), file, case)
            for task in ("node", "query"):
                cases.append(dict(case, task=task))
    if len({(c["name"], c["task"]) for c in cases}) != 140:
        raise ValueError("unexpected question set")
    return cases


def main():
    parser = ArgumentParser(description=__doc__)
    parser.add_argument("--cache", type=Path, default=ROOT / ".build/m4/repos")
    parser.add_argument("--fetch", action="store_true")
    parser.add_argument("--node", required=True)
    parser.add_argument("--oracle", type=Path, default=ROOT / ".build/oracle")
    parser.add_argument("--release-dist", type=Path)
    parser.add_argument("--bin-dir", type=Path, default=ROOT / "dist")
    parser.add_argument("--diagnose", action="store_true")
    args = parser.parse_args()
    if args.fetch:
        fetch(args.cache)
    report = []
    commands = references(args)
    for layout in ("src", "vendor", "deps", "vendor-opt-in"):
        group = "vendor" if layout == "vendor-opt-in" else layout
        with TemporaryDirectory() as tmp:
            base = Path(tmp).resolve()
            cases = prepare(base / "library", args.cache, group)
            if layout == "vendor-opt-in":
                (base / "library/.gitignore").write_text("!vendor/\n")
            for label, cmd in commands.items():
                active = [
                    c
                    for c in cases
                    if label == "bloodgraph" or not c["file"].endswith(".blood")
                ]
                replies = [
                    row
                    for _, _, row in run(
                        label,
                        cmd,
                        "library",
                        base,
                        dict(scope={}, cases=active),
                        [1],
                        1,
                        "compat",
                        record_reply=lambda **_: None,
                    )
                ]
                for r in replies:
                    if args.diagnose and not r.get("located_source", r["exact"]):
                        print(
                            layout,
                            label,
                            r["task"],
                            r["name"],
                            r["error"],
                            file=sys.stderr,
                        )
                report.extend(
                    dict(row, group=layout) for row in summarize(label, active, replies)
                )
    if Counter(r["language"] for r in report) != Counter(
        {ext: 8 if ext == "blood" else 24 for ext in EXTENSIONS}
    ) or any(r["questions"] != 10 for r in report):
        raise ValueError("incomplete library comparison")
    writer = csv.DictWriter(sys.stdout, fieldnames=list(report[0]), lineterminator="\n")
    writer.writeheader()
    writer.writerows(report)


if __name__ == "__main__":
    main()
