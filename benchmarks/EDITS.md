# Strict edit checks after expanding language support

For each of three pinned project copies, the [runner](edit_matrix.py) runs an eight-client high fan-in control and separate linked edits with one and eight live clients. Each cell has ten cycles of three edits. The high fan-in run edits the busiest eligible file. On the first cycle, compare the persisted graph after every edit with a fresh index. Linked edits also check that the caller gains or loses its dependency. No explicit refresh, no live user workspace and no retired questions.

Run `python3 benchmarks/edit_matrix.py --bin-dir dist` with prepared M1 inputs. The command keeps per-edit evidence under a new ignored directory, checks input and binary identity, and exits nonzero if any cell misses 30/30. Each row is a separate acceptance gate. Timings cover the edit through the final checked answer. A correct answer over 2,000 ms still fails. With 30 edits, nearest-rank p95 is the second slowest observation and p99 is the slowest. These small samples are controls, not production tail estimates.

## eaa606a: missed the deadline

The last addition in the Microsoft TypeScript eight-client high fan-in test took 2,031 ms. The result and the live control were correct, but the row failed at 29/30. The target file had 213 importers. On this host the median for that row was 1,696 ms, compared with 1,494 ms in the [earlier M2 run](m2-second-edits.csv). The runs were not interleaved. Investigate rather than attributing the difference to a particular change.

[All nine cells](edits-eaa606a.csv). All 270 answers and their live controls were correct. All nine rebuild checks passed. Eight cells met the deadline on all 30 edits. The missed deadline remains a failure of this build.

## Investigating the writer

On a disposable copy of the Microsoft snapshot, a temporary instrumented worker timed discovery, extraction, graph resolution and commit separately. For a change to the most imported file, deleting and repopulating derived edges and bindings dominated the update. A 16 MiB SQLite page cache in the writer reduced the median of four exploratory syncs from 1.230 s to 1.122 s. A 32 MiB cache took 1.117 s. These were single-worker probes, not a live benchmark. Try the smaller setting only when recomputing the full graph. No extra cache for readers or for a no-change sync. Do not relax file verification, durability, transactions or timeouts.
