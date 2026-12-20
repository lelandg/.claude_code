# Evaluation of the agy usage recommendations

**Date:** 2026-12-20, decisions added the same day

A Gemini session audited a week of local `agy` use and made eight
recommendations to cut Gemini 4 Neon tokens, almost all of them spent by the
review council. This records what was checked, what was decided, and the result.

## Was the quota used up?

No evidence of it. `agy usage` prints the limit **remaining**: 99% at 07:57 and
98% at 08:25, after about ten test reviews. No saved council result failed on
quota. The previous week's final level was not recorded.

## Recommendations and decisions

| # | Recommendation | Decision |
|---|---|---|
| 1 | Deny subagents in agy's permission rules | Right problem, wrong fix: agy logs "unknown action" and ignores the rule. Fixed in v0.28.0 with an agent limited to `read_file`, plus a reference index. Subagents were about a third of Neon's uncached input |
| 2 | A cheaper council for Dependabot pins | Went further: dependency-only PRs get no council. The session handling the PR evaluates it (`claude/instructions/model-delegation.md`) |
| 3 | Neon at `medium` by default | No change. `high` reported 18 critical and 148 major findings in 230 completed runs; `medium` is untested |
| 4 | Skip duplicate rule reads | Fixed. All three default CLIs load the global rules by themselves. The prompt now names each rule file's first and last line, and a member that already holds the file skips it |
| 5 | Do not review a commit twice | A rule in the delegation guide; no cache. 3 of 118 commits were reviewed twice in 7 days |
| 6 | Keep lockfiles and generated files out of the diff | Fixed, without hiding them: large sections move to `bulk.diff` and leave a stub with counts and suspicious lockfile lines. In 159 saved diffs, lockfiles were 1% of the bytes and generated files 12%, in 16 of the reviews, so most reviews gain nothing from this one |
| 7 | Compact long sessions | Nothing to change. Every turn of any agent resends its context, so this holds for all of them, but a council member is a single run that ends by itself. What the runner controls is the size of the input and the number of turns, which 1, 4 and 6 reduce |
| 8 | Report tokens | Done in v0.28.0, in `summary.md` |

## Measured effect

Neon at `high`, the same commit before and after each change. Average tokens
per review:

| Change | Runs each | Uncached input | Cached input |
|---|---|---|---|
| No subagents, reference index (1) | 3 | 539K to 329K (-39%) | -55% |
| Rule files and bulk sections (4, 6), on a commit with a 69 KB generated file | 2 | 313K to 268K (-14%) | 3.97M to 2.17M (-45%) |

The two rows are different commits, so the figures do not add up. In the second
test all four runs reported the same main defect, and only the old runs opened
the global and project rule files. In the first, a known race was reported in 2
of 4 new runs and in both old runs that finished. Both samples are too small to
settle whether recall changed.

## Found on the way

agy runs `.agents/hooks.json` from the folder it starts in, outside its
sandbox, so a change under review could run commands on the reviewer's machine.
Fixed in `council` and `deep-review` in v0.28.0.
