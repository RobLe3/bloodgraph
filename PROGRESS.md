# Progress

## First working slice

- Rebuilt both binaries from a clean staged tree with fetched upstream sources. Blood check and lint passed. All four native tests and seven integration tests passed. The CLI integration suite sets an empty PATH.
- Checked TypeScript, TSX, JavaScript, JSX, Rust and Blood fixtures, including edits, deletion, rename, rollback, scoped MCP requests and self-indexing. `python3 tests/coexist.py` also kept a real CodeGraph 1.6.7 session usable across companion startup, sync and shutdown.
- [Two-order pilot](benchmarks/PILOT.md): all 27,943 compared symbol tuples matched. Many call pairs differed. Three TS files still produce native recovery warnings.

## Next work

1. Bucket call differences by receiver, import, shadowing, macro and dispatch patterns. Turn the largest classes into independently checked positive and negative fixtures.
2. Compare recovered references, source spans and diagnostics. Verify TSX, JS and JSX on real projects. Expand Blood fixtures beyond self-indexing.
3. Build the full benchmark with held-out answers, per-language scoring, warm MCP, concurrent clients, edits and resource measurements.
4. Test compatibility schemas, explicit snapshot import and cooperative handoff. No client cutover or history transfer has occurred.

M1 remains open. See [the milestone](https://github.com/RobLe3/bloodgraph/milestone/1).
