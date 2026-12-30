# Cold indexing with explicit vendor scope

[Protocol](README.md#cold-costs-with-matched-vendor-discovery) · [Measured revision ecaf037](https://github.com/RobLe3/bloodgraph/tree/ecaf037) · [Pinned inputs](LOOKUPS.md)

Fresh projects, not empty OS caches. macOS arm64, 16 logical CPUs, 128 GiB RAM. Both CodeGraph builds and Bloodgraph indexed the same paths with the same opt-in, including the six Commander files in the CodeGraph snapshot. Ten runs of each engine per row. All 40 question declarations were present each time. Ratios divide Bloodgraph's median by the better peer median **for that metric**. Brackets give paired bootstrap 95% intervals. See [both peers](cold-ecaf037.csv) for unrounded results.

| Snapshot | Metric | Bloodgraph | Better CodeGraph | Ratio [95%] | Target |
|---|---|---:|---:|---:|---:|
| CodeGraph, 362 files | elapsed | 3.031 s | 5.135 s | .590 [.586, .598] | .50 |
| | CPU | 3.008 s | 18.531 s | .162 [.160, .163] | .50 |
| | sampled RSS | 97.2 MB | 1,752.6 MB | .055 [.053, .057] | .70 |
| | index | 37.1 MB | 72.3 MB | .513 [.513, .513] | .70 |
| Excalidraw, 550 files | elapsed | 1.458 s | 3.229 s | .451 [.444, .476] | .50 |
| | CPU | 1.448 s | 9.401 s | .154 [.152, .162] | .50 |
| | sampled RSS | 32.3 MB | 871.7 MB | .037 [.036, .038] | .70 |
| | index | 23.6 MB | 43.4 MB | .544 [.544, .544] | .70 |

**Not a replacement pass.** CodeGraph elapsed time misses the target. For CodeGraph, Bloodgraph stored 23,836 call rows versus 25,681 per peer. For Excalidraw, 8,128 versus 14,240. The candidate includes marked callbacks. These are row counts, not counts of correct, missing or unique endpoints. Inspect endpoint differences against source before crediting savings. The Microsoft TypeScript snapshot and other workloads remain outstanding for this protocol.
