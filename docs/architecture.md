# Architecture and ownership

The core is a local modular monolith with a separate native process. The following are logical boundaries, not a claim that each package is finished.

| Context | Owns | Output |
|---|---|---|
|01 Workspace|Canonical root, worktree and policy|Manifest|
|02 Discovery|Paths, ignores and hashes|Change set|
|03 Extraction|Parsing and diagnostics|Declaration and reference batches|
|04 Language semantics|JS behavior, coordinate conversion|Semantic facts|
|05 Resolution|Scopes, imports, receivers|Justified targets or unresolved records|
|06 Frameworks|Route, event and callback rules|Derived edges|
|07 Graph|Identity, adjacency and traversal|Read snapshot|
|08 Storage|Transactions and schema|Committed generation|
|09 Incremental|Invalidation and freshness|Index delta|
|10 Retrieval|Candidate union and ranking|Ranked results|
|11 Context|Verified source and limits|Evidence|
|12 Sessions|Per-client, per-root coverage|Bounded session view|
|13 Compatibility|Protocol and snapshot translation|Validated external records|
|14 Interfaces|CLI, MCP and SDK|Public responses|
|15 Evaluation|Fixtures and paired measurements|Regression evidence|

A workspace owns source units, not sessions. A source unit binds facts to one revision. A resolution batch records the evidence for its edges. A generation publishes all affected facts together. Readers pin a snapshot; context assembly must not mix source from another revision. An ambiguous reference is not an edge. A session owns only its own delivery history.

[Workspace imports](adr/077.md) bind discovery, resolution and storage through one transactional mapping. Package metadata can invalidate a generation without changing a source hash.

[Staged publication](adr/078.md) compares resolved value bindings per importer before rewriting them. This avoids unnecessary writes without skipping dependency analysis. It does not change eligibility for the staged path.

## From syntax to a navigation result

For [Python imports](adr/096.md), extraction owns scope and call facts. The language resolver owns package lookup and declaration identity; publication replaces derived edges transactionally. A clean extraction report does not certify resolution. CLI and MCP expose coverage without changing neighbor lists.

The [CFML syntax reader](adr/071.md) shields nested SQL operands during parsing. The worker preserves the original expression positions, not positions in a reconstructed query.

[Rust local evidence](adr/072.md) relies on exact syntax coordinates during extraction. The resolver can link a specialized implementation to its contract without asserting a concrete call.

For a TypeScript call, the native walker records lexical evidence while the syntax tree is available. The resolver consults type and value exports separately. A [captured construction](adr/061.md) binds in the scope that created it; a [factory chain](adr/062.md) changes modules at the declaration of each result. For [captured factories and typed fields](adr/065.md), the initializer, field declaration and call site can each have a different owner. A [guarded reassignment](adr/066.md) requires agreement between both possible receiver types. A [destructured result](adr/068.md) keeps the property key separate from the local name. The [imported instance lookup](adr/069.md) uses runtime bindings, not the type-only namespace. A [literal indexed access](adr/070.md) follows type declarations across modules before consulting a concrete field initializer. Resolution stages new edges so they cannot prove themselves. Blood ranks and presents the resulting neighbors. An edge is not a trace of a running program.

The [lexical query](adr/067.md) retains the deepest eligible scope even when that scope is ambiguous. A cheaper grouping experiment did not show a consistent live-client benefit.

For dense JS/TS updates the [SQLite adapter](adr/063.md) still resolves all dependencies. It compares old and new relationship rows per file, including repeated calls, before writing changed groups in the same transaction. The query service never reads the staging table.

[Plain callback parameters](adr/089.md) and [defaulted ones](adr/075.md) retain distinct extraction witnesses. Neither proves a runtime call target.

[Ruby block scope](adr/088.md) belongs to extraction. It prevents bare parameter reads from entering the call graph without suppressing explicit calls.

The [Ruby parser adapter](adr/064.md) owns bounded recovery before extraction. It can reparse a temporary copy, but locations and text refer to the unmodified source. Ruby’s Ripper parser belongs only to development evaluation.

Extraction also owns [Delphi package recovery](adr/060.md). Recognizing a package records a module and file containment. Neither extraction nor the client should infer calls from the unit list. The [evaluation ledger](../benchmarks/DEPTH.md#delphi-packages-and-relationship-review-v48) records why a relationship differs. Those decisions never feed the resolver.

## Compatibility contract

Use separate roots, sockets and writer locks. Support CodeGraph protocol 2024-11-05 in compatibility mode. Release 1.6.7 (1dd70eb2) and development 84428f98 both use schema 17 but extraction 30/31, ABI 2/3 and different derived fingerprint rules. Both fixture databases use SHA-256 for the ordinary source bytes checked during [snapshot import](SNAPSHOTS.md). Never select a decoder by package version alone.

A migration run must validate a consistent exported snapshot, producer, completeness, pending synthesis and workspace before importing into separate storage. Never open a live original for mutation. Existing sessions finish on CodeGraph. A future cooperating adapter can transfer bounded delivery ranges and counters only for the same authorized client and workspace; never transfer conversations. Re-serve after edits, missing proof, reconnects or compaction. No source suppression by default.

See the [decision register](adr/README.md) for individual proposals and verification steps.

## Implemented boundary

`src/main.blood` owns query dispatch and scoring. `src/server.blood` owns each client connection. `src/path.blood` builds a directed Blood graph over a single snapshot, then finds a shortest call path. The CLI starts a worker per operation. MCP reuses one read-only worker per session with a fresh transaction per request. Paths are limited to 100,000 nodes and 500,000 distinct edges; ambiguous endpoints require IDs.

`native/src/main.rs` discovers sources and runs an immediate transaction. It rehashes the manifest on sync, replaces changed units and recomputes derived edges. A failed parse removes that unit's previous facts and records a diagnostic. Storage errors abort the transaction. This is not yet a watcher or dependency-directed invalidation.

`native/src/extract.rs` decodes the five kernel buffers or walks Blood syntax. `native/src/resolve.rs` links simple relative named imports, explicit TS parameter and field types including named imports, simple Rust crate paths and calls within a Blood namespace. `native/src/rust.rs` recovers scoped aliases, concrete typed receivers and trait relations. Blood service requirements and implementations are separate from call edges. These are syntactic heuristics. `native/src/modules.rs` follows relative named re-exports and star exports through cycles. It rejects ambiguous targets. It is not a type checker: package export maps, macro expansion, Ruby runtime dispatch and dynamic service wiring remain unverified.

[ADR 073](adr/073.md) keeps the wide re-export index local to module resolution. Type and runtime lookups share frozen direct declarations but have separate visibility and aliases. The worker discards the indexes after resolution. No hashed search key crosses into Blood or the stored graph.

[ADR 075](adr/075.md) distinguishes a defaulted parameter use from a direct call at extraction. Its reference survives sync without inventing a fixed target for traversal.

[ADR 079](adr/079.md) records project ownership and distinguishes lexical calls in format 59. [ADR 080](adr/080.md) reuses only lexical rows with unchanged inputs on the staged JS/TS path. The native transaction owns invalidation. Blood sees the same call kinds and priorities. The SDK cannot authorize an index merely by opening a readable SQLite file.

[ADR 081](adr/081.md) trades a small increase in index size for fewer scans. [ADR 082](adr/082.md) keeps nested receiver paths in syntax facts. The resolver, not the extractor, owns cross-module field traversal and rejects ambiguous owners.

[ADR 083](adr/083.md) separates operating-system read failures from incomplete syntax. Blood selects the explicit change scan. The workspace adapter compares the source manifest and metadata with a single read transaction.

[ADR 084](adr/084.md) keeps clean lexical calls in the database. Factory resolution reads them alongside new calls in the same writer transaction. The publication filter and the comparison filter must stay identical.

[ADR 087](adr/087.md) puts proof of an isolated declaration delta in the incremental context. Resolution still owns binding and target selection. If the proof fails, the writer runs the ordinary resolver in the same transaction.

[ADR 086](adr/086.md) keeps the empty-export check inside resolution. It reads the current construction set, never a previous generation.

[ADR 085](adr/085.md) uses lexical provenance to separate a direct local initializer from explicit method calls on its line. This belongs to call resolution, not ranking. Upgrade checks now verify the existing owner before schema initialization for all formats that record it.

## Session boundaries

CodeGraph's [explore state](https://github.com/colbymchenry/codegraph/blob/84428f9836c126e8fff812c0e4bb592d0bc3f13f/src/mcp/explore-session-state.ts) belongs to one socket and is not persisted. A second process cannot recover it from the index. The current coexistence test keeps the original connection alive, exercises the companion, closes it and queries the original again. It does not certify handoff or data migration.

## M1 contract review

| Boundary | Invariant and evidence | Remaining obligation |
|---|---|---|
| Discovery → storage | Linked worktrees do not enter their parent manifest. Full and incremental builds produce identical sorted facts for the edit fixture (`tests/test_contracts.py`). | Compare ignore policies on large monorepos. |
| Extraction → graph | ABI 3 descriptors, buffers and row identities are checked before commit. Rust tests inject malformed data. Derived calls remain distinct from extracted edges. | Track inference provenance beyond the derived flag. |
| Graph → context | Rank exact matches ahead of lexical matches. Use distinct callers to break ties, never to resolve an ambiguous import. Verify content hashes and extract UTF-16 spans. | Measure candidate loss at the SQL limit; graph queries still require sync. |
| Client → workspace | Scope each connection to one root. Each approved handoff re-reads evidence. No shared delivery state. | [Two-project handoff and rollback](SNAPSHOTS.md#m3-verification-on-815c281) tested. Verify actual editor hosts separately. |
| Evaluation → release | Score a pinned comparison separately from release eligibility. Require an independent reference, not just equal counts. | Do not accept proposed ADRs as verified features. |

The [optional SDK search boundary](adr/076.md) lets a session retrieve a single candidate from its own snapshot. Blood owns every ordering decision. Sessions may retain bounded ordered identities for one committed generation, never mutable response objects or source.

[Dart construction ownership](adr/090.md) stays in the extraction adapter. It has the original syntax positions needed to distinguish duplicate visits from separate expressions. Same-file construction edges are replaced with their file; they do not depend on global name lookup.

[Parameter patterns](adr/092.md) belong to the TS/JS extraction adapter. It supplies a lexical witness, not a prediction of the runtime argument. The SDK [hydrates ranked pages](adr/091.md) without reimplementing Blood ordering.

[Lexical pattern witnesses](adr/093.md) are scoped to a block, loop or catch. The parser drops its block cache with the file. The graph retains an unresolved local reference rather than a guessed global or callback target.

[Namespace pattern calls](adr/094.md) carry the original key from a local const binding to module resolution. They are neither file-level re-exports nor unconstrained receiver expressions.

[TypeScript selections and factory results](adr/095.md) distinguish a use-site assertion from the origin of a value. The compiler diagnostic reports expression spans separately from the graph's line-level edges.

[Python value references](adr/097.md) are file-owned and committed in the extraction savepoint. Replacing the source replaces those edges. Cross-file call edges remain resolver-owned. Automatic refresh rejects incomplete results instead of replacing a committed graph with a partial one.

The [optional SDK traversal](adr/098.md) keeps only predecessor edges
until it finds a shortest route. It reads the selected nodes in the same
verified snapshot. The installed Blood CLI does not load this adapter.

[Incremental binding](adr/099.md) separates value lookups from annotation
targets. Only the proven lexical refresh can omit annotation lookups.
The resolver still recomputes value imports against the current exports,
and the storage transaction retains the previous nonlexical edges.

[Python namespace portions](adr/100.md) are temporary directory keys
derived from indexed Python files, not new symbols, search roots or
public exports. The resolver discards them with the transaction.

[Batch endpoint reads](adr/101.md) use the optional SDK's read-only
connection. One validated transaction covers all chunks. The graph
context still owns IDs; the adapter owns map assembly, not ranking.

[Endpoint page reuse](adr/102.md) stays inside one SDK reader. Validation
precedes lookup, including on hits. Public nodes never become cache entries.

[Python scope ownership](adr/103.md) belongs to extraction. It records
a static target only when the owning scope permits it. The module linker
does not reconstruct a hidden binding from its spelling.

[Package prefixes](adr/104.md) belong to Python lexical extraction.
The linker resolves explicit child paths against indexed files; query
clients do not infer missing edges from names.

[Python star masks](adr/105.md) are negative evidence. Extraction bounds
possible provider names; the linker checks every provider before allowing
an explicit, non-conflicting package child.

[Import coverage](adr/106.md) is a derived graph summary, not an
extraction diagnostic. The Python linker publishes the unresolved count
with its edges. Client adapters read it without inferring graph completeness.

[Rust file modules](adr/107.md) combine caller-owned module and call facts
with target-owned visibility evidence. A caller never acquires an import
solely because a same-named sibling file exists.

[Block aliases](adr/107.md#local-aliases-in-format-77) belong to the
declaring Rust body, not the workspace import map.

[Package-scoped calls](adr/108.md) use syntax facts distinct from JS
exports. Go functions and Java static methods are resolved on the ordinary
cross-file pass. The worker streams package call sites, retains declaration
identities during linking and republishes edges in the index transaction.

[Python lazy exports](adr/109.md) supply a negative name constraint, not
a binding. A compatible child still needs its own indexed declaration.

The [Python write mask](adr/110.md) belongs to lexical extraction. The
linker still requires an indexed module and a unique target. A write to
a different member is not evidence that a call resolves.

For [TypeScript catch scopes](adr/111.md), the walker checks exception
bindings at both the receiver use and constructor origin. An explicit
shadow blocks the signature fallback. The query layer does not guess.

[Explicit Ruby relative loads](adr/112.md) produce file-local proof facts
during extraction. The ordinary resolver joins those facts across loaded
paths. Instance lookup and singleton calls use different evidence.

[C and C++ linkage](adr/113.md) uses declaration-order evidence from
the existing parse tree and transaction-local candidate selection.
The adapter never loads a build system or compiler at query time.

[Namespace-local TypeScript annotations](adr/114.md) keep their
declaration block during extraction. The existing method resolver
checks the qualified owner and preserves callback provenance.

[Module cache annotations](adr/115.md) live only in the current
TypeScript walker. The existing resolver owns type aliases and
cross-file declaration lookup. An edge to a declared method is not a
claim that the object exists or that the call executes at runtime.

[SDK path validation](adr/116.md) caches canonical ancestor names on
macOS, not identity results. Every public graph read still checks the
current path and opens a transaction on the reader's connection.

[TypeScript result fields](adr/117.md) reuse the factory reference and
instance field evidence. The walker records syntax and scope. The resolver
checks each declaration in its own module before adding the outer call.

[Rust record variants](adr/118.md) use the existing extraction-time
syntax tree and kernel coordinates. The adapter binds an expression to
its enum member in the same file. The compiler serves only as a test
oracle. Scoring a relationship does not require running the project.

[Ruby scoped classes](adr/119.md) separate declaration lookup from
singleton dispatch. The walker records syntax, not a binding. Resolution
checks current class identities and mutations across indexed Ruby files.
The worker recomputes these edges on sync even when only another file
changed. The installed application does not invoke Ruby.

[Typed Rust fields](adr/120.md) use a syntax index scoped to a single
source tree. A proven same-file call carries a qualified declaration
and source line, separate from a reference awaiting cross-file binding.
Neither MIR generation nor the compiler is part of the installed reader.

[Swift implicit calls](adr/121.md) separate local syntax and scope checks
from the current index's method identities. A blocked site cannot reenter
file-level lookup. An extension added in another file can invalidate a
candidate without a new parse of the caller. Swift is a test dependency
for the compiler comparison, not a runtime dependency.

[Swift value resolution](adr/122.md) retains individual sites while the
tree is available. The walker distinguishes first-class functions, types,
stored fields and a limited set of method receivers. The worker checks
their current declaration paths at publication, not by global spelling.

[Dart library resolution](adr/123.md) separates syntax from visibility.
The walker stores imports, exports and per-expression facts. At publication
the worker walks only visible export paths inside the indexed manifest.
The Dart analyzer runs separately on test data, never in the installed core.

[Pascal unit resolution](adr/124.md) retains interface and implementation
facts in the syntax adapter. The worker applies ordered visibility to the
indexed manifest. Finding a unit is weaker evidence than resolving a
call. The Free Pascal compiler is a development oracle only.

[Pascal type evidence](adr/125.md) distinguishes a forward from the
class body while the syntax tree is available. The worker resolves
inheritance and helper ownership before considering implicit helper calls.

[Pascal inherited calls](adr/126.md) use the immediate parent and
per-expression argument facts. The worker preserves repeated sites
on one line. This rule does not predict runtime virtual dispatch.

[Terraform lexical scope](adr/127.md) belongs to the syntax walker.
The worker binds surviving addresses within one module directory.
The Go HCL parser runs only in the comparison harness.

[Terraform error recovery](adr/128.md) separates intact output sites
from the damaged block. Parser retries use a temporary buffer. A
recovered output never clears the file's partial-results warning.

[Terraform provider selection](adr/129.md) is a role, not a value
lookup. The parser identifies explicit selections and configurations.
The worker checks the exact target in the parent directory's module.

[Dart function values](adr/130.md) are local syntax evidence, not
invocations. The adapter stores a reference per occurrence under its
owner. Import lookup remains a separate responsibility.

[Dart typedefs](adr/131.md) use source positions for lexical scope.
Prefixed types enter the library resolver separately from function
calls. Changing the exporting file can invalidate a type reference.

[Dart class member calls](adr/132.md) are file-local extraction facts.
Resolve an unambiguous method or constructor only within its declaring
class. The class reference and invocation have separate source positions.

[Static Dart reads](adr/133.md) use the declaration to distinguish
a getter invocation from a field read or method value. The bare-name
constant pass no longer owns qualified member tokens.

[Imported Dart receiver calls](adr/134.md) separate a method declaration
from a call through a parameter type. Only the library resolver knows
the current export paths. A type annotation identifies a declaration,
not the implementation selected at runtime.

[Package parameter dispatch](adr/135.md) keeps Java and Go instance
sites distinct from static and free-function calls. Extraction owns
the declared parameter type; the package join checks unique owners
and targets. It does not infer a runtime override.

[Rust child receivers](adr/136.md) use the existing direct-module
resolver. The caller supplies the path and arity; the provider supplies
visibility, owner and receiver shape. Neither a matching name alone
nor a nearby source file establishes a call.

[Swift target ownership](adr/137.md) belongs to the package linker.
The syntax adapter records literal target names, declared methods and
scoped call sites. It does not choose providers or load package code.
The linker rejects conflicting owners inside a target, not namesakes
in other modules.

[Swift extension ownership](adr/138.md) preserves the upstream class
row and its members. Both the type-reference join and the package
linker distinguish that row from a primary declaration. Method conflicts
still matter. [Target isolation](adr/139.md) uses transient membership
evidence for the current graph, not cached project configuration.

[Pascal bare calls](adr/140.md) use the local syntax tree and scope
markers together. The adapter returns a same-file symbol row, which the
worker validates and publishes with that file. Imported calls remain
the responsibility of the unit linker.

[Pascal argument checks](adr/141.md) use declaration signatures before
the generic lexical pass. A rejected or ambiguous call retains reference
evidence without authorizing the generic join to pick a destination.

[Scoped import masks](adr/142.md) apply at extraction. The existing
package and Rust module joins still require unique local ownership.

[Cross-package calls](adr/143.md) depend on the verified root Go module
or a unique public Java class. Metadata changes invalidate the join
without executing project code.

[Header visibility](adr/144.md) joins file-owned prototypes to source
calls at relink time. No preprocessor runs in the installed core.

[Saved Python imports](adr/145.md) retain lexical provenance during
extraction. The linker resolves the imported destination as before.
A saved name alone never establishes a cross-file relationship.

[PHP function imports](adr/146.md) separate compile-time names from
explicit file loads. The worker joins these facts inside the existing
transaction. It does not invoke PHP or a project autoloader.

[Objective-C class messages](adr/147.md) require receiver scope,
a shared visible declaration and a unique class-method body. The
worker resolves these facts without loading any application code.

[OCaml compilation units](adr/148.md) keep local calls in extraction.
The worker resolves qualified applications at publication so an interface
edit can change visibility without reparsing the caller.

[Tcl script visibility](adr/149.md) joins literal source dependencies
to indexed files only. The worker keeps command substitutions separate
from variable reads. The installed pair does not require Tcl.

[Bash and Tcl](adr/150.md) share a per-caller source dependency traversal.
They retain separate syntax, lookup and shadowing rules. Neither language
requires executing project scripts to discover a provider.

[Python alias history](adr/151.md) lives only in the extraction worker.
A saved name uses the provider visible at the assignment. The normal
import resolver rechecks the destination when that provider changes.
No Python interpreter is needed for indexing.

[Lua and Luau](adr/152.md) share a returned-table matcher. Their
module paths follow different rules. The resolver consumes existing
dot calls and indexed files, not a live interpreter or a global
function-name map.

[Kotlin and Scala objects](adr/153.md) share the same ownership proof
but not the same package graph. Native extraction associates calls with
source scopes. Publication requires one visible owner and a unique
fixed-arity method. An instance shadow is not a singleton target.

[Declared JVM receivers](adr/154.md) use distinct type and object keys.
The constructor property or inherited value is rechecked when graph
facts are published. Clients receive a declared destination, not a
prediction of runtime overrides.

[Perl extraction](adr/155.md) records package-qualified references and
module requests. The script linker restricts visibility to indexed paths.
The worker never needs an installed Perl interpreter. The separate
development oracle traces only the two approved repository fixtures.

[Clojure calls](adr/156.md) use syntax and scoped bindings in the
extraction adapter. The ordinary resolution transaction joins calls to
visible definitions in the indexed file set. Runtime tracing is a
development control and does not ship with the worker.

[Zig module resolution](adr/157.md) separates file-relative extraction
from visibility checks against the indexed file set. The optional
development compiler audit does not ship with the worker.

[CFScript query detection](adr/158.md) uses the grammar's Unicode
separator rules in the build-copy adapter. Neither the original source
bytes nor CodeGraph's checkout are rewritten.

[Fortran module association](adr/159.md) belongs to the native syntax
adapter and transaction-local linker. The adapter records the enclosing
procedure or imported module for each supported call. The linker checks
uniqueness, access, procedure kind and argument count. Blood clients
continue to consume ordinary call edges. No compiler runs during indexing.

[Elixir call resolution](adr/160.md) uses syntax for scope and arity.
The worker owns the module lookup and validates public access before
publishing ordinary edges. Compiler traces and BEAM disassembly are
test inputs only. No Mix project, compiler or runtime is loaded.

[Julia binding](adr/161.md) uses indexed include paths and explicit
module scopes. The worker resolves names before filtering by argument
count. The graph transaction republishes the resulting call edges.
Blood clients require no Julia runtime or package environment.

[Haskell resolution](adr/162.md) separates visibility and name
binding from application shape. The worker stores source facts
and resolves imports inside the graph transaction. GHC is used
only for independent fixture checks.

[F# resolution](adr/163.md) keeps earlier local declarations and
module aliases in source order. The worker stores direct local calls
with the file and resolves external targets in the graph transaction.
Neither the compiler nor the .NET runtime ships with this adapter.

[Literal Erlang calls](adr/164.md) use the existing grammar to capture
export and call evidence on changed files. The resolver checks module
uniqueness against the full manifest before publishing derived edges.
Neither Erlang nor Node is required for this pass.

[Pascal unit extraction](adr/165.md) now distinguishes an initial ObjFPC
mode directive from an unknown conditional. The existing resolver
still owns unit visibility. It receives zero arguments for explicit
empty calls, not for arbitrary identifiers.

[Standalone .NET resolution](adr/166.md) shares an extraction adapter
between C# and VB.NET. The writer groups sibling declarations by
language and declared namespace before resolving qualified calls.
Embedded C# stays with the Razor reader. No assembly is loaded at
index time.

[Solidity source units](adr/167.md) keep import aliases, member roles
and call sites in the worker. Resolution consults the current manifest
and skips partial trees. A typed receiver can identify an interface
declaration, not an implementation. The compiler is a test oracle only.

[R source environments](adr/168.md) use the existing syntax tree and
manifest. The worker joins direct member calls to verified function
providers in the current transaction. A script call cannot bind to a
later assignment. WebR belongs to developer verification only.

[Swift receiver roles](adr/169.md) distinguish an unbound candidate
type from a known or unknown value binding. Static and instance methods
have separate slots inside a proven target. The indexer never invokes
SwiftPM or the compiler to guess package membership.

[Swift tuple invocations](adr/170.md) keep a private positional fact
rather than a named call. The walker still visits the projection's
receiver and the call arguments. There is no runtime dependency on Swift.

[Single C++ linkage declarations](adr/171.md) use a bounded syntax
retry. The adapter verifies declaration spans before the original
walker reads them. Neither the graph writer nor clients repair names.

[C++ file variables](adr/172.md) retain the identifier's own position.
The syntax adapter marks stored values separately from callable
definitions so the lexical resolver does not guess an indirect target.

[Qualified C++ calls](adr/173.md) use the document merger's symbol IDs.
The worker matches declaration and receiver evidence inside the changed
file. These facts never enter the global name resolver.

[Java package resolution](adr/174.md) links qualified sibling types in
one compilation unit. Extraction owns record component synthesis. The
package join consumes the exact method ID, not the backing field, and
rechecks unique providers on relink. Go retains its same-file resolver.

[Java generic receiver arity](adr/175.md) is a constraint on an
otherwise unique package owner. It is not part of the owner's identity.
The package resolver checks it again when only the provider changes.

[Java local type resolution](adr/176.md) owns block-local method edges
within the file. The package resolver owns relinkable sites for variables
whose types can change in other files. Do not retry a local miss as a
package match. Neither path invokes the JVM.

[Java static field receivers](adr/177.md) use the same file-local
boundary. A field read establishes the receiver type, not a call edge.
Only the method invocation contributes a call.

The [ranked page budget](adr/179.md) belongs to one optional SDK reader,
not the workspace or Blood ranking engine. Rankings share the limit.
Generation changes discard the pages. No page supplies an answer
before the ordinary snapshot checks.

[Optional macOS workspace proof](adr/180.md) belongs to the Node
adapter. It can replace one ancestor walk on a verified match. The
portable reader still owns all index checks and recovery. No worker,
schema, watch or registration change.

[SDK neighbor traversal](adr/181.md) batches repeated endpoints inside
one read snapshot. The adapter owns traversal order. The index remains
the authority for symbol and file visibility. Impact analysis still
retains separate edges.

[Context rendering](adr/182.md) borrows one worker snapshot for Markdown
and moves the rows into JSON. Both outputs use the same clipping rule.

[ADR 183](adr/183.md) keeps C++ constructor matching inside extraction,
where syntax nodes and source positions are available. The resolver
receives only selected relationships. No compiler runs during indexing.

The [JVM bridge](adr/184.md) joins typed syntax evidence inside the
existing graph transaction. The [bounded parser window](adr/185.md)
changes full-build scheduling only; it retains a single ordered writer.
