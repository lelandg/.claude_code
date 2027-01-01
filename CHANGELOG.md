# Changelog

A plain-English history of what changed in this repository and why. Newest first.
(Dates match the git history; run `git log --oneline` for the commit-level detail.)

## [0.29.2] - 2027-01-01

- Setup Studio's security sweep now carries its "land only its own PRs" limit into the plan you copy.
- Corrected the wording of the PR-owner ledger and the platform of the security-sweep ledger.

## [0.29.1] - 2027-01-01

- Setup Studio's scheduled routines now match how they run today, and five entries that did not help visitors are gone.
- A saved plan no longer counts an entry that has left the catalog.

## [0.29.0] - 2026-12-20

- Council reviews use fewer tokens: large lockfile and generated sections move to `bulk.diff` with a stub in the diff, and reviewers skip rule files their CLI already loaded. `--full-diff` turns the first off.
- Dependency-only pull requests no longer get a council review; the agent handling one evaluates it against a checklist.

AI-Model: claude-opus-5-5

## [0.28.0] - 2026-12-20

- Security: a change under review can no longer run hooks or plant rules through agy's `.agents/` folders
- Neon council reviews use about 39% fewer uncached input tokens and no longer start subagents
- The council summary shows agy's token use

## [0.27.1] - 2026-12-15

- Remove CodeRabbit PR comment harvesting (`--from-prs`) and watcher references from `tools/deep-review` and `/deep-review` command docs

## [0.27.0] - 2026-12-14

- Sync `config/council.toml` with `opus`/`fable` aliases and `agy-review`/`agy-security` councils
- Align tool inventory docs and add pointers to standalone `lelandg/deep-review`

## [0.26.0] - 2026-12-13

- `/getting-started apply` applies a Setup Studio plan, snapshotting every file before it changes; `/getting-started undo N` puts them back, and `/getting-started history` lists what changed.
- New optional packs in the interview: security routines, PR & landing, review council, docs & memory, scheduled routines.
- Setup Studio: a visual planner for picking tools, with explanations, approvals and an undo history.

## [0.25.0] - 2026-12-10

- New `deep-review` tool and `/deep-review` command: a staged, multi-model pre-PR review with cross-family verification, a fix checklist, and a recheck after fixes.

## [0.24.1] - 2026-12-09

- `snyk-code-pr.sh` tells a moved head apart from a changed working tree, and asks for a forced retry only when one is needed.

## [0.24.0] - 2026-12-09

- `new-repo` now requires approval for every outside contributor's fork PR workflows on public repositories, and `check` reports it.
- New guidance on when to approve, analyze, or refuse a held fork workflow run.

## [0.23.1] - 2026-12-08

- `snyk-code-pr.sh` no longer says it took over a stale lock it could not remove; it names the directory to delete.
- `snyk-code-pr.sh` refuses to scan when git cannot report the index flags.
- A Snyk Code verdict that cannot be saved no longer leaves a temp file behind.

## [0.23.0] - 2026-12-07

- Snyk Code now runs once per branch before the pull request (`tools/githooks/snyk-code-pr.sh`) instead of at commit time, so a worktree-per-feature workflow no longer spends a metered test per worktree per day.
- `SNYK_HOOK_CODE_AT_COMMIT=1` restores the commit-time test.

## [0.22.0] - 2026-12-07

- `land-pr`: the CodeRabbit allowance check no longer waits while the account's usage credits pay for a review. Set `coderabbit_credits_since` in `~/.claude/land-pr.json` to turn it on.

## [0.21.4] - 2026-12-06

- Review rounds are capped at two per pull request; later findings are fixed only when major.
- The lander holds a head whose CodeRabbit review is paused until it is reviewed.

## [0.21.3] - 2026-12-06

- `land-pr`: a pull request whose head CodeRabbit was rate limited on no longer lands unreviewed; the lander holds it until the review arrives.
- `land-pr coderabbit`: sees review limits set on merged and closed pull requests, estimates when the hourly allowance is spent, and reports an error instead of "available" when it cannot read the data.
- Rules: open every pull request as a draft and mark it ready once checks are green.

AI-Model: claude-fable-5-2

## [0.21.2] - 2026-12-06

- Council runner: reviewers are told when the repository's own `.council-review/` folder was left out of the review snapshot.

ðŸ¤– Generated with [Claude Code](https://claude.com/claude-code)

## [0.21.1] - 2026-12-06

- Council runner: the Codex member (Astra) can now review on native Windows. Review material lives in `tree/.council-review/` inside the snapshot.

## [0.21.0] - 2026-12-05

- New `new-repo` skill: create or adopt repositories the secure way (private, from a template, settings applied, code through a PR), configurable with `NEW_REPO_*` variables.
- Runbook writing rules: one step per command group, combined commands, full console URLs.
- Landing rule 9: mark secret-scanner false positives, never real secrets.
- Advisory reviewers documented.
- Removed the retired `code-reviewer` agent; the built-in `/code-review` skill replaces it.

## [0.20.0] - 2026-12-03

- An `Adversarial review:` line counts only for the head commit it names; a push after the review sends the PR back to `REVIEW`.
- `Council review:` lines are read head-bound and shown in `status` and `land` (and as `notes` in `--json`), as information only.
- Reviewer bots and checks can be set per machine in `land-pr.json` (`reviewer_bots`, `reviewer_checks`, `advisory_bots`, `advisory_checks`).
- The re-trigger hint for a missing CodeRabbit review names `@coderabbitai full review`.

AI-Model: claude-opus-5-5

## [0.19.0] - 2026-12-02

- `council review` takes `--members name@effort`, `--effort`, and `--member [name=]cli:model[@effort]` to choose models and efforts per run without editing `council.toml`.

AI-Model: claude-opus-5-5

## [0.18.1] - 2026-11-30

- Neon (Gemini 4 via `agy`) council reviews finish again on agy 1.5.20. Headless `agy` ended the whole run, with an empty or partial reply, when Neon tried a shell command the permission rules didn't mention; the runner now denies shell commands outright, so Neon reads files instead.
- New `Docs/agy-neon-code-review.md`, and the by-hand Neon recipes in the delegation guide now: check the result with the runner's own `council.judge` (exit status, complete JSON, right commit) instead of a non-empty file; restore the base branch's auto-loaded files in a detached worktree without following symlinks; and require PowerShell 7.3+.

## [0.18.0] - 2026-11-27

- New `tools/ci-local`: run a repository's GitHub Actions workflows locally with act and Docker before you push. It is matched to a GitHub runner: the committed head merged into base, 2 CPUs and 7 GB, Ubuntu 24.04. A run passes only when every planned job succeeds.

## [0.17.0] - 2026-11-25

- The shared `AGENTS.md` is now under 21 KB, so no agent CLI cuts it short (agy stops reading a rule file at 22,035 bytes). Each CLI still has to be wired to load it, as the README's cross-CLI section describes. The full text of the scanning, git-workflow and landing rules moved to three new files under `instructions/`.
- Reviews before a pull request are described as a review council of several models, chosen in one config file, instead of a fixed Codex review.
- New rules: no agent runs the Sol model; every new repository starts from a secure template and is private; the guide records what each CLI loads at start-up and where it cuts a file.

## [0.16.0] - 2026-11-25

- New `tools/council`: run a configurable council of reviewer models (Codex, Antigravity, Copilot, Claude Code) over one committed change.
- `agent-config-sync` now keeps `~/.config/agents/council.toml` in step between WSL and Windows.

## [0.15.0] - 2026-11-24

- `land-pr` no longer lands a PR opened by anyone other than you, your listed agent accounts or your listed bots (default: Dependabot). Copilot and other bots no longer pass automatically. Such PRs are shown as `EXTERNAL`, explained to you, and land only with `land <ref> --apply --approved-head <full sha>` after you approve that exact commit.
- `status --json` adds the facts needed to explain such a PR: author type, fork, base, head and code commits, file count, a checks summary, review state and open threads.

## [0.14.3] - 2026-11-23

- Codex reviews, adversarial reviews and rescue jobs are now documented as `codex` CLI commands instead of plugin slash commands, and the Sol guard also catches the short `-m gpt-5.6` flag.

## [0.14.2] - 2026-11-20

- Added license texts for the two bundled third-party skills (NVIDIA's rag-blueprint, Apache 2.0; graphify, MIT) and a THIRD_PARTY_NOTICES.md listing them.

## [0.14.1] - 2026-11-20

- Removed three stale `.skill` archives. Skills install through the plugin marketplace.
- Fixed `claude/commands/repo-doctor.md` to match the sanitized copy and added the missing `yt-transcript` command to the installable folder.
- Added a `tests` workflow: the bundled tools' test suites, the secrets-guard cases, and a command-folder drift check.

## [0.14.0] - 2026-11-20

- New conservative starter config: `claude/settings.example.json` (read-only allows, asks before edits) and `claude/mcp.example.json` (GitHub only). The README, setup guide and `/install-claude-config` now default to them and flag the author's own settings as "review before copying".
- Optional Chrome DevTools and ACE Studio MCP servers are documented with pinned versions.
- README tags every skill General, Template or Personal.

## [0.13.1] - 2026-11-18

- The no-fix advisory policy now blocks a dependency that can leak or corrupt data on its own, even when untrusted input never reaches it.

## [0.13.0] - 2026-11-17

- New house rule: how to handle a dependency advisory that has no fixed version, in four tiers by reachability and impact.

## [0.12.1] - 2026-11-17

- Runbook: failed autosaves are retried before Submit or a tick, reopening is never blocked, item ids are never reused, env-var style secrets are refused, the processor runs with a command allowlist instead of unrestricted Bash, and WSL gets a real `runbook` command.
- land-pr: safer local branch cleanup (untracked files always seen, only the validated tip deleted, branch config removed), and CRLF PR bodies keep their release notes.
- yt-transcript keeps a summary you already wrote; the local-review rule names the `/code-review` base range.

## [0.12.0] - 2026-11-17

- New central-runbook tool (`tools/runbook/`) and the house rule that sends every step waiting on you there (`runbook-standards.md`, "Where pending steps go").
- Landing rules 7–8: a conflict or failure is work, never a status; a scheduled routine adopts orphaned PRs. Adversarial Codex reviews run through the `codex` CLI, and the built-in `/code-review` is the local-review fallback.
- `land-pr` removes a merged PR's local worktree and branch; `version-manager` tracks multi-plugin catalogs by `metadata.version` and bumps single plugins with `release --plugin`; `yt-transcript` has a cross-platform launcher.
- CI: zizmor scans the workflows for vulnerable actions, with stricter action-pin checks (#14–#16).

## [0.11.0] - 2026-11-11

- New `land-pr` skill: finishes pull requests by cutting the version bump at merge time, waiting for checks, merging, tagging the merge commit and closing leftover autofix drafts.
- House rules: a PR now carries a `## Release notes` section with a `Release:` line instead of a version number, and every PR ends merged or closed.
- `version-manager`: `release --no-tag`, and bumps keep each file's line endings on Windows.

## [0.10.1] - 2026-11-09

### Added
- **MIT `LICENSE` file.** The README and the plugin manifest already said
  MIT. Now the repository carries the license text too, so GitHub shows the
  license.
- **`SECURITY.md`**, covering how to report a vulnerability privately, and
  **`CONTRIBUTING.md`**, covering how to report bugs and send pull requests.
- **Free security scanning in CI** (`.github/workflows/security.yml`).
  gitleaks scans the commits each pull request or push to `master` introduces, and the
  full history weekly. osv-scanner checks workflow action references for
  known vulnerabilities. Actions are SHA-pinned and scanner binaries are
  checksum-verified. Both are installed outside the PR-controlled checkout,
  and suppression config supplied by a pull request is ignored.
- **Dependabot** for GitHub Actions, the only ecosystem this repository has.
  A pending major-version update cannot block the weekly minor and patch
  group.

## [0.10.0] - 2026-11-02

### Added
- **New command + skill: `/unify-agents-global-git-config`.** Makes git and
  commit rules identical across every repository, copied from one source of
  truth: the global `~/.claude` / `~/.config/agents` config by default, or
  `local`/`project` or a `dir`. It refuses to copy rules out of a source that
  is uncommitted, out of step with its published mirror, or CI-red, because a
  rule copied into twenty repos from an unreproducible state can never be
  traced back. The fan-out runs as a saved Workflow
  (`claude/workflows/unify-agents-global-git-config.js`) in two runs: a
  read-only `scan` (canon extraction → per-repo rule inventory, following
  `@imports` and linked files → per-repo diff → one barrier that merges
  disagreements into the *fewest* questions, one per rule rather than one per
  repo), then an `apply` that works in throwaway worktrees cut from
  `origin/<default>` so local WIP never leaks. Each repo gets a single
  self-contained `<!-- BEGIN unified-git-rules -->` block, and duplicates
  elsewhere in the repo are removed so nothing can drift. Each repo's change
  is committed locally from the exact commit the user approved, checked by an
  independent verifier, and published only if it passes, so nothing reaches
  a remote unverified, not even on the direct-to-main route. Whether a change
  goes straight to `main` or through a PR is decided by each repo's own rules
  and whether its pre-commit gate actually runs there. `quiet` mode applies
  only when no question would be needed. Otherwise it changes nothing and
  writes a report.

### Fixed
- **`/unify-agents-global-git-config` works on a real Windows + WSL machine.**
  Verified there before installing, and four things would not have worked:
  - *The green-source gate always failed in `global` mode.* It treated any
    difference between the live config and the mirror as divergence, but the
    mirror is sanitized on purpose. So every run stopped, and `quiet` mode
    could never apply. Divergence now means a git rule missing or changed
    once placeholders and CR/LF are ignored.
  - *On WSL, `~/.claude` sits inside a home dotfiles repo that tracks none of
    it.* The uncommitted-source check is now scoped to the rule files, and an
    untracked set is skipped rather than offered for commit there.
  - *The PowerShell repo discovery skipped linked worktrees and submodules*,
    whose `.git` is a file (found by the Codex review). Here that was 154 of
    200 repos found.
  - *Apply-step paths.* `worktree add` uses absolute paths, and backups go
    under the common git dir, which a removed worktree does not take with
    it. Workflow labels handle `D:\` paths, and same-minute reruns get a
    suffix instead of colliding. Kept `.ugr-*` worktrees are excluded from
    later scans, and a main checkout and its linked worktrees are scanned
    once, not twice.
- **The source gate checks each rule file where it is actually versioned.**
  Every file is resolved to its owning repo first. The check sees ignored
  files and files hidden by `assume-unchanged`, and compares a symlink by
  its link text, because hashing a clean link reads its target and looks
  modified.
- **Publishing is bound to the approved remote.** The scan records the push
  URL. Every plan must carry it, and publish pushes nothing if `origin` was
  repointed between approval and push.
- **The githooks pip tests no longer lose their own evidence.** The Python
  stubs baked `$PYLOG` in at generation time, so a temp path containing `$`
  logged nowhere and the "Python never ran" check passed vacuously. The suite
  also again watches the hook's fallback message, since an empty call log
  alone cannot tell "nothing ran" from "ran unseen".

## [0.9.2] - 2026-10-31

### Fixed
- **The `pip install` opt-in is per-repository, as the README promised.** The
  hook read it with plain `git config --get hook.snykPipInstall`, which searches
  local, then global, then system — so a single global setting would have run
  package builds in *every* repository on the machine. It now reads `--local`,
  and a new case proves a global setting does not enable it, using
  `GIT_CONFIG_GLOBAL` against a throwaway file so the test never touches a real
  `~/.gitconfig`.
- **Executed scripts are pinned to LF, so a Windows clone can run them.** The
  repository shipped without a `.gitattributes`, and with `core.autocrlf=true`
  every shebang script was checked out CRLF. `#!/bin/sh\r` is a bad
  interpreter: under WSL and Linux the script exits 127 without running a line,
  git aborts with `fatal: cannot exec <hook>`, and the commit does not land. So
  the hooks failed closed — every commit blocked and `install.sh` unable to run
  at all, on the two-runtime setup the README documents. Not a scanning hole; it
  over-blocked. Invisible from the machine that published it, because Git Bash
  tolerates the stray CR and `sh -n` calls the CRLF file syntactically fine.
  Scoped to executed paths, so nothing is renormalized.

### Changed
- **The pip tests no longer perform the build they forbid.** Those cases exist
  to prove that a commit never triggers a package build, because `pip install -r`
  builds source distributions and a build runs arbitrary code as the developer.
  Only `snyk` was stubbed, so on the *failure* path the hook reached a real
  `python -m venv` and a real `pip install` and built packages in order to
  report that packages must not be built. `python` and `python3` are now
  stubbed, `-m venv` fabricates a venv whose interpreter is a second stub so the
  hook still takes its success path, and the install is recorded instead of run.
  Each case asserts the call log is empty — which also retires an assertion that
  checked the output merely *lacked* a failure string, and so would have passed
  had the forbidden install actually succeeded.
- **`SNYK_HOOK_OS_CAP` is pinned in the pip cases.** They share one hook copy
  and one monthly usage counter that each run increments, so a low cap in the
  surrounding shell — or enough accumulated runs — would make a later case reach
  the cap and skip the manifest before the opt-in was ever read, reporting ok
  without having tested its subject.

- **The Python stubs read their log path at runtime, and fail loudly if they
  cannot record.** The stubs were generated through an unquoted heredoc, which
  bakes the log path in at generation time — so a temp directory containing a
  dollar sign would have been re-expanded when the stub ran, sending the append
  nowhere while the stub still exited 0. `no_py` would then have read an empty
  log and reported ok: detection silently lost, which is the very defect class
  these cases exist to close. The heredoc is now quoted, the path is exported
  and resolved at runtime, and a stub that cannot write its log exits 97 and
  says so, with `no_py` refusing to pass on a log it cannot trust.

## [0.9.1] - 2026-10-31

### Security
- **An emptied `pip install` switch no longer falls through to the git setting.**
  `tools/githooks/pre-commit` read the opt-in as
  `${SNYK_HOOK_PIP_INSTALL:-$(git config --get hook.snykPipInstall)}`, and
  `${VAR:-default}` substitutes when the variable is **empty** as well as
  unset. So `SNYK_HOOK_PIP_INSTALL= git commit` in a repo with
  `hook.snykPipInstall=1` fell through to the enabled setting and ran the
  package build — the opposite of what an explicitly emptied switch means, and
  the opposite of the precedence the README documents. `-` instead of `:-`
  falls back only when the variable is unset. The switch exists because
  `pip install -r` *builds* packages and a source distribution's build runs
  arbitrary code as the developer, which is what makes a one-character
  default-substitution slip a security fix rather than a style note. Shipped in
  0.9.0 and found by a second reviewer on another copy of the same hook.

- **The opt-in can no longer be turned on globally.** The hook read it with
  plain `git config --get`, which consults local, then **global**, then system
  config — so one global `hook.snykPipInstall=1` would have run package builds
  in every repository on the machine, against the per-repository opt-in the
  README promises. Now `--local --get`. Covered by `T30b`, which fakes a global
  setting through `GIT_CONFIG_GLOBAL` so the case can prove the scoping without
  touching the developer's real `~/.gitconfig`, and which was verified to fail
  when the scope flag is removed.

### Added
- **Test coverage for the pip opt-in, which 0.9.0 shipped without any.** There
  was no case for the default and none for the switch, which is how the bug
  above reached a published hook unnoticed. `T30` asserts no install by
  default; `T30a` asserts an emptied switch beats an enabled git setting. Both
  were verified in both directions — the suite passes at 39 assertions, and
  `T30a` fails when the `:-` form is restored. A regression test nobody has
  watched fail is not known to test anything.

## [0.9.0] - 2026-10-31

### Security
- **Two identity leaks removed from files this repo was already publishing.**
  The author's private Windows account name appeared 19 times across two
  `Docs/plans/` design docs, always in a home path — and always on lines that
  had already tokenized the Linux side as `/home/user`. That asymmetry is the
  tell: the publish sweep tokenizes one home and not the other, and its pattern
  list carries the author's email and his teammates' handles but neither his
  Windows account name nor their real names. A teammate's real full name was in
  a third doc's `Origin:` line, in a repo whose contact table deliberately
  replaces that row with a placeholder. Both are now placeholders.
- **The config secrets guard had thirteen bypass classes.** Four rounds of
  cross-provider review found them, all present in the config this mirror was
  published from. The ones worth knowing about: an arbitrary `--query` treated
  as proof of redaction when a whole-object projection returns the values
  anyway; a projection accepted on its *shape*, which let
  `app.basicAuthCredentials` through — base64 basic-auth credentials, perfectly
  dotted, no `environment` in the name; the Amplify *list* forms, which carry
  every app's `environmentVariables` and `basicAuthCredentials` and so leak
  strictly more than the `get` forms the guard was named for; a global flag
  before the subcommand or the service (`stripe --live charges create`,
  `aws --region … amplify get-app`); one safe flag vouching for every call in a
  pipeline; `--debug`, which prints the unfiltered response body before the
  projection applies; a glob that selects protected files without naming one; a
  newline not counting as a shell separator; and case-sensitive matching on
  case-insensitive PowerShell command names.
- **Two of those checks were the wrong shape, not merely incomplete**, which is
  why the rounds kept finding more. Both are now default-deny: projections are
  an **allowlist** of named fields rather than a denylist of bad-looking ones,
  and glob selectors are **structural** — any wildcard over the YAML or dotenv
  families blocks, because the protected families are infinite and a probe list
  is not.
- **`claude/tools/test-config-secrets-guard.py`** — 88 cases, one per bypass
  class, with the forbidden strings assembled from fragments so the file does
  not trip the guard that reads it. One case had asserted that the Amplify list
  form was *fine*: a bypass written down as correct behaviour, which is worse
  than no test because it looks like coverage.
- **The secrets guard could be made to fail *open*.** `expand_braces` built the
  full cross-product of a brace pattern before anything checked the first
  alternative, so 25 two-way groups is 33.5 million alternatives — enough to
  exhaust memory or exceed the hook's 10-second timeout. A `PreToolUse` hook
  that times out is treated as **non-blocking**, so the single input shaped to
  break the guard was the one input that switched it off. The fan-out is now
  counted first, bounded and short-circuited, and a pattern past the cap is
  denied rather than expanded: 0.6 ms to deny. "Ambiguity denies" has to cover
  ambiguity about the pattern itself.
- **Rule 4's premise needed two preconditions it did not state.** A direct push
  publishes everything local `main` is holding, not just the commit you made —
  and a repo-local `core.hooksPath` (Husky, lefthook, the `pre-commit`
  framework) takes precedence over the global one, so git never starts the
  global hook and the gate is silently absent exactly where you assumed it was
  present. Rule 4 now requires starting from the remote head, and
  `git config --local core.hooksPath` coming back empty.
### Changed
- **Rule 4 reverses direction.** Code still reaches `main` through a pull
  request, but a commit whose *every* path is non-functional may be committed
  straight to `main` — prose and images under `Docs/`, `Plans/`, `Notes/`,
  `README*`, `CHANGELOG*`, `LICENSE*`, comment-only source edits, and the
  agent-instruction files themselves. A mixed commit is still a PR, and so is
  anything a machine executes, schedules, or serves even when it reads like
  prose. This replaces the blanket "everything reaches `main` through a PR"
  rule v0.8.0 introduced, so the v0.8.0 entry below is history, not policy.
- **Including the rule files in that allowance carries an obligation.** A
  contradiction *between* two instruction files is the one defect class a
  diff-scoped reviewer cannot see, so when a rule changes on `main`, every copy
  of it moves in the same commit. If you cannot find all the copies, it is a
  PR. Grep before you commit.
- **Rule 4 now states its own precondition.** It is safe only because something
  preventive still runs on a direct commit, and this repo ships no pre-commit
  hook and no CI — so a stranger adopting the rule got the PR bypass with no
  gate at all while the prose told them one existed. No hook, no allowance.
- **Branch protection, honestly described.** v0.8.0 said to protect `main` with
  no bypass actors. If you grant one, know what you bought: a bypass is granted
  to a *role*, and GitHub cannot scope one by path, so the same grant also stops
  your security checks from gating any push by that role. They still run and
  fail visibly afterwards — detection, not prevention. Check
  `gh api repos/<owner>/<repo>/rulesets` instead of assuming.
- **Secret scanning fails closed.** A finding blocks with nothing to pass it,
  and a scan you cannot trust — missing binary, errored run — blocks too; only
  *that* case gets a one-commit override. Run `gitleaks` with `--exit-code 3`
  so 0 / 3 / anything-else are unambiguous, and make every switch in the hook
  enable on the exact value `1`, so a `=false` cannot turn one on by
  truthiness. The reasoning is written down now: a local hook is the only
  *preventive* gate, server-side scanning is *detective*, and once a bypass
  exists on the default branch the hook is the only gate left.
- **Remediation has a deadline, and it is today.** A dependency advisory with an
  available fix is remediated in the session that found it — the same branch
  when the PR already touches that manifest, otherwise its own PR, opened and
  merged the same day. This retires the 7-day window v0.8.0 set.
- **Dependency findings and SAST findings are different work.** A dependency
  advisory has a deterministic fix — a version — so it is applied, not debated.
  A code-scanning finding's "fix" is a design decision with a real
  false-positive rate, so it is *triaged* the same day instead: fixed now when
  contained, otherwise a recorded verdict with its reasoning. This release
  takes its own advice — `grep_is_blocked` now carries a docstring explaining
  why an unrestricted content search is a known, accepted gap rather than a
  patch, since closing it would block most of what Grep is for, and a guard
  that blocks ordinary work gets switched off.
- **The PR reviewer is per-repo, not assumed.** Two properties decide which one
  you gate on, and they differ by vendor: whether it re-reviews a push (some
  review on open only, so added commits go unreviewed with the check simply
  *missing*), and whether a passing check means "no findings" (usually not —
  findings arrive as inline comments while the summary stays empty, and a green
  check can also mean the review was rate-limited or skipped). The gate is the
  check reporting **on the head you are merging** *and* the comments read. If
  the ruleset does not require those checks, waiting on them is your rule
  rather than enforcement — which is why it has to be written down.
  `claude/instructions/pr-review-automation.md` is now explicitly scoped to the
  Claude Code GitHub App, since its autofix procedure does not transfer.
- **The merge gate** adds one condition: no dependency advisory with an
  available fix left open against the code the branch ships.

### Fixed
- **The version bump was ordered three different ways** across `AGENTS.md`'s two
  workflow paths, its versioning section, `pr-review-automation.md`, the
  `version-manager` skill and the `feature-team` command. v0.8.0 introduced
  bump-last and fixed one of them, so an agent following the skill the rule
  names as authoritative produced exactly the stale bump the rule exists to
  prevent. All of them now cut it immediately before the merge.
- **`feature-team.md`** — the one command that encodes the end-to-end finishing
  sequence — skipped the pre-PR cross-provider review `AGENTS.md` makes
  unconditional, and hardcoded `npx eslint` / `npx tsc` / Prisma as *the* task
  gate in a config whose own contribution guide asks for stack-neutral agents.
  Its two copies had also diverged in content; they are identical again.
- **`Docs/SETUP_GUIDE.md`** advertised 6 agents (1 ships), 5 instructions (10),
  21 skills (26) and an 8-case test harness (10 cases), and still tabled the
  five agents retired in August 2026 along with their files.
- **`README.md`** called `CLAUDE.md` a ~50-line pointer file; it is ~100. Its
  tree omitted two shipped skills (`getting-started`, `agent-config-sync`), and
  it claimed every case under the guard suite's `BYPASSES` marker was a hole,
  when some are the false positives and negative controls the fixes must not
  break.
- **The operative instruction files a stranger installs** still named a person
  they will never meet (`feature-team`, `agent-config-sync`,
  `github-stacked-prs`, `agent-sync.toml`). Deliberate attribution is
  untouched: the marketplace author, the README credit, the install-guide
  byline, the catalog title, and the `Docs/plans/` design docs, which are
  authored historical artifacts with an author line.
- **The bump-timing rule contradicted itself in six places.** v0.8.0 introduced
  "the bump is the last commit before merge" and never propagated it, so
  `AGENTS.md`'s two workflow paths, its branch-finish pass, its PR-review
  section, the `version-manager` skill's own description, and the
  `feature-team` command all still cut the bump before the push. An agent
  following the skill the rule names as authoritative produced exactly the
  stale bump the rule exists to prevent. The `feature-team` finishing flow is
  now split in two, because collapsing it in one direction cuts the bump before
  review and in the other lands the release commit on the base branch.
- **The installer pointed Windows git at a path Windows cannot read.** Under
  WSL the default destination has no drive-letter spelling, the rewrite
  silently no-opped, and commits from Windows skipped the secret scan while the
  installer printed success. It now sets Windows git only when the path
  converts, and warns otherwise.
- **A blocked Snyk Code finding was forgotten on retry.** The day's stamp was
  written before the block, so re-running the same commit took the skip and
  passed with the finding unfixed. The stamp now records the verdict.
- **Chained repo-local hooks ran under `sh`**, ignoring their shebang, which
  broke the Husky and `pre-commit`-framework hooks that chaining exists to
  preserve.
### Added
- **The config secrets guard covers four categories, not one.** Beyond
  config-file reads it blocks bare environment dumps, cloud calls that return
  secret values, and live-money CLI mutations — each with its own
  human-approved escape hatch appended to the command. It also speaks the Codex
  `exec_command`/argv shapes and Claude Code's PowerShell tool, and
  `process.env.X` no longer false-matches as a dotenv file. The hatches are
  human-only by design, and that matters more than it sounds: the guard matches
  on command text, so documentation *about* a blocked call trips the same wire
  as the call itself.
- **No Qt, except PySide** joins the misc rules — a stack preference that had
  been in the live config since 2026-09-12 and was never ported.
- **`tools/githooks/` — the hooks the rules depend on, instead of a disclaimer.**
  `install.sh`, a `pre-commit` that runs `gitleaks` fail-closed and then
  delta-aware dependency checks, passthrough hooks for every event
  `core.hooksPath` would otherwise silence, a README, and a 37-assertion
  self-test. Rule 4's safety rests on a preventive local gate; publishing the
  rule without the mechanism left anyone adopting it with neither.
  Two findings there are recorded rather than patched, with the reasoning in
  the code: `pip install -r` during a commit is now off by default behind
  `SNYK_HOOK_PIP_INSTALL=1`, because a source distribution's build backend runs
  arbitrary code as you and a temporary venv isolates the packages rather than
  the build; and the decision to test reads the index while the test reads the
  working tree, so partial staging can scan bytes you are not committing.
## [0.8.1] - 2026-10-26

### Removed
- **Simplified Technical English and the output-formatting bullets.** These
  rules were removed from every live copy on 2026-09-25. The 2026-09-26 sync
  dropped the matching `CLAUDE.md` section but missed this one in
  `config/agents/AGENTS.md`, which now matches live: a "Prompt formatting"
  section holding only the XML-tags rule.

### Fixed
- **The changelog reads newest-first again.** `version-manager` inserts each
  release above the first versioned heading, which sat under the older
  date-headed entries, so v0.7.0 and v0.8.0 landed at the bottom of the file.
  The dated entries (2026-02-09 to 2026-08-06) now follow the versioned ones;
  every versioned entry is newer, and no line was edited, only moved.

## [0.8.0] - 2026-10-26

### Changed
- **Security now outranks velocity.** `config/agents/AGENTS.md` opens its security
  section with a precedence rule: when any rule would delay removing a known
  vulnerability, the vulnerability goes first. The minimum-package-age rule is
  rebuilt around it — a reported vulnerability with a fixed version is patched
  immediately, taking the lowest version that clears the advisory, and the 7-day
  floor applies only when nothing is vulnerable.
- **New "Dependency, code, and secret scanning" section.** Free scanners
  (`npm audit`, `osv-scanner`, `pip-audit`, `gitleaks`) run on every commit and
  PR; Dependabot alerts — not the Dependabot PR list — are the source of truth;
  metered Snyk runs only where it adds something. A high or critical finding with
  a fix available gets its own remediation PR within 7 days.
- **Shipping rules.** Everything reaches `main` through a PR (the old
  small-changes-straight-to-main rule is retired); a new "Shipping autonomy"
  section lets green gates authorize the merge; the version bump is the last
  commit before merge, and a version tag another branch holds is moved aside,
  never deleted. `claude/instructions/pr-review-automation.md` now defers to
  that section instead of ending with "do not merge unless asked", so the
  procedure no longer contradicts the policy that points to it.
- **System dependencies** split into machine scope (the user runs it) and user
  scope (the agent may run it when the tool is free and clears the age floor).
- **Version picks follow the longest security-support window**, replacing the
  even/odd heuristic, which generalised a Node-only, pre-Node-27 fact to all
  software. `claude/instructions/environment.md` carries the verified Node and
  Python EOL dates.
- `claude/instructions/package-min-age.md` is rewritten: why the age floor and
  scanners defend against different threats, a provenance check that replaces
  the age check when a security fix overrides the floor, and where the npm floor
  does not reach (`npm ci` ignores it). It also tells you to verify the floor is
  actually configured, and warns that a Node.js installer can silently downgrade
  npm below the version that supports it.

### Fixed
- `agent-config-sync` review fixes that merged with PR #2 after v0.7.0 was cut,
  released here for the first time. `diff` no longer prints environment values
  from `.claude/settings.json`. An apply that would mass-delete one side now
  refuses unless `--allow-deletes`. `--take` with a path that matches nothing is
  an error, not a silent no-op. Orphaned derived copies are reported instead of
  passing as ok, a failed atomic replace cleans up its temp file, and malformed
  scope entries exit with code 20 instead of a traceback.
- The README's size claim for `AGENTS.md` said ~2,500 tokens; it was already
  ~3,500 and is now ~6,000. The figure is corrected.
- Three places still described the rules this release retires, in the live
  config as well as here: the Versioning section required a bump on every PR
  while rule 4 exempts docs-only PRs (the exception is now stated in both);
  `github-stacked-prs` still sent small changes straight to `main`; and step 1
  of `pr-review-automation.md` still bumped first and skipped the Codex review.
- `package-min-age.md` cited `npm pack` as ignoring `min-release-age-exclude`;
  npm 11.19.0 fixed that (npm/cli#9811). The exclude itself arrived in 11.17.0
  (npm/cli#9534), now cited.

## [0.7.0] - 2026-10-25

### Changed
- **Breaking:** `tools/agent-config-sync/` is now one script, `sync.py`. It replaces
  the WSL-authoritative three-layer scanner and merger (about 4,000 lines and 279
  tests). It runs a two-way, three-way sync of agent instruction files between the
  WSL and Windows homes. A change on one side is copied to the other side. A
  change on both sides is a conflict that you resolve with `--take`.
- `config/agent-sync.toml` now uses schema 2. Skills, plugins and agents are out of
  scope: Claude Code syncs skills and plugins itself.
- The `agent-config-sync` skill replaces `agent-config-report` and
  `agent-config-merge`.

### Added
- The per-CLI `AGENTS.md` copies (Codex, Copilot, Gemini) are regenerated from the
  canonical file. A WSL symlink is never written. The script detects WSL symlinks
  seen from Windows (`IO_REPARSE_TAG_LX_SYMLINK`) as links.
- Report-only checks for `settings.json` and the Codex config. The report names
  keys only and never prints values.
- The script runs from PowerShell or WSL with the standard library only. A check
  takes seconds (the old scan took 22 minutes).

## [0.6.3] - 2026-09-26

### Changed
- `config/agent-sync.toml` now sets `wsl_home = "~"` instead of a hardcoded home directory. The tool expands it at load time, so on a fresh machine the manifest works without editing.

### Fixed
- Replaced hardcoded personal home-directory paths in the agent-config-sync docs, design and plan documents, code comments, test fixtures, and the `agent-config-merge` skill. They now use `~` or `/home/user`.

## [0.6.2] - 2026-09-26

### Removed
- The `## Output` section of `claude/CLAUDE.md` ("use AskUserQuestion for non-visual options"). It was dropped from the live config, so the mirror no longer carries it.

## [0.6.1] - 2026-09-26

### Changed
- `AGENTS.md` working procedures: agents keep going on steps that don't need the user's input, put status notes in the same message as the next action, and stop to ask only when blocked or before destructive actions (deleting data, force-pushing, changing anything outside the repo).
- `AGENTS.md` branching rule 1 now names `origin/master` as well as `origin/main` as the base for feature branches.

### Fixed
- Added a `.snyk` exclude for `claude/tools/config-secrets-guard.pi.ts`. Snyk Code read its secret-filename regex as a hardcoded secret, and the resulting false positive blocked every commit.

## [0.6.0] - 2026-09-22

### Added
- `claude/instructions/pr-review-automation.md`: the GitHub App PR review and autofix inspection procedure, referenced from the house rules.
- House rules: site UI verification for every site, an `AI-Model` attribution trailer for commits and PRs, "a local pass is not deployment", and a missing-script lookup rule across Windows and WSL.
- `github-issues.md`: generic opt-out marker and `skip-auto-fix` conventions for automated investigation and review pipelines.
- `environment.md`: checkout-scoped `safe.directory` override for Windows dubious-ownership errors.

### Changed
- Model selection: `gpt-6-astra` at `high` is the standing Codex default, preferred over Terra for every task including reviews, and allowed on the write-capable rescue path on a committed tree. `model-delegation.md` is rewritten and gains the Codex auth-expiry procedure.
- The PR-review rule replaces the mandatory local review gate when the Claude Code GitHub App is installed on the repo.
- The Sol review-only rule moves from the shared `AGENTS.md` to `CLAUDE.md`, because it governs how Claude Code invokes the codex plugin.
- The hookify Codex guard now blocks Sol and the bare `gpt-5.6` alias on the rescue and exec paths instead of requiring a Terra or Luna pin. Its test harness locates the installed plugin directory and covers ten cases.
- agent-config-sync: the manifest excludes Codex worktrees and the claude.ai synced-skills bundle, which removed 1735 spurious drift items and a 30-minute scan. The operator guide and report skill no longer describe a stale-lock case that cannot occur.

## [0.5.1] - 2026-08-23

### Added
- House rules (`config/agents/AGENTS.md`): the Simplified Technical English output rules, the review-BEFORE-push sequence, and a two-runtimes note for WSL + native Windows setups.
- version-manager: `.csproj` support. The tool reads `<Version>` as canonical, keeps `<AssemblyVersion>`/`<FileVersion>` in step, and skips `obj/`/`bin/` during scans.
- feature-team command: Verification tiers per task and a Finishing phase that owns the full build, the final review, and the version bump.

### Changed
- House rules: the multi-task build gate is now precise — scoped lint + project typecheck + task tests per task; the full build runs once, in the branch-finish pass.
- `claude/CLAUDE.md`: `/codex:adversarial-review` is restricted to the user; date commands now cover Windows PowerShell.

## [0.5.0] - 2026-08-23

### Added
- agent-config-sync: a `plugin_removed` classification. The scanner now reports a plugin that WSL removed as its own item class, in the schema, the report, and the merge plan.
- agent-config-sync: PowerShell renderer tests (`test_render_ps1.py`). Windows-side plugin actions render as a reviewable `.ps1` script.
- New repo records synced from the live machine: `claude/commands/` (six slash-command pointers), the `github-stacked-prs` skill, and `agents/skills/rag-blueprint/` (NVIDIA's Apache-2.0 RAG Blueprint skill, upstream copy).

### Changed
- agent-config-sync: the house-rules family (AGENTS.md, CLAUDE.md, instructions, per-CLI mirrors) now keeps its faithful baseline under the gitignored `baseline/` directory. The public tree keeps only sanitized copies, owned by `/publish-claude-config`. This ends the permanent-conflict noise on every scan.
- agent-config-sync: ephemeral tool caches (pytest, Copilot session state, Codex visualizations) and the three-platform `yt-transcript` copies are excluded from scans.
- `claude/settings.json` example refreshed from the live config: current plugin roster after 13 approved removals, the config-secrets-guard hook, canonical key order. The machine-personal `model` key stays out of the public example.
- version-manager: the dirty-repo check ignores untracked files inside submodules.

### Fixed
- agent-config-sync: the Windows `.ps1` script emitted `claude plugin enable` for both directions of an enabled mismatch. The record's desired state now decides the verb, so a plugin the record wants disabled gets `claude plugin disable`.

### Removed
- Five retired agents: `documentation-specialist`, `performance-optimizer`, `research-assistant`, `software-engineer`, `test-generator`. The README trees now match the current roster.

## [0.4.1] - 2026-08-11

- **The config merge tool could not apply most of what it reported.** `merge.py` resolved a *tree* item — anything under `claude/agents/`, `claude/skills/`, `claude/instructions/`, and the other directory-shaped entries — to the directory that holds the file instead of the file itself. The dry run named the directory, so an approval covered a path that would never be written, and the apply then crashed on it. 128 of the 340 items a scan finds here are tree items, so this was most of the tool's real work. Tree items now resolve to the file the item id names, and the plan carries the source path it will read, so the dry run and the apply can no longer disagree.
- **A TOML field merge wrote a JSON document into a `.toml` file.** Approving a field of `~/.codex/config.toml` would have replaced it with JSON — and the corruption was silent, because the next scan compares the two sides in a normalized form and reports them as matching. Python 3.12 has a TOML reader and no TOML writer, so the tool now refuses a TOML field merge and says to edit the file by hand. `Docs/agent-config-sync.md` gained a **Known limitations** section recording that refusal along with the other three things a report can show but the tool will not apply — deletions, a deleted JSON field, and conflicts.
- **A malformed file was listed twice in the drift report.** One unreadable file produced two bullets under a heading that counted it once. Drift items are now the single source of truth, and read failures that belong to no item are listed separately and explicitly not counted.
- **The drift-report skill claimed the merge tool did not exist.** Both `agent-config-report` and the operator guide still said `merge.py` "does not exist yet" and would land in a later change, months after it shipped — so the reporting skill refused to point at an installed tool. The rule that the report skill never applies anything stays; it now hands off to `agent-config-merge` for the reason that rule exists.
- **The report analyzer could not read Claude's actual output.** `extract_json` did not handle the real `claude -p --output-format json` envelope, so every model-backed report fell back to the deterministic renderer. Also sanitized two real identifiers that had been captured in the test fixture recording that envelope.
- Added a Discord announcement draft for the `getting-started` skill, written back on 2026-08-06 and left untracked since.

## [0.4.0] - 2026-08-11

- **New: WSL-authoritative agent config sync.** A report-first pipeline that
  keeps agent configuration aligned across WSL, this repository, and a Windows
  desktop without ever applying a change unattended. A deterministic scanner
  (`tools/agent-config-sync/scan.py`) reads only what `config/agent-sync.toml`
  declares, normalizes away cosmetic differences (line endings, JSON key order,
  `/home/user` vs `C:\Users\...`), and emits a drift document that carries no
  secret values — denied keys are represented by a pointer, a reason code, a
  type, and a hash. When there is no drift, no model runs at all. When there is,
  a bounded `claude -p` call supplies judgment only, and a deterministic renderer
  writes the Markdown report, so a malformed model response can never replace the
  last good one. Applying is a separate approved step: `merge.py` acts only on
  item ids you name, rejects a report whose files moved since the scan, backs up
  every target, and restores. Plugin code is never copied between environments —
  a newer native build is preserved unless you pin it, and plugin commands are
  printed for you to run rather than executed. Two skills drive it:
  `agent-config-report` and `agent-config-merge`. Operator guide:
  `Docs/agent-config-sync.md`.

---

*Entries below predate versioning (v0.4.0 was the first tagged release) and
are headed by date rather than version.*

## 2026-08-06

- **New skill: `getting-started`.** Added the `getting-started` concierge — the marketplace's new headline skill. It interviews newcomers one question at a time (goals, subscriptions, surface), adapts (efficiency mode on trial plans, companion-tool pointers for other AI subscriptions, PyCharm CE advice scaled to whether an IDE exists), checks configuration with consent, recommends from a curated catalog of Leland's open source, and generates a personalized HTML action plan with copy-to-clipboard commands. Wired into `.claude-plugin/marketplace.json` (`claude-config-skills` now at 0.3.0, nine skills) and the README.

## 2026-08-05

- **New skill: `astrocade-game-creation`.** Design, prompt-plan, playtest, and ship casual games on [Astrocade](https://www.astrocade.com), the wish-based AI game-creation platform. Ships a staged wish-prompt pattern library (`references/wish-patterns.md`), the Astro Academy method — including the silent-observation playtest protocol with its binary build/abandon decision rule (`references/academy-method.md`) — and a one-page game-design-doc template (`assets/gdd-template.md`). Pure markdown with relative paths, so it's also packaged into the `claude-config-skills` marketplace plugin (now at 0.2.0, eight skills).

## 2026-08-02

- **This repo is now a plugin marketplace too.** Added `.claude-plugin/marketplace.json`, so `/plugin marketplace add lelandg/.claude_code` works directly — no clone needed. One plugin, `claude-config-skills`, exposes the seven general-purpose skills that run self-contained (claude-md-optimizer, unify-agents-md, project-documenter, technical-documenter, feature-documenter, raginclude-generator, model-registry). `graphify` is deliberately not packaged — it is third-party work by Safi Shamsi ([Graphify-Labs/graphify](https://github.com/Graphify-Labs/graphify), MIT/Apache-2.0) that ships its own installer; install it from upstream. The four skills that ship bundled tools (`version-manager`, `repo-doctor`, `update-code-map`, `yt-transcript`) reference `~/.claude/skills/...` paths that only exist after a full config install, so they're published separately — with plugin-relative paths — on the [Chameleon Labs marketplace](https://github.com/Chameleon-Labs-LLC/plugins) as `repo-hygiene`, `docs-toolkit`, and `yt-transcript`. The README's Installation section explains both routes. Cloning and `/install-claude-config` remain the way to get the *full* config (agents, commands, CLAUDE.md, instructions, settings).

## 2026-07-31

- **New skill: `repo-doctor`.** A read-only checkup for everything an AI agent actually reads in a repo. It measures rather than guesses: instruction-file topology (is `AGENTS.md` canonical, do `CLAUDE.md`/`GEMINI.md` `@import` it), the token cost you pay on every single request, how old the CodeMap is *and* whether its line numbers still resolve to the symbols they name, pointers that no longer exist, and a changelog that disagrees with the version in the code. It fixes nothing itself — it reports, then hands off to `unify-agents-md` → `claude-md-optimizer` → `update-code-map` → `version-manager`, always in that order. The order is the point: rightsizing a `CLAUDE.md` that is about to be replaced by a one-line `@import` pointer throws the work away, so topology gets settled first. A repo carrying only a `CLAUDE.md` is called out loudly, because Codex, Copilot, and the other CLIs read `AGENTS.md` and are getting no repo rules at all.

## 2026-07-29

- **`claude-md-optimizer` rewritten around Anthropic's Claude 5 context-engineering guidance.** The skill now teaches six shifts — rules→judgment, examples→interface design, upfront→progressive disclosure, repetition→single source, memory dump→auto-memory, specs→rich references — and runs classification-first: every instruction is sorted into keep-verbatim (security and data-loss rules), compress-to-judgment, move-to-a-skill-or-reference, or delete-as-duplicate, and you see that table before anything is edited. Also gained `/doctor` reconciliation, layer-model placement guidance, keep/cut audit tables, and the token math that justifies the cuts.

## 2026-07-24

- **Documentation refresh + this changelog.** Brought `Docs/SETUP_GUIDE.md` up to date with everything added since February (the AGENTS.md house-rules split, all 21 skills, the secrets-guard hook, the hookify Codex guard, current plugins and MCP servers). Fixed the HTML install guide's stale bits — personal info now goes in `~/.config/agents/AGENTS.md`, and the manual-copy commands now install that file too. Refreshed the plugins-and-skills inventory in `Notes/`. Added this file.
- **Cross-provider model delegation arrived.** The shared house rules (`config/agents/AGENTS.md`) gained a full section on pairing Claude with OpenAI's Codex: per-model routing scores, a reasoning-effort ladder, and a hard safety rule that the `gpt-5.6-sol` model is review-only. The full guide lives in `claude/instructions/model-delegation.md` (new).
- **A guard rule enforces that safety rule mechanically.** New `claude/hookify-rules/` directory with a hookify rule that blocks any Codex rescue/exec run that doesn't explicitly pin an allowed model, plus a test script covering all eight allow/deny cases.
- **Four new skills:** `discord-post` (draft community announcements), `html-doc` (standalone HTML reports and explainers), `imageai-cli` (drive the ImageAI command-line tool for images, video, and layouts), and `model-registry` (keep LLM model IDs current from a published registry).

## 2026-07-14

- **New secrets guard for the conversation transcript.** `claude/tools/config-secrets-guard.py` is a hook that stops any shell command or file read that would print a secret-bearing config file (`.env`, `config*.yaml`) into the chat, where it could be logged or shared. A companion `safe-config-reader.py` shows a config file's structure with all values masked, so debugging is still possible without exposing secrets. `settings.json` wires the guard in.
- **The same guard now covers other AI CLIs.** It speaks the Codex hook protocol, has an `--agy` mode for the Antigravity CLI, and ships a TypeScript port (`config-secrets-guard.pi.ts`) for Pi. The sync skill distributes all of it.
- **update-code-map rewritten around a real symbol extractor.** Line numbers in generated CodeMaps now come from a deterministic Python script (`references/extract_symbols.py`) instead of being estimated by the model — so they're actually correct.
- **New instruction file:** `file-dispositions.md`, a template for recording standing decisions about stray working-tree files so the same question never gets asked twice.

## 2026-07-10

- **The big house-rules split.** The global instructions were reorganized so that one shared file — `config/agents/AGENTS.md` — holds the tool-agnostic rules (security, git hygiene, work procedures, conventions) for *every* AI coding CLI, and `claude/CLAUDE.md` shrank to a thin file that imports it and adds only Claude-Code-specific extras. The installer places both files.
- **Status line rewritten.** Now shows worktree badges, rate-limit badges (5-hour and 7-day, for Claude.ai subscribers), a PR badge color-coded by review state, and the session name.
- **Two new repo commands:** `/feature-team` (run a multi-task plan with an implement→review loop across a ladder of models) and `/rename-code` (safe cross-codebase symbol rename with verification).
- **New skill:** `update-hermes`, a backup-first updater for a Hermes Agent install — it backs up local source customizations that the built-in updater would silently skip.
- **Plugin list refreshed** (19 plugins added to the mirror) and the project-documenter skill gained a disclosure/leak-check phase.

## 2026-06-19 – 2026-06-21

- **New skill and command: `unify-agents-md`.** Restructures any project's (or the whole machine's) AI-agent instruction files so `AGENTS.md` is the single canonical guide that Claude Code, Codex, Copilot, Gemini, and Pi all follow, with `CLAUDE.md`/`GEMINI.md` reduced to thin pointers.
- **The sync skill learned to sync the shared house rules too**, treating `GEMINI.md` as a first-class per-CLI instruction file, and was sanitized for public consumption.

## 2026-06-18

- **New skill: `disk-doctor`** — disk cleanup and install hygiene, built test-first over ~20 commits. It scans home/dev/cache locations, proposes a plan, and only ever deletes through an audited "safe-trash" helper: every removal is manifest-logged first, protected system paths are hard-denied, and a one-command undo restores any run. Ships rule packs for Linux, macOS, and Windows, with design docs and the implementation plan in `Docs/plans/`.

## 2026-06-12

- **Beginner-friendly HTML install guide** (`Docs/install-guide.html`) — a visual walkthrough with a copy button on every command, linked from the README.
- Design spec added for a plan-aware installer (Pro/Max profiles).

## 2026-06-10

- **Status line gained live messaging indicators** showing when a Discord or Telegram session is paired.
- Config refreshed from the live machine (sanitized), and a project-local skill was excluded from the repo since it lives in its own project.

## 2026-04-22

- **Seven new skills** pulled in from the live config: `graphify`, `project-documenter`, `technical-documenter`, `raginclude-generator`, `doc-all-projects`, `yt-transcript`, and `cl-project-init` (a sanitized company-specific example).
- **README gained the Platform section** — the config targets Linux/WSL, with a ready-to-paste prompt for converting it to native Windows — and the `cl-*` prefix was documented as marking sanitized company-specific templates.
- Settings, MCP servers (chrome-devtools added), and the status line script all refreshed. All company names, credentials, and personal paths stripped or replaced with placeholders.

## 2026-02-09 – 2026-03-01

- **Initial public release**: a sanitized mirror of a real `~/.claude/` setup — six custom agents, the first skills, output styles, instructions, settings, and the CodeMap spec.
- Added the `install-claude-config` skill (diff-and-ask installer), the `sync-claude-config` skill (sanitizing reverse sync), and `Docs/SETUP_GUIDE.md`.
- Everything was reorganized under a `claude/` subdirectory so the repo maps cleanly onto `~/.claude/`, clone URLs were fixed, unused MCP entries removed, and the README expanded with detailed installation options.
