# Claude Code Configuration Setup Guide

*Last updated: 2026-07-24*

This guide covers everything needed to install and configure the Claude Code configuration from this repository into your `~/.claude/` directory (plus the shared cross-CLI house rules in `~/.config/agents/`).

## Quick Start

```bash
# Clone the repo
git clone https://github.com/lelandg/.claude_code.git
cd .claude_code

# Open Claude Code in the repo directory and run:
# /install-claude-config
```

The `/install-claude-config` command is available immediately after cloning — no pre-installation required.

Or manually copy everything:
```bash
# Claude Code config
cp -r claude/agents/*.md ~/.claude/agents/
cp -r claude/agents/specs/*.md ~/.claude/agents/specs/
cp -r claude/skills/* ~/.claude/skills/
cp -r claude/instructions/*.md ~/.claude/instructions/
cp -r claude/output-styles/*.md ~/.claude/output-styles/
cp -r claude/tools ~/.claude/tools
cp -r claude/hookify-rules ~/.claude/hookify-rules
cp claude/CLAUDE.md claude/CLAUDE_CodeMap.md claude/statusline-command.sh claude/agentic_prompt_template.md ~/.claude/
# Starter settings. This overwrites: skip it if you already have your own.
cp claude/settings.example.json ~/.claude/settings.json
# Starter MCP server, registered at user scope (Claude Code stores it in ~/.claude.json).
# Single quotes keep ${GITHUB_PERSONAL_ACCESS_TOKEN} literal; it is expanded from your environment at startup.
claude mcp add-json github '{"type":"http","url":"https://api.githubcopilot.com/mcp/","headers":{"Authorization":"Bearer ${GITHUB_PERSONAL_ACCESS_TOKEN}"}}' --scope user
chmod +x ~/.claude/statusline-command.sh ~/.claude/tools/*.py ~/.claude/hookify-rules/*.sh

# Shared cross-CLI house rules (CLAUDE.md @imports this file on line 1)
mkdir -p ~/.config/agents
cp config/agents/AGENTS.md ~/.config/agents/AGENTS.md
```

## What's Included

| Category | Files | Description |
|----------|-------|-------------|
| House Rules | `config/agents/AGENTS.md` | Tool-agnostic rules shared by every AI coding CLI (Claude Code, Codex, Copilot, Gemini, Pi) |
| Core Config | `claude/CLAUDE.md` | Thin Claude-Code-specific file; line 1 `@import`s the shared AGENTS.md |
| CodeMap Spec | `CLAUDE_CodeMap.md` | Language-neutral codebase documentation spec |
| Starter Settings | `settings.example.json` | Conservative starter: read-only allows, `defaultMode: "default"`, a few official plugins, status line, secret-guard hook. **Copy this one.** |
| Starter MCP | `mcp.example.json` | GitHub's hosted MCP server only. **Register this one** with `claude mcp add-json` (see Quick Start). |
| Author's Settings | `settings.json` | The author's own setup, with broad allows (`python3:*`, `git:*`, `curl:*`, `ssh:*` ...). Review before copying; see the README's "Which settings file?" |
| Author's MCP | `mcp.json` | The author's own servers: GitHub, chrome-devtools, ACE Studio. Review before registering |
| Status Line | `statusline-command.sh` | Two-line status bar: user@host, path, git branch/worktree; model, context %, rate-limit badges, PR badge, session name |
| Agentic Template | `agentic_prompt_template.md` | Template for autonomous agent workflows |
| Agents | `agents/*.md` | none ship now: the last one, code-reviewer, retired in November 2026 for the built-in `/code-review` skill — see `claude/agents/README.md` |
| Agent Specs | `agents/specs/CLAUDE_CodeMap.md` | CodeMap spec copy for agent access |
| 13 Instructions | `instructions/*.md` | credentials, environment, file-dispositions, file-operations, git-workflow, github-issues, landing-and-versioning, model-delegation, package-min-age, plan-templates, pr-review-automation, runbook-standards, security-scanning |
| 3 Output Styles | `output-styles/*.md` | genui, html, technical-quality |
| 26 Skills | `skills/*/` | See the [Skills](#skills) table below |
| Guard Tools | `tools/*.py`, `tools/*.pi.ts` | config-secrets-guard hook (blocks printing secrets) + its 88-case regression suite + masked safe-config-reader; Pi port included |
| Hookify Rules | `hookify-rules/` | Guard denying unpinned Codex rescue/exec runs, with a 10-case test harness |
| Repo Commands | `.claude/commands/*.md` | Slash commands available inside the cloned repo: `/install-claude-config`, `/sync-claude-config`, `/unify-agents-md`, `/feature-team`, `/rename-code`, `/update-hermes`, `/yt-transcript` |

## Required Environment Variables

### GITHUB_PERSONAL_ACCESS_TOKEN

**Required for**: GitHub MCP server (repository access, issue management, PR operations)

**Create a token:**
1. Go to https://github.com/settings/tokens
2. Click "Generate new token (classic)"
3. Select scopes: `repo`, `read:org`, `read:user`
4. Copy the generated token

**Set the variable (choose your shell):**

```bash
# Linux/macOS - add to ~/.bashrc or ~/.zshrc
export GITHUB_PERSONAL_ACCESS_TOKEN="ghp_your_token_here"

# WSL - add to ~/.bashrc
export GITHUB_PERSONAL_ACCESS_TOKEN="ghp_your_token_here"

# Then reload:
source ~/.bashrc
```

```powershell
# Windows PowerShell (persistent)
[Environment]::SetEnvironmentVariable("GITHUB_PERSONAL_ACCESS_TOKEN", "ghp_your_token_here", "User")
```

**Verify it's set:**
```bash
echo $GITHUB_PERSONAL_ACCESS_TOKEN | head -c 10
# Should show: ghp_xxxxxx
```

## Required Customization

### 1. AGENTS.md Personal Info

Personal info lives in the **shared house rules**, not in `CLAUDE.md`. Edit `~/.config/agents/AGENTS.md` and replace the placeholder table at the top:

```markdown
## User & contact

| Person | GitHub | Discord |
|--------|--------|---------|
| Your Name | your-github-username | your-discord-username |
| Teammate Name | teammate-github | teammate-discord |
```

Replace with your actual info. Remove the teammate row if not applicable.

### 2. settings.json Read Permission Path

Edit `~/.claude/settings.json` and find:
```json
"Read(//home/<YOUR_USER>/.claude/**)"
```

Replace `<YOUR_USER>` with your actual username:
```json
"Read(//home/john/.claude/**)"
```

### 3. AGENTS.md Environment Sections

Customize these sections in `~/.config/agents/AGENTS.md`:

| Section | What to Customize |
|---------|-------------------|
| **Cloud / infrastructure safety** | Your infra tooling and rules (or remove) |
| **Environment & file operations** | Your IDE, languages, virtual env setup |
| **Screenshots** | Your screenshot storage path, or remove this section entirely |
| **Project locations** | Your repo directory layout |

And in `~/.claude/CLAUDE.md`: the skill triggers and Codex plugin mechanics, if your skill/plugin set differs.

### 4. Optional: statusline-command.sh

The status line script works out of the box. It renders a two-line status bar: user@host, working directory, git branch, and worktree badge on line 1; model, context usage (color-coded), rate-limit badges, PR badge, session name, and vim mode on line 2. No customization needed unless you want a different format.

## Plugins

The `enabledPlugins` block in `settings.json` reflects a real working setup and changes over time — treat it as a menu, not a mandate. Check the file itself for the authoritative current list. Highlights:

### Core Enabled Plugins

| Plugin | Category | Purpose |
|--------|----------|---------|
| `superpowers` | Workflow | Advanced development workflows (TDD, debugging, planning, brainstorming) |
| `code-review` | Quality | Code review workflow with PR integration |
| `commit-commands` | Git | Git commit, push, and PR creation skills |
| `context7` | Documentation | Fetches up-to-date library documentation |
| `frontend-design` | Development | Frontend design skills and workflows |
| `security-guidance` | Security | Security best practices and vulnerability analysis |
| `codex` | Cross-provider | OpenAI Codex delegation (see `instructions/model-delegation.md` and the hookify guard rule) |
| `hookify` | Guardrails | Turn observed mistakes into PreToolUse hook rules |
| `remember` | Memory | Session-state save/recall across sessions |
| `discord` | Messaging | Discord channel pairing for remote sessions |
| `playwright` | Testing | Browser automation |
| `skill-creator` | Skills | Create, test, and benchmark skills |
| `example-skills` | Skills | Example skill collection from Anthropic |
| `huggingface-skills` | AI/ML | HuggingFace model and dataset operations |
| `ralph-loop` | Workflow | Ralph Loop iterative development workflow |

### Language Server Plugins

These provide IDE-like features. **Disable any for languages you don't use:**

| Plugin | Language | Install Requirement |
|--------|----------|-------------------|
| `clangd-lsp` | C/C++ | `sudo apt install clangd` or equivalent |
| `csharp-lsp` | C# | .NET SDK (`dotnet --version` to verify) |
| `pyright-lsp` | Python | `npm install -g pyright` or `pip install pyright` |
| `typescript-lsp` | TypeScript | `npm install -g typescript typescript-language-server` |

**To disable a plugin:** Edit `~/.claude/settings.json`, find the plugin in `enabledPlugins`, and set it to `false`.

### Disabled by Default

Installed but off in the repo config (enable if you use them): `agent-sdk-dev`, `plugin-dev`, `explanatory-output-style`, `learning-output-style`, `serena`, `gitlab`, `databases-on-aws`, `aws-core`, `aws-agents`, `blueprint`.

## MCP Servers

### Included Servers

`mcp.example.json` (the starter) configures one server:

| Server | Transport | Requires |
|--------|-----------|----------|
| **github** | HTTP, `https://api.githubcopilot.com/mcp/` (GitHub's hosted MCP server) | `GITHUB_PERSONAL_ACCESS_TOKEN` |

The author's own `mcp.json` still runs the older `@modelcontextprotocol/server-github` npm package, which is archived and unmaintained. Prefer the hosted server above.

### Optional Servers

Register these only if you use the tool. Claude Code keeps user-scope servers in `~/.claude.json`, so add each with `claude mcp add-json <name> '<json>' --scope user`, passing the object shown, then check it with `/mcp`. Both are pinned to an exact version: an `@latest` spec runs whatever was published most recently, every time the server starts. Bump the pin deliberately.

**chrome-devtools** — drive and inspect a Chrome started with `--remote-debugging-port=9222`. `--browser-url` attaches to that browser; without it the server launches a Chrome of its own:

```json
"chrome-devtools": {
  "command": "npx",
  "args": ["-y", "chrome-devtools-mcp@1.13.0", "--browser-url=http://127.0.0.1:9222"]
}
```

**acestudio** — ACE Studio's local MCP endpoint, bridged with `mcp-remote` (ACE Studio must be running):

```json
"acestudio": {
  "command": "npx",
  "args": ["-y", "mcp-remote@0.16.6", "http://localhost:21572/mcp"]
}
```

### Adding Your Own MCP Servers

Register more servers the same way, at user scope (stored in `~/.claude.json`, not `~/.claude/mcp.json`):

```bash
claude mcp add-json your-server '{"command":"npx","args":["your-mcp-server-package@1.2.3"],"env":{"YOUR_API_KEY":"${YOUR_API_KEY}"}}' --scope user
```

Use `${VAR_NAME}` syntax for environment variable references (never hardcode tokens).

## Agents

No custom agent ships now. The last one, code-reviewer, retired in November 2026: Claude Code's built-in `/code-review` skill does its job.

**Upgrading an older install?** Re-running the installer adds and updates files but never removes one, so a copy installed before the retirement stays in `~/.claude/agents/code-reviewer.md`. Move it out (keep it if you changed it): `mkdir -p ~/.claude/agents/retired && mv ~/.claude/agents/code-reviewer.md ~/.claude/agents/retired/code-reviewer-$(date +%Y%m%d%H%M%S).md` (a dated name, so an earlier archived copy is never overwritten).

Five others (software-engineer, performance-optimizer, documentation-specialist, research-assistant, test-generator) were retired in August 2026 — Claude Code's own general-purpose agent had caught up with them, and a thin wrapper that only restates the default is worse than no wrapper, because it looks like it adds something. `claude/agents/README.md` has the reasoning.

Agents are automatically selected by Claude Code based on your task. No manual invocation needed - just describe what you need.

## Skills

| Skill | What it does / trigger phrases |
|-------|-------------------------------|
| **update-code-map** | "update the code map", "refresh CodeMap" — deterministic symbol extractor, never LLM-estimated line numbers |
| **sync-claude-config** | Push this machine's config to an SSH host, or sync `~/.claude/` back into this repo (sanitized) |
| **install-claude-config** | "install this config" — diff-and-ask merge of this repo into `~/.claude/` |
| **unify-agents-md** | Make `AGENTS.md` the single canonical guide across all AI coding CLIs |
| **disk-doctor** | Disk cleanup + install hygiene with audited safe-trash and one-command undo |
| **update-hermes** | Backup-first Hermes Agent updater |
| **graphify** | Any input → clustered knowledge graph (HTML + JSON) |
| **model-registry** | Wire current LLM model IDs from a published registry into any project |
| **imageai-cli** | Drive the ImageAI CLI: images, video, and page layouts across providers |
| **html-doc** | Standalone HTML deliverables (reports, explainers, announcements) |
| **discord-post** | Draft community posts/announcements into a `Discord/` directory |
| **feature-documenter** | "document the features", "list all capabilities" |
| **project-documenter** | Per-project user-facing docs + sitemap + `.raginclude` update |
| **technical-documenter** | Developer/support docs (APIs, data models, error handling) |
| **doc-all-projects** | Parallel sweep regenerating stale docs across all registered projects |
| **raginclude-generator** | Generate a `.raginclude` file for RAG ingest |
| **claude-md-optimizer** | "optimize CLAUDE.md", "my resume is slow" |
| **product-manager** | Full PM toolkit (strategy, discovery, GTM, execution) |
| **yt-transcript** | Download a YouTube transcript |
| **cl-project-init** | *(sanitized company example)* project scaffolder — fork and rename |
| **time** | Start any prompt with "time" to track per-step execution time |

## Output Styles

Select these in Claude Code's output style picker:

| Style | Best For |
|-------|----------|
| **GenUI** | Generating standalone HTML documents with embedded modern styling |
| **HTML** | Web development with semantic HTML, accessibility, and standards compliance |
| **Technical Quality** | Comprehensive technical analysis with systematic problem-solving |

## Config Secrets Guard (hook)

`settings.json` wires `tools/config-secrets-guard.py` as a `PreToolUse` hook. It blocks any Bash command or Read call that would print a secret-bearing config file (`config*.yaml`, `.env*`) into the conversation transcript. The companion `tools/safe-config-reader.py` prints a config file's structure with string values masked. The same guard extends to Codex, Antigravity (`--agy` flag), and Pi (`config-secrets-guard.pi.ts`) — see the README's "Config Secrets Guard" section for the per-CLI wiring snippets.

## Global Git Hooks (the secret gate)

Separate from the Claude Code config above, and **not installed by
`/install-claude-config`** — these are machine-wide git hooks, so installing
them changes how `git commit` behaves in every repository on the machine. That
is a deliberate opt-in step.

### What they are for

Three layers, cheapest first:

| Layer | Cost | Blocks? | When it runs |
|---|---|---|---|
| `gitleaks` on the staged diff | free, ~1 s | **yes, always** | every commit |
| Snyk Open Source | metered | no, by default | only a manifest whose *resolved dependencies* changed |
| Snyk Code | metered | exit 1 on findings | **not at commit time**: once per branch head, before the pull request, with `sh "$(git config --global core.hooksPath)/snyk-code-pr.sh" -C <repo>` |

The secret gate **fails closed**: a secret blocks the commit, and so does a scan
that could not be trusted — `gitleaks` missing from PATH, or a scan that
errored. An errored scan is not a clean scan. Only that case is overridable
(`GITLEAKS_DEGRADED_OK=1`, one commit, explained in the message); a finding
never is.

That matters because server-side scanning is only *detective*. By the time CI
reports a secret it is already in history and the fix is rotation. A local hook
is the only *preventive* gate — and the moment your default branch grants anyone
a ruleset bypass, that bypass belongs to a **role** (GitHub cannot scope one by
path), so a direct push by that role skips the server-side checks as gates too.
This hook is then the only gate left.

**Rule 4 in `AGENTS.md` depends on this.** That rule lets a non-functional
commit skip the pull request and land straight on `main`. It is safe only
because something preventive still runs on a direct commit. If you have not
installed these hooks, do not use rule 4 — keep using pull requests.

The dependency layers default to *warn*, and because they only report findings
that already **have a fix available**, a warn is an obligation rather than a
grace period. Open the fix the same day.

### Install

```bash
sh tools/githooks/install.sh
```

Copies the hooks to `~/.githooks` (pass a path, or set `GIT_HOOKS_DEST`, to put
them elsewhere) and sets `core.hooksPath`. Re-run it after editing a hook: git
runs the installed copy.

**On WSL, if you also commit from Windows, install to a Windows-visible path:**

```bash
sh tools/githooks/install.sh /mnt/c/Users/$USER/.githooks
```

Git for Windows is a separate install with its own global config, and it cannot
reach the WSL filesystem by path — `/home/user/.githooks` has no drive-letter
spelling. So the default destination guards WSL only. The installer warns
instead of pointing Windows git at an unreachable path, because that would find
no hooks and skip the scan with nothing to tell you.

Then install `gitleaks`, because the gate fails closed and will otherwise block
every commit:

```bash
winget install --id Gitleaks.Gitleaks --scope user
```

```bash
brew install gitleaks
```

`snyk` and `node` are optional. Without them the dependency layers skip
silently and the secret gate still runs.

Verify, without spending any Snyk quota:

```bash
sh tools/githooks/test-pre-commit.sh
```

### It does not disable your existing hooks

Setting `core.hooksPath` makes git ignore each repo's own `.git/hooks`
entirely, so a naive global install would silently kill every Husky, lefthook
or `pre-commit`-framework setup on the machine. Every hook here chains to the
repo-local hook of the same name — which is also why the no-op passthroughs
(`commit-msg`, `pre-push`, `post-merge`, …) are installed at all.

Full reference, including every environment switch:
[`tools/githooks/README.md`](../tools/githooks/README.md).

## Verification Checklist

After installation, verify everything works:

- [ ] **Restart Claude Code** - Required to load new config
- [ ] **Check status line** - Two-line bar with user@host + path on top, model + context % below
- [ ] **Test a review** - Run `/code-review` on a small diff
- [ ] **Test GitHub MCP** - Ask about a GitHub repo to verify the MCP server works
- [ ] **Check plugins** - Run `/help` to see available skills and commands
- [ ] **Verify AGENTS.md** - Your personal info is filled in at `~/.config/agents/AGENTS.md` (not placeholders)
- [ ] **Verify settings.json** - Read permission path has your actual username
- [ ] **Test the secrets guard** - `cat .env` in a project should be blocked with a pointer to `safe-config-reader.py`
- [ ] **Decide on the git hooks** - If you installed them, `git config --global core.hooksPath` has a path and `gitleaks version` works. If you did not, do not use rule 4 in `AGENTS.md` (direct commits to `main`)

## File Structure After Installation

```
~/.config/agents/
└── AGENTS.md                          # Shared house rules for every AI coding CLI

~/.claude/
├── CLAUDE.md                          # Thin Claude-Code file; @imports AGENTS.md (line 1)
├── CLAUDE_CodeMap.md                  # CodeMap specification
├── settings.json                      # Settings, permissions, plugins, hooks
├── statusline-command.sh              # Custom status line script
├── agentic_prompt_template.md         # Agentic workflow template
├── agents/                            # Custom agent definitions
│   ├── CLAUDE.md                      # Agent-specific instructions
│   ├── Claude-Code-Agents-Documentation.md
│   ├── README.md                       # Why the custom agents were retired
│   └── specs/
│       └── CLAUDE_CodeMap.md          # CodeMap spec for agent access
├── instructions/                      # On-demand reference docs
│   ├── credentials.md                 # Secrets management patterns
│   ├── environment.md                 # IDEs, runtimes, version-support windows (template)
│   ├── file-dispositions.md           # Standing approvals for working-tree files (template)
│   ├── file-operations.md             # File operation guidelines
│   ├── git-workflow.md                # Rule 4 in full + new-repository rules
│   ├── github-issues.md               # Issue triage, labels, needs-info flow
│   ├── landing-and-versioning.md      # Landing every PR; the lander cuts the version
│   ├── model-delegation.md            # Review council + cross-provider routing
│   ├── package-min-age.md             # Minimum-package-age floor, per manager
│   ├── plan-templates.md              # Implementation plan format
│   ├── pr-review-automation.md        # The repo's automated reviewers + autofix inspection
│   ├── runbook-standards.md           # Zero-inference instructions for a human to run
│   └── security-scanning.md           # Vulnerability fixes, no-fix tiers, scanner tiers
├── tools/                             # Hook scripts wired in settings.json
│   ├── config-secrets-guard.py        # PreToolUse hook: blocks printing secrets
│   ├── config-secrets-guard.pi.ts     # Same guard as a Pi extension
│   ├── test-config-secrets-guard.py   # 88-case regression suite for the guard
│   └── safe-config-reader.py          # Masked config reader
├── hookify-rules/                     # Guard rules (symlink into a project's .claude/)
│   ├── hookify.block-unpinned-codex-rescue.local.md
│   └── test-codex-guard.sh
├── output-styles/                     # Output formatting styles
│   ├── genui.md
│   ├── html.md
│   └── technical-quality.md
└── skills/                            # Custom skills (21 — see Skills table)
    ├── time.md
    ├── cl-project-init/
    ├── claude-md-optimizer/
    ├── discord-post/
    ├── disk-doctor/
    ├── doc-all-projects/
    ├── feature-documenter/
    ├── graphify/
    ├── html-doc/
    ├── imageai-cli/
    ├── install-claude-config/
    ├── model-registry/
    ├── product-manager/
    ├── project-documenter/
    ├── raginclude-generator/
    ├── sync-claude-config/
    ├── technical-documenter/
    ├── unify-agents-md/
    ├── update-code-map/
    ├── update-hermes/
    └── yt-transcript/
```

## Troubleshooting

| Issue | Solution |
|-------|----------|
| Agents not appearing | Verify `.md` files in `~/.claude/agents/` have proper YAML frontmatter (`---` delimiters) |
| Skills not triggering | Check `~/.claude/skills/*/SKILL.md` exists with proper YAML frontmatter |
| CLAUDE.md import fails | Verify `~/.config/agents/AGENTS.md` exists — `CLAUDE.md` line 1 `@import`s it |
| GitHub MCP fails | Run `echo $GITHUB_PERSONAL_ACCESS_TOKEN` to verify the token is set |
| Status line missing | Check `~/.claude/statusline-command.sh` exists and is executable (`chmod +x`) |
| Secrets guard not firing | Check the `hooks` block in `settings.json` points at `~/.claude/tools/config-secrets-guard.py` and the script is executable |
| Plugins not loading | Restart Claude Code; verify plugin names in `enabledPlugins` match available plugins |
| `/resume` is slow | Run the `claude-md-optimizer` skill to extract rarely-used sections from CLAUDE.md |
| Node.js not found | Install nvm and Node.js LTS: `nvm install --lts` |
