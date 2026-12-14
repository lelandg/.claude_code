# deep-review

> **Standalone home:** Active development, `--author-cli` routing (`agy` -> **Claude Fable + Codex Astra**), and the CodeRabbit parity/latency watcher now live in the standalone [`lelandg/deep-review`](https://github.com/lelandg/deep-review) repository (`D:\Documents\Code\GitHub\deep-review`).

Pre-PR multi-specialist review engine for local AI coding CLIs (`codex`, `agy`, `claude`, `copilot`). Runs as a sibling to [`tools/council/`](../council/README.md) using your existing CLI subscriptions so branches arrive clean before opening or un-drafting a PR, preserving cloud review allowances.

## Quickstart

```bash
# Check detected CLIs, config, and profile routing
python tools/deep-review/deep_review.py doctor

# Run full 3-stage deep review on the current committed branch
python tools/deep-review/deep_review.py review --repo /abs/path/to/repo --purpose "Short PR summary"

# Incremental fix-regression recheck after committing fixes
python tools/deep-review/deep_review.py recheck --prev /path/to/deep-review-run-dir
```

On WSL / Linux / macOS use `python3`.

## How the 4 Stages Work

1. **Stage 1 — Deterministic Context Pack (zero LLM cost):**
   - Parses `git diff` into structured hunks and detects risk signals (auth/permissions/crypto/SQL/billing/concurrency).
   - Extracts changed symbols (Python `ast`, `ast-grep` when installed, or regex fallback), SQL tables, and setting/env keys.
   - Maps cross-file external callers and flags **writer/reader asymmetries** (e.g., a setting key or SQL table written in one module while production reads a different key/table).
   - Runs read-only static sweeps when installed (`ruff`, `gitleaks --redact`, `mypy`). The head is untrusted: mypy runs
     with an empty trusted config (the repo's own `mypy.ini` / `[tool.mypy]` only opts in, so its plugins never load),
     file names follow `--`, and a scanner that errors is reported as failed, never as zero findings.
   - Loads path-scoped invariants from the **base branch** copy of `.agents/review-learnings.toml`.
   - Clusters large multi-file diffs into subsystem shards so reviewer attention stays sharp.
2. **Stage 2 — Parallel Specialist Fan-Out:**
   - Runs focused read-only specialists in parallel inside an isolated commit-blob snapshot (base-branch auto-loaded rules swapped in, `.deep-review` reserved):
     - **Security & Blast-Radius** (`security.md`)
     - **Concurrency, Transactions & Lifecycle** (`concurrency.md`)
     - **Contracts, Cross-File Wiring & Edge Cases** (`contracts.md`, sharded on large diffs)
     - **Test Quality & Spec Coverage** (`tests_docs.md`)
3. **Stage 3 — Cross-Family Skeptical Verifier & Deduplicator:**
   - Merges overlapping findings into deduplicated candidates (`C1`, `C2`, ...).
   - Sends Codex-sourced candidates to `agy` (`neon`) and `agy`-sourced candidates to `codex` (`astra`) to confirm, upgrade, or reject false positives against the snapshot.
   - Emits `summary.md`, `findings.json`, and a grouped `claude-fix-prompt.md` checklist.
4. **Stage 4 — Local Fix-Regression Recheck (`recheck`):**
   - Diffs `prev_head..HEAD`, checks every prior finding (`fixed | partial | unfixed`), and audits the fix commits for newly introduced bugs or broken sibling invariants before you push or un-draft the PR.

## Profiles

| Profile | Trigger (`--profile auto`) | Specialists |
|---|---|---|
| `fast` | Docs-only or `<= 80` changed lines and `<= 3` files | Combined security/concurrency + contracts (2 tasks) |
| `standard` | Default for medium source changes | Security, concurrency, contracts, tests/docs (4 tasks) |
| `deep` | `> 400` changed lines or `> 6` source files | Security, concurrency, sharded contracts, tests/docs |
| `security` | Auth, permissions, tokens, SQL/migrations, crypto, billing, clone/subprocess signals | Dual-family adversarial security (`astra@xhigh` + `neon@xhigh`), concurrency, sharded/full contracts, tests/docs |

## Path-Scoped Learnings (`.agents/review-learnings.toml`)

Learnings are always read from the **base branch** (never from the PR head under review):

```toml
schema_version = 1

[[learnings]]
id = "L1"
paths = ["app/repo_search.py"]
summary = "Preserve consistent path-segment and basename glob matching across ripgrep and built-in search."
source = "PR #132"
```

Harvest invariants automatically (dry-run by default; add `--apply` to write):

```bash
# Promote critical/major findings from a local deep-review run
python tools/deep-review/deep_review.py harvest-learnings --repo /abs/path/to/repo --from-run /path/to/run-dir --apply

# Harvest CodeRabbit learnings and resolved major findings from past GitHub PRs
# (only comments authored by coderabbitai[bot] are read)
python tools/deep-review/deep_review.py harvest-learnings --repo /abs/path/to/repo --from-prs owner/repo --prs 132,131,129 --apply
```

## Recommended Pre-PR Loop

1. Commit feature work -> run `deep_review.py review --repo /abs/path/to/repo`.
2. Read `summary.md` and `claude-fix-prompt.md`; fix all confirmed root causes in one batch and commit.
3. If step 2 produced fix commits, run `deep_review.py recheck --prev <run-dir>` until `new_findings` is empty and all prior findings are `fixed`. Skip it on `READY_FOR_PR`: there is nothing to recheck.
4. Push, open PR as draft, let CI pass, then mark ready for CodeRabbit as the final cloud check.

## Cloud / Phase 2 Extensibility

All model invocations go through the `Driver` interface in `tools/deep-review/drivers.py`. Local CLI drivers (`codex`, `agy`, `claude`, `copilot`) can later sit alongside HTTP/API cloud drivers without changing `context_pack.py`, `specialists.py`, `synthesis.py`, or the CLI workflow.

## Tests

```bash
python -m pytest -q tools/deep-review/tests
```
