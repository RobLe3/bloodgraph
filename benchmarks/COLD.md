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

## Call coverage after indexing

Run `python3 benchmarks/call_scope.py --node "$NODE24"` on the same inputs. This is a separate, untimed diagnostic. The [v25](calls-v25.csv) and [v27](calls-v27.csv) comparisons use closed disposable indexes. The peer columns below apply to each reference individually. Their counts agree, which does not establish agreement on individual calls.

| Snapshot | v27 distinct pairs | Peer pairs | Shared | v25 import hits | v27 import hits | Peer import hits |
|---|---:|---:|---:|---:|---:|---:|
| CodeGraph | 18,257 | 19,624 | 18,029 | 4,589/4,589 | 4,589/4,589 | 4,589/4,589 |
| TypeScript | 42,393 | 50,380 | 42,011 | 14,730/16,177 | 16,153/16,177 | 16,172/16,177 |
| Excalidraw | 5,894 | 10,233 | 5,587 | 126/126 | 126/126 | 126/126 |

**Two different questions.** The first columns count directed pairs of declaration IDs, regardless of repeated calls or line. For shared IDs the scorer checks file, name, kind and start position, not the qualified name. A different caller owner changes the pair. Neither graph defines truth.

The [positive control](import_sites.cjs) uses TypeScript 5.9.3 without ambient packages. Count a resolved call through a relative named import when its aliased value declaration is the concrete function body. Match caller file and line plus destination file, name and declaration line. Collapse repeats at the same key. This checks presence, not caller ownership, precision or dispatch through receivers. It excludes package imports, overload signatures, namespace imports and many JSX calls. In particular, 126 imports cannot stand in for all of Excalidraw.

A nested object property could previously compete with a real export behind a star barrel. The binder now checks module scope separately from the visibility flag. TypeScript still misses 24 positive sites, including collisions between declarations inside and outside namespaces. The two CodeGraph builds each miss five. No release credit for the unresolved differences.
