---
description: Run the multi-specialist pre-PR deep review (context pack + Ultra agy/Codex specialists + cross-family verifier), fix confirmed issues in one batch, and recheck before opening/un-drafting a PR.
argument-hint: [--profile auto|fast|standard|deep|security] [--base <ref>] [--purpose "<summary>"]
---

Run `tools/deep-review/deep_review.py` on the current repository's committed branch before opening or un-drafting a PR so CodeRabbit receives a clean branch and uses at most 1–2 attempts.

> **Note:** Active `deep-review` development (Fable + Astra routing via `--author-cli agy` and CodeRabbit watch/benchmarking) now lives in [`lelandg/deep-review`](https://github.com/lelandg/deep-review) (`D:\Documents\Code\GitHub\deep-review`).

## Steps

1. **Ensure everything to review is committed.** `deep_review.py` exports `HEAD` and diffs against the base branch; uncommitted edits are ignored.
2. **Run the deep review:**
   - Locate `tools/deep-review/deep_review.py` in your `.claude_code` checkout and run:
     `python <path-to-.claude_code>/tools/deep-review/deep_review.py review --repo <abs-repo-path> $ARGUMENTS`
     (`python3` on Linux/WSL/macOS.)
3. **Read the output directory** printed at the top of the report (`Out: <run-dir>`):
   - Inspect `<run-dir>/summary.md` and `<run-dir>/claude-fix-prompt.md`.
   - Also check `<run-dir>/context-pack/wiring-graph.md` if any reader/writer asymmetries were flagged.
4. **Fix in one batch** (only when readiness is `FIX_BEFORE_PR`; on `INCOMPLETE_REVIEW`, fix the failed stage or the uncovered material and run the review again):
   - Verify each confirmed/upgraded finding against the repository source.
   - Fix all valid root causes together, add regression tests, run lint/typecheck/tests, and commit.
5. **If you committed fixes in step 4, run the incremental recheck before pushing / marking PR ready** (skip it when readiness was `READY_FOR_PR`: with no fix commits there is nothing to recheck, and recheck refuses an unchanged HEAD):
   - `python .../deep_review.py recheck --prev "<run-dir>"`
   - Confirm all prior findings are `fixed` and `new_findings` is empty.
   - If the first run also failed a specialist or left material unreviewed, a recheck cannot clear that (it covers only the fix delta) and exits 10: run the full review again instead.
6. **Optional — promote major invariants:** if the review uncovered a subtle repo-wide invariant worth remembering on future PRs, run:
   - `python .../deep_review.py harvest-learnings --repo <abs-repo-path> --from-run "<run-dir>" --apply`
