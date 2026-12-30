"""Optional host adapter for a separately launched Bloodgraph compatibility client."""

from dataclasses import dataclass
from pathlib import Path
import re
import stat
from typing import Callable


@dataclass(frozen=True)
class Focus:
    project: Path
    file: str
    line: int
    symbol: str


class Unavailable(Exception):
    """Stop here. The caller must not guess another declaration or workspace."""


def resume(
    focus: Focus,
    *,
    root: Path,
    approve: Callable[[Focus], bool],
    call: Callable[[str, dict], dict],
) -> str:
    """Ask the trusted host before each fresh read. Never reuse a previous reply."""
    if (
        not root.is_absolute()
        or focus.project != root
        or root.resolve(strict=True) != root
    ):
        raise PermissionError("not the companion workspace")
    path = Path(focus.file)
    if (
        not path.parts
        or path.is_absolute()
        or ".." in path.parts
        or path.as_posix() != focus.file
        or type(focus.line) is not int
        or not 1 <= focus.line <= 4294967295
        or not focus.symbol.strip()
        or any(not x.isprintable() for x in (focus.symbol, focus.file))
    ):
        raise ValueError("expected an exact relative file, declaration line and symbol")
    if approve(focus) is not True:
        raise PermissionError("focus read not approved")
    file = root / path

    def identity():
        # Check metadata only. The companion remains responsible for hashing
        # and reading the source; the host does not ingest the entire file.
        try:
            if file.resolve(strict=True) != file:
                raise Unavailable("redirected file")
            current = file.lstat()
        except (OSError, RuntimeError) as err:
            raise Unavailable("missing or redirected file") from err
        if not stat.S_ISREG(current.st_mode):
            raise Unavailable("not a regular file")
        return (
            current.st_dev,
            current.st_ino,
            current.st_size,
            current.st_mtime_ns,
            current.st_ctime_ns,
        )

    original = identity()
    args = dict(
        projectPath=str(root), file=focus.file, line=focus.line, symbol=focus.symbol
    )

    def fetch(code):
        response = call("codegraph_node", dict(args, includeCode=code))
        if identity() != original:
            raise Unavailable("file changed while resuming; review focus again")
        parts = response.get("content", [])
        if response.get("isError") or len(parts) != 1 or parts[0].get("type") != "text":
            raise Unavailable("companion could not provide current evidence")
        return parts[0]["text"]

    # Metadata alone cannot contain additional declaration bodies. Fail closed
    # on ambiguous locations, moved declarations and unsupported output formats.
    header = fetch(False)
    expected = rf"{re.escape(focus.file)}:{focus.line}:\d+  (?P<identity>\S+ (?:[^\n]*::)?{re.escape(focus.symbol)})"
    metadata = re.fullmatch(expected, header)
    if not metadata:
        raise Unavailable("no unique declaration at the requested location")
    evidence = fetch(True)
    actual, _, body = evidence.partition("\n")
    # Including export prefixes may shift the displayed column, not the identity.
    result = re.fullmatch(expected, actual)
    if (
        not result
        or metadata["identity"] != result["identity"]
        or not body
        or body.endswith("[truncated]")
        or body.endswith(" matches omitted]")
    ):
        raise Unavailable("changed, missing or incomplete declaration")
    return evidence
