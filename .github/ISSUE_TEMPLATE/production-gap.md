---
name: Production gap
about: Record one reproducible issue preventing trustworthy everyday use
title: "P1 · Area: observed failure"
---

Attach as a direct sub-issue of #26 · Milestone: M5 / M6 · Related issue:

### User impact
State the affected workflow, safe fallback and priority. P0 blocks a daily-use recommendation. P1 still blocks production qualification. Check for an existing report first.

### Evidence and reproduction
List the exact build, platform, input pin, command and expected versus observed behavior. Include both references where relevant. Report sample sizes, deadlines and regressions, not only averages. Use disposable fixtures. Omit private paths, source, credentials and protected cases.

### Acceptance
- [ ] Specify measurable pass criteria and negative controls.
- [ ] Add a failing regression case and verify the fix without losing prior results.
- [ ] Link the tested revision, CI and evidence, including failed experiments.
- [ ] Update affected guides, PROGRESS.md and #26. Record any remaining risk.
