# Proposed v1 support matrix

**Review draft, not a release claim.** The [pinned CodeGraph platform table](https://github.com/colbymchenry/codegraph/blob/84428f9836c126e8fff812c0e4bb592d0bc3f13f/README.md#supported-platforms) lists six OS and architecture pairs. Each needs its own build, runtime and lifecycle evidence. A cross-compile alone cannot qualify a platform.

| Platform | ARM64 | x64 |
|---|---|---|
| macOS | Source build and local tests only | No independent run |
| Linux | No independent run | No independent run |
| Windows | No independent run | No independent run |

For **each cell**, retain the build revision, pinned tools and dependencies, native runner details, artifact checksums and test log. Test the actual delivery channels on clean machines, not just executables in the checkout. Verify CLI and MCP without Node, upgrade from the preceding supported version, reopen after rollback, uninstall and check that unrelated files and CodeGraph clients survive. Record any OS trust prompts and packaging prerequisites. A blank cell remains a release gap.

| Surface | Current limit | Verification required |
|---|---|---|
| Languages | [Seven qualified routes](../benchmarks/LANGUAGES.md) at a recorded checkpoint; other readers experimental | Replay on the candidate. Verify every upstream language and embedded mode separately. |
| CLI and MCP | Partial command overlap and an eight-tool compatibility catalog | Compare arguments, responses, errors, lifecycle and cancellation. |
| Sessions | [Cooperative focus handoff](SNAPSHOTS.md), not conversation transfer | Recheck reconnect, rollback, access boundaries and source freshness. |
| SDK and viewer | [Partial Node reader](../sdk/node/README.md); [offline snapshot](PARITY.md#viewer-boundary) only | Replay public methods, events and interactive tasks. |
| Editors and agents | No installer parity | Exercise each advertised client in an isolated profile, including removal and preservation of user edits. |

Do not register an editor, redirect a client or replace a working installation as part of these tests. Use only disposable roots until the owner approves a switch. See the [replacement checklist](PARITY.md) for the open behavior comparisons.

## Local relocation rehearsal

Run `python3 tests/distribution.py --current dist --previous /path/to/older/pair` on trusted local builds with successive index formats. Without an older build, migration is skipped. Both pairs are copied into temporary directories and verified against their inputs. The test moves the new pair, runs it with a restricted PATH, removes the worker to check failure, then removes only the owned executable. It checks an unrelated neighbor, mock CodeGraph marker, synthetic source, home file and retained companion index.

The migration case tests refusal before sync, upgrade, rejection by the older worker, SQLite backup restoration and an old-worker source read. These checks passed locally for 6b2b3a0 (index 26) to 2bf32cf (27). Only the synthetic companion database is restored. This is not an operating-system installer test, artifact authentication, a production rollback plan or an assertion about published files.
