# Claude Code Configuration

A comprehensive, production-tested configuration for [Claude Code](https://docs.anthropic.com/en/docs/claude-code) - Anthropic's CLI for Claude. This repository mirrors a real-world `~/.claude/` setup with custom agents, skills, output styles, and best-practice instructions.

## New here? Start with `/getting-started`

```
/plugin marketplace add lelandg/.claude_code
/plugin install claude-config-skills@lelandg-claude-config
```

Then say **"help me get started"** (or type `/getting-started`). The concierge interviews
you — goals, subscriptions, setup — then checks your configuration, recommends the right
tools from this catalog, and hands you a personalized HTML action plan.

*Maintainers: when a new public repo ships, add a line for it to
`claude/skills/getting-started/references/catalog.md` before the next publish.*

## Platform

**This config is written for Linux** (native Linux or WSL on Windows). macOS should work with minimal changes — swap `python3` for `python` where needed and replace `/home/<user>` with `/Users/<user>` in permission entries.

**Using Windows without WSL?** Ask Claude to port it for you:

> Here is my Claude Code config repo cloned at `<repo-path>`. Convert everything from Linux/WSL conventions to native Windows PowerShell equivalents: change shell scripts like `statusline-command.sh` to a PowerShell `.ps1` (or keep Bash if using Git Bash), update `/home/<USER>/` paths in `claude/settings.json` permissions to `C:\Users\<USER>\` form, replace `python3` with `python`, and adjust any `bash ~/.claude/...` invocations in `settings.json` / `statusLine` to whatever shell you want to use. Leave the rest (agents, skills, CLAUDE.md, instructions) alone — they are OS-neutral.

### `cl*` skills — heads-up

Any skill prefixed with `cl-` (e.g. `cl-project-init`) is a **sanitized example of a [Chameleon Labs](https://chameleonlabs.ai)-specific workflow**. The company-specific details (emails, product names, brand colors) have been replaced with `YourCompany` / `yourdomain.com` placeholders, but the skill is still structured around the author's use case. Treat it as a template you fork and rename for your own company, not something to install verbatim.

## What's Included

```
.claude_code/
├── README.md
├── .claude/
│   └── commands/
│       ├── install-claude-config.md  # Bootstrap command (run after cloning)
│       ├── sync-claude-config.md     # /sync-claude-config slash command
│       ├── unify-agents-md.md        # /unify-agents-md slash command
│       ├── unify-agents-global-git-config.md  # Same git/commit rules in every repo (workflow)
│       ├── feature-team.md           # Multi-task plan with review loop + model ladder
│       ├── rename-code.md            # Safe cross-codebase symbol rename
│       ├── repo-doctor.md            # /repo-doctor slash command
│       ├── update-hermes.md          # /update-hermes slash command
│       └── yt-transcript.md          # /yt-transcript slash command
├── agents/                            # Mirrors ~/.agents — cross-CLI skills record
│   └── skills/
│       └── rag-blueprint/             # NVIDIA RAG Blueprint skill (Apache-2.0, upstream copy + LICENSE)
├── config/
│   └── agents/
│       └── AGENTS.md                  # Shared house rules for EVERY AI coding CLI
│                                      #   (mirrors ~/.config/agents/AGENTS.md; slim —
│                                      #   hard rules inline, detail via instructions/ pointers)
├── claude/                            # Mirrors ~/.claude/ — install this
│   ├── CLAUDE.md                      # Thin Claude-Code-specific file; line 1
│   │                                  #   @imports the shared AGENTS.md above
│   ├── CLAUDE_CodeMap.md              # CodeMap specification (language-neutral)
│   ├── settings.example.json          # Conservative starter settings (copy this one)
│   ├── mcp.example.json               # Starter MCP server: GitHub only (register this one)
│   ├── settings.json                  # The author's own settings: review before copying
│   ├── mcp.json                       # The author's own MCP servers: review before registering
│   ├── agentic_prompt_template.md     # Template for agentic workflows
│   ├── statusline-command.sh          # Custom status line script
│   ├── commands/                      # Repo record of ~/.claude/commands
│   ├── agents/                        # Custom agent definitions
│   │   ├── README.md                  # Agent documentation
│   │   ├── CLAUDE.md                  # Agent-specific instructions
│   │   ├── Claude-Code-Agents-Documentation.md  # Full agent architecture reference
│   │   └── specs/
│   │       └── CLAUDE_CodeMap.md      # CodeMap spec (copy for agent access)
│   ├── instructions/                  # On-demand reference docs
│   │   ├── credentials.md             # Secrets management patterns
│   │   ├── environment.md             # IDEs, Python/.NET/Node, debugging, screenshots,
│   │   │                              #   installs and updates
│   │   ├── file-dispositions.md       # Standing approvals for working-tree files (template)
│   │   ├── file-operations.md         # File operation guidelines
│   │   ├── git-workflow.md            # Rule 4 in full (what may go straight to main) + new-repo rules
│   │   ├── github-issues.md           # Issue workflow mechanics + label conventions
│   │   ├── landing-and-versioning.md  # Every PR ends merged or closed; the lander cuts the version
│   │   ├── model-delegation.md        # Review council + cross-provider routing (Codex, Gemini via agy,
│   │   │                              #   Copilot): ratings, effort ladder, what each CLI loads, Sol ban
│   │   ├── package-min-age.md         # Vuln fixes beat the 7-day age floor: per-manager config
│   │   ├── plan-templates.md          # Implementation plan format
│   │   ├── pr-review-automation.md    # Waiting on the repo's automated reviewers + autofix inspection
│   │   ├── runbook-standards.md       # Central runbook + fully-specified (zero-inference) steps
│   │   └── security-scanning.md       # Vulnerability fixes, no-fix tiers, scanner tiers, Dependabot sweep
│   ├── hookify-rules/                 # Hookify guard rules (symlink into a project's .claude/)
│   │   ├── hookify.block-unpinned-codex-rescue.local.md  # Blocks Codex rescue/exec pinned to
│   │   │                              #   Sol or the bare gpt-5.6 alias (Sol lockdown)
│   │   └── test-codex-guard.sh        # 26-case test harness for the rule
│   ├── tools/                         # Hook scripts wired in settings.json
│   │   ├── config-secrets-guard.py    # PreToolUse hook: blocks printing config*.yaml / .env* secrets
│   │   │                              #   (also speaks Codex hooks + Antigravity --agy protocols)
│   │   ├── config-secrets-guard.pi.ts # Same guard as a Pi extension (~/.pi/agent/extensions/)
│   │   ├── test-config-secrets-guard.py # Regression tests — one case per known bypass class
│   │   └── safe-config-reader.py      # Masked config reader (structure only, strings hidden)
│   ├── output-styles/                 # Output formatting styles
│   │   ├── genui.md                   # Generative UI (HTML output)
│   │   ├── html.md                    # HTML/web development focus
│   │   └── technical-quality.md       # Comprehensive technical analysis
│   ├── workflows/                     # Saved Workflow scripts (multi-agent fan-out)
│   │   └── unify-agents-global-git-config.js
│   └── skills/                        # Custom skills (slash commands)
│       ├── time.md                    # Execution time tracking
│       ├── agent-config-sync/         # Report/reconcile drift between two runtimes' agent config
│       ├── astrocade-game-creation/   # Design, prompt-plan, playtest & ship games on Astrocade
│       ├── cl-project-init/           # Sanitized example: company project scaffolder
│       ├── claude-md-optimizer/       # Rightsize CLAUDE.md/skills (Claude 5 context-engineering rules)
│       ├── discord-post/              # Draft community posts/announcements to Discord/ dir
│       ├── disk-doctor/               # Disk cleanup + install hygiene (safe-trash, undo)
│       ├── doc-all-projects/          # Sweep-and-regenerate docs across projects
│       ├── feature-documenter/        # Feature documentation skill
│       ├── getting-started/           # Interview-first concierge for people new to Claude Code
│       ├── github-stacked-prs/        # Split a big feature into a chain of dependent PRs (gh-stack)
│       ├── graphify/                  # Any input → knowledge graph (HTML + JSON; MIT, upstream copy)
│       ├── html-doc/                  # Standalone HTML deliverables (reports, explainers)
│       ├── imageai-cli/               # Drive the ImageAI CLI (images/video/layouts, any provider)
│       ├── install-claude-config/     # Install config into ~/.claude/
│       ├── land-pr/                   # Finish PRs: classify, bump at merge, merge, tag, close drafts
│       ├── model-registry/            # Wire current LLM model IDs from a published registry
│       ├── new-repo/                  # Create/adopt repos the secure way: template, private, settings, PR-only code
│       ├── product-manager/           # Product management toolkit
│       ├── project-documenter/        # Per-project user-facing docs generator
│       ├── raginclude-generator/      # Generate .raginclude file for RAG ingest
│       ├── repo-doctor/               # Audit a repo's agent-docs layer; dispatch the right fix
│       ├── sync-claude-config/        # Sync ~/.claude/ to this repo
│       ├── technical-documenter/      # Developer/support docs generator
│       ├── unify-agents-md/           # Make AGENTS.md canonical across all AI CLIs
│       ├── unify-agents-global-git-config/  # One source of git rules → every repo
│       ├── update-code-map/           # CodeMap maintenance skill
│       ├── update-hermes/             # Backup-first Hermes Agent updater
│       ├── version-manager/           # Standardized version bumps + changelog currency
│       └── yt-transcript/             # YouTube video → Notes (summary, chapters, transcript,
│                                      #   screenshots); cross-platform launcher
├── tools/                             # Standalone tooling, installed separately
│   ├── agent-config-sync/             # Report/reconcile agent-config drift between runtimes
│   ├── ci-local/                      # Run a repo's GitHub Actions workflows locally (act + Docker)
│   ├── council/                       # Review council: several reviewer models, one config file
│   ├── deep-review/                   # Pre-PR multi-specialist review engine (context pack + verifier)
│   ├── githooks/                      # Global git hooks: fail-closed secret gate + dep scans
│   └── runbook/                       # Central runbook: one local page for every step
│                                      #   waiting on you, across all repos (stdlib Python)
├── Docs/
│   ├── SETUP_GUIDE.md                 # Full setup & configuration guide
│   ├── install-guide.html             # Beginner-friendly visual install guide
│   └── plans/                         # Design docs for features built in this repo
└── CHANGELOG.md                       # Plain-English history of what changed and why
```

## Installation

> **New to Claude Code?** There's a beginner-friendly visual walkthrough with copy buttons for every command: **[open the HTML install guide](https://htmlpreview.github.io/?https://github.com/lelandg/.claude_code/blob/master/Docs/install-guide.html)** (or open [`Docs/install-guide.html`](Docs/install-guide.html) locally in your browser after cloning).

### Just want the skills? One-command install, no clone

This repo doubles as a Claude Code plugin marketplace. To install the general-purpose skills (claude-md-optimizer, unify-agents-md, the documenter suite, raginclude-generator, model-registry, astrocade-game-creation) without cloning anything:

```
/plugin marketplace add lelandg/.claude_code
/plugin install claude-config-skills@lelandg-claude-config
```

Four skills ship bundled tools and are packaged separately on the [Chameleon Labs marketplace](https://github.com/Chameleon-Labs-LLC/plugins) instead: `version-manager` + `repo-doctor` (in `repo-hygiene`), `update-code-map` (in `docs-toolkit`), and `yt-transcript`:

```
/plugin marketplace add Chameleon-Labs-LLC/plugins
/plugin install repo-hygiene@chameleon-labs
```

For the full config — agents, commands, CLAUDE.md, instructions, settings — use the options below.

### Prerequisites

- [Claude Code](https://docs.anthropic.com/en/docs/claude-code) installed and working (`claude --version`)
- Linux, WSL, or macOS shell (Bash/Zsh). Native Windows users should run the conversion prompt [above](#platform) first.
- `~/.claude/` directory exists (created automatically by Claude Code on first run)
- `git` installed

---

### Option 1: Use the Install Command (Recommended)

Clone the repo, open Claude Code inside it, and run `/install-claude-config`.

```bash
git clone https://github.com/lelandg/.claude_code.git
cd .claude_code
claude .
```

Then in Claude Code:
```
/install-claude-config
```

The command is available immediately after cloning — no pre-installation needed.

**What it does:**
1. Scans `claude/` and compares every file against your existing `~/.claude/`
2. Presents a table: `NEW`, `CHANGED`, or `IDENTICAL` for each file
3. For each changed file, shows a diff and asks: **Install** / **Keep current** / **Smart merge**
4. Smart merge for `settings.json`: unions `permissions.allow` and `enabledPlugins`, keeps your personal values (`defaultMode`, `trustedWorkspaces`, etc.)
5. Smart merge for `CLAUDE.md`: keeps your version, reports any new sections you don't have yet
6. Backs up all overwritten files to `~/.claude/.backup/YYYY-MM-DD/` before writing
7. Sets `chmod +x` on shell scripts automatically

---

### Option 2: Copy Everything

```bash
git clone https://github.com/lelandg/.claude_code.git
cp -r .claude_code/claude/* ~/.claude/
# Start from the conservative examples, not the author's own settings:
cp .claude_code/claude/settings.example.json ~/.claude/settings.json
rm ~/.claude/settings.example.json ~/.claude/mcp.example.json ~/.claude/mcp.json
# Claude Code keeps user-scope MCP servers in ~/.claude.json, not in a file
# under ~/.claude/, so register the GitHub server with the CLI. The single
# quotes keep ${GITHUB_PERSONAL_ACCESS_TOKEN} literal: Claude Code expands it
# from your environment at startup, and the token never lands in a file.
claude mcp add-json github '{"type":"http","url":"https://api.githubcopilot.com/mcp/","headers":{"Authorization":"Bearer ${GITHUB_PERSONAL_ACCESS_TOKEN}"}}' --scope user
mkdir -p ~/.config/agents
cp .claude_code/config/agents/AGENTS.md ~/.config/agents/AGENTS.md
```

> **Note:** This overwrites existing files without merging. Back up `~/.claude/` first if you have existing config. The `AGENTS.md` copy matters — `CLAUDE.md` line 1 `@import`s it. Read [Which settings file?](#which-settings-file) before you swap in the author's own `settings.json`.

---

### Option 3: Cherry-Pick What You Need

```bash
cd .claude_code

# Just the agents
cp claude/agents/*.md ~/.claude/agents/

# Just the skills
cp -r claude/skills/* ~/.claude/skills/

# Just the output styles
cp claude/output-styles/*.md ~/.claude/output-styles/

# Just the instructions
cp claude/instructions/*.md ~/.claude/instructions/

# Starter settings (only if you have none yet: this overwrites)
cp claude/settings.example.json ~/.claude/settings.json
# Starter MCP server, registered at user scope (stored in ~/.claude.json)
claude mcp add-json github '{"type":"http","url":"https://api.githubcopilot.com/mcp/","headers":{"Authorization":"Bearer ${GITHUB_PERSONAL_ACCESS_TOKEN}"}}' --scope user
# The starter settings' hook and status line need these too:
mkdir -p ~/.claude/tools
cp claude/tools/config-secrets-guard.py ~/.claude/tools/
cp claude/statusline-command.sh ~/.claude/
```

---

### Option 4: Start from the House Rules Only

```bash
mkdir -p ~/.config/agents
cp .claude_code/config/agents/AGENTS.md ~/.config/agents/AGENTS.md
cp .claude_code/claude/CLAUDE.md ~/.claude/CLAUDE.md
```

Customize them for your workflow. `AGENTS.md` carries the core benefits — security
rules, work procedures, issue workflow, and project conventions — shared by every AI
coding CLI (Claude Code, Codex, Copilot, Gemini, Antigravity/`agy`, Pi). It is
deliberately **slim**: hard security rules stay inline, and situational detail lives in
`claude/instructions/*.md` files it points to (models read them on demand — install the
instructions dir alongside it so no pointer dangles). `CLAUDE.md` is a thin file that
`@import`s it (line 1) and adds Claude-Code-specific skill/agent triggers. See the
`unify-agents-md` skill for wiring other CLIs to the same file. Wiring summary:

- **Codex:** `ln -s ~/.config/agents/AGENTS.md ~/.codex/AGENTS.md`
- **Copilot CLI:** `ln -s ~/.config/agents/AGENTS.md ~/.copilot/copilot-instructions.md`,
  plus in `~/.bash_aliases`: `copilot() { command copilot --add-dir "$HOME/.claude/instructions" "$@"; }`
  (lets it follow the pointer files outside the working dir)
- **Antigravity/agy:** `ln -s ~/.config/agents/AGENTS.md ~/.gemini/AGENTS.md`
  (its global rules root is `~/.gemini/`; it does not resolve `@import` lines)
- **Gemini CLI:** `GEMINI.md` line 1 = `@/home/<you>/.config/agents/AGENTS.md`
- **Pi:** in `~/.bash_aliases`: `pi() { command pi --append-system-prompt "$HOME/.config/agents/AGENTS.md" "$@"; }`

---

### Required After Install

**1. Personalize `~/.config/agents/AGENTS.md`** — replace the placeholder table at the top:

```markdown
| Your Name | your-github-username | your-discord-username |
```

**2. If you copied the author's `settings.json` rather than `settings.example.json`, fix its Read permission path** — find and update:

```json
"Read(//home/<YOUR_USER>/.claude/**)"
```

Replace `<YOUR_USER>` with your actual username. (`settings.example.json` has no home-path entries, so there is nothing to change.)

**3. Set the GitHub token** (required for GitHub MCP server):

```bash
# Add to ~/.bashrc or ~/.zshrc
export GITHUB_PERSONAL_ACCESS_TOKEN="ghp_your_token_here"
```

Generate a token at [github.com/settings/tokens](https://github.com/settings/tokens) with `repo`, `read:org`, `read:user` scopes.

**4. Restart Claude Code** to load the new config.

See **[Docs/SETUP_GUIDE.md](Docs/SETUP_GUIDE.md)** for the full guide including plugin installation, verification checklist, and troubleshooting.

## Customization Guide

### AGENTS.md + CLAUDE.md (Start Here)
The shared `~/.config/agents/AGENTS.md` holds the tool-agnostic house rules every AI
coding CLI follows; the global `CLAUDE.md` `@import`s it (line 1) and is loaded into
every Claude Code session. Customize these sections of `AGENTS.md`:

| Section | What to Change |
|---------|---------------|
| **User & Contact** | Your name, GitHub, Discord handles |
| **Cloud / infrastructure safety** | Your infra tooling and rules |
| **Environment & file operations** | Your IDE, languages, virtual env setup |
| **Screenshots** | Your screenshot storage path |

And in `CLAUDE.md`: the skill triggers, if you install a different skill set.

### Which settings file?

| File | What it is | Use it when |
|---|---|---|
| `claude/settings.example.json` | Conservative starter: read-only command allows, `defaultMode: "default"` (Claude asks before editing), five official plugins, the secrets-guard hook and the status line | First install, or you want a clean base |
| `claude/settings.json` | **The author's own setup — review before copying.** One person's trust decisions on their own machine | You have read it and want specific pieces of it |
| `claude/mcp.example.json` | GitHub's hosted MCP server only, authenticated by `GITHUB_PERSONAL_ACCESS_TOKEN`. Register it with `claude mcp add-json` (see Option 2) | First install |
| `claude/mcp.json` | **The author's own MCP servers — review before registering.** Adds ACE Studio and Chrome DevTools | You use those tools; see [optional servers](Docs/SETUP_GUIDE.md#optional-servers) |

The author's `settings.json` pre-approves commands that can change your machine, or reach other machines, without a prompt. Among them:

- `Bash(python3:*)`, `Bash(npx:*)`, `Bash(node -e:*)`: run arbitrary code
- `Bash(git:*)`, `Bash(git push:*)`, `Bash(git reset:*)`: any git operation, including pushes and history rewrites
- `Bash(curl:*)`, `Bash(ssh:*)`, `Bash(scp:*)`, `Bash(rsync:*)`: network access and copying files to other hosts
- `Bash(pip install:*)`, `Bash(npm install:*)`: install packages
- `Bash(psql:*)`, `Bash(aws ...)`: database and cloud access
- `defaultMode: "acceptEdits"`: file edits are applied without asking

Add any of these to your own file one at a time, once you know you want them.

### settings.json
- **permissions.allow**: Add Bash patterns for commands you frequently approve. The example allows only commands that cannot write files whatever their arguments. Some familiar read commands are left out on purpose because an option makes them write: `find -delete` / `find -exec`, `git diff --output=FILE`, `git log --output=FILE`, `tree -o FILE`. Claude asks before running those
- **permissions.defaultMode**: the example uses `"default"` (ask before edits); `"acceptEdits"` auto-accepts file edits once you trust the setup
- **enabledPlugins**: Toggle plugins on/off based on your needs
- **Read permissions**: if you add path-scoped `Read(...)` entries, use your own home directory

### mcp.json
- **github**: Requires `GITHUB_PERSONAL_ACCESS_TOKEN` environment variable ([setup instructions](Docs/SETUP_GUIDE.md#github_personal_access_token)). The example uses GitHub's hosted server; the `@modelcontextprotocol/server-github` npm package in the author's `mcp.json` is archived and unmaintained
- Claude Code does not read `~/.claude/mcp.json`: user-scope servers live in `~/.claude.json`. Treat the repo's `mcp*.json` files as server definitions to register with `claude mcp add-json <name> '<json>' --scope user`, then check them with `/mcp`
- Optional servers (Chrome DevTools, ACE Studio): [Docs/SETUP_GUIDE.md](Docs/SETUP_GUIDE.md#optional-servers)
- Add your own MCP servers as needed

## Key Features

### Agents
No custom agent ships today. Earlier revisions carried six (software-engineer, performance-optimizer, test-generator, documentation-specialist, research-assistant, code-reviewer). The first five retired in August 2026 and code-reviewer in November 2026, when Claude Code's built-in `/code-review` skill took over its job; built-in capabilities and the skills below cover the rest. Their definitions remain in git history, and `claude/agents/README.md` shows the format for writing your own.

### Skills
Custom skills extend Claude Code with repeatable workflows:

- **update-code-map** - Maintains a comprehensive CodeMap.md for codebase navigation; line numbers come from a deterministic symbol extractor (`references/extract_symbols.py`) with a parallel document/verify workflow — never LLM-estimated
- **feature-documenter** - Generates user-facing feature documentation from code analysis
- **project-documenter** - Per-project user-facing feature docs + sitemap
- **technical-documenter** - Developer and support-staff documentation (APIs, data models, errors)
- **doc-all-projects** - Parallel sweep that regenerates stale docs across every registered project
- **claude-md-optimizer** - Audits and rightsizes CLAUDE.md/AGENTS.md and skills per Anthropic's Claude 5 context-engineering guidance (the six shifts: rules→judgment, examples→interface design, upfront→progressive disclosure, repetition→single source, memory dump→auto-memory, specs→rich references), with a classification-first workflow, `/doctor` reconciliation, and eval-verified cuts
- **graphify** - Turns any input (code, docs, papers, images) into a clustered knowledge graph (HTML + JSON)
- **raginclude-generator** - Generates a `.raginclude` file to curate what a RAG knowledge base should ingest
- **disk-doctor** - Disk cleanup + install hygiene: scans home/dev/cache locations, proposes a plan, deletes only via an audited safe-trash helper with one-command undo
- **unify-agents-md** - Restructures instruction files so `AGENTS.md` is the single canonical guide every coding CLI follows (Claude Code, Codex, Copilot, Gemini, Pi), with `CLAUDE.md`/`GEMINI.md` as thin `@import` pointers
- **unify-agents-global-git-config** - Makes git/commit rules identical across every repo: reads them from one source of truth (global `~/.claude` config by default, or a project/dir), refuses to copy from an uncommitted or red source, scans all repos via a saved Workflow, asks the fewest possible questions to settle cross-repo conflicts, then writes one managed `unified-git-rules` block per repo and commits/PRs/merges as each repo's own rules allow. `quiet` mode applies only when no question is needed, otherwise writes a report
- **repo-doctor** - Read-only triage over the whole agent-docs layer of a repo: instruction-file topology, always-loaded token cost, CodeMap age plus *sampled line-number accuracy* (claims are checked against the source, not assumed), broken pointers, and changelog-vs-code version drift. Reports first, then dispatches `unify-agents-md` → `claude-md-optimizer` → `update-code-map` → `version-manager` in dependency order — topology before content, because rightsizing a `CLAUDE.md` that is about to become an `@import` pointer throws the work away
- **update-hermes** - Backup-first updater for a Hermes Agent install: patch/tarball backup of source customizations (the built-in backup excludes the source repo), `hermes update --backup`, post-update verification, and a documented restore path
- **cl-project-init** - *(ChameleonLabs-specific, sanitized)* Example project scaffolder (Next.js SaaS / Python / library templates). Fork and rename for your own company — the `cl-` prefix marks it as company-scoped.
- **yt-transcript** - Download a YouTube transcript into a local `yt-transcript` project
- **product-manager** - Full PM toolkit (strategy, discovery, market research, GTM, execution)
- **astrocade-game-creation** - Design, prompt-plan, playtest, and ship casual games on [Astrocade](https://www.astrocade.com), the wish-based AI game-creation platform: staged wish plans, a game-design-doc template, and the Astro Academy silent-observation playtest method
- **install-claude-config** - Merges this repo's config into `~/.claude/` with diff-and-ask conflict resolution
- **sync-claude-config** - Syncs `~/.claude/` back to this repo with automatic sanitization of private info
- **version-manager** - Standardized version bumping and changelog currency for any repo, in any stack. Auto-detects where the version lives (pyproject, package.json, `VERSION` file, module constants, README display) with no per-repo config, reconciles git history against the changelog, and reconstructs missing git tags from history. Dry-run by default. `release --no-tag` commits a bump and leaves the tag to the lander, and writes keep each file's line endings.
- **land-pr** - Drives every pull request to merged or closed. `status` classifies each open PR (READY, WAITING, THREADS, FAILING, CONFLICT, REVIEW, BLOCKED, SUPERSEDED, AUTOFIX, DRAFT, EXTERNAL, ELSEWHERE, with a STALE overlay); `land <owner/repo#N> --apply` cuts the version bump at merge time from the PR body's `## Release notes` section, waits for checks, merges in the repo's own style, tags the merge commit and closes leftover autofix drafts; `sweep --apply` does that for the whole backlog. Keeps no state, so a run that times out waiting on CI is finished by running it again from any session. Which accounts count as yours and where your clones live go in `~/.claude/land-pr.json` (`{"owners": [...], "code_roots": [...]}`); with nothing set it surveys only the account `gh` is signed in as. Stdlib + `gh` + `git`; delegates bumps to `version-manager`.
- **new-repo** - Every new repository the same way: `create OWNER/NAME` makes it private from a secure template, clones it, and applies the settings a template cannot copy (Dependabot alerts and security updates, private vulnerability reporting, a branch ruleset that requires a PR and the template's security checks); `adopt PATH` puts a local-only repo on GitHub, private, only after a clean full-history `gitleaks` scan; `check OWNER/NAME` audits an existing one. Read-only until `--apply`. Configure with `NEW_REPO_TEMPLATE`, `NEW_REPO_OWNER`, `NEW_REPO_ROOT` and `NEW_REPO_CHECKS`; the default template is the public `Chameleon-Labs-LLC/secure-repo-template`. Stdlib + `gh` + `git`
- **time** - Tracks execution time for each step in a workflow

#### Which skills fit your setup?

| Tag | Meaning | Skills |
|---|---|---|
| **General** | Works anywhere as shipped | update-code-map, feature-documenter, project-documenter, technical-documenter, claude-md-optimizer, graphify, raginclude-generator, disk-doctor, unify-agents-md, unify-agents-global-git-config, repo-doctor, yt-transcript, product-manager, astrocade-game-creation, install-claude-config, sync-claude-config, version-manager, land-pr, new-repo, getting-started, github-stacked-prs, model-registry, discord-post, time |
| **Template** | Works once you fill in your own details | cl-project-init (company name, brand, stack), html-doc (house style and `template.html`), doc-all-projects (your project list in `~/.claude/my-projects.yaml`) |
| **Personal** | Built around the author's own machines or projects; read before using | update-hermes (a Hermes Agent run from a source checkout with local patches), imageai-cli (only useful inside the author's ImageAI repo), agent-config-sync (one WSL home plus one Windows home kept in step) |

### Agent config sync (two-way, WSL <-> Windows)

`tools/agent-config-sync/sync.py` keeps agent instruction files identical in
the WSL and Windows homes: the canonical `AGENTS.md`, the review council's
`council.toml`, `CLAUDE.md`, `~/.claude/instructions/`, and the
config-secrets guard. It regenerates the
per-CLI copies of `AGENTS.md` (Codex, Copilot, Gemini).

- Neither side is the authority. A change on one side is copied to the other.
  A change on both sides is a conflict that you resolve with `--take`.
- `settings.json` hooks/permissions/env and the Codex config are report-only,
  compared by key name and never by value.
- Every write is backed up first. The script uses the standard library only
  and runs from PowerShell or WSL in a few seconds.
- Skills, plugins and agents are out of scope (Claude Code syncs them).

Skill: `agent-config-sync`. Operator guide: `Docs/agent-config-sync.md`.

### Review council (several reviewer models, one config file)

`tools/council/council.py` sends one committed change to every model on the
council and collects the answers. The line-up is data: `config/council.toml`
(or your own `~/.config/agents/council.toml`) names each member, its CLI
(Codex, Antigravity, Copilot, Claude Code), model and effort, plus the default
seating and any named councils.

- Every member gets the same prompt and the same diff file, and runs read-only
  in a snapshot of the commit. In it, a fixed list of root-level files that a
  CLI loads by itself (`AGENTS.md`, `CLAUDE.md`, `GEMINI.md`, settings, MCP
  configs) are the base branch's versions. A rule file nested in a subfolder
  is not on that list and stays as the change has it, so read
  `tools/council/README.md` ("Known limits") before relying on this for a
  change you do not trust.
- An empty, truncated or off-format answer is a failed review, never a clean
  one. Exit code 10 means at least one member did not review the change.
- A repository can add members to the seating in `.agents/council.toml`, read
  from the base branch. It cannot define a member or drop one you seated.
- Standard library only; runs from PowerShell or WSL.

Guide: [`tools/council/README.md`](tools/council/README.md).

### Deep pre-PR review (context pack + parallel specialists + cross-family verifier)

`tools/deep-review/deep_review.py` is a sibling of `tools/council/` built to catch cross-file wiring, security, concurrency, and test issues locally before opening or un-drafting a PR. It builds a deterministic Context Pack (AST symbol & caller graph, reader/writer asymmetry check, static sweeps, base-branch learnings, and subsystem shards), dispatches focused specialists across model families, verifies candidates skeptically across families, and supports incremental `recheck` loops. Standard library only; runs from PowerShell or WSL.

Guide: [`tools/deep-review/README.md`](tools/deep-review/README.md).

### Local CI — your workflow files, on your machine, before you push

`tools/ci-local/ci-local.sh` runs a repository's own GitHub Actions workflows
with act and Docker, so a push only goes up once its jobs pass, and fixes go up
in one batch instead of one CI run each.

- Tests the committed head merged into the base branch, like GitHub's
  `refs/pull/N/merge`, in a clean clone: uncommitted edits never count.
- Each job gets a GitHub runner's 2 vCPU / 7 GB, on Ubuntu 24.04.
- Service ports already taken on your machine move to free ones in the
  throwaway clone; your workflow files are never changed.
- No Actions minutes, no check posted to the pull request, no repository
  secrets.

Guide: [`tools/ci-local/README.md`](tools/ci-local/README.md).

### Central runbook — every step waiting on you, in one place

`tools/runbook/` is a small local tool (standard-library Python) that gives
every agent one place to put a step only you can do — typing a secret, a
console setting, a DNS go-ahead, a decision. Agents add items with the
`runbook add` / `runbook add-decision` CLI; you work them from one page at
`http://127.0.0.1:8765`, and a processor verifies finished items and clears
them. The house rule that sends agents there is the first section of
`instructions/runbook-standards.md` ("Where pending steps go"): **if it is not
on the page, nothing is waiting on you.** Install and configuration:
`tools/runbook/README.md`.

### CodeMap System
The CodeMap is a structured documentation file (`Docs/CodeMap.md`) that provides:
- Line-number-accurate class/method inventory
- Visual ASCII architecture diagrams
- Cross-file dependency mapping
- Multi-level tables of contents
- Language-specific guidelines (Python, C#, JavaScript/TypeScript, XAML)

### Instructions Directory
On-demand reference files that Claude Code reads only when needed (reduces context bloat):
- **credentials.md** - Platform-specific secret storage patterns
- **file-operations.md** - Absolute path conventions and parallel search patterns
- **plan-templates.md** - Implementation checklist format with status markers
- **pr-review-automation.md** - Waiting for and inspecting the repo's automated reviewers and autofix PRs, with the review council before the push
- **runbook-standards.md** - Where pending steps go (the central runbook) and how to write steps that run exactly as written
- **security-scanning.md** - Full text of the dependency rules: remediation beats the age floor, the four tiers for an advisory with no fix, scanner tiers, the Dependabot sweep
- **git-workflow.md** - Full text of rule 4 (what may be committed straight to `main`, and what that assumes) and the new-repository rules
- **landing-and-versioning.md** - Full text of the landing rules (every PR ends merged or closed) and versioning (the lander cuts the bump at merge time)

`config/agents/AGENTS.md` is deliberately short (under 21 KB): it states each rule in brief and points at these files, whose text is equally binding. The size is a measured limit, not a style choice: the Antigravity CLI (`agy`) silently cuts a rule file at 22,035 bytes (measured 2026-11-25), so a longer `AGENTS.md` loses its last rules for that CLI without any error. Two more measured facts shape the layout: Gemini CLI loads only `GEMINI.md` and reaches `AGENTS.md` through an `@AGENTS.md` line there, and Copilot CLI loads a repo's `CLAUDE.md` and `GEMINI.md` as well as its `AGENTS.md`, so "Claude-only" text is not private to Claude. The table is in `instructions/model-delegation.md` ("What each CLI loads at start-up").

### Cross-Provider Model Delegation and the Review Council
`instructions/model-delegation.md` is the full guide to cross-provider review, written for every agent CLI. Its shipping loop is *one model writes, the review council audits, the author reconciles the findings*: every PR is reviewed before it opens by each seated council member, read-only. Who sits on the council is data (`~/.config/agents/council.toml`, default Codex GPT-6 Astra and Gemini 4 Neon through `agy`), run by `tools/council/council.py`, so no rule file names a fixed pair of reviewers; a member that cannot run is named in the PR body and is never a gate. The guide also carries per-model routing scores (quota/intelligence/taste), a reasoning-effort ladder with quota impact, the measured read-only recipes for Neon through `agy` and for Copilot, and a table of what each CLI loads at start-up. Codex is reached through the `codex` CLI (the plugin's `/codex:*` slash commands are user-only, so the guide gives no slash commands). Since 2026-09-22 the standing default is **`gpt-6-astra` at `high`** (preferred over Terra for every task, including reviews), and Astra may run write-capable `codex exec -s workspace-write` jobs on a committed tree. It keeps a hard safety policy: **no agent ever runs `gpt-5.6-sol`** or the bare `gpt-5.6` alias, review or not (a Sol review is the user's, in their own terminal); the council runner refuses a Sol model id at load time. `hookify-rules/hookify.block-unpinned-codex-rescue.local.md` enforces that mechanically — it denies any Bash invocation of the Codex rescue/exec path pinned to Sol or the bare `gpt-5.6` alias (symlink it into a project's `.claude/` to arm it; `test-codex-guard.sh` verifies all 26 allow/deny cases). The Sol ban itself lives in `AGENTS.md` § "Security", so every CLI sees it; the compact routing rule is in `AGENTS.md` § "Model delegation & cross-provider review", and the auth-expiry procedure (name `codex login` to the user, record the review as owed, go on with the other members) is in the guide.

### Output Styles
Three output styles for different contexts:
- **GenUI** - Generates self-contained HTML documents with modern styling
- **HTML** - Web development focus with accessibility and standards compliance
- **Technical Quality** - Comprehensive analysis with systematic problem-solving

### Status Line
`statusline-command.sh` renders a two-line status bar: user@host, working directory, git branch, and worktree badge on line 1; model, context usage (color-coded: green <50%, yellow 50–79%, red ≥80%), rate-limit badges (5h/7d, for Claude.ai subscribers), PR badge (color-coded by review state), session name, and vim mode on line 2.

### Config Secrets Guard
A `PreToolUse` hook (`tools/config-secrets-guard.py`, wired in `settings.json`) blocks any tool call that would print a secret-bearing config file (`config*.yaml`, `.env*`) into the conversation transcript — where it could be logged or shared. It covers four categories, each with its own human-approved escape hatch appended to the command: config-file reads (`# config-ok`), bare environment dumps (`# env-ok`), cloud calls that return secret values (`# aws-ok`), and live-money CLI mutations (`# stripe-ok`). The companion `tools/safe-config-reader.py` prints a config file's structure with every string value masked, so agents can debug configuration without ever seeing the secrets.

The hatches are **human-only** by design: the guard matches on command text, so documentation *about* a blocked call trips the same wire as the call itself. That false positive is the intended trade — switch tools and move on; never let the model append its own hatch.

`tools/test-config-secrets-guard.py` is the regression suite — 100 cases, and worth reading before you touch a pattern. Most cases under its `BYPASSES` marker are a hole that four rounds of cross-provider review found *after* the guard grew past config-file reads (the rest are the false positives and negative controls those fixes must not break), and the rounds kept finding more because the first fixes were the wrong shape. Four lessons, in the order they were learned the hard way:

- **The seams between a command and its arguments are where bypasses live.** A global flag before the subcommand (`stripe --live charges create`), before the service (`aws --region … amplify get-app`), or a resource path that nests (`stripe --live checkout sessions create`) defeats any pattern assuming a fixed word order — in the one spelling that matters most.
- **Judge each call, not the command line.** One safe-looking flag vouched for every call in a pipeline, so `aws … --query app.name; aws … get-branch` passed with one projection and two reads. Segments are now split and judged individually — *quote-aware*, because a regex split tore `--query 'app.name && app'` in half and the leading fragment then looked safe.
- **A denylist of bad shapes cannot establish that a value is safe.** This one cost two rounds. "A dotted path with no `environment` in it" accepted `app.basicAuthCredentials` — base64 basic-auth credentials, perfectly dotted. Projections are now an **allowlist** of named fields, and anything else needs the hatch.
- **"Names a protected file" is not "can read one."** A glob like `*.yaml` reaches `config.yaml` without naming it; a finite probe list then missed `*.production.yaml` for the same reason. The rule is now structural and default-deny: any wildcard over the YAML or dotenv families blocks, and only a literal name keeps the `.example` carve-out.

The accepted false positives are pinned by tests too, because they are decisions and not accidents: `*.example.yaml` blocks although it selects nothing protected (naming the file lifts it), and `Env:PATH` is *allowed* because it is the named single-variable read the deny message recommends — a guard that contradicts its own advice teaches people to reach for the override.

The honest summary: a pattern-matching guard over free-form shell text is a sieve, and every new category adds seams. It is a guardrail against accidental exposure, not a sandbox, and it earns its keep at that job. Where a check cannot prove a thing is safe, it denies and lets a human say otherwise.

The same guard extends to the other agent CLIs:

- **Codex CLI** — Codex hooks speak the same protocol as Claude Code. Add to `~/.codex/hooks.json`:
  ```json
  {"hooks": {"PreToolUse": [{"matcher": "Bash|shell|local_shell|Read|read_file|view_file",
    "hooks": [{"type": "command", "command": "python3 /home/<USER>/.claude/tools/config-secrets-guard.py", "timeout": 10}]}]}}
  ```
  Then run `/hooks` inside Codex once to review and **trust** the hook (untrusted hooks are silently skipped).
- **Antigravity CLI (`agy`)** — different hook protocol (`toolCall.args` in, `{"decision": "deny"}` out); the script handles it via the `--agy` flag. Add to `~/.gemini/config/hooks.json`:
  ```json
  {"config-secrets-guard": {"PreToolUse": [{"matcher": ".*",
    "hooks": [{"type": "command", "command": "python3 /home/<USER>/.claude/tools/config-secrets-guard.py --agy", "timeout": 10}]}]}}
  ```
- **Pi** — no external-command hooks; `tools/config-secrets-guard.pi.ts` is a TypeScript port of the same rules as a Pi extension. Copy it to `~/.pi/agent/extensions/` and it blocks `bash`/`read` tool calls globally.

### Global Git Hooks — the commit-time secret gate

A different mechanism from the guard above, guarding a different moment. The guard stops a secret reaching the *conversation*; these stop one reaching *git history*.

```bash
sh tools/githooks/install.sh   # -> ~/.githooks, sets core.hooksPath (needs gitleaks on PATH)
```

Three layers: `gitleaks` on the staged diff (free, ~1 s, **always blocks**), then Snyk Open Source for a manifest whose *resolved dependencies* changed, then Snyk Code once per branch head before the pull request (`snyk-code-pr.sh`, not at commit time: a per-worktree daily stamp spent a month's allowance in a week). The dependency layers default to warn — and since they only report findings that already **have a fix available**, a warn is an obligation rather than a grace period.

**The secret gate fails closed**, which is the design decision that matters: a secret blocks, and so does a scan that could not be trusted — `gitleaks` missing from PATH, or a scan that errored. An errored scan is not a clean scan. Only that case is overridable, for one commit, explained in the message; a finding never is.

Why so strict: server-side scanning is only *detective*. By the time CI reports a secret it is already in history and the fix is rotation, not deletion. A local hook is the only *preventive* gate — and once your default branch grants anyone a ruleset bypass, that bypass belongs to a **role** (GitHub cannot scope one by path), so a direct push by that role skips the server-side checks as gates too. The hook is then the only gate left, on every machine holding a token with that role.

**Rule 4 of `AGENTS.md` depends on this.** The rule that lets a non-functional commit skip the PR and land on `main` is safe only because something preventive still runs on a direct commit. No hook, no rule 4.

Installing them does **not** disable hooks your projects already have. `core.hooksPath` makes git ignore each repo's `.git/hooks` entirely, so a naive global install would silently kill every Husky and lefthook setup on the machine — every hook here chains to the repo-local one of the same name instead, which is why the no-op passthroughs are installed at all. Full reference and every switch: [`tools/githooks/README.md`](tools/githooks/README.md).

## Design Philosophy

### Context Efficiency
The always-loaded instruction files stay lean: `CLAUDE.md` is a ~100-line pointer file, and the shared `AGENTS.md` is a compact (~7,000-token) rulebook — hard security/money/data-loss rules verbatim, everything procedural compressed to one-liners, and situational detail extracted to `instructions/` files that any CLI's model reads on demand via plain-path pointers. This halves always-loaded context versus a monolithic AGENTS.md while keeping critical rules always in force.

### Security First
- Credentials are never stored in project directories
- Bash commands never contain inline secrets
- All issues/inputs are treated as untrusted (prompt injection awareness)
- Security outranks velocity: a reported vulnerability with a fixed version is patched immediately, overriding the 7-day minimum package age that otherwise guards npm/pnpm/pip/uv/poetry/cargo against compromised fresh publishes (see `AGENTS.md`)
- Free scanners everywhere (`npm audit`, `osv-scanner`, `pip-audit`, `gitleaks` on every commit and PR), Dependabot alerts as the source of truth, metered Snyk where it counts
- The secret scanner fails **closed**: a finding blocks, and so does a scan you can't trust (missing binary, errored run). Server-side scanning only *detects* — once a secret is pushed it's already in history — so the local pre-commit hook is the one preventive gate, and the only one left the moment the default branch grants a bypass
- No grace window: a dependency advisory with an available fix gets its remediation PR the **same day**; a SAST finding is *triaged* the same day instead, because its "fix" is a design decision with a real false-positive rate
- GitHub Actions: `pull_request_target` is banned — the #1 source of Actions supply-chain compromises

### Convention Over Configuration
- Projects follow their own naming conventions (checked before creating files)
- CodeMaps use standardized format across all languages
- Plan files use consistent checklist markers

## Authors

Created by **Leland Green** ([@lelandg](https://github.com/lelandg)) and **Claude** (Opus 4.6) at [Chameleon Labs](https://chameleonlabs.ai).

Join our **[Discord server](https://discord.gg/chameleonlabs)** - free AI chat with the latest Claude, Gemini, and ChatGPT pro models.

## Contributing

Found something useful to add? PRs welcome. Keep these principles in mind:
- No private information (names, paths, credentials, even as examples)
- Keep `CLAUDE.md` concise - extract detail to `instructions/`
- Agents should be generic enough for any project
- Skills should be self-contained with reference files

## License

MIT - see [LICENSE](LICENSE). Use however you like.

A few skills were written by others and keep their own licenses (Apache 2.0, MIT); see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
