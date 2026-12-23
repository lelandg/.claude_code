---
name: land-pr
description: Use when a pull request needs finishing or the open-PR list needs clearing — before reporting work done in any repo you opened a PR in, when the user says "land it", "merge when green", "finish the PRs", "why are these PRs still open", "clear the PR backlog", or on /land-pr [status|land <ref>|sweep]. Classifies every open PR, lands the ready ones (version bump, checks, merge, tag) and closes superseded autofix drafts. Enforces the Landing and Versioning rules in AGENTS.md.
---

# Land PR

Every pull request ends merged or closed. This tool does the last mile
mechanically, so finishing a PR costs one command and any session can do it
for any PR.

- **Tool:** `~/.claude/skills/land-pr/pr_tool.py` (stdlib + `gh` + `git`)
- **Bumps:** delegated to `~/.claude/skills/version-manager/version_tool.py`
- **Rules it implements:** "Landing" and "Versioning & changelog" in
  `~/.config/agents/AGENTS.md`
- `status`, `land` and `sweep` are read-only until `--apply`. The one other
  write is `threads --resolve`, which resolves the threads it is given.
- On Windows use `python` and a Windows path.

## Verbs

```bash
T=~/.claude/skills/land-pr/pr_tool.py
python3 $T status                         # every open PR, classified
python3 $T status --repo OWNER/NAME       # one repo (use before reporting done)
python3 $T land OWNER/NAME#N              # dry run: release level, merge style
python3 $T land OWNER/NAME#N --apply      # bump, wait, merge, tag, clean up
python3 $T sweep                          # dry run of the whole backlog
python3 $T sweep --apply                  # close superseded, land all READY
python3 $T threads OWNER/NAME#N           # unresolved review threads, with ids
python3 $T threads OWNER/NAME#N --resolve ID [ID ...]
python3 $T coderabbit --repo OWNER/NAME   # is a CodeRabbit review free now?
python3 $T coderabbit --owner LOGIN --wait 60   # sleep until it is (max 60 min)
```

Exit codes: `0` done or nothing to do, `1` refused or failed, `3` waiting on
checks or on CodeRabbit's review limit, `10` work pending (`status`, `sweep`
dry run).

## CodeRabbit's review limit: draft first, check before each attempt

CodeRabbit allows each developer a number of reviews **per hour, per
account** (the organization or user that owns the repo, across all its
repos). The number shrinks with the past 7 days of review attempts (Advanced
plan: 10 an hour under 50 attempts, 1 an hour from 80), and adding seats does
not raise it. An attempt is: a PR opened ready, a draft marked ready, **every
push to a PR that is not a draft**, and each `@coderabbitai review` or `full
review` comment. Over the limit, reviews pause, or bill per file while a
usage cap has room. The rule and its reasons:
`~/.claude/instructions/pr-review-automation.md`, "CodeRabbit's review
allowance".

- **Open every PR as a draft** (`gh pr create --draft`). A draft, and every
  push to it, costs nothing. Mark it ready (`gh pr ready`) once the council
  is reconciled and the checks are green.
- Run `coderabbit --repo OWNER/NAME` **before `gh pr ready` and before every
  push to a PR that is not a draft**. Exit `3`: wait (`--wait MIN`), or keep
  the fixes local and push them together later. It prints the minutes left
  and the PR that set the limit.
- **No wait while usage credits pay.** When the owner has raised the usage
  spending cap, the config key `coderabbit_credits_since` in
  `~/.claude/land-pr.json` maps that account to the time (ISO 8601 with a
  zone): `{"coderabbit_credits_since": {"my-org": "2026-12-07T12:34:00Z"}}`.
  From then on the check exits `0` over that account's allowance too and
  prints `BILLED per reviewed file`: go ahead, the review runs now and is
  charged to the cap. The time must not be in the future. The first review
  CodeRabbit refuses after that time (its limit note) ends this by itself:
  a check that reads the note records it in `~/.claude/land-pr-state.json`,
  and from then on the check is what it was without the key (exit `3` while
  the allowance is used, exit `0` when an included review is free) until
  the owner raises the cap and puts a newer time in the key. So after a
  refused review, run the check once while its note is still there. Only
  the owner sets or changes that key; never edit the state file to turn
  credits back on.
- Aim for three attempts a PR: marking it ready, one push with every fix,
  and the lander's own version-bump push. The bump needs no check: if it is
  rate limited it costs nothing, and the review of the commit before it
  still covers the head.
- A PR that skips CodeRabbit on purpose spends no attempts and needs no
  check.
- Several sessions share one account's allowance. When a slot opens, decide
  which PR takes it and tell the other sessions.
- What the check reads: CodeRabbit's own comments on the pull requests the
  signed-in account opened in that account in the last 24 hours, **in any
  state** (the allowance is per developer). A limit note ("Next
  included review available in N minutes") counts until its time passes,
  also on a PR since merged. With the allowance the latest note states, it
  also counts the reviews run in the last 60 minutes, and reports the
  account limited once they fill it (marked `estimated`). With no limit note
  in 24 hours the allowance is unknown and nothing is estimated: `review
  available` then means "nothing says otherwise".
- **A head CodeRabbit was rate limited on is owed its review**, and so is
  one whose check says `Review paused` (CodeRabbit pauses itself after
  several reviewed pushes). `status` and `land` report it WAITING, then
  `FAILING`, and `--accept-missing-review` does not cover it. When `coderabbit` exits `0`, comment `@coderabbitai
  review` on the PR once. To skip CodeRabbit on purpose, say so when the PR
  opens (the instructions file above, "Which PRs skip CodeRabbit"), never by
  waiving a limit afterwards.

**Exit 3 means run the same command again.** `land` reads its state from the
PR: a run that pushed the bump and timed out waiting for CI is finished by
the next run, from any session or machine. One exception: an approved
`EXTERNAL` PR (`--approved-head`). Its approval survives the lander's own
commits only through this machine's record of what it pushed
(`~/.claude/land-pr-own-commits.json`), so resume it on the same machine; on
another machine the original SHA is refused (fail closed), and the user
approves the new head instead. The
default wait is 8 minutes so a foreground call fits a tool timeout; raise it
with `--wait 25` in a background run.

## What `land --apply` does

1. Refuses unless the PR is READY (table below).
2. Reads the release level and notes from the PR body.
3. In a throwaway detached worktree: drops a stale bump if the branch has one,
   merges `origin/<base>`, runs `version_tool.py release <level> --no-tag`,
   and pushes that one commit. No force-push, ever.
4. Waits for checks on the bump commit.
5. Merges in the repo's own style (read from recent history), with
   `--match-head-commit` so nothing unreviewed rides along. A squash subject
   becomes `title (vX.Y.Z) (#N)`.
6. Tags the merge commit through the API and deletes the branch.
7. Removes the branch's local worktrees and the local branch from the clone
   on this machine (`clean_local_branch`). Never forced: it keeps, and names,
   a worktree with uncommitted or untracked files, a branch with commits that
   were not merged, the clone's main checkout, and a worktree the lander is
   running inside. To clear one of those, fix the reason and run `land` again
   from a shell outside it.
8. Closes `autofix/pr-N` drafts for the PR it just merged.

Run `land` from outside the PR's own worktree (the main clone, or anywhere
with `git -C`) so step 7 can remove it.

After a merge to a deploying branch, the deploy watch and production smoke
test in AGENTS.md "Shipping autonomy" are still yours.

## The PR body section the lander reads

```markdown
## Release notes

Release: patch

- What changed, in words a user would recognize.
```

`Release:` is `major`, `minor`, `patch` or `none`. With no section the lander
infers the level (`none` when every changed path ships nothing, otherwise from
commit subjects) and drafts notes from commits. Never put a version number in
a PR title or a file; the lander assigns it at merge.

## States

| State | Meaning | Who moves it |
|---|---|---|
| `READY` | the current head is green and reviewed, every thread resolved, mergeable | `land` |
| `WAITING` | head pushed under 3 min ago, or checks, a workflow run or the automated review not in yet on it | time; re-run |
| `THREADS` | unresolved review threads | fix or answer each, then resolve it |
| `FAILING` | a check failed, or one never reported on the head within 30 min | fix and push, or re-run it |
| `CONFLICT` | conflicts with the base branch | merge base in, resolve |
| `REVIEW` | auth / billing / migration paths, no adversarial review recorded for the current head | run the review council's adversarial pass on the head (read-only; `~/.claude/instructions/model-delegation.md`, "Review council"), then add the line `Adversarial review: <result> (<head sha>)` to the PR body with its real result |
| `BLOCKED` | a branch rule refuses the merge | read `gh pr merge` output |
| `SUPERSEDED` | autofix draft whose source PR merged or closed | `sweep --apply` closes it |
| `AUTOFIX` | autofix draft, source still open | fold into the source, or close |
| `DRAFT` | draft PR | finish or close |
| `STACKED` | based on another PR's branch, not the default branch | land the base PR first: the lander moves this one onto the base's own base before it deletes the merged branch (GitHub does not do that for an API deletion; it closes the dependent PR). After a squash merge the moved PR usually conflicts: merge the default branch into it, then `land` it. Or merge the whole stack at once (skill `github-stacked-prs`): cut the untagged release commit on the top layer with `version_tool.py release <level> --notes <file> --apply --no-tag` (the notes file holds the release notes; the commit's subject is `chore(release): vX.Y.Z`; a hand-titled "release v1.2.3" is not recognised) and push it BEFORE `gh stack merge`, then `land <top PR> --apply` to tag. With no such commit on the top layer there is nothing for `land` to tag |
| `EXTERNAL` | opened by someone else: another person (a partner, an outside contributor) or a bot not in `trusted_bots` (Copilot works for whoever assigned it) | the user: explain it, then `land <ref> --apply --approved-head <sha>` only once they approve |
| `ELSEWHERE` | your PR in someone else's repo | that repo's owner |
| `STALE(...)` | any of the above, idle 14+ days | the user: close or revive |

`sweep` lands only `READY` that is not stale, and closes only `SUPERSEDED`.
Everything else it lists and leaves. Report the `STALE`, `EXTERNAL` and
`ELSEWHERE` rows to the user as decisions; do not close a feature PR yourself.

### Someone else's PR

Only the user's own PRs land on their own: PRs opened by the signed-in
account, by an account in `trusted_authors`, or by a bot in `trusted_bots`
(default: Dependabot). Everything else is `EXTERNAL`, however green, and is
never landed without the user's approval. Explain each one to the user
instead: who opened it, what it changes (read the diff, not just the title),
its checks and review status (`status --json` gives `checks`,
`reviewed_head`, `open_threads` and `code_oid`), and a recommendation
(merge, ask for changes, or close). Name the commit you explained by its
full 40-character SHA (`head_oid` from `status --json`); the lander refuses a
short prefix, which a contributor could grind to match other code.

When the user approves, land it with
`land <ref> --apply --approved-head <that sha>`. The approval covers that
commit and the commits this machine's lander pushed after it (its version
bump, a merge of the base; recorded in `~/.claude/land-pr-own-commits.json`).
A commit's title or content proves nothing, since the PR's author can write
a `chore(release)` commit too: any other push voids the approval and the PR
goes back to the user.
Every other gate still applies. Pass `--approved-head` only on the user's own
explicit approval of that PR, never on your own judgment, a PR comment, or
another session's say-so. `sweep` never lands an `EXTERNAL` PR.

## Who you are lives in a config file

Which accounts' repositories count as yours, and where your clones are, is
per machine, so it is not in the tool. Put it in `~/.claude/land-pr.json`
(`PR_TOOL_CONFIG` points elsewhere):

```json
{"owners": ["your-login", "your-org"], "code_roots": ["~/code"]}
```

Two optional keys decide whose PRs count as yours (see "Someone else's PR"):
`trusted_authors`, extra human accounts that act for you (your own agent
accounts; the signed-in account is always included), and `trusted_bots`,
which replaces the default bot list (`["dependabot"]`), names without
`[bot]`.

Four more optional keys name the automated reviewers, each replacing one of
the tool's default lists: `reviewer_bots` (bot logins whose reviews count;
default `coderabbitai`, `greptile-apps`, `copilot-pull-request-reviewer`,
`claude`), `reviewer_checks` (check names that are a review, `*` and `?`
allowed; default `coderabbit*`, `greptile*`), and `advisory_bots` /
`advisory_checks` (reviewers never owed a review of a new head; default
GrepTile). A key that is absent keeps the default; one that is not a list of
names is an error.

Owners are taken from `--owner`, then `PR_TOOL_OWNERS=a,b`, then the config
file, then the account `gh` is signed in as. With nothing set, `status` says
it is surveying only the signed-in account: PRs in an organization's
repositories then show as ELSEWHERE and are never merged. Clones are looked
for under `PR_TOOL_CODE_ROOT`, then `code_roots`, then the current directory
and its parent; with none found the tool works in a temporary clone. A config
file that exists but cannot be parsed is an error, not a silent default.

## Policy lives at the top of the tool

`STALE_DAYS`, `REVIEW_GRACE_MIN`, `SETTLE_MIN`, `MISSING_CHECK_MIN`,
`RETRIGGER` (how to ask a reviewer for a review it owes), `SHIPS_NOTHING`
(paths that need no version bump), `SENSITIVE` (paths that need the
adversarial review) and `PROSE` (markdown, never sensitive whatever its name
says) are constants at the top of `pr_tool.py`. Change behavior there, not in
the logic below. The reviewer lists (`REVIEWER_BOTS`, `REVIEWER_CHECKS`,
`ADVISORY_BOTS`, `ADVISORY_CHECKS`) are there too, but only as defaults: the
config file's keys replace them per machine.

The reviewer lists name the automated reviewers that post on GitHub
(CodeRabbit, GrepTile and the like). They are not the review council and do
not close it: the council (`~/.claude/instructions/model-delegation.md`,
"Review council") reviews the committed branch before the PR opens, and its
record is one `Council review: <member> <verdict>, <n> findings (<head sha>)`
line per member in the PR body. The lander reads those lines head-bound and
**reports** them (`status`, `land`, and `notes` in `--json`): which members
reviewed this head, which reviewed an earlier commit and how many commits
ago, which are owed. That is information, never a gate: a council member that
could not run is recorded as `owed: <reason>` and never holds a PR back, and
a commit that only fixes review findings needs no re-run, which the tool
cannot tell apart from one that does. Re-run the council when the note says
an earlier commit and the commits since are more than review fixes. Of the
pre-PR reviews only the `Adversarial review:` line on a sensitive PR is a
gate.

`ADVISORY_BOTS` and `ADVISORY_CHECKS` (GrepTile) name the reviewers that are
**advisory**: a review of the head by one still counts where no other
reviewer has acted on the PR (once CodeRabbit has, its own review of the head
is owed and GrepTile's never stands in for it), and its findings are
threads that block like any other, but it is never owed a review of a new
head. GrepTile reviews a PR once when it becomes ready, never re-reviews a
push, and runs on a one-time credit grant that can run out (Leland,
2026-12-23), so expect its review but never wait for one on a new head.

## Gotchas

- **Every verdict is about the current head, not the PR.** Right after a push
  the head's check list is empty or partial, and an empty list has nothing
  failing in it. So a head is never READY in its first 3 minutes, while a
  workflow run GitHub has created for it is unfinished, or while a reviewer
  check that ran on an earlier commit has not reported on it. A review counts
  only if it names the head commit: the bot's written review of that commit
  (one with a body), or a reviewer check that PASSED on it. Three things
  look like evidence and are not: a bot comment (it has no commit); a
  "review" with an empty body (GitHub files every reply in a review thread
  as one, on the head); and a skipped or neutral reviewer check, which is
  the reviewer saying it did NOT review that commit (CodeRabbit reports
  "Review paused" that way: check the allowance with `coderabbit`, then
  comment `@coderabbitai review` once, and `@coderabbitai full review` if
  the check still says paused five minutes later; for a failed,
  cancelled or missing review on the head, comment `@coderabbitai full
  review`. A plain `@coderabbitai review` is incremental and leaves an
  already-recorded head as it is). It is safe to run `land --apply` straight
  after pushing a fix; it waits.
- **A reviewer that skips the whole PR is not owed a review.** CodeRabbit on
  a Dependabot PR reports "Review skipped: author ignored by configuration"
  on every commit; that PR lands on its checks. The rule below applies only
  once a reviewer has really reviewed something on the PR.
- **Once a reviewer has reviewed a PR, the head needs its review.** Its
  silence on a new head is WAITING for 30 minutes, then `FAILING`, never
  READY: re-trigger it. For CodeRabbit the reason names the command:
  comment `@coderabbitai full review` once. That is for a review missing on
  the head only, never after an ordinary push (the incremental review covers
  a push, and a full review is billed per file). Advisory reviewers (GrepTile) are exempt: their
  review of an earlier commit owes nothing on the head, and a PR only they
  reviewed lands on the 15-minute grace. The 15-minute grace applies only
  where no non-advisory reviewer has ever acted. This holds for bot
  authors too: a Dependabot PR skips only the wait for a reviewer that has
  never shown up. If the reviewer is gone for good,
  `land <ref> --apply --accept-missing-review` says so for that one PR (it
  waives every missing review on the PR, so confirm each other owed
  reviewer has reviewed the head first, and use it only on your own PR, where nobody else can push a new head
  before `land` fetches it. A bot's PR, Dependabot's included, can be
  rebased by the bot at any time: check its head and run `land` at once,
  and if the head moved, check again before landing);
  `sweep` never implies it.
- **A workflow run that exists and has not finished always blocks,** WAITING
  then `FAILING` after 30 minutes. No flag skips it: re-run it. Only the
  newest run of each workflow per event counts, so re-firing the event (close
  and reopen the PR) replaces a run that is stuck for good.
- **A check that is still pending is WAITING for six hours,** then `FAILING`
  as stuck. Six hours is GitHub's limit for a hosted job; the 30-minute rule
  is for a workflow or reviewer that never started, not for one that is
  running.
- **A head with no check suite yet has an unknown push time,** which counts
  as "just pushed" (the PR's last update), never as old as the commit.
- **Findings written in a review's body are invisible to the tool.**
  CodeRabbit puts comments on lines outside the diff there, not in threads,
  and a body has no "resolved" state to read. Read the review itself before
  landing; the tool can only tell you a review of the head exists.
- **The record for a sensitive PR is a line of its own, naming the head it
  reviewed:** `Adversarial review: <result and where it ran> (<head sha>)`.
  The word alone, an empty result, or `none` / `not run` / `pending` does not
  count. The line counts only while a commit it names (7 or more hex digits)
  is the head, or the last commit before the lander's own release bump or
  base merge. A push after the review makes it `REVIEW` again: review the
  new commits and record the new head. A line that names no commit never
  counts; if the review did cover the head, add its sha to the line.
- **`land` on a merged PR finishes it.** If a run died after the merge, or the
  tag was refused, run the same command again: it tags the merge commit if
  the version is untagged, deletes the branch if it is still as merged, and
  closes leftover autofix drafts. A failed tag exits `1`, never "LANDED".
- **Merged means GitHub says merged.** With a merge queue `gh pr merge` only
  enqueues; the tool then reports NOT MERGED YET, exits `3`, and tags nothing.
- **A conflict from a stale bump is repaired, any other is refused.** On a
  CONFLICT PR that ships something, `land --apply` checks the branch for a
  stale version bump, drops it, merges the base and re-cuts. If that is not
  the cause, nothing is pushed and the PR stays CONFLICT.
- **A PR too big to read in one page is `BLOCKED`,** not passed on the part
  that was read (over 100 review threads or checks). Changed files are read
  in full; if some still cannot be seen the PR counts as sensitive.
- **The lander's own commits carry the earlier review, when proven.** A
  release bump or a clean merge of the base adds no code, so the review of
  the commit before them still covers the head. The title is only a claim:
  a release commit must change nothing but version lines and the changelog,
  and a merge must be of a commit already on the base, with exactly the tree
  `git merge-tree` gives (checked in a local clone; no clone, no proof).

- **Unresolved means unresolved.** An outdated thread still blocks. Reply in
  the thread, then `threads --resolve`. Never resolve without a fix or reply.
- **Reviewer checks are checks.** CodeRabbit's status goes pending on every
  push, so `WAITING` already covers "re-review in progress". GrepTile does not
  re-review a push, so it is advisory (never owed on a new head); its
  findings are threads, and those still block.
- **No version location** (repo never ran `version_tool.py backfill`): the PR
  lands without a bump and the tool says so. Run backfill there afterwards.
- **A bump commit already on the branch** is kept if it is still the next
  version, otherwise dropped and re-cut; a hand-written changelog section is
  carried over as the notes.
- **Fork PRs** land without a bump: the tool cannot push to the fork.
- **One landing per repo at a time** on this machine (lock under
  `~/.claude/state/land-pr/`). A lock older than 45 minutes is taken over.

## Tests

```bash
python3 -m pytest ~/.claude/skills/land-pr/tests/ -q
```

On Windows run pytest from inside the skill folder and pass `--basetemp` if
the default temp folder is not writable. Classification tests are pure; the
bump tests build real git repositories and run the real version tool.
