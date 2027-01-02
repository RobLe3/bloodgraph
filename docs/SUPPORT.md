# Proposed v1 support matrix

**Review draft, not a release claim.** The [pinned CodeGraph platform table](https://github.com/colbymchenry/codegraph/blob/84428f9836c126e8fff812c0e4bb592d0bc3f13f/README.md#supported-platforms) lists six OS and architecture pairs. Each needs its own build, runtime and lifecycle evidence. A cross-compile alone cannot qualify a platform.

| Platform | ARM64 | x64 |
|---|---|---|
| macOS | Source build and local tests only | No independent run |
| Linux | No independent run | Independent source test only |
| Windows | No independent run | No independent run |

The [Linux x64 reviewer](../benchmarks/PREVIEW.md) built the preview
from source and tested CLI, SDK, MCP, upgrades and restores. This did not
test independently reproducible distribution binaries or clean installs.

For **each cell**, retain the build revision, pinned tools and dependencies, native runner details, artifact checksums and test log. Test the actual delivery channels on clean machines, not just executables in the checkout. Verify CLI and MCP without Node, upgrade from the preceding supported version, reopen after rollback, uninstall and check that unrelated files and CodeGraph clients survive. Record any OS trust prompts and packaging prerequisites. A blank cell remains a release gap.

| Surface | Current limit | Verification required |
|---|---|---|
| Languages | [Seven qualified routes](../benchmarks/LANGUAGES.md) at a recorded checkpoint; other readers experimental | Replay on the candidate. Verify every upstream language and embedded mode separately. |
| CLI and MCP | Partial command overlap and an eight-tool compatibility catalog | Compare arguments, responses, errors, lifecycle and cancellation. |
| Sessions | [Cooperative focus handoff](SNAPSHOTS.md), not conversation transfer | Recheck reconnect, rollback, access boundaries and source freshness. |
| SDK and viewer | [Partial Node reader](../sdk/node/README.md); [offline snapshot](PARITY.md#viewer-boundary) only | Replay public methods, events and interactive tasks. |
| Editors and agents | [Four configuration previews](#project-bound-mcp-launch), not installer parity | Exercise each advertised client in an isolated profile, including removal and preservation of user edits. |

Do not register an editor, redirect a client or replace a working installation as part of these tests. Use only disposable roots until the owner approves a switch. See the [replacement checklist](PARITY.md) for the open behavior comparisons.

## Local relocation rehearsal

Formats 59 and 60 bind a database to its workspace. Binary relocation is different from moving the database to another root. Retain the old pair and consistent SQLite backup in the original root. A format-58 database lacks ownership metadata. Upgrade only via an explicit rebuild there or create a separate source-only copy for tests. A wrong-owner error means stop and restore, not force a new binding. [ADR 079](adr/079.md) describes the non-Unix limitation.

Run `python3 tests/distribution.py --current dist --previous /path/to/older/pair` on trusted local builds with successive index formats. Without an older build, migration is skipped. Both pairs are copied into temporary directories and verified against their inputs. The test moves the new pair, runs it with a restricted PATH, removes the worker to check failure, then removes only the owned executable. It checks an unrelated neighbor, mock CodeGraph marker, synthetic source, home file and retained companion index.

The migration case tests refusal before sync, upgrade, rejection by the older worker, SQLite backup restoration and an old-worker source read. These checks passed locally for 6b2b3a0 (index 26) to 2bf32cf (27). Only the synthetic companion database is restored. This is not an operating-system installer test, artifact authentication, a production rollback plan or an assertion about published files.

The local macOS ARM64 rehearsal from format 57 to 58 passed relocation, rollback and failed upgrade recovery. The first rehearsal skipped same-format fallback. A subsequent local pair with staged binding publication passed all four cases, including format-58 reads and incremental writes across builds. Rebuild both binaries and use the matching SDK. If a package manifest changes, run explicit sync even when the changed-source count is zero. Keep the prior backup until the new [workspace bindings](adr/077.md) have been checked.

On macOS ARM64, a local clean format-60 build and a separate format-60 worker passed all four cases, using 5a4fe62's format-59 source for the previous pair. Format 60 rebuilds nested receiver paths; switching back requires the old companion database as well as the old pair. This does not qualify distribution artifacts.

**Format 63.** The same isolated 62 → 63 control refused a stale read, re-extracted the TypeScript parameter case on explicit sync, retained ownership, matched a clean build and rejected an old-writer sync. Do not upgrade a working index for a trial.

**Format 62.** A disposable macOS ARM64 61 → 62 rehearsal rejected stale reads, rebuilt the Ruby calls on explicit sync without a source edit, preserved ownership, rejected a subsequent old-writer sync and matched a clean rebuild. This is not a distribution upgrade or rollback qualification. Use matching binaries and SDK. Restore the backup with the previous binaries to roll back.

**Format 61 owner checks.** An index from format 59 onwards without an owner record is damaged. Both explicit sync and full indexing must refuse an in-place upgrade. Restore a consistent backup with the matching binaries in the original trusted project, or start with a separate clean source copy. Do not edit the database header or manufacture an owner. The [damaged-owner control](../tests/sync_contention.py) uses a synthetic database and restores its own original test record only.

The clean format-61 macOS ARM64 development build passed 4/4 local relocation checks against an earlier format-60 build and a second format-61 worker. The checks cover a failed upgrade with the previous index still readable, migration and rollback, relocation and removal of owned files only, and incremental writes across same-format builds. No installed copy, CodeGraph client or registry changed. These local directories are not packaged distributions.

### Rehearsing a failed migration and same-format fallback

With trusted builds only, run:

```sh
python3 tests/distribution.py --current dist --previous /path/to/older-pair --compatible /path/to/other-current-format-pair
```

The previous pair must require a migration. The compatible pair must have a different worker on the current format. Omitting either path skips the associated tests.

The [rehearsal](../tests/distribution.py) injects a database write failure during a synthetic v45 upgrade, checks the previous format and logical dump, runs an integrity check, removes only the test trigger and verifies the old reader before retrying. It also creates a fresh v46 project in each direction, uses the other worker to sync an edited caller and verifies the new result through both workers. The check compares logical content, not original file bytes. A database write failure is not a power-loss test. Neither test runs a real installer, modifies a client registration or opens a user index.

## Project-bound MCP launch

From an indexed project, `bloodgraph agent-config codex` prints **one entry**, not a replacement settings file. The other targets are `cursor`, `vscode` and `claude`. Inspect the result privately. It contains absolute paths to both the executable and the project. The entry uses native tool names and the last synced index. Do not copy it to other machines, commit it, overwrite settings, or register it without approval.

| Target | Entry | Evidence |
|---|---|---|
| Codex | TOML, `mcp_servers.bloodgraph` | Disposable CLI profile read the command and argument list |
| VS Code | JSON, `servers.bloodgraph` | Parsed and launched independently of the editor |
| Cursor and Claude Code | JSON, `mcpServers.bloodgraph` | Parsed and launched independently of the editors |

Run `python3 tests/agent_config.py --node "$NODE24" --codex /path/to/codex`. The client harness launches each entry from a second indexed directory with the same symbol name and different source. It checks correct content, refusal of a different explicit workspace and recovery. A fifth session uses CodeGraph compatibility and fresh reads. Both references were also tested from another indexed directory with `--path` and watching disabled. Those checks require positive retrieval, not identical cross-project policy.

This is not a GUI, trust-prompt, permissions or installer test. The exporter never merges or removes settings, adds instructions or installs a prompt hook. If an approved trial later adds an entry, record its exact content and keep the original file. To revert, stop only that trial server and remove only its unchanged entry. Review intervening edits before restoring any file.

## Continuous integration scope

[Portable controls](../.github/workflows/controls.yml) checks scoring, drift detection, status reporting and the six Rust, Go and Java dispatch labels on pushes to main and pull requests. The job has read-only repository access. It does not publish artifacts or install Bloodgraph. Reproduce the checks without a configured development workspace:

```sh
(cd benchmarks && python3 -m unittest $(printf '%s\n' test_*.py | grep -Ev '^test_(cfml_scope|embedded)\.py$'))
python3 tests/test_parity.py
python3 tests/test_progress.py
python3 benchmarks/dispatch_compilers.py
```

The CFML and embedded-document integration tests need a built binary and remain in `make test`. The last command needs rustc, Go and a JDK. These checks do not build Bloodgraph, run the sibling CodeGraph checkout, validate the SDK or qualify a platform. Those still require separate evidence on the exact candidate.

## Interrupted writer rehearsal

Run `python3 tests/crash_recovery.py` after building the local pair. In three fresh temporary projects the test stops only its own writer during `sync`, `index` and an on-demand fresh read. A test-only SQLite trigger delays commit until the test observes at least 1 MiB written to a previously empty write-ahead log. A read-only MCP session stays connected throughout.

On macOS ARM64 with a4413e4, all three cases retained the old seven graph tables, passed the SQLite integrity check and rejected stale source both before and after the interruption. Explicit sync then exposed the new source in the same session and matched a clean rebuild. A synthetic CodeGraph marker survived. This tests a killed writer, not power loss, disk failure, a live CodeGraph installation or recovery of an interrupted client.

## Local reproducibility rehearsal

Run `python3 scripts/repro.py` from a trusted checkout on macOS with the build prerequisites and Python 3.12. It uses committed HEAD, not working changes. It fetches build inputs as needed and runs the build and relocation test twice in temporary directories. Logs go to stderr. Keep those local; they can contain absolute paths. The JSON summary goes to stdout. The temporary builds are discarded. Nothing is signed, installed or published.

Use `python3 scripts/repro.py --check dist` for the separate local-path check. This does **not** rebuild anything or compare against a trusted checksum. The ordinary developer worker at 7815578 failed that check. Do not distribute it. See [ADR 058](adr/058.md) for what changed in the rehearsal.

The [d448568 report](repro-d448568.json) covers a single macOS 27.3 ARM64 host, Blood 0.0.28, rustc and Cargo 1.101.0, Apple Clang 21.0.0, Node 20.20.2 for build tooling and Python 3.12.8. Both clean exports used the same host toolchains and dependency caches. The relocation smoke test runs without Node on PATH. The three checks requiring previous or compatible versions are skipped in that smoke test. They passed separately with the matching development pair, v45 and the ordinary v46 build. The remapped and ordinary v46 workers also produced identical rows in all seven compared graph tables across 1,444 input paths. This does not transfer benchmark timings to the rebuilt executables.

### Verify migration on the rebuilt pair

With the [benchmark inputs](../benchmarks/README.md) prepared, use this checkout's ordinary development build and a trusted pair requiring migration:

```sh
python3 scripts/repro.py --ordinary dist --previous /path/to/older-pair
```

This command **executes all three pairs** in disposable projects. It does not install anything. Use a trusted committed HEAD and keep all input builds unchanged. The reported revision identifies the exported sources. The checker comes from the working checkout. Record both when they differ.

The two initial smoke tests still exercise relocation only. After matching their digests and checking paths, the additional replay runs all four distribution tests on the first rebuilt pair. It rejects duplicate workers and changed binaries. It compares all seven persisted graph tables, including duplicate rows, between the ordinary and remapped builds. A successful extended report includes `replay.lifecycle_tests`, graph counts and all three pairs' digests. The default command omits this replay. A passing test on one machine does not certify an installer or a release artifact.

[28e3937 report](repro-28e3937.json): two local macOS ARM64 exports produced byte-identical CLI and worker binaries. Both matched a preceding two-export run. All four lifecycle tests passed, including a failed v47 migration, retry, rollback and alternating reads and writes with the other v48 worker. The two v48 builds produced the same stored rows on 1,444 input paths (362 CodeGraph, 321 Microsoft TS, 550 Excalidraw, 211 language fixtures), including the 16 known diagnostics. This compares the two Bloodgraph builds, not Bloodgraph with CodeGraph. Performance results from the ordinary build do not transfer to the remapped one.

[81b3830 report](repro-81b3830.json), format 51: two clean local exports on the same macOS ARM64 host matched byte for byte. Neither binary contained the tested home, checkout or Cargo directory prefixes. The separate replay passed all four lifecycle tests with the v50 pair from 1d5945f and the ordinary v51 pair. All seven graph tables matched on 1,444 input paths, including 16 known diagnostics. This is a local rebuild rehearsal, not independent platform verification, a scan for every possible machine identifier or a published artifact.

### Worker exits immediately after a local rebuild

A development build on macOS ARM64 exited with signal 9 from `dist`. The freshly linked worker and a byte-identical copy in a new directory both indexed an empty test project. The failing and working copies had identical SHA-256 digests and passed the local signature check. Replacing the destination file rather than overwriting its contents restored operation. The OS-level cause was not established.

`make worker` now copies the worker to a temporary file in `dist/`, preserving the executable mode, then renames it into place. This affects the development build only. It does not update an installed pair or redirect a running client. Rebuild and try the pair on a disposable directory before investigating index migration. Do not remove the existing index as a workaround for an executable failure.

**Format 64.** On macOS ARM64 a disposable format-63 Dart index rejected reads from the newer pair before sync. Explicit sync recovered the missing construction without editing the source, kept the original owner and matched reindexing. The older writer refused the upgraded index. This did not test a packaged installer or a live workspace.

**Format 65.** On macOS ARM64, an isolated 64 → 65 upgrade rejected a stale read, rebuilt the parameter facts on explicit sync without a source change, preserved ownership, refused the old writer and matched a clean reindex. Use a disposable copy for testing.

**Format 66.** A synthetic format-65 loop fixture on macOS ARM64 rejected a stale read, re-extracted the file on explicit sync while retaining the workspace owner, refused the old writer and matched a clean build. It did not touch a live project.

**Format 67.** On macOS ARM64 a format-66 synthetic namespace fixture rejected a mismatched status read. Explicit sync recovered the missing target and kept the workspace identity. The previous binary refused sync without changing the new graph. A clean rebuild matched. This was not an installation upgrade.

**Format 68.** In a disposable macOS ARM64 fixture the new reader rejected a format-67 index before sync. Explicit sync recovered an asserted selection and preserved the workspace owner. The older writer refused the upgraded graph. A rebuild matched. These controls cover local index compatibility, not distribution lifecycle qualification.

**Format 69.** A disposable two-file Python project on macOS ARM64 reproduced the missing edge on format 68. The new reader rejected the old index without mutation. Explicit `sync` rebuilt the owned index, retained workspace identity and restored the call. A format-68 writer rejected the newer index. A clean index reproduced the same graph. This is not a distribution upgrade or a CodeGraph migration test.

**Format 70.** The new reader rejected an older owned format-69 index. Explicit sync restored a local function-value reference, retained workspace identity and matched a clean index. The old writer refused the new database. If a Python file reports partial syntax, repair it and run `bloodgraph sync` explicitly. A fresh request refuses an incomplete automatic update; do not treat a prior snapshot as current.

**Format 71.** In a disposable namespace-package project, the new reader
rejected format 70 without changing the graph. Explicit sync restored
the missing call and retained the owner. The old writer refused the
new index. A clean rebuild matched the upgraded graph. This is a local
development check, not distribution or rollback qualification.

**Format 72.** Explicit sync of a disposable format-71 project recovered
the missing outer import after a comprehension. The reader refused the
old format before upgrade. Owner identity survived; the previous writer
refused the upgraded graph. The new graph matched a clean rebuild.

**Format 73.** A disposable 72→73 sync restored an imported function
with an attribute write. Status rejected the old graph first, ownership
survived sync, the previous writer refused the new index, and a clean
index matched. This is a local development test only.

**Format 74.** In a disposable 73→74 rehearsal the reader rejected the
old graph. Explicit sync recovered an unmasked Python child, kept the
owner and matched a clean rebuild. The previous writer rejected it.

**Format 75.** The 74→75 disposable upgrade preserved the workspace
identity and introduced the missing-import summary. Read-before-upgrade
and old-writer-after-upgrade checks failed closed. Explicit sync and
clean indexing agreed on graph and count.

**Format 76.** A disposable 75→76 mixed Rust/Python upgrade recovered
a Rust file-module call while preserving the unresolved Python count.
The prior writer refused the upgraded graph. Ownership and the clean
rebuild matched. No installed workspace was migrated.

**Format 77.** Explicit 76→77 sync restored a Rust alias call in a
disposable Python/Rust tree. The owner and Python summary survived.
Both wrong-version checks rejected the graph and the rebuild agreed.

**Format 78.** A disposable mixed 77→78 sync recovered Go and Java calls,
preserved owner and Python coverage and matched a fresh build. The new
reader rejected the old index and the old writer rejected the new one
without changing the checked rows. No installed workspace was upgraded.

**Format 79.** In a disposable four-language copy, explicit 78→79 sync
recovered a sibling call and preserved the owner. Mismatched status and
reverse sync failed without changing the checked rows. Rebuild matched.

**Format 80.** The 79→80 mixed sync rehearsal recovered a call after an
unrelated module attribute write, preserved ownership and matched rebuild.
The mismatched reader and writer both refused access as expected.

**Format 81.** A disposable 80→81 mixed-language sync recovered the
handler call, retained the workspace identity and matched a clean index.
Mismatched reader and writer attempts did not change the checked rows.

**Format 82.** Explicit 81→82 sync on a disposable mixed copy recovered
the Ruby call, retained ownership and matched rebuild. The incompatible
reader and writer both failed without changing checked rows.

**Format 83.** On a disposable mixed copy, explicit 82→83 sync added the
two external C and C++ calls and matched a clean index. Workspace identity
stayed fixed. Incompatible read and downgrade attempts left the checked
rows unchanged. This is not authorization to migrate a working index.

**Format 84.** A disposable 83→84 sync recovered the namespace call and
matched a clean rebuild. Both mismatched binaries refused access without
changing the checked rows. Use a separate source copy for comparisons.

**Format 85.** A disposable 84→85 sync added the three lazy cache calls
and matched a clean rebuild. Workspace identity was unchanged. Attempts
to read the old index with the new binary or downgrade the new index with
the old writer failed without changing checked rows.

**Format 86.** In a disposable mixed-language workspace, the new reader
rejected format 85 before sync. Explicit sync retained the workspace owner,
added three result-field calls (17 → 20 direct calls) and matched a clean
index. The old binary refused reverse sync without changing the compared
tables. Restore the matching binary and backup to roll back. This test
does not qualify a distribution or change your existing installation.

**Format 87.** The disposable 86→87 sync added one Rust construction
and preserved the 20 direct calls, workspace owner and Python coverage.
The new binary rejected status before sync and the old one refused to
downgrade. The compared tables matched a clean rebuild. No existing
installations were changed.

**Format 88.** A disposable 87→88 sync retained the workspace owner and
Python coverage, added one Ruby call, one class reference and one
superclass edge, and matched clean rebuilds on the compared tables. The
new binary rejected status before sync and the old one refused reverse sync
without mutation. No existing workspace or CodeGraph index was upgraded.

**Format 89.** In the disposable 88→89 rehearsal, explicit sync added
two Rust method calls while retaining the record construction,
workspace identity and Python coverage. The new reader rejected status
before sync and the old one refused reverse sync. The compared tables
matched a clean index. Restore the matching backup and binaries to
return to format 88.

**Format 90.** The disposable 89→90 rehearsal reclassified Swift calls
on explicit sync. The candidate rejected status before sync, retained
workspace identity and Python coverage and matched a clean index on
the checked tables. Format 89 refused reverse sync without changing
those tables. Roll back with matching binaries and a saved format-89
index or rebuild a separate copy. This does not qualify distribution upgrades.

**Format 91.** In a disposable 90→91 rehearsal, status rejected the old
format. Explicit sync added 15 Swift relationships. The checked tables
matched a clean index, including workspace identity. Format 90 refused
reverse sync without changing those tables. Use matching binaries and a
saved index or rebuild a separate copy for rollback. SwiftUI compiler
controls need full Xcode on macOS, not for ordinary indexing.

**Format 92.** In a disposable macOS ARM64 workspace the new reader
rejected format 91. Explicit sync retained the workspace identity, added
11 Dart import calls and removed a false call to an anonymous extension.
The old writer refused the upgraded database. Reindexing matched the
checked tables. Restore the matching old pair and consistent backup
to roll back. This rehearsal did not touch a live client or installer.

**Format 93.** The macOS ARM64 rehearsal rejected reads before the
92→93 upgrade. Explicit sync retained the workspace owner, added 16
Pascal calls and five imports, and matched clean reindexing. The older
writer refused the upgraded database without changing the checked
tables. Restore the matching pair and pre-upgrade backup to roll back.
This was a disposable source workspace, not a distribution test.

**Format 94.** A disposable macOS ARM64 93→94 upgrade added inheritance,
two helper references and one method call. The reader refused the old
index before sync. The previous writer refused the upgraded one. The
owner and checked graph tables matched a clean reindex. Use a matching
pre-upgrade binary pair and consistent backup for rollback.

**Format 95.** In a disposable macOS ARM64 workspace the 94→95 sync
added six ancestor calls without removing an edge or changing ownership.
Status refused the old format before sync. The older writer rejected
the upgraded index without changing the checked tables. A clean reindex
matched. Roll back with the original binary pair and consistent backup.

**Format 96.** A disposable macOS ARM64 95→96 sync preserved ownership
and all non-Terraform edges, added eleven references and removed the
spurious loop-variable link. Status refused the old format before sync
and the previous writer refused the new one. Checked tables matched a
clean rebuild. Keep the matching pre-upgrade backup and pair for rollback.

**Format 97.** The disposable 96→97 sync recovered an output and its
reference without removing an edge or changing the workspace owner.
The old writer rejected the new format. A clean rebuild matched. For
rollback restore the earlier pair and consistent pre-sync backup.
A Terraform partial-results warning still requires source review.

**Format 98.** A disposable macOS ARM64 97→98 sync added five explicit
provider references, preserved all earlier edges and kept the same
owner. Status rejected format 97 before sync. The old writer refused
format 98 without changing the checked tables. A clean rebuild matched.
For rollback use the original binary pair and consistent pre-sync backup.

**Format 99.** On macOS ARM64 a disposable 98→99 sync added eight
Dart function references. Prior edges and ownership survived. Status
refused the old format before sync. The older writer refused the new
format without changing the checked tables. A clean rebuild matched.
Restore the original binary pair and consistent 98 backup for rollback.

**Format 100.** On macOS ARM64, a disposable 99→100 sync added ten
Dart type references and preserved all previous edges and ownership.
Status rejected the old index before sync. The older writer rejected
the new format without changing the checked tables. A clean rebuild
matched. Roll back with the original pair and consistent 99 backup.

**Format 101.** An isolated 100→101 sync on macOS ARM64 added 12 Dart
calls and 12 class references. The checked graph retained all prior edges
and workspace identity and matched a clean rebuild. Status refused the
old index before sync. The older writer refused the new format without
changing the checked tables. Restore the consistent format-100 backup
and matching binaries for rollback.

**Format 102.** On macOS ARM64, a disposable 101→102 sync added two
getter calls and 14 references without removing an edge from the upgrade
fixture. Workspace identity and clean rebuild equality held. Status
refused the old format before sync. The old writer refused the new
format without changing the checked tables. Restore the matching
format-101 binaries and consistent backup for rollback.

**Format 103.** A disposable 102→103 sync on macOS ARM64 added one
method call in the imported-parameter probe. The previous edges and
workspace identity remained intact. The clean rebuild matched. Status
refused the old format before sync and the old writer refused the new
format without changing the checked tables. Restore a consistent
format-102 backup and its binary pair for rollback.

**Format 104.** In an isolated macOS ARM64 copy, 103→104 sync added
one Go and one Java call without removing a relationship. The result
matched a clean index. The old worker refused the newer format. Upgrade
the optional SDK with the worker; keep a separate old index for rollback.

**Format 105.** On macOS ARM64, isolated 104→105 sync added the
expected Rust call, removed no relationship, preserved workspace
identity and matched a clean index. Format 104 refused a downgrade.
This checks development builds only.

**Format 106.** Isolated macOS ARM64 sync from 105 added seven Swift
calls with no lost edge, preserved workspace identity and matched a
clean index. The previous binary refused to sync the upgraded index.
Use a matched SDK and worker. This is a local development check, not
distribution qualification.

**Format 107.** A disposable macOS ARM64 106→107 sync added two
optional return references, removed no edges and matched a clean
index. The old worker refused downgrade. This is not a release build.

**Format 108.** In an isolated macOS ARM64 upgrade from 107, sync added
one Swift reference with no lost edge, preserved workspace identity and
matched a clean index. The old worker rejected the upgraded index. Use
a fresh test copy for comparisons, not a production index.

**Format 109.** An isolated 108→109 sync on macOS ARM64 added five
Pascal calls, lost no edge, preserved workspace identity and matched
a clean rebuild. The previous binary rejected downgrade. This does
not qualify an installed upgrade or a distribution build.

**Format 110.** Re-extract Pascal signatures with the matching worker.
An isolated 109→110 sync added four direct calls and removed a callback
false positive. It preserved workspace ownership, matched a clean build
and refused a 109 downgrade without changing the graph. Use a matching
backup for rollback.

**Format 111.** Five disposable 110→111 syncs on macOS ARM64 restored
two calls apiece. All preserved ownership, matched clean builds and
rejected older writers. Use the matching SDK and worker. Retain the
previous binary pair and consistent backup for rollback.

**Format 112.** A disposable 111→112 sync matched a clean build for
five projects and rejected a downgrade without changing the graph.
Use a root-level simple go.mod. A nested module, go.work or more complex
directives disable the new Go path. Java requires the package directory
under the indexed root. Back up before syncing and restore matching
binaries and data together.

**Format 113.** Twelve isolated 112→113 syncs matched rebuilds and
preserved ownership. Older writers were refused without graph changes.
Use the matching SDK and binary pair. Restore a matching backup to roll
back. A header can change the graph even if no implementation changed.

**Format 114.** Two isolated 113→114 syncs preserved ownership, added
three Python calls apiece and matched clean rebuilds. The 114 reader
refused the old format before sync. The 113 writer refused the upgraded
index without graph changes. Use the matching SDK and binary pair.
Restore the previous pair and consistent backup together for rollback.

**Format 115.** Four disposable 114→115 syncs matched clean builds,
preserved ownership and refused downgrade without graph changes.
Use the matching SDK. Restore the previous binary pair and consistent
backup together to roll back. PHP is needed only for compiler checks.

**Format 116.** Four disposable 115→116 upgrades matched rebuilds and
preserved ownership. Older writers were refused without graph changes.
Use the matching SDK and binary pair. Restore a consistent backup and
the old pair together for rollback. Recheck stored selector names:
`rate:` and `rate::` now have distinct identities.

**Format 117.** Adds OCaml discovery. Four disposable 116→117 syncs
(two layouts, both file creation orders) matched clean rebuilds, kept
the owner and rejected the older writer without graph changes. Use
the matching worker and SDK. For rollback restore the 116 index copy
and matching binaries together. This does not qualify a live migration.

**Format 118.** Adds Tcl discovery. Four disposable 117→118 upgrades
(two layouts, both creation orders) matched clean rebuilds, preserved
ownership and refused the earlier writer without changing the graph.
Use a matching SDK and binary pair. Roll back with a consistent 117
backup and the corresponding binaries, not a downgrade in place.

**Format 119.** Adds Bash discovery. Four disposable 118→119 syncs
matched clean rebuilds, preserved ownership and rejected the older
writer without graph changes. Use the same-format SDK. Roll back with
the complete previous pair and a consistent copy of the earlier index.
See [Quickcheck reader compatibility](../benchmarks/QUICKCHECK.md)
if a development check fails before it can read the index format.

**Format 120.** Re-extracts Python aliases. In both file creation
orders a 119→120 sync matched a clean build and preserved workspace
identity. A 120 status read refused 119 and the old writer refused
120 without changing the tested graph. Use a matching SDK and binary
pair. To roll back, restore the 119 pair and its consistent backup
or rebuild separately from source. Do not edit the format number.

**Format 121.** Adds Lua and Luau table facts. In four disposable
120→121 upgrades, sync matched a clean build and retained every
previous edge. The old writer refused 121 without changing the graph.
Use a matching SDK and both binaries. Roll back with a consistent 120
backup and the 120 pair, or rebuild separately. Neither Lua compiler
is required for normal indexing.

**Format 122.** Adds package object facts for Kotlin and Scala. Four
disposable 121→122 syncs preserved ownership and all previous edges,
added two calls each and matched clean builds. The old writer refused
the upgraded index without graph changes. Use the matching SDK. Restore
the 121 pair and consistent backup together or rebuild separately.
The indexing runtime does not need Java, Kotlin or Scala installed.

**Format 123.** Adds JVM type and field facts. Six 122→123 upgrades
preserved prior edges and workspace identity, matched clean builds and
rejected the older writer without graph changes. Use the same-format
SDK. For rollback, restore the 122 pair and consistent backup together
or rebuild separately from source.

**Format 124.** Adds Perl files and module-use facts. Four isolated
123→124 syncs (two directory layouts, two creation orders) preserved
existing Python rows and workspace identity, added the six expected
Perl calls and matched rebuilds. The older writer rejected the new
index without mutation. Restore a matching pair and backup to roll back.

**Format 125.** Adds Clojure discovery and scoped references. Four
isolated 124→125 syncs preserved prior Python facts and workspace
identity and matched clean rebuilds, in both creation orders under
the root and `src/`. Old writers refused the upgraded indexes without
mutation. Restore the matching pair and backup to roll back.

**Format 126.** Adds Zig discovery and module facts. Four isolated
125→126 syncs preserved existing Python facts and workspace identity,
added nine Zig sites and matched clean rebuilds, in both creation
orders under the root and `src/`. Older writers refused upgraded
indexes without mutation. Restore a matching pair and backup to revert.

**Format 127.** Re-extracts CFScript references. Four disposable
126→127 syncs removed the ten incorrect references without changing
other recorded rows. Each matched a clean rebuild. The previous binary
rejected the upgraded index without mutation. Restore a consistent
backup with its older binary pair to roll back.

**Format 128.** Adds free-form Fortran module procedures. Four disposable
127→128 upgrades (two file creation orders, LF and CRLF) added eight
call sites, retained the existing Python rows and matched clean rebuilds.
Read-only access before upgrade and downgrade writes were refused.
This is a fixture check, not authorization to migrate a live index.

**Format 129.** Adds Elixir module functions. Four disposable
128→129 upgrades (two file orders and LF/CRLF) retained all existing
Python facts, added nine call sites and matched clean rebuilds.
Pre-upgrade reads and downgrade writes were refused. No live index
was upgraded.

**Format 130.** Adds Julia functions and include relationships used
for call resolution. Four disposable 129→130 upgrades (two file
orders, LF and CRLF) added nine direct sites and retained existing
Python facts. All matched clean builds. Pre-upgrade reads and
downgrade writes were refused.

**Format 131.** Adds Haskell module bindings. Four disposable
130→131 upgrades (two file orders and LF/CRLF) retained prior Python
facts, added eight direct applications and matched clean rebuilds.
Pre-upgrade reads and downgrade writes were refused.

**Format 132.** Adds named F# file modules. Four isolated 131→132
upgrades (LF and CRLF, both creation orders) added eight direct calls,
preserved Python facts and matched rebuilds. Pre-upgrade reads and
downgrade writes were refused. File creation order is not F# compile order.

**Format 133.** Adds literal cross-file Erlang calls and explicit
imports. Four 132→133 upgrades with both file creation orders and LF
or CRLF matched fresh graphs. The new reader refused the old format;
the old writer refused downgrade. Preprocessed modules and runtime
dispatch are outside the [tested subset](../benchmarks/DEPTH.md#erlang-module-calls).

**Format 134.** Recognizes explicit zero-argument Pascal unit and
inherited calls and an initial ObjFPC mode declaration. Four 133→134
upgrades matched rebuilds with both creation orders and LF or CRLF.
Incompatible reads and downgrade writes were rejected. See the
[compiler controls](../benchmarks/DEPTH.md#pascal-empty-argument-lists).

**Format 135.** Experimental C# static and VB.NET module calls use
sibling files, one language and a matching namespace. This is not
MSBuild project evaluation. Four 134→135 upgrades matched rebuilds
with both file creation orders and LF or CRLF. Old-format reads by
135 and downgrade writes by 134 were refused. See the [independent
compiler controls](../benchmarks/DEPTH.md#c-and-vb-module-calls).

**Format 136.** [Solidity](../benchmarks/DEPTH.md#solidity-named-imports)
supports simple named relative imports and calls on declared interface
parameters and results. Warnings can now accompany recovered symbols.
Four 135→136 upgrades (LF/CRLF and both file orders) preserved the old
rows and matched clean rebuilds. The new reader rejected the old index
before sync and the old worker refused downgrade writes. Keep the
matching pair and backup for rollback.

**Format 137.** [R source environments](../benchmarks/DEPTH.md#r-source-environments)
assume a workspace-root launch. No R installation is needed for indexing.
Four 136→137 upgrades retained prior rows and matched rebuilds (LF/CRLF,
both creation orders). The new reader refused the old format before
sync and the old worker refused downgrade writes. Roll back with the
original binary pair and consistent index backup.

**Format 138.** [Swift receiver roles](../benchmarks/DEPTH.md#swift-static-receivers)
apply inside supported SwiftPM targets. Neither Swift nor SwiftPM is
needed to index these sources. Eight 137→138 upgrades (two fixtures,
LF/CRLF and both creation orders) kept prior rows and matched rebuilds.
The previous format was rejected before sync and the old worker
could not write the upgraded index. Roll back with the original pair
and its consistent backup.

**Format 139.** [Numeric Swift tuple calls](../benchmarks/DEPTH.md#swift-tuple-invocations)
now retain the invoked slot instead of a misleading name. This does
not resolve the stored function. On isolated 138 copies, sync upgraded
both line endings and eight SwiftPM cases. Old readers refused the
new format. Keep the old binary pair and matching index together for
rollback, or rebuild in a separate workspace.

**Format 140.** Selected top-level [C++ linkage aliases](../benchmarks/DEPTH.md#cpp-linkage-aliases)
require re-extraction. On disposable .cpp and .hpp copies, sync upgraded
139 to 140 and the old writer refused the new index. Restore a matching
binary pair and saved index or rebuild separately to roll back.

**Format 141.** [C++ variable extraction](../benchmarks/DEPTH.md#cpp-file-variables)
adds file-level declarations. The worker must re-extract from source.
Isolated .cpp and .hpp upgrades from 140 matched rebuilds. For rollback
use the previous binary pair and saved index or rebuild separately.

**Format 142.** [Same-file C++ calls](../benchmarks/DEPTH.md#cpp-qualified-calls)
cover selected named namespace functions and public methods on directly
typed pointer parameters or Objective-C++ implementation ivars. These are
declared targets, not proof of runtime dispatch. General overloads,
header expansion and indirect pointer flow are not covered by this path.

**Format 143.** [Java sibling types and record accessors](../benchmarks/DEPTH.md#java-record-calls)
require rebuilt facts. Six disposable format 142 upgrades matched fresh
indexes across LF and CRLF. This covers simple declared types, not Java
runtime dispatch, generated builders or local records. Keep the previous
binary pair and corresponding companion index together for rollback.

**Format 144.** [Java parameterized receivers](../benchmarks/DEPTH.md#java-parameterized-receivers)
require re-extraction of the owner and site facts. Four isolated
143 → 144 upgrades matched clean rebuilds, with both newline conventions
and one or two source files. This is not platform qualification.

**Format 145.** Reindex for [Java local and nested types](../benchmarks/DEPTH.md#java-local-and-nested-types).
Four isolated 144 → 145 upgrades preserved old edges and matched clean
rebuilds. Nested receiver support is limited to selected same-file types.
This does not qualify an installation or live session migration.

**Format 146.** Reindex a disposable copy for [Java static field calls](../benchmarks/DEPTH.md#java-static-field-receivers).
Four 145 → 146 upgrades matched rebuilds. Keep the older binary pair and
its matching index for rollback. No live migration was tested.

**Format 146 revision 4.** The [optional SDK workspace helper](../sdk/node/README.md#optional-macos-workspace-check)
has local macOS ARM64 tests only. It is not a distributed artifact.
Other platforms retain the existing checks. No index migration.

**Format 147.** Reindex a disposable copy for [C++ constructor calls](../benchmarks/DEPTH.md#cpp-constructor-bodies).
Status rejects an older index until explicit sync. Keep the 146 binary
pair and its original index separate for rollback. Do not downgrade in
place. The product is still on the 0.1.x development line. Inspect its
metadata with `python3 -B scripts/release_version.py` (Python 3.11+).
The [stable version check](../GOAL.md#promote-the-verified-stable-version-to-main)
is a release requirement, not a development build prerequisite.

### Format 148

Use `make preview` for a source build and a short
disposable CLI check. Keep the prior binary pair and its index separate.
Use a fresh index for [JVM interop](../benchmarks/DEPTH.md#jvm-interop-control).
**0.1.0-alpha.2** changes version metadata, not the format. Check it with
`python3 -B scripts/release_version.py --preview 0.1.0-alpha.2` and
`dist/bloodgraph --version`. If either disagrees, stop and build a
fresh checkout rather than mixing binaries. Use Node 24 for the optional
[SDK](../sdk/node/README.md). Run `python3 -B tests/sdk.py --node "$(command -v node)"`
and `python3 -B tests/python_clients.py --node "$(command -v node)"`
from the repository root to exercise the SDK and live MCP calls in
temporary workspaces. Neither command registers an agent. This source
preview is not a stable version or an automatic upgrade.
