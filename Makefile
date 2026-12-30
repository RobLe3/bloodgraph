.PHONY: all worker test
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
	cp native/target/release/bloodgraph-worker dist/
test: all
	cd native && CFLAGS=-fsigned-char cargo test --release --locked
	rustc --edition 2021 --test tests/fixtures/rust/src/lib.rs -o .build/rs-contract
	.build/rs-contract
	blood test --engine native
	cd tests/fixtures/blood && blood check && blood test --engine native
	python3 tests/blood_compiler.py
	python3 tests/rust_compiler.py
	python3 tests/smoke.py
	python3 tests/fresh.py
	python3 tests/sync_contention.py
	python3 tests/node_profile.py
	python3 tests/graph_profile.py
	python3 tests/files_profile.py
	python3 tests/test_contracts.py
	python3 tests/language_routes.py
	python3 tests/dependencies.py
	python3 tests/context_cli.py
	python3 tests/test_parity.py
	python3 tests/test_snapshot.py
	python3 tests/test_focus.py
	python3 tests/test_progress.py
	python3 -m unittest discover -s benchmarks -p "test_*.py"
