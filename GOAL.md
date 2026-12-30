# First goal: a benchmarkable port

Scope: TypeScript, TSX, JavaScript, JSX, Rust and Blood. Score each separately. Use independently checked fixtures where the comparator lacks a language.

Keep implementing and testing until every M1 verification in [ROADMAP.md](ROADMAP.md) is supported by evidence and the [benchmark protocol](benchmarks/README.md) runs from a fresh clone. Do not count mocks, hard-coded answers or forwarding to CodeGraph. The core must work without Node. Keep both CodeGraph references independent, and leave existing indexes and sessions untouched.

Work in dependency order. Diagnose failures, reduce repeated failures to a reproducer and revisit the relevant decision. Record tested behavior, gaps and next actions in PROGRESS.md. Scan and review each public checkpoint. Pause at an authorization boundary or a genuine blocker. Do not publish private data or switch installations. A slower port can complete M1; replacement requires separate quality, performance and migration gates.

Beyond M1, beat the strongest matched reference in every measured category by the [competitive margins](benchmarks/README.md#competitive-target-separate-from-m1). Keep accuracy and freshness as independent requirements. Neither a faster CLI pilot nor an imported historical report qualifies as a win.
