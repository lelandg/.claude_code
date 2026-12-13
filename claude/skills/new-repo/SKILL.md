---
name: new-repo
description: Use when a project needs a repository - starting a new project, tool, app or website, "create a repo", "new repo for X", "start a project", "put this on GitHub", a folder with `git init` and no remote, a repo found with no GitHub remote, or on /new-repo [create|adopt|check]. Also use before running `gh repo create` or `git init` by hand, and when asked whether a repo has the standard security setup.
---

# New repo

Every repository is on GitHub, private, and starts from the secure template,
with its code arriving through a pull request. This tool does the mechanical
part so none of it is skipped. Rules it implements: rules 5 and 6 under
"Branching & working-tree hygiene" in `~/.config/agents/AGENTS.md`.

- **Tool:** `~/.claude/skills/new-repo/new_repo.py` (stdlib + `gh` + `git`;
  `adopt` also needs `gitleaks`). On Windows use `python` and a Windows path.
- `create` and `adopt` are read-only until `--apply`. `check` never writes.
- Exit codes: `0` done, `1` refused or failed (including a required setting
  that GitHub refused: the repo exists, report the `NOT SET` lines), `10` dry
  run with work pending.
- **Configure once** (environment variables, all optional):
  `NEW_REPO_TEMPLATE` (default `Chameleon-Labs-LLC/secure-repo-template`, a
  public template built for this), `NEW_REPO_OWNER` (default: your `gh`
  login), `NEW_REPO_ROOT` (where clones go; default: the current directory),
  `NEW_REPO_CHECKS` (comma-separated required checks; default: the template's
  security workflow jobs), `NEW_REPO_TEMPLATE_SHA` (pin the template commit
  you reviewed, because its files land on the default branch without a
  review: `create` then builds exactly that commit's content locally, checks
  it, and only then creates an empty repository and pushes it; a template
  that has moved on is reported, never used). If you use your own
  template, set
  `NEW_REPO_CHECKS` to its job names, or the ruleset requires checks that
  never run.
- A PR by the owner merges under the ruleset without `--admin`.

## 1. Pick the path

| The project is | Do this |
|---|---|
| A standalone website or web app | `create OWNER/NAME --kind site` (clones under `Web/` in the root). |
| Anything else: tool, library, service, desktop app, scripts | `create OWNER/NAME` |
| A local folder that is already a git repo with no remote | `adopt PATH` (never `~/.claude-setup-history`: that undo log stays local, and `adopt` refuses it) |
| An existing GitHub repo, "does it have the setup?" | `check OWNER/NAME` |

A bare `NAME` goes to the default owner. If the user did not say which owner
(personal account or an organization) and it is not obvious, state the one
you picked in one line.

**Private is the default and needs no question.** Pass `--public` only when
the user asked for *this* repository, by name, to be public now. "Open
source eventually" means private now: keep the template's `LICENSE` and put
the question of when to make it public on the runbook (`runbook
add-decision`).

The dry run is for you, not a step that waits on the user: read it, then run
`--apply`.

## 2. Run it

```bash
T=~/.claude/skills/new-repo/new_repo.py
python3 $T create OWNER/NAME [--kind site] [--dir PARENT]   # dry run
python3 $T create OWNER/NAME [--kind site] [--dir PARENT] --apply   # same options as the dry run
python3 $T adopt PATH [--name OWNER/NAME]                   # dry run: scans the whole history
python3 $T adopt PATH [--name OWNER/NAME] --apply
python3 $T adopt PATH [--name OWNER/NAME] --resume --apply  # after a failed push
python3 $T check OWNER/NAME
```

`create --apply` makes the repo from the template, clones it, turns on
Dependabot alerts and security updates and private vulnerability reporting,
creates the `no-ai-review` label, and adds the branch ruleset (PR required,
the required checks, admin bypass). Read every line it prints: `NOT SET`
names a setting GitHub refused, usually because the plan does not offer it on
a private repo. Report those; do not retry them another way. For each one,
`runbook add-decision` it for the user (a paid plan is a recurring cost, and
going public is their call). Until they decide, keep using PRs: nothing
enforces it.

If the last line says `core.hooksPath` is unset, the secret hook will not run
in the clone. Do not commit there. `runbook add` the install step for the
user (`sh Scripts/githooks/install.sh` in the template).

`adopt` scans the full history with gitleaks before anything leaves the
machine. A finding or a scan error refuses the push. Never work around a
refusal: a found secret goes to the user (rotation and history rewrite are
theirs).

## 3. After create

The creating push holds the template only. Everything else is a PR, so the
repo's automated reviewers see it.

1. **Setup PR.** Branch from the repository's default branch
   (`gh repo view OWNER/NAME --json defaultBranchRef`), not a hardcoded
   `origin/main`: a template's clone keeps the template's branch name. Open it without the
   `no-ai-review` label, so the automated reviewers review it. It contains:
   - `.github/CODEOWNERS` from section 7.2 of `docs/agent-guide.md`, with the
     owner's login.
   - `AGENTS.md`: replace the Project section, keep the Security rules. Add a
     `CLAUDE.md` holding `@AGENTS.md` if the template's does not already.
   - `README.md`: the project's own, with a quick start.
   - `.github/dependabot.yml`: uncomment the ecosystems the project really has.
   - `.greptile/`: delete unless Greptile is enabled for this repo.
         - `LICENSE`: keep the template's license and its notice in every copy,
     private or not: the default template's MIT license requires it; for
     another template, follow its own license. Keep the template's copyright
     line and add the owner's below it.
   - `VERSION` and `CHANGELOG.md` arrive holding the template's history. Set
     `VERSION` to `0.0.0` and empty the changelog. This is the one hand edit
     of a version allowed; the lander cuts every later one. If the project
     keeps its version elsewhere (`pyproject.toml`, `package.json`), delete
     `VERSION` and start that file at `0.0.0`.
2. **Code PR(s):** the project's code, one PR per whole feature. Copy stack
   and config files only from any starter you use: no `.env*` and no foreign
   git history. Hosting and DNS are admin work: hand them off, do not start
   them.
3. Land each PR with `land-pr`. Then run `check OWNER/NAME`: it exits `0`,
   or every `MISSING` line matches a `NOT SET` you already reported.
4. End-of-task report: repo URL, visibility, any `NOT SET` line, and the
   `check` result.

## 4. After adopt

The repo is now backed up and private, with Dependabot alerts on. `adopt`
pushes committed branches and tags only: say so if the folder has uncommitted
changes. gitleaks finds credentials, not hostnames or addresses; the repo is
private, so that is acceptable.

It does not have the template's files or a ruleset yet, so `check` fails until
they land. Found this repo during other work? `adopt --apply` takes a minute:
do it now, then finish what you were doing. Adopt the template's files with
section 4 of its `docs/agent-guide.md` as a PR before you report done, or name
it as open in your report.

## Mistakes this prevents

| Mistake | What happens instead |
|---|---|
| `gh repo create --source . --push` with all the code | Code never gets a review. `create` pushes the template only. |
| `git init` and "I'll add a remote later" | A repo with no remote is a defect: `adopt` it in the session that finds it. |
| A public repo by default, or by guess | Private unless the user named this repo as public. |
| Creating the repo and skipping settings | A template copies files, not settings. The tool sets them and `check` proves it. |
| Pushing a local-only repo unscanned | `adopt` refuses without a clean full-history gitleaks scan. |
