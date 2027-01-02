.PHONY: all worker preview test
all: worker
	blood pkg fetch --frozen
	blood check --frozen
	blood lint --frozen
	blood build --frozen --release -o dist/bloodgraph
worker:
	mkdir -p .build dist
	python3 scripts/kernel.py
	python3 scripts/grammar.py
	cd native && CFLAGS=-fsigned-char cargo build --locked --release
	@set -e; tmp=$$(mktemp dist/.worker.XXXXXXXX); \
	trap 'rm -f "$$tmp"' EXIT; \
	cp -p native/target/release/bloodgraph-worker "$$tmp"; \
	mv -f "$$tmp" dist/bloodgraph-worker
preview: all
	python3 -B scripts/release_version.py --preview 0.1.0-alpha.2
	python3 -B tests/readme_demo.py
	@echo "Source preview ready: dist/bloodgraph (keep dist/bloodgraph-worker alongside it)"
test: all
	cd native && CFLAGS=-fsigned-char cargo test --release --locked
	rustc --edition 2021 --test tests/fixtures/rust/src/lib.rs -o .build/rs-contract
	.build/rs-contract
	blood test --engine native
	cd tests/fixtures/blood && blood check && blood test --engine native
	python3 tests/blood_compiler.py
	python3 tests/rust_compiler.py
	python3 tests/smoke.py
	python3 tests/readme_demo.py
	python3 tests/cli_help.py
	python3 tests/test_bulk.py
	python3 tests/fresh.py
	python3 tests/crash_recovery.py
	python3 tests/sync_contention.py
	python3 tests/node_profile.py
	python3 tests/graph_profile.py
	python3 tests/files_profile.py
	python3 tests/test_contracts.py
	python3 tests/test_workspace_imports.py
	python3 tests/test_inheritance.py
	python3 tests/test_routes.py
	python3 tests/test_typed_dispatch.py
	python3 tests/test_heritage.py
	python3 tests/test_pascal_packages.py
	python3 tests/test_jsdoc.py
	python3 tests/test_ruby_appends.py
	python3 tests/language_routes.py
	python3 tests/next_routes.py
	python3 tests/dependencies.py
	python3 tests/context_cli.py
	python3 tests/viewer.py
	python3 tests/agent_config.py
	python3 tests/test_parity.py
	python3 tests/test_snapshot.py
	python3 tests/test_focus.py
	python3 tests/test_progress.py
	python3 tests/test_index_format.py
	python3 tests/test_storage.py
	python3 tests/test_repro.py
	python3 -m unittest discover -s benchmarks -p "test_*.py"

# Requires the two CodeGraph builds from benchmarks/LOOKUPS.md and a built pair.
.PHONY: test-sessions
test-sessions:
	@test -n "$(NODE24)" || { echo 'Set NODE24 to an absolute Node 24 path' >&2; exit 1; }
	python3 tests/test_snapshot.py
	python3 tests/test_focus.py
	python3 tests/coexist.py
	python3 tests/cli_help.py --node "$(NODE24)"
	python3 benchmarks/call_neighbors.py --node "$(NODE24)"
	python3 tests/profile.py --node "$(NODE24)"
	python3 tests/bridge.py --node "$(NODE24)"
	python3 tests/continuity.py --node "$(NODE24)"
	python3 tests/handoff.py --node "$(NODE24)"
	python3 tests/agent_config.py --node "$(NODE24)"

# Optional embedding surface; no Node dependency for the native product.
.PHONY: test-sdk
test-sdk:
	@test -n "$(NODE24)" || { echo 'Set NODE24 to an absolute Node 24 path' >&2; exit 1; }
	"$(NODE24)" .build/oracle/node_modules/typescript/bin/tsc --noEmit --strict --module node16 --target es2022 --types node --typeRoots .build/oracle/node_modules/@types tests/sdk_types.ts
	python3 tests/call_targets.py --node "$(NODE24)"
	"$(NODE24)" tests/sdk_lifecycle.cjs
	"$(NODE24)" tests/sdk_ownership.cjs
	"$(NODE24)" tests/sdk_paths.cjs
	"$(NODE24)" tests/sdk_neighbors.cjs
	"$(NODE24)" tests/sdk_ranking.cjs
	"$(NODE24)" benchmarks/sdk-open.cjs > .build/sdk-open.jsonl
	"$(NODE24)" benchmarks/sdk-open.cjs . --live > .build/sdk-live.jsonl
	python3 tests/python_clients.py --node "$(NODE24)"
	python3 tests/php_clients.py --node "$(NODE24)"
	python3 tests/sdk.py --node "$(NODE24)" --peers

# Read-only report. Cleanup always requires a separate explicit --apply.
.PHONY: storage
storage:
	python3 -B scripts/storage.py
