# PR review through the repo's automated reviewers

Referenced from `~/.config/agents/AGENTS.md` → "PR review through the repo's
configured automated reviewer". Standing rule since 2026-09-13; review
council 2026-11-25.

## When it applies

The user asks to commit, push, or open a PR on one of their repos, and the
repo has at least one automated reviewer (named in its own `AGENTS.md`; it is
not necessarily a Claude Code GitHub App). The review council runs before the
push on every repo either way, except on dependency-only PRs
(`~/.claude/instructions/model-delegation.md`, "Review council"). On a repo with no automated reviewer, the council review
of the committed diff stands in for the wait; the last section of this file
says how, and what to do when no council member can run.

- **A reviewer other than the Claude Code GitHub App:** the autofix steps
  below are specific to that App and do not transfer. Establish the two
  things the last section of this file calls out before you gate on it —
  whether it re-reviews a push, and whether a passing check means "no
  findings" — and record the answers in that repo's own `AGENTS.md`.

## Procedure

1. Complete local checks, commit the feature, run the review council
   against the committed branch
   (`~/.claude/instructions/model-delegation.md`, "Review council"), push,
   and open the PR **as a draft** (`gh pr create --draft`) with a
   `## Release notes` section in its body. Mark it ready (`gh pr ready`) once
   the council's findings are reconciled and the checks are green; where the
   repo has CodeRabbit, check its allowance first ("CodeRabbit's review
   allowance" below). A council
   member that cannot run is never a gate: name it and the reason in the PR
   body and go on. Do not cut a version bump: the lander cuts it at merge time
   (`~/.claude/instructions/landing-and-versioning.md`). The
   request authorizes the automation to review the PR; no further confirmation is needed before opening it.
2. After marking the PR ready, wait for each automated reviewer the repo names. A
   review normally arrives in 2-5 minutes. An **advisory** reviewer (below)
   that has posted nothing after 10 minutes is not waited for: say in the PR
   body that it did not review this PR and go on. A check run of its that is
   still pending does hold the lander: wait for it to finish, or re-run it. A reviewer that re-reviews
   pushes and has not reviewed is reported as pending (step 8). Autofix is conditional and can create a separate
   draft PR without adding a comment or changing the original PR head.
3. To find review and autofix results, inspect all of these locations:
   - PR issue comments, submitted reviews, and inline review comments.
   - The paginated PR timeline, especially `cross-referenced` events. Follow
     `source.issue.pull_request.html_url` when the referenced item is a PR.
   - Labels, check runs, commit statuses, and changes to the original PR head.
   - Related PRs in all states, including drafts and closed PRs. Look for the
     original PR URL or number in titles and bodies and branches such as
     `autofix/pr-<number>`. Do not rely only on a branch naming convention.
4. Use the GitHub API timeline endpoint
   `repos/{owner}/{repo}/issues/{number}/timeline` with pagination when the
   normal PR view does not expose linked PRs. If needed, list repository PRs
   with `--state all` and follow pagination. Do not conclude that autofix did
   not run from missing comments or an unchanged original head. Automation may
   post using the user's account; do not filter only for bot authors.
5. A review's autofix-candidate metadata establishes eligibility, not that a
   run started. When eligible, check for a run or linked fix PR before making
   overlapping manual edits. Wait for active autofix work to finish. Inspect a
   linked PR's base, head, commits, diff, draft/merge state, and checks. It may
   include the original feature commits and target main, so distinguish the
   additional fix from the full PR diff. Preserve authorized automation commits.
   A linked draft PR does not mean the fix is applied to the original PR or
   merged.
6. Address PRs in order, starting with the original feature PR and its review.
   Do not wait for an autofix PR to merge. If the original PR remains open,
   incorporate inspected, validated fixes into its existing branch and update
   it. Reuse ready autofix commits when appropriate; do not stall on draft PR
   status.
7. When authorized to address review feedback, comment on the original PR with
   what changed, validation results, unresolved findings, and concrete next
   steps. If work remains pending, post next steps instead of leaving the PR
   silent. Resolve each review thread once it is fixed or answered: an
   unresolved thread is what the lander reads as an open finding. After
   updating the original PR, close any superseded autofix PR with a comment
   saying why; the lander closes `autofix/pr-<number>` drafts itself when
   their source PR merges.
8. Verify fixes before reporting completion. For ineligible findings or failed
   autofix, address verified findings directly. Do not assume every review
   triggers autofix. Push tested manual corrections within the authorized scope
   and wait for the updated review from each reviewer that re-reviews pushes
   (an advisory one owes none on a later head). Report missing review or unresolved
   automation status as pending. Commit/push/PR per "Shipping autonomy" in
   `~/.config/agents/AGENTS.md`, then land the PR with
   `python3 ~/.claude/skills/land-pr/pr_tool.py land <owner/repo#N> --apply`.
   Exit `3` means checks are still running: run the same command again.

## CodeRabbit's review allowance

Every PR is reviewed. Not every PR is reviewed by CodeRabbit, and none is
merged on a CodeRabbit review that did not run. (Added 2026-12-06, after a
PR opened into an empty allowance and seven PRs in one week merged with a
head CodeRabbit had not reviewed.)

**The limit.** CodeRabbit counts review attempts per developer identity, per
account, over rolling windows; seats do not add capacity, and every agent
session opens PRs as the same identity. On the Advanced plan the hourly
allowance follows the attempts of the past 7 days: under 50 it is 10 an hour,
50-59 is 8, 60-69 is 4, 70-79 is 2, and from 80 it is 1 an hour (other plans
have their own bands). An attempt is: a PR opened ready, a draft marked
ready, each push to a PR that is not a draft, each `@coderabbitai review` or
`full review` comment, and each "Update branch". Not attempts: a draft and
pushes to it, a PR excluded by label, author or `@coderabbitai ignore`, a
push that was itself rate limited, and `@coderabbitai rate limit`. Source:
`docs.coderabbit.ai/management/rate-limits` (read 2026-12-06; the bands are
the vendor's and can change). Over the allowance a review is paused, or
billed per reviewed file while the account's monthly usage cap has room. The
cap is the account owner's to set; never raise it.

**While usage credits remain, do not wait** (2026-12-07). When the owner
raises the cap they record the time in `~/.claude/land-pr.json` under
`coderabbit_credits_since`, per account; only the owner sets or changes that key. From
that time the allowance check exits `0` over the allowance too and prints
`BILLED per reviewed file`: make the attempt, the review runs at once and is
charged to the cap. CodeRabbit states the money left nowhere an agent can
read, so the check goes by refusals: the first limit note newer than that
time means the cap is spent. A check that reads the note records the
refusal in `~/.claude/land-pr-state.json`, so run the check once after a
refused review while its note is still there. From then on credits are
off and the steps below apply as written (exit `3` while the allowance is
used, exit `0` when an included review is free) until the owner raises the
cap again and records a newer time. That time must not be in the future.
Never edit the state file to turn credits back on. A billed review is still
an attempt: the budget of three a PR, the two-round cap and the skip list
all hold, and they are what keeps the cap from running out.

**The budget: three attempts a PR, and fewer than 50 a week per account.**
The steps below apply to a PR CodeRabbit reviews. One that skips it on
purpose ("Which PRs skip CodeRabbit") spends no attempts: no allowance check,
and its `Review skipped` title is the expected result, not something to
retry.

1. **Draft first.** Open every PR as a draft. Run the council, fix, and get
   the checks green while it is a draft: none of that costs a review.
2. **Check before each attempt.** Before `gh pr ready`, and before any push
   to a PR that is not a draft, run
   `python3 ~/.claude/skills/land-pr/pr_tool.py coderabbit --repo OWNER/NAME`.
   Exit `3` means the account is limited and no usage credits pay for the
   review: wait (`--wait 60`), do not spend the attempt. Exit `0` with
   `BILLED` in the line means go ahead on credits.
3. **Mark ready once.** That is the first attempt. Wait 5 minutes, then read
   the `CodeRabbit` check's title on the PR's head. `Finished` is a review.
   `Review skipped` on a PR just marked ready, and not skipped on purpose,
   means the ready event was not picked up: run the allowance check again
   (another session may have taken the slot while you waited), then comment
   `@coderabbitai full review` once.
4. **One push with every fix.** Collect CodeRabbit's findings, fix them all,
   and push once: the second attempt. Convert the PR back to a draft
   (`gh pr ready --undo`) if the fixes will take more than one push.
   The lander's version-bump push at merge time is the third attempt. It
   needs no check first: a rate-limited push costs nothing, and the lander
   carries the review of the commit before its own bump over to the head.
5. **Rate limited is a wait, never a waiver.** A head whose `CodeRabbit`
   check says `Review rate limited` is owed its review: the lander holds it
   (`WAITING`, then `FAILING`) and `--accept-missing-review` does not cover
   it. When the `coderabbit` check exits `0`, comment `@coderabbitai review`
   on the PR once. CodeRabbit does not come back to a limited PR on its own.

**Which PRs skip CodeRabbit.** The council still reviews each of them except
dependency-only PRs (`model-delegation.md`, "Review council"), and
the PR body says `CodeRabbit: skipped (<reason>)`. Decide when the PR opens:

- Docs-only and trivial PRs, unless the PR changes a rule other files repeat.
- A fleet rollout (the same change opened in many repos): CodeRabbit reviews
  the first repo's PR, and the rest skip it.
- Dependabot and Renovate PRs (already excluded by author where the repo's
  `.coderabbit.yaml` lists them under `ignore_usernames`).

How to skip: where the repo's `.coderabbit.yaml` lists `"!no-ai-review"`
under `reviews.auto_review.labels`, create the PR with
`--label no-ai-review` (the label must be on the PR when it opens). In any
other repo put `@coderabbitai ignore` on a line of its own in the PR body.
A skipped PR lands on the lander's 15-minute no-reviewer grace. Never skip
CodeRabbit on a PR that touches auth, billing or a data migration.

**When the queue is longer than the allowance.** Source changes go first,
oldest first. Do not open a new PR ready, and do not mark a draft ready,
while another PR of the same account is waiting for its review. If PRs would
wait more than a few hours, tell the user: the choices (raise the usage cap,
skip more, slow down) are theirs.

## Review rounds are capped at two

Review has diminishing returns, and each round costs a metered review and
ten minutes or more. One PR went through seven council rounds in two and a
half hours; another took five CodeRabbit rounds, where the last three found
one or two small things each. Two rounds, then stop:

- **Council: one run before the PR opens, and at most one re-run.** Fix the
  findings and go on. The re-run happens before merging under the test in
  `AGENTS.md`: the commits since the first run hold something beyond review
  fixes and the version bump. A review fix is a change that does what a
  finding asked for, however it does it; it needs no re-run. Behaviour no
  finding asked for is new work, even inside a commit labelled a fix, and
  it is what the re-run is for.
  If commits after the re-run would call for a third run, stop: the PR is
  still growing. Ask the owner, or move the new work to its own PR. This is how
  the "re-run it once before merging" sentence in `AGENTS.md` is applied:
  once.
- **CodeRabbit: the review when the PR is marked ready, and the review of
  the one push that fixes its findings.** That is rounds one and two.
- **After round two, fix only what is major**: a security hole, lost or
  corrupted data, a wrong result a user would see, a crash, a hang or
  another availability failure, a broken build or test, a change that
  breaks a written rule (an error that is not logged, for example), or two
  rule files that contradict each other.
- **A major finding is always fixed, whenever it arrives.** Put the major
  fixes from one review into one push, and read that push's review for
  major findings only. If it raises another major finding, fix that too, the
  same way; there is no limit on major fixes. What the cap ends is fixing
  the rest.
- **Everything else from round two onwards is answered, not fixed.** Reply
  in the thread with the reason, open a GitHub issue when the finding is
  real and worth doing later (link it in the reply), and resolve the thread.
  A nit, a style preference, or a hypothetical gets a one-line reply and no
  issue.
- **Not capped:** a PR that touches auth, billing or a data migration is
  reviewed until a round comes back clean.
- **A paused review is still owed.** After several reviewed pushes
  CodeRabbit pauses itself, and the next head shows a check titled
  `Review paused`. The lander holds that head like a rate-limited one.
  Check the allowance (`pr_tool.py coderabbit --repo OWNER/NAME`), then
  comment `@coderabbitai review` once: it reviews that head (seen working
  2026-12-06). If the check still says `Review paused` five minutes later,
  the head was already recorded: comment `@coderabbitai full review` once. `@coderabbitai resume` instead turns automatic reviews back
  on for later pushes, which a PR past round two does not need.

Say in the PR body what was deferred: `Deferred after round two: #<issue>, ...`.

## Notes

- The council review, and any additional local review, runs before push; it
  does not replace waiting for the automated PR review.
- CodeRabbit retries are commands, not new commits: `@coderabbitai full
  review` for a failed, cancelled or missing review on a head,
  `@coderabbitai review` for a paused one ("Review rounds are capped at
  two" above). A plain `@coderabbitai review` is incremental and does
  nothing on a head it has already recorded.
- To watch a PR without triggering autofix, put `skip-auto-fix` on its own
  line in the PR body (`~/.claude/instructions/github-issues.md`).

## From AGENTS.md: PR review through the repo's configured automated reviewer

Moved from `~/.config/agents/AGENTS.md` on 2026-11-24 so that file stays under agy's rule-file cut (22,035 bytes, measured 2026-11-25); reworded for the review council on 2026-11-25. AGENTS.md keeps the rule in brief and points here; this text is the full version and is equally binding.

When the user asks to commit, push, or open a PR (or gives a shipping
go-ahead), run the local checks, commit, run the review council (see
"Shipping autonomy" in `~/.config/agents/AGENTS.md`; runner and commands in
`~/.claude/instructions/model-delegation.md`, "Review council"), push, and
open the PR as a draft with its `## Release notes` section (marked ready once
the checks are green; "CodeRabbit's review allowance" above); the version bump is cut when
the PR lands, not before. That request authorizes whatever automated reviewer
the repo has configured to review the PR. After opening, wait for that review
(2-5 minutes) and inspect its results and any autofix PR by the procedure
above. The council review runs before push; it does not replace the wait for
the automated review. On a repo with no automated reviewer configured, the
council review of the committed diff stands in for it. A repo's own pre-PR
reviewer (a script the repo ships) runs beside the council, not instead of
it.

A council member that cannot run is never a gate: name it and the reason in
the PR body and go on. Only when no member can run at all, review the PR's
full range, `git diff <remote>/<base>...HEAD`, with the running CLI's own
reviewer (Claude Code: `/code-review <remote>/<base>...HEAD`; other CLIs:
write the diff to a file and review it), with `<base>` the PR's actual base
branch (`main`, `master`, ...) and `<remote>` the remote that hosts it
(`origin`, or `upstream` in a fork workflow; fetch it first). Never a bare
`/code-review`: it reviews only the commits ahead of the branch's upstream
plus uncommitted edits, so once the branch is pushed it skips the PR's
earlier commits.

Sequence: implement → tests green → commit → review council → reconcile/fix →
commit the fixes (one council re-run at most; "Review rounds are capped at
two" above) → push → draft PR → checks green → mark ready → the repo's
automated reviewers → one push of fixes → land.

**Which automated reviewer that is varies by repo, so read the repo's own
`AGENTS.md` rather than assuming.** A repo's `AGENTS.md` adds reviewers to
the council; it never replaces or closes it. It is not necessarily a Claude
Code GitHub App. Two properties decide which one you actually gate on,
and they differ by vendor:

- **Does it re-review a push?** Some reviewers review on PR *open* only, so
  after you add commits their check goes missing and a fresh review has to be
  triggered by hand — otherwise the commits you actually merge are unreviewed.
  Others re-review every push, but only while the settings that control that
  are right: watch for one that pauses automatic review after N reviewed
  commits, because it goes quiet *later*, on a long PR, with a green check.
  A reviewer that reviews only once when the PR opens is **advisory**: list
  it in the lander's `advisory_bots` / `advisory_checks`, so it is never
  waited for on a later head, while its findings still block as unresolved
  threads. Setting either list replaces the lander's defaults (`greptile-apps`,
  `greptile*`), so keep those entries and add yours. A reviewer that
  re-reviews pushes but is out of plan credits is advisory **only until its
  credits return**: add it with a dated note saying when they renew, and take
  it out again on that date, or it stops gating every later PR. The lists
  are machine-wide (one config file covers every repo you land from that
  machine), so add a reviewer only if it is advisory in **all** of them. One
  that reviews only on open in one repo but re-reviews pushes in another
  stays off the lists: wait for it by hand where it owes a review. In a repo
where it reviews only on open, the lander still waits for it on every later
head: land there with `land <ref> --apply --accept-missing-review` and say
in the PR body that it reviews only on open. The flag covers every missing
review on the PR, not one reviewer, so first confirm that every other
owed reviewer (not an advisory one) has reviewed the head. Use it only on
your own PR, where nobody else pushes: the waiver covers whatever head
`land` fetches, not only the one you checked. A bot can rebase its own
PR at any time, so on a bot's PR check the head and run `land` at once.
- **Does its check passing mean "no findings"?** Usually not — it means the
  review ran. Findings arrive as inline comments while the summary body stays
  empty, so the check is green and the conversation tab looks clear with a
  real finding sitting in a thread. A passing check can also mean the review
  was rate-limited or skipped rather than performed, so read the check run's
  output title, not just its conclusion.

The gate is therefore the check reporting **on the head you are merging** (for
a reviewer that re-reviews pushes; an advisory one is exempt) *and* the inline
comments read — never the check alone. Know, too, whether these
reviewers are required status checks at all: if the ruleset does not require
them, waiting on them is your rule rather than enforcement, which is exactly
why it has to be written down.
