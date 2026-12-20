# Reviewing code with Gemini 4 Neon via agy from Claude Code

Claude Code can call the Antigravity CLI (`agy`) with Gemini 4 Neon through its
**Bash** tool to run read-only code reviews over committed changes. Native
Claude Code subagent `model:` fields select Claude models only, so cross-provider
reviews run through the shell.

**Scope: reviews only.** Gemini 4 Neon is cleared for read-only reviews, not
write jobs.

Canonical references in this repository:

- [`tools/council/council.py`](../tools/council/council.py) (`drive_agy`)
- [`tools/council/README.md`](../tools/council/README.md)
- [`config/council.toml`](../config/council.toml)
- [`claude/instructions/model-delegation.md`](../claude/instructions/model-delegation.md)
- [`claude/CLAUDE.md`](../claude/CLAUDE.md)

## Prerequisites

- **`agy` installed and signed in:** verify with `agy models` that
  `gemini-4-neon-*` IDs are available.
- **Committed changes:** only committed work is reviewed. Uncommitted edits
  stay out of the snapshot.
- **Python 3:** `python3` on WSL/Linux or `python` on native Windows to run
  `council.py`.
- **Windows shim requirement:** on Windows, `council.py` uses PowerShell 7
  (`pwsh`) with npm's `agy.ps1` shim when arguments contain shell
  metacharacters (which `agy` prompts always do), because `cmd.exe` re-parses
  `.cmd` shims.
- **Claude Code permissions:** `claude/settings.json` pre-approves
  `python3:*`, so `council.py` runs in WSL without extra approval prompts;
  direct `agy` invocations prompt unless allowed in your settings.

## Recommended: Run through `council.py`

Use the review council runner from Claude Code's Bash tool (set
`run_in_background` for large diffs):

```bash
# Check configured members and installed CLIs
python3 /path/to/.claude_code/tools/council/council.py list

# Default council (astra + neon at high)
python3 /path/to/.claude_code/tools/council/council.py review \
  --repo /abs/path/to/repo \
  --purpose "<PR title and first paragraph>"

# Neon only
python3 /path/to/.claude_code/tools/council/council.py review \
  --repo /abs/path/to/repo \
  --members neon \
  --purpose "<PR title and first paragraph>"

# Adversarial / high-risk pass (auth, billing, data migration; neon at xhigh)
python3 /path/to/.claude_code/tools/council/council.py review \
  --repo /abs/path/to/repo \
  --council security --adversarial \
  --purpose "<PR title and first paragraph>"
```

On native Windows PowerShell, invoke with `python C:\path\to\.claude_code\tools\council\council.py ...`.
Pass `--base <remote>/<branch>` when the PR's base is not the remote's default
branch.

What `council.py` does:

1. Exports a byte-for-byte snapshot of `HEAD` to `<out>/tree`, swapping
   root-level auto-loaded files (`AGENTS.md`, `CLAUDE.md`, `GEMINI.md`,
   settings, MCP configs) with the base branch's versions so a change cannot
   rewrite its own reviewer instructions or hooks. agy's `.agents/` folder is
   left out from both branches, because agy would run its `hooks.json`.
2. Writes `change.diff`, `bulk.diff` (large lockfile and generated sections,
   when there are any), `commits.txt`, `references.txt` (where the snapshot
   mentions each definition the diff touches), `files.txt`, `prompt.md`, and trusted rule copies
   (`rules/`) into `<out>` outside any git checkout.
3. Invokes `agy` read-only inside `<out>/tree`, validates the returned JSON
   verdict, and writes `<out>/summary.md`, `<out>/summary.json`, and
   `<out>/neon/result.md`.

### Exit codes

| Code | Meaning |
|---|---|
| `0` | Every seated member returned a usable answer (or `list` / `--dry-run` succeeded) |
| `10` | At least one member failed (missing CLI, auth, timeout, empty/off-format output, or an `agy` prompt over the argument limit); check `summary.md` |
| `20` | Run could not start (bad config, empty diff) |

## Direct `agy` invocation (by hand)

Let `council.py` prepare the snapshot and prompt in an empty folder `O`
**outside any git checkout**, then run `agy` directly.

### Bash / WSL

```bash
R=/abs/path/to/repo; O=/abs/scratch/neon-run
python3 /path/to/.claude_code/tools/council/council.py review --repo "$R" --members neon --dry-run --out "$O"
# Stop here unless that exited 0
S='{"permissions":{"allow":["read_file(*)"],"deny":["command(*)"]}}'
mkdir -p "$O/neon"
( cd "$O/tree" && agy \
  --model gemini-4-neon-high \
  --agent council-reviewer \
  --mode plan \
  --sandbox \
  --settings "$S" \
  --add-dir "$O/tree" \
  --add-dir "$O/tree/.council-review" \
  --print-timeout 1800s \
  -p="$(cat "$O/prompt.md")" \
  > "$O/neon/result.md" 2> "$O/neon/err.txt" )
agy_status=$?
# the runner's own check: exit status, complete JSON, known verdict, this commit
python3 -c 'import sys; sys.path.insert(0, sys.argv[1]); import council; s, d, _ = council.judge(int(sys.argv[4]), open(sys.argv[2], encoding="utf-8").read(), "", sys.argv[3]); print(s, d); sys.exit(s != "ok")' \
  /path/to/.claude_code/tools/council "$O/neon/result.md" "$(git -C "$R" rev-parse HEAD)" "$agy_status" \
  || { echo "Neon review FAILED:"; cat "$O/neon/err.txt"; }
```

### PowerShell 7.3+ (`pwsh`, Windows)

Windows PowerShell 5.1, and PowerShell 7.0-7.2 by default, strip the
embedded `"` from `$S` when they pass it to a native command, so `agy` gets
broken JSON. Run this in `pwsh` 7.3 or later, and don't set
`$PSNativeCommandArgumentPassing = 'Legacy'`.

```powershell
$R = 'C:\abs\path\to\repo'; $O = 'C:\abs\scratch\neon-run'
python C:\path\to\.claude_code\tools\council\council.py review --repo $R --members neon --dry-run --out $O
# Stop here unless $LASTEXITCODE is 0
$S = '{"permissions":{"allow":["read_file(*)"],"deny":["command(*)"]}}'
New-Item -ItemType Directory -Force "$O\neon" | Out-Null
Push-Location "$O\tree"
agy --model gemini-4-neon-high --agent council-reviewer --mode plan --sandbox --settings $S `
  --add-dir "$O\tree" --add-dir "$O\tree\.council-review" --print-timeout 1800s `
  -p="$(Get-Content -Raw "$O\prompt.md")" `
  > "$O\neon\result.md" 2> "$O\neon\err.txt"
Pop-Location
$agyStatus = $LASTEXITCODE
# the runner's own check: exit status, complete JSON, known verdict, this commit
python -c 'import sys; sys.path.insert(0, sys.argv[1]); import council; s, d, _ = council.judge(int(sys.argv[4]), open(sys.argv[2], encoding="utf-8").read(), "", sys.argv[3]); print(s, d); sys.exit(s != "ok")' `
  C:\path\to\.claude_code\tools\council "$O\neon\result.md" (git -C $R rev-parse HEAD) $agyStatus
if ($LASTEXITCODE -ne 0) { 'Neon review FAILED:'; Get-Content "$O\neon\err.txt" }
```

From an agent tool call, set the command's working directory to `<O>/tree`
rather than changing directory in your own shell.

### Without `council.py`

If `tools/council/council.py` is unavailable:

1. Create an empty scratch folder outside any git checkout and write
   `git -C <repo> diff <remote>/<base>...HEAD` to `change.diff` and
   `git -C <repo> log --oneline <remote>/<base>..HEAD` to `commits.txt` (stop
   if either fails or the diff is empty).
2. Make a detached worktree of `HEAD`
   (`git -C <repo> worktree add --detach <checkout-dir> HEAD`, removed
   afterwards) so uncommitted edits are not read as part of the change.
   In it, put back the base branch's version of every file an agent CLI
   loads by itself, as `council.py` does (its `AUTOLOADED` list:
   `AGENTS.md`, `AGENTS.override.md`, `CLAUDE.md`, `CLAUDE.local.md`, `GEMINI.md`,
   `.github/copilot-instructions.md`, `.claude/settings.json`,
   `.claude/settings.local.json`, `.mcp.json`, `.vscode/mcp.json`, `.codex/`,
   `.gemini/`, `.copilot/`; delete `.agents/`, `.agent/`, `_agents/` and
   `_agent/` without putting them back, because agy runs the hooks in them):
   remove each path, file or whole folder, then
   `git -C <checkout-dir> checkout <remote>/<base> -- <path>` where the base
   has it. Removing first matters for folders: a checkout alone leaves files
   the change added inside `.codex/`, `.gemini/` or `.copilot/`. Check every
   component of each path without following links first (`test -L` in bash,
   `(Get-Item -Force <p>).LinkType` in pwsh): if one is a symlink, delete
   the link itself (`rm -- <link>`, no trailing slash, never `-r` through it)
   and go no further down that path, or the removal can delete files outside
   the worktree. Otherwise the change can
   rewrite its own reviewer's instructions. Never do this in your own
   working tree.
3. Write a self-contained read-only prompt naming `change.diff`, `commits.txt`,
   the base/head refs, and the binding rule files.
4. Run `agy` with `cwd` set to `<checkout-dir>` and `--add-dir` pointing to
   `<checkout-dir>`, the scratch folder, `~/.config/agents`, and
   `~/.claude/instructions`.

## Flags & model IDs reference

| Flag | Value / Notes |
|---|---|
| `--model` | `gemini-4-neon-low`, `gemini-4-neon-medium`, `gemini-4-neon-high` (default for reviews), `gemini-4-neon-xhigh` (adversarial/security pass). Effort is part of the model ID; there is no `max` or `ultra`. |
| `--agent council-reviewer` | Runs the agent the runner writes to `.council-review/.agents/agents/`; its only file tool is `read_file`, so no subagents, shell or web search. A deny rule cannot do this: agy ignores `invoke_subagent(*)` as an unknown action. Exits 1 if the definition is missing. |
| `--mode plan --sandbox` | Read-only enforcement. Never pass `--dangerously-skip-permissions` or `--mode accept-edits\|auto` on a review. |
| `--settings` | `'{"permissions":{"allow":["read_file(*)"],"deny":["command(*)"]}}'` — session-only rules: the allow rule is required in headless mode outside `trustedWorkspaces` (path-scoped globs failed in testing), and the explicit shell deny keeps a stray `ls`/`git` attempt from ending the run (see troubleshooting). |
| `--add-dir` | `agy` has no `-C` flag; pass every directory it may read (snapshot/checkout dir and scratch/diff dir) as absolute paths. |
| `--print-timeout` | `1800s` (or member timeout) — bounds the run. `agy`'s default is `0s` (wait until the turn completes), so without it a hung review never returns. |
| `-p="<text>"` | Prompt passed as an argument, not on stdin. |

## Measured behaviors, limits & troubleshooting

Measured against `agy` 1.5.16 (Windows) and 1.5.13 (WSL) on 2026-11-24/25:

- **No shell commands in `--sandbox`:** headless sandbox mode refuses every
  shell command, including `git`. Pass the diff and commit log as files via
  `--add-dir` instead of widening permissions.
- **An unmatched tool ends the run (agy 1.5.20, 2026-11-30):** headless mode
  cannot ask, so a tool call that matches no allow or deny rule is
  auto-denied and the whole turn stops. `agy` exits `0` with a partial reply
  ("I'll start by listing the files with `ls`...") or nothing, and stderr may
  say `a tool required the "command" permission that headless mode cannot
  prompt for`. Neon reaches for `ls` or `git` even when the prompt says not
  to. An explicit `"deny":["command(*)"]` comes back to the model as a
  refusal, and it reads the files instead. Never fix this with
  `--dangerously-skip-permissions`.
- **No directory listing or search:** the review agent has only `read_file`,
  so Neon cannot enumerate folders or grep. `files.txt` and `references.txt`
  in the review material stand in for both. (`list_dir` is not a permission
  action: agy logs "unknown action" and ignores a rule that names it.)
- **Prompt must use `-p="..."`, not stdin:** piping into `-p` exits `2`. On
  Windows, the 32,767-character command-line limit applies; `council.py`
  enforces `MAX_ARG_PROMPT = 28000` characters (`--purpose` + `--focus` must
  fit within it).
- **Silent failure on denied tools:** when `read_file` or `list_dir` is
  denied, `agy` exits `0` with an empty `result.md` and writes the refusal to
  stderr. Always capture stderr and check that `result.md` is non-empty — an
  empty result is a failed review, never "no findings".
- **Rule file truncation at 22,035 bytes:** `agy` auto-loads
  `~/.gemini/AGENTS.md`, `GEMINI.md`, and repo `AGENTS.md`/`GEMINI.md`
  (without expanding `@AGENTS.md` lines), and silently truncates any single
  file at **22,035 bytes**. Keep `AGENTS.md` under 21 KB.
- **MCP caveat:** `agy` has no switch to disable all user-configured MCP
  servers; read-only safety relies on `--mode plan --sandbox` and the
  session tool allowlist.
- **Non-gating failure policy:** if `agy` is missing, signed out, times out,
  or refuses the model, record `Council review: neon owed: <reason>` in the PR
  body and continue without blocking the PR.
