# Test and benchmark storage

Keep raw results, failed runs, source and binary identities, reproduction
commands and required reference builds. A build tree is not a result.
Keep one verified copy of each required binary, not a new export of the
same dependency tree per run.

## Start a disposable trial

For new isolated diagnostics, run a trusted, foreground command:

```sh
python3 scripts/trial.py -- sh -c 'python3 -B tests/test_storage.py >"$BG_EVIDENCE/tests.log" 2>&1'
```

The wrapper checks for **5 GiB free before launch**. For a larger test
put `--min-free-gib 20` before `--` to require 20 GiB. Choose enough
space for the expected peak plus room for normal work. This is a
preflight check, not a reservation or running quota. If it fails, the
command never starts and no trial directory is created. Check available
space and preview cleanup before retrying.

The wrapper prints the path of a new retained run under `.build/trials/`.
Write measurements and manifests to `BG_EVIDENCE` during the run, including
failure evidence. It does not automatically copy stdout or stderr.
Put source copies, temporary indexes, generated grammars and other
rebuildable files in `BG_SCRATCH`. The wrapper sets the temporary
directory variables and points Cargo's target directory there. It removes
only its own scratch directory on normal exit or a command failure. Do
not write retained files there or start background clients from the trial.

This is not a sandbox. The command starts in the repository. Scripts
that hard-code output paths still write there. Use a disposable checkout
inside scratch for such scripts. Reuse an existing verified binary for
read-only checks instead of rebuilding it. An abrupt kill or system crash
can leave a scratch directory. Check for active users and needed evidence
before removing it. Never sweep all of `.build/` or the baseline archive.

## Reclaim old compiler outputs

Finish active builds and timed runs first. On the tested macOS Cargo
layout, preview and then explicitly apply the same age threshold:

```sh
make storage
python3 -B scripts/storage.py --hours 24 --verbose
python3 -B scripts/storage.py --hours 24 --apply
```

Preview is the default. Each invocation rescans. The minimum age is one
hour. The tool retains at least the four newest eligible groups of each
kind and skips linked files. It checks the Cargo cache marker and requests
nonblocking locks. An unrecognized layout can be refused or yield no
eligible files. No support for Windows cleanup is claimed.

Only selected products under `native/target/release/build/` qualify:
worker tests, kernel libraries, generated parser archives and object
files. A cached release worker also requires a separate worker matching
its SHA-256 in a local evidence manifest. The tool invalidates each
selected Cargo fingerprint before unlinking the outputs. A future build
may need to regenerate them. No undo for discarded intermediates.

This tool does not delete benchmarks, logs, indexes, manifests, release
artifacts, project source or CodeGraph data. Logical sizes can overstate
reclaimed space on copy-on-write volumes. Check the reported free-space
change and the next preview. Do not run automatic cleanup during timing.
