# Paired benchmark protocol

Pin CodeGraph release 1dd70eb2, development 84428f98 and the candidate. Verify the native kernel actually loads. Use identical public snapshots of CodeGraph, Microsoft TypeScript and Excalidraw with explicit manifests and filter settings. Freeze 40 independently scored questions per project (100 application, 20 vendor overall). Never count skipped subjects as passes.

Alternate A/B and B/A order on the same host. Collect ten paired fresh-index trials and 30 warm repetitions per query after warm-up, separating response caching from index warming. Run one and eight clients. Record revision, hardware, setup failures, CPU, peak RSS, index bytes, exact answers, item precision/recall/F1, definition and edge coverage, emitted source volume and p50/p95/p99 latency per project, language and condition. Test 30 edits including rename and deletion. Report counts and paired intervals, not just percentages. Store raw results locally.

A working comparison may lose. Replacement requires zero unexplained graph differences, no accuracy, recall or precision loss, 20% lower warm TypeScript median and p95 than the better baseline, cold time within 5%, memory within 10%, 30/30 small edits reflected within two seconds, no silent stale answers, and session isolation and rollback tests.

## Language coverage

Report TS, TSX, JS, JSX and Rust separately. Add a Rust module and method corpus with Cargo metadata. For Blood, run self-indexing and a compiler-checked fixture suite covering namespaces, calls, services and edits. Record unsupported reference languages as not applicable rather than awarding points. The [first pilot](PILOT.md) covers TS and Rust only and cannot satisfy these gates.
