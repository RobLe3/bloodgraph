#!/bin/sh
# Optional SDK-only local build. Not part of either Bloodgraph executable.
set -eu
cd "$(dirname "$0")"
test "$(uname -s)" = Darwin || { echo "macOS only" >&2; exit 1; }
node=${NODE24:-node}
headers=$("$node" -p 'require("node:path").resolve(process.execPath,"../../include/node")')
test -f "$headers/node_api.h" || { echo "Missing node_api.h in $headers" >&2; exit 1; }
mkdir -p dist
tmp=$(mktemp -d dist/workspace.XXXXXXXX)
trap 'rm -f "$tmp/workspace.node"; rmdir "$tmp"' EXIT
cc -std=c11 -D_DARWIN_C_SOURCE -Wall -Wextra -Werror -O2 -bundle -undefined dynamic_lookup \
    -I"$headers" workspace.c -o "$tmp/workspace.node"
mv -f "$tmp/workspace.node" dist/workspace.node
