---
name: install-claude-config
description: Install this repo's Claude Code configuration into a user's ~/.claude/ directory. Merges agents, skills, output styles, instructions, settings, MCP servers, and supporting files using a diff-and-ask approach so users keep their existing customizations. Use when the user asks to install, deploy, apply, or set up the config from this repo. Triggers on requests like "install this config", "set up my claude config", "apply these settings", "deploy to my ~/.claude", or "merge this into my config".
---

# Install Claude Config

Merge this repo's Claude Code configuration into `~/.claude/`, comparing each file and letting the user choose how to handle conflicts.

## Workflow

### 1. Validate Prerequisites

Confirm Claude Code is installed and `~/.claude/` exists:

```bash
if [ -d "$HOME/.claude" ]; then
    echo "~/.claude/ found"
else
    echo "ERROR: ~/.claude/ not found. Install Claude Code first."
    exit 1
fi
```

Detect the repo root (the directory containing this skill):

```bash
REPO_ROOT="<detect from current working directory or user input>"
```

Confirm both paths with the user before proceeding.

### 2. Discover Files to Install

Scan the repo for installable files and compare against user's existing config.

**File manifest:**

| Repo Path | Target Path | Category |
|-----------|-------------|----------|
| `config/agents/AGENTS.md` | `~/.config/agents/AGENTS.md` | Shared house rules (all CLIs) |
| `claude/CLAUDE.md` | `~/.claude/CLAUDE.md` | Core config |
| `claude/CLAUDE_CodeMap.md` | `~/.claude/CLAUDE_CodeMap.md` | Spec |
| `claude/settings.example.json` | `~/.claude/settings.json` | Settings (default source; see "Which settings source?") |
| `claude/mcp.example.json` | user-scope MCP servers in `~/.claude.json`, via `claude mcp add-json --scope user` | MCP servers (default source; see "mcp.json" below) |
| `claude/statusline-command.sh` | `~/.claude/statusline-command.sh` | Script |
| `claude/agentic_prompt_template.md` | `~/.claude/agentic_prompt_template.md` | Template |
| `claude/agents/*.md` | `~/.claude/agents/*.md` | Agents |
| `claude/agents/specs/*.md` | `~/.claude/agents/specs/*.md` | Agent specs |
| `claude/instructions/*.md` | `~/.claude/instructions/*.md` | Instructions |
| `claude/output-styles/*.md` | `~/.claude/output-styles/*.md` | Output styles |
| `claude/skills/*/SKILL.md` | `~/.claude/skills/*/SKILL.md` | Skills |
| `claude/skills/*/references/*` | `~/.claude/skills/*/references/*` | Skill refs |
| every other file under `claude/skills/<name>/` (tools, scripts, assets, data), except `tests/` and `__pycache__/` | `~/.claude/skills/<name>/` (same relative path) | Bundled files a skill uses (e.g. `new-repo/new_repo.py`, `land-pr/pr_tool.py`); install them with their skill or the skill fails |
| `claude/skills/*/LICENSE`, `claude/skills/*/NOTICE` | `~/.claude/skills/*/` | Third-party license texts (always install them with their skill; see `THIRD_PARTY_NOTICES.md`) |
| `claude/skills/time.md` | `~/.claude/skills/time.md` | Skill |
| `claude/workflows/*.js` | `~/.claude/workflows/*.js` | Saved Workflow scripts (e.g. `/unify-agents-global-git-config`) |
| `claude/tools/*.py` | `~/.claude/tools/*.py` | Hook tools (secrets guard; wired via `hooks` in settings.json) |

**Skip these files** (repo-specific, not user config):
- `README.md`, `claude/agents/README.md` - repo documentation
- `.gitignore`, `.git/`, `.idea/` - repo metadata
- `.claude/` directory - project-local settings
- `Docs/`, `Notes/` - repo documentation
- `claude/skills/sync-claude-config/` - reverse-direction skill
- `claude/skills/install-claude-config/` - this skill itself
- `claude/skills/*.skill` - packaged skill archives
- `claude/settings.json`, `claude/mcp.json` - the author's own setup; used only when the user asks for it (see below)

#### Which settings source?

The repo ships two versions of each config file:

| File | What it is |
|------|------------|
| `claude/settings.example.json` | Conservative starter: read-only command allows, `defaultMode: "default"`, a few official plugins, the secrets-guard hook and the status line |
| `claude/settings.json` | The author's own setup. Its `permissions.allow` pre-approves `python3:*`, `npx:*`, `node -e:*`, `git:*` (including `git push` and `git reset`), `curl:*`, `ssh:*`, `scp:*`, `rsync:*`, `pip install:*`, `npm install:*`, `psql:*` and some `aws` reads, with `defaultMode: "acceptEdits"` |
| `claude/mcp.example.json` | GitHub's hosted MCP server only |
| `claude/mcp.json` | The author's own servers (adds ACE Studio and Chrome DevTools) |

- **Fresh install** (no `~/.claude/settings.json`, or no user-scope MCP
  servers in `claude mcp list`): offer the `.example.json` file by default and
  install it (settings as `~/.claude/settings.json`; MCP servers registered as
  described under "mcp.json" below). Offer the author's file only as the second
  choice, and before installing it list the risky allows above so the user
  chooses knowingly.
- **Existing file:** the smart merge below uses the `.example.json` file as
  its source, so a merge never adds broad allows the user did not choose. If
  the user asks for the author's settings, show the allow entries the merge
  would add and let them pick entries one by one.

### 3. Compare and Present Diff Summary

For each file in the manifest:

1. Check if target exists in `~/.claude/`
2. If target exists, diff source vs target
3. Classify as: `NEW`, `CHANGED`, `IDENTICAL`

Present a summary table:

```
Status    | File                              | Notes
----------|-----------------------------------|---------------------------
NEW       | agents/test-generator.md          | Not in ~/.claude/
CHANGED   | CLAUDE.md                         | 12 lines differ
CHANGED   | settings.json                     | Plugins, permissions differ
IDENTICAL | instructions/credentials.md       | No changes
```

### 4. Per-File Decision

For each `NEW` file: Ask user to confirm adding it.

A skill's `LICENSE` and `NOTICE` files are part of that skill, not separate
choices: whenever the user installs or updates a skill, install its `LICENSE`
and `NOTICE` with it, without a separate question. Never install a skill while
leaving its license text behind.

For each `CHANGED` file: Show the meaningful differences and ask:

- **Install repo version** - Replace user's file with repo version
- **Keep current** - Skip this file
- **Smart merge** - Merge specific sections (for JSON files and CLAUDE.md)

### 5. Smart Merge Logic

#### settings.json

Merge strategy for each section:

| Key | Strategy |
|-----|----------|
| `env` | Union of keys (repo + user) |
| `permissions.allow` | Union of entries (deduplicate) |
| `permissions.defaultMode` | Keep user's value |
| `enabledPlugins` | Union of keys; keep user's true/false for existing; add new as true |
| `statusLine` | Use repo version (generic) |
| `alwaysThinkingEnabled` | Keep user's value |
| `installMethod` | Keep user's value |
| `trustedWorkspaces` | Keep user's value (never overwrite) |
| `feedbackSurveyState` | Keep user's value (never overwrite) |

#### AGENTS.md + CLAUDE.md (split structure)

The repo mirrors a **two-file structure**: `config/agents/AGENTS.md` holds the
tool-agnostic house rules shared by every AI coding CLI, and `claude/CLAUDE.md`
is a thin file whose first line is `@~/.config/agents/AGENTS.md` plus
Claude-Code-specific extras (skill/agent triggers).

Merge strategy:
1. Both files contain **generic placeholders** (e.g., "Your Name", "your-github-username")
2. Install `AGENTS.md` to `~/.config/agents/AGENTS.md` (create the directory:
   `mkdir -p ~/.config/agents`)
3. If the user has a customized CLAUDE.md **without** an `@import` line, offer to
   migrate: move their house rules content into `~/.config/agents/AGENTS.md` and
   reduce CLAUDE.md to the `@import` + tool-specific extras — or keep their
   monolith and just **report new sections** the repo has that they don't
4. If user's files match the repo structure, offer to add any missing sections
5. Other CLIs (Codex, Copilot, Gemini, Pi) can point at the same AGENTS.md —
   see the `unify-agents-md` skill for per-tool wiring

#### mcp.json

Claude Code does not read `~/.claude/mcp.json`; user-scope MCP servers live in
`~/.claude.json`. Never write that file directly. For each server in the
source file's `mcpServers`:
- Skip it only if a **user-scope** server with that name already exists
  (`claude mcp get <name>` shows its scope; never overwrite it). A project- or
  local-scope server of the same name does not count: it is unavailable in
  other projects, and Claude Code allows the same name at different scopes
- Otherwise ask, then register it:
  `claude mcp add-json <name> '<server JSON>' --scope user`
- Keep `${VAR}` references literal (single-quote the JSON) so tokens are
  expanded from the environment at startup and never written to disk
- Afterwards, tell the user to check the servers with `/mcp`

### 6. Apply Changes

For each approved file:

1. **Backup first**: Copy existing file to `~/.claude/.backup/YYYY-MM-DD/`
2. Write the new or merged content
3. Set appropriate permissions (`chmod +x` for `.sh` files)

```bash
# Create backup directory
BACKUP_DIR="$HOME/.claude/.backup/$(date +%Y-%m-%d)"
mkdir -p "$BACKUP_DIR"

# Backup existing file before overwriting
cp "$TARGET_FILE" "$BACKUP_DIR/$(basename $TARGET_FILE)"
```

### 7. Post-Install Customization

After all files are installed, prompt the user to customize:

**CLAUDE.md personal info:**
```
The installed CLAUDE.md has placeholder values. Update these:
- "Your Name" -> your actual name
- "your-github-username" -> your GitHub username
- "your-discord-username" -> your Discord handle
- "Teammate Name" / "teammate-github" / "teammate-discord" -> teammate info
```

**settings.json paths:**
```
Update the Read permission path:
- "Read(//home/<YOUR_USER>/.claude/**)" -> "Read(//home/<actual-username>/.claude/**)"
```

### 8. Generate Setup Document

After installation, write a setup guide to `<REPO_ROOT>/Docs/SETUP_GUIDE.md`. See `references/setup-guide-template.md` for the template.

### 9. Report

Present final summary:

```
Installation Complete
=====================
Installed:  N files (X new, Y merged, Z replaced)
Skipped:    M files (unchanged or user declined)
Backed up:  P files to ~/.claude/.backup/YYYY-MM-DD/

Files installed:
  NEW       agents/test-generator.md
  MERGED    settings.json (added 3 plugins, 5 permissions)
  REPLACED  output-styles/genui.md

Next steps:
  1. Customize CLAUDE.md with your personal info
  2. Set GITHUB_PERSONAL_ACCESS_TOKEN environment variable
  3. Restart Claude Code to load new config
  4. See Docs/SETUP_GUIDE.md for full setup instructions
```

## Important Notes

- **Never overwrite without asking** - Always show diff and get user approval
- **Always backup** - Create timestamped backups before any changes
- **Preserve user customizations** - Smart merge keeps user's personal settings
- **Skip private data** - Never install files that could contain private info from another user
- **Verify after install** - Confirm all files were written correctly
