# Every tool we use — a beginner's map

A catalog of the 241 tools, routines and settings behind this setup, generated from a read-only inventory of a working Windows + WSL machine (2026-12-13). Entries marked *(pattern)* describe an approach to build for yourself rather than something to download.

**How to read it.** *Starter* = install on day one. *Intermediate* = once you ship code every week. *Advanced* = when you run several agents and many repos.
*Needs* says which subscription or account a tool requires. Everything marked *Claude plan* works on Pro or Max with no other AI subscription.

Prefer clicking to reading? The same catalog is in the interactive Setup Studio page (`Docs/setup-studio/`), which turns your picks into a plan for `/getting-started`.

## At a glance

| Category | Starter | Intermediate | Advanced |
|---|---:|---:|---:|
| [Core setup](#core-setup) | 21 | 8 | 4 |
| [Security](#security) | 19 | 14 | 4 |
| [PR & shipping](#pr--shipping) | 4 | 7 | 7 |
| [Code review](#code-review) | 0 | 9 | 3 |
| [Scheduled routines](#scheduled-routines) | 4 | 5 | 12 |
| [Multi-model (Codex/Antigravity/Copilot)](#multi-model-codexantigravitycopilot) | 0 | 9 | 5 |
| [Docs & knowledge](#docs--knowledge) | 8 | 7 | 8 |
| [Writing & content](#writing--content) | 7 | 1 | 3 |
| [Environment](#environment) | 10 | 13 | 14 |
| [Business ops](#business-ops) | 2 | 3 | 4 |
| [Other](#other) | 5 | 8 | 13 |

## Core setup

### Starter

- **anthropic-agent-skills (marketplace)** — Anthropic's public skills repo published as a marketplace: document skills (Word, Excel, PowerPoint, PDF) and example skills.
  Needs: Claude plan · Get it: `/plugin marketplace add anthropics/skills`
  *Without it:* Needed for document-skills and example-skills.
- **Chameleon Labs plugin marketplace** — The owner's public plugin catalog. Adding it once lets you install docs-toolkit, repo-hygiene, humanizer, model-registry, yt-transcript, scan-source and others with one command each.
  Needs: Claude plan · Get it: `/plugin marketplace add Chameleon-Labs-LLC/plugins`
  *Without it:* Without it each skill must be copied by hand and never updates.
- **chameleon-labs (marketplace)** — The team's own plugin catalog: security scanning, docs, repo hygiene, humanizer, model registry, YouTube transcripts and more.
  Needs: Claude plan · Get it: `/plugin marketplace add Chameleon-Labs-LLC/plugins`
  *Without it:* It is the source of the in-house skills (land-pr, version-manager, repo-doctor, scan-source and others) that the house rules depend on.
- **Claude Code CLI** — Anthropic's command-line coding agent. It reads your code, runs commands and makes changes in a terminal. It is the main 'author' agent in this setup; every other CLI here is optional and mostly used to review its work.
  Needs: Claude plan · Get it: `Official installer from docs.claude.com (Claude Code). Verified version 2.1.340 on both Windows and WSL.`
  *Without it:* Without it nothing else in this catalog has a driver: the skills, hooks, council runner and routines are all launched from Claude Code sessions.
- **Claude desktop app** — The Claude app for Windows (and Mac). It hosts chat, Claude Code sessions with a side browser/preview pane, connectors (Gmail, Drive, etc.) and artifacts, all on the same Claude subscription.
  Needs: Claude plan · Get it: Download from claude.ai/download (or Microsoft Store). Installed as a Store package on this machine; version not checked.
  *Without it:* Beginners get a GUI for Claude Code plus connectors and interactive artifacts (the proposed beginner catalog page would be published there) without living in a terminal.
- **claude-code-setup** — Looks at a codebase and recommends hooks, skills, MCP servers and subagents that would help.
  Needs: Claude plan · Get it: `/plugin install claude-code-setup@claude-plugins-official`
  *Without it:* A useful first step for a newcomer's own repo; /getting-started covers similar ground.
- **claude-config-skills** — The house skill set in one plugin. Start with /getting-started, an interview that checks your setup, adapts to which subscriptions you have, and installs the rest.
  Needs: Claude plan · Get it: `/plugin marketplace add lelandg/.claude_code then /plugin install claude-config-skills@lelandg-claude-config`
  *Without it:* The single entry point for a new developer copying this way of working.
- **claude-plugins-official (marketplace)** — Anthropic's official plugin catalog. Claude Code knows it out of the box, so you can install any plugin from it by name.
  Needs: Claude plan · Get it: `Built in. If it is missing: /plugin marketplace add anthropics/claude-plugins-official`
  *Without it:* Most of the plugins below come from here. Without it, nothing installs by short name.
- **claude.ai plugin directory (synced plugins)** — Plugins you add in the claude.ai web app (Customize > Plugins, including your own uploads) sync down to Claude Code automatically. Nothing to install in the terminal.
  Needs: Claude plan · Get it: `claude.ai > Customize > Plugins > Browse, then add. They show up in Claude Code at the next start`
  *Without it:* The easiest route for beginners: no commands, and the same plugins follow you to every machine signed in to the account.
- **getting-started** — An interview-style onboarding guide for people new to Claude Code. It asks one question at a time about your plan and other AI subscriptions, checks your setup only with your permission, suggests tools from the owner's open-source catalog, and gives you a personalized HTML action plan.
  Needs: Claude plan · Get it: `Copy claude/skills/getting-started from github.com/lelandg/.claude_code into ~/.claude/skills/`
  *Without it:* Beginners otherwise face hundreds of plugins and skills with no guidance on which few to install first.
- **git** — Version control. Two separate installs with separate global configs, each needing the global hooks path set. Git Bash also provides the POSIX shell the hooks and Claude's Bash tool use on Windows.
  Needs: Free tool · Get it: winget install Git.Git (Windows); sudo apt install git (WSL/Linux); macOS: xcode-select --install or brew install git
  *Without it:* Without git there is no history, no branches, no pull requests, and nothing for the reviewers or secret scanner to check.
- **install-claude-config** — Installs the shared Claude Code configuration (agents, skills, output styles, instructions, settings, MCP servers) into your ~/.claude folder. It shows a diff and asks before each change, so you keep your own customizations.
  Needs: Claude plan · Get it: `Clone github.com/lelandg/.claude_code and run the skill from that repo`
  *Without it:* Copying config by hand overwrites your own settings or misses pieces that other pieces depend on.
- **Instructions reference library (~/.claude/instructions/)** — A folder of about 13 detailed rule files (credentials, git workflow, landing and versioning, PR review, security scanning, package age, runbook standards, file dispositions, plan templates, GitHub issues, environment, file operations, model delegation). The short global AGENTS.md points into them, and each one counts as a binding rule for the agent.
  Needs: Free tool · Get it: `Copy claude/instructions from github.com/lelandg/.claude_code. Skip any *.bak-* files.`
  *Without it:* AGENTS.md only gives one-line summaries and says 'read that file first'. Without the library, agents cannot follow the real procedures for scanning, landing, reviews or credentials, and beginners get the pointers without the rules.
- **lelandg-claude-config (marketplace)** — The public mirror of this whole Claude Code setup, packaged as a marketplace with one plugin (claude-config-skills) that starts with /getting-started.
  Needs: Claude plan · Get it: `/plugin marketplace add lelandg/.claude_code`
  *Without it:* It is the main way a new developer gets the house skills and the Getting Started concierge.
- **Mirror MCP templates (claude/mcp.example.json and claude/mcp.json)** — In the public config mirror: mcp.example.json is the one recommended starter server (hosted GitHub); mcp.json is an example list to review before copying. Claude Code does not read these files directly; you register each server with 'claude mcp add-json'.
  Needs: Free tool · Get it: `https://github.com/lelandg/.claude_code (README 'mcp.json' section)`
  *Without it:* Copying the files into ~/.claude does nothing; beginners must register servers with the CLI and check them in /mcp.
- **Per-repo AGENTS.md security rules (+ SECURITY.md, CONTRIBUTING.md)** — A short rules block in each repo's AGENTS.md: never --no-verify, never add a suppression to pass a check, never pull_request_target, pin actions to SHAs, lowest fixed version. It also names the repo's reviewers (e.g. 'CodeRabbit').
  Needs: Free tool · Get it: Copy the template's 'Security rules' block into your AGENTS.md (create one if missing); CLAUDE.md can just contain '@AGENTS.md'.
  *Without it:* Every agent CLI reads AGENTS.md first; it is how a repo tells the agent which reviewer to wait for and what never to do.
- **Planning workflow: brainstorming + writing-plans skills and plan-templates.md** — For new work, the superpowers brainstorming skill turns an idea into a design and writing-plans turns that design into a step-by-step checklist. The plan file follows the template in plan-templates.md and is committed before any helper agent starts coding.
  Needs: Claude plan · Get it: /plugin install superpowers (Claude Code plugin marketplace), then copy plan-templates.md from the public mirror .claude_code/claude/instructions.
  *Without it:* If the plan is not committed, subagents work from an untracked file that can be lost or that differs between sessions, and there is no record of what was meant to be built.
- **Python (runtime for the house tools)** — Runs all the helper tools above (council, runbook, lander, version tool, new-repo, repo-doctor), which use only the standard library, no extra packages.
  Needs: Free tool · Get it: `winget install Python.Python.3.12 (or newer supported line); sudo apt install python3`
  *Without it:* Without it none of the shipping, review or runbook tools run.
- **remember** — Keeps a running memory: it summarizes your sessions into daily logs so Claude knows what you did yesterday.
  Needs: Claude plan · Get it: `/plugin install remember@claude-plugins-official`
  *Without it:* Context is lost between sessions.
- **Shared house rules (~/.config/agents/AGENTS.md)** — One plain-text rules file every AI agent on the machine follows: security rules, git/branch hygiene, when to merge, review requirements. Claude Code imports it from ~/.claude/CLAUDE.md with an @ line; the other CLIs get copies.
  Needs: Free tool · Get it: Copy from github.com/lelandg/.claude_code and replace the person-specific rules with your own; keep it under 21 KB.
  *Without it:* Without one shared file, each CLI behaves differently (one force-pushes, one skips reviews). It must stay under ~21 KB because agy silently truncates a rule file at 22,035 bytes.
- **superpowers** — A disciplined way of working: brainstorm before building, write a plan, test-first development, systematic debugging, parallel sub-agents, verification before claiming done, and requesting/receiving code review (15 skills).
  Needs: Claude plan · Get it: `/plugin install superpowers@claude-plugins-official`
  *Without it:* Without it agents jump straight to code, skip tests, and claim success without checking.

### Intermediate

- **project-init** — Scaffolds a new project (Next.js SaaS, Python tool or library) with folders, CLAUDE.md, .gitignore, .env.example and IDE setup.
  Needs: Claude plan · Get it: `Copy from github.com/lelandg/.claude_code and replace YourCompany conventions with your own`
  *Without it:* Each new project starts with a different, incomplete layout.
- **Claude Docs and Claude Code Remote connectors** — First-party claude.ai connectors: Claude Docs creates shareable living documents; Claude Code Remote lets one session read what your cloud Claude Code sessions said or whether they finished.
  Needs: Claude plan · Get it: `claude.ai > Settings > Connectors`
  *Without it:* Useful for sharing write-ups and supervising cloud sessions; not required for core coding.
- **claude-community (marketplace)** — Anthropic's community plugin catalog (third-party plugins such as html-plan).
  Needs: Claude plan · Get it: `/plugin marketplace add anthropics/claude-plugins-community`
  *Without it:* Required for html-plan.
- **googlechrome (marketplace)** — Google Chrome team's marketplace containing the modern-web-guidance plugin.
  Needs: Claude plan · Get it: `/plugin marketplace add GoogleChrome/modern-web-guidance`
  *Without it:* Required for modern-web-guidance.
- **Per-CLI rule copies (Codex / Copilot / agy AGENTS.md, GEMINI.md)** — Each non-Claude CLI reads its global rules from its own path: ~/.codex/AGENTS.md, ~/.copilot/copilot-instructions.md, ~/.gemini/AGENTS.md. On WSL these are symlinks to the shared file; on Windows they are regenerated copies. ~/.gemini/GEMINI.md contains only an '@AGENTS.md' import line plus a note, so Gemini CLI gets the same rules.
  Needs: Free tool · Get it: WSL/Mac/Linux: `ln -s ~/.config/agents/AGENTS.md <path>`; Windows: let agent-config-sync regenerate copies.
  *Without it:* Each CLI only reads its own path; if a copy is missing, that CLI runs with no house rules at all (no Sol ban, no secret rules).
- **runbook queue hook (SessionStart)** — At the start of every Claude Code session, prints the list of runbook items that are waiting for an agent in the current repo, with how long each has waited. Read-only and silent when the queue is empty.
  Needs: Free tool · Get it: `Clone the public lelandg/runbook repo and add a SessionStart hook: python <runbook>/queue_hook.py`
  *Without it:* Without it, work the human handed back to an agent sits unnoticed for days because no session looks at the queue.
- **skill-creator** — Create and improve your own skills, and test how well they trigger.
  Needs: Claude plan · Get it: `/plugin install skill-creator@claude-plugins-official`
  *Without it:* The way to package your own repeatable workflows.
- **Working-tree dispositions ledger (file-dispositions.md)** — A table of your standing answers about leftover files in a repo: commit it, gitignore it, leave it alone, or ask. Agents check it before cutting a new branch so they stop asking the same question, and they add a row whenever you answer a new one.
  Needs: Free tool · Get it: Start from an empty template: a 'Global patterns' table and the four disposition words (commit, gitignore, leave, ask). Your own rows build up as you answer.
  *Without it:* Without it, unrelated work-in-progress or local-only snapshot commits leak into PRs (this has happened), or the agent stops to ask about the same scratch files every session.

### Advanced

- **agent-sdk-dev** — Kit for building apps with the Claude Agent SDK.
  Needs: Claude plan · Get it: `/plugin install agent-sdk-dev@claude-plugins-official`
  *Without it:* Only for Agent SDK projects.
- **mcp-server-dev** — Skills for designing and building MCP servers.
  Needs: Claude plan · Get it: `/plugin install mcp-server-dev@claude-plugins-official`
  *Without it:* Only for MCP server authors.
- **plugin-dev** — Toolkit for writing your own Claude Code plugins (hooks, MCP, commands, agents).
  Needs: Claude plan · Get it: `/plugin install plugin-dev@claude-plugins-official`
  *Without it:* Only for plugin authors.
- **unify-agents-global-git-config workflow** — A saved multi-agent workflow script (phases: canon, scan, compare, unify, apply, verify, publish) that does the heavy lifting for the command above: one agent per repo scans, another applies in a worktree, an independent one verifies before anything is pushed.
  Needs: Claude plan · Get it: `Copy from lelandg/.claude_code claude/workflows/ into ~/.claude/workflows/`
  *Without it:* Changing dozens of repos by hand is slow and error-prone; the verify phase stops unchecked commits from being pushed.

## Security

### Starter

- **.gitattributes (LF line endings for hooks)** — Tells git to keep the hook scripts' line endings as Unix LF, even on Windows checkouts.
  Needs: Free tool · Get it: `Copy from the template; merge if the repo already has one.`
  *Without it:* sh fails on CRLF line endings, which would break the hooks on Windows.
- **config-secrets-guard (PreToolUse hook)** — A small Python script that runs before every shell command, file read or search an AI agent makes. If the command would print a secret (a .env or config.yaml file, a full environment dump, AWS calls that return secret values) or make a live-money Stripe change, it blocks the command before anything is shown.
  Needs: Free tool · Get it: Copy claude/tools/config-secrets-guard.py from the public lelandg/.claude_code repo to ~/.claude/tools/ and add a PreToolUse hook with matcher Bash|Read|Grep|PowerShell in ~/.claude/settings.json (python on Windows, python3 on WSL). Self-test: claude/tools/test-config-secrets-guard.py
  *Without it:* Without it, one 'cat config.yaml' or 'env' from an agent can put API keys and passwords into a chat transcript that may be logged or shared. It was created after exactly that happened.
- **Dependabot (dependabot.yml + alerts + security updates)** — GitHub's free bot that opens pull requests to update dependencies. Configured for grouped weekly minor/patch updates with a 7-day cooldown, GitHub Actions on by default, npm/pip blocks ready to uncomment. Two repo settings (alerts, security updates) must be switched on separately.
  Needs: Free tool · Runs: GitHub: weekly version updates; security updates on new advisories · Get it: Copy the file, uncomment your ecosystems, then 'gh api -X PUT repos/OWNER/REPO/vulnerability-alerts' and 'gh api -X PUT repos/OWNER/REPO/automated-security-fixes' (needs owner go-ahead).
  *Without it:* Without it, SHA-pinned actions never update and fixes arrive late. 'No Dependabot PR' never means 'no vulnerability': read the alert list too.
- **Dependabot alerts and security updates** — GitHub's free, always-on service that watches your dependencies and opens pull requests when a vulnerability fix is available. The house rule is to check the open alerts list (not just PRs) before every PR.
  Needs: Free tool · Get it: Repo Settings > Code security > enable Dependabot alerts and security updates; commit a .github/dependabot.yml (template in secure-repo-template)
  *Without it:* Without it you only learn about vulnerable dependencies when you happen to scan; alerts are the source of truth even when no PR was opened.
- **Dependabot weekly version updates (dependabot.yml)** — GitHub's free dependency bot. The template config proposes grouped minor/patch updates weekly with a 7-day cooldown on new releases; security-fix PRs come immediately (enabled in repo Settings).
  Needs: Free tool · Runs: GitHub Dependabot: weekly, Monday 07:30 Etc/UTC for version updates; security updates on advisory publication. · Get it: Copy .github/dependabot.yml from secure-repo-template and turn on Dependabot alerts + security updates in Settings > Code security.
  *Without it:* Without it outdated and vulnerable dependencies pile up silently.
- **Fail-closed secret-scanning git hooks (Scripts/githooks)** — Shell scripts git runs before every commit, automatic merge commit and 'git am'. They scan what you are about to commit with gitleaks and refuse the commit if a password or key is found, or if the scanner is missing or broken. They chain to any repo-local hooks and can optionally run Snyk.
  Needs: Free tool · Get it: Install gitleaks, then 'sh Scripts/githooks/install.sh' (global, copies to ~/.githooks) or 'sh Scripts/githooks/install.sh --repo' (this repo only). Run the global install once in each runtime (WSL and Git Bash) you commit from. Test: 'sh Scripts/githooks/test-pre-commit.sh'.
  *Without it:* CI only sees a secret after it is pushed into history; the hook is the only gate that stops it first, and with an admin bypass it is the only preventive gate at all.
- **gitleaks** — Scans code and git history for passwords, API keys and other secrets that should never be committed. Runs automatically on every commit and fails closed (a scan error blocks the commit too).
  Needs: Free tool · Get it: winget install Gitleaks.Gitleaks; Linux/WSL: release binary from https://github.com/gitleaks/gitleaks/releases into ~/.local/bin; brew install gitleaks
  *Without it:* A leaked key in history must be rotated and can be abused within minutes of a push; once committed, removing it later does not clear the history.
- **Global git hooks (secret gate)** — Machine-wide git hooks. Before every commit, merge commit or applied patch they run gitleaks on what is about to be committed and refuse the commit if a secret is found or if the scan itself fails. They also run an optional Snyk dependency check when a package manifest's dependencies change. Other hooks just pass through to any repo-local hook.
  Needs: Free tool · Get it: From lelandg/.claude_code: sh tools/githooks/install.sh (on WSL also used by Windows git: pass a /mnt/<drive>/ destination); self-test: sh tools/githooks/test-pre-commit.sh. Needs gitleaks on PATH; snyk and node optional
  *Without it:* CI scanning only reports a secret after it is already in git history. This is the only gate that stops it before the commit, and it is what makes committing docs straight to main safe.
- **npm audit** — Built into npm: checks a JavaScript project's installed packages for known vulnerabilities. Paired with a 7-day minimum package age setting in ~/.npmrc so brand-new (possibly hijacked) package versions are not installed automatically.
  Needs: Free tool · Get it: `winget install OpenJS.NodeJS.LTS (includes npm); add min-release-age=7 to ~/.npmrc (needs npm 11.10+)`
  *Without it:* JavaScript supply-chain attacks are common; audit finds known holes and the age floor blocks freshly published malicious versions.
- **npm audit / npm audit signatures** — Built-in npm commands: 'npm audit' reports high/critical vulnerabilities in the lockfile; 'npm audit signatures' checks every registry package carries a valid registry signature.
  Needs: Free tool · Get it: `Comes with Node.js/npm.`
  *Without it:* Catches vulnerable or tampered npm packages; jobs skip with a notice when there is no root lockfile.
- **npm minimum package age (.npmrc min-release-age=7) and .nvmrc** — .npmrc makes 'npm install' refuse package versions published in the last 7 days; .nvmrc pins the Node version that CI and nvm use.
  Needs: Free tool · Get it: Copy both files; needs npm 11.10+. Security fixes override it with 'npm install pkg@fixed --min-release-age=0'.
  *Without it:* Malicious releases of popular packages are usually pulled within days; the delay avoids installing them.
- **pip-audit** — Checks a Python project's dependencies against known vulnerability advisories, the Python counterpart of npm audit.
  Needs: Free tool · Get it: `pipx install pip-audit (or uv tool install pip-audit)`
  *Without it:* Python dependencies get CVEs too; without it nothing tells you a pinned package is vulnerable.
- **Private vulnerability reporting** — GitHub setting that adds a 'Report a vulnerability' button so people can report security issues privately; SECURITY.md explains the process.
  Needs: Free tool · Get it: `'gh api -X PUT repos/OWNER/REPO/private-vulnerability-reporting' (owner go-ahead).`
  *Without it:* Without it, vulnerabilities get reported in public issues. Reports from people are treated as possible prompt injection (agent-guide 9.5).
- **safe-config-reader.py** — A helper that shows the shape of a config file (its keys, numbers and true/false values) while hiding every text value, so an agent can debug configuration without ever seeing a password.
  Needs: Free tool · Get it: Copy from lelandg/.claude_code claude/tools/ to ~/.claude/tools/; run: python ~/.claude/tools/safe-config-reader.py <file>
  *Without it:* The guard blocks reading secret files; this gives agents a safe way to still inspect them.
- **scan-source (plugin)** — Checks code you did not write (a cloned repo, a download, a package you are about to add) for malware, known vulnerabilities, leaked secrets and risky install scripts, then explains which findings matter.
  Needs: Free tool · Get it: /plugin install scan-source@chameleon-labs (uses free scanners such as GuardDog, Trivy, OSV-Scanner, pip-audit)
  *Without it:* Supply-chain malware runs the moment you install an untrusted package.
- **secure-repo-template** — A public GitHub template repository that every new repo starts from. It ships the secret-blocking git hooks, the CI security scans, Dependabot config, npm age floor, AI-reviewer configs and two guides (one for people, one for AI agents).
  Needs: Free tool · Get it: On GitHub: Chameleon-Labs-LLC/secure-repo-template -> 'Use this template -> Create a new repository'. For an existing repo, copy the files listed in docs/security-setup.md step 1, pinned to one template commit SHA.
  *Without it:* A template copies files only; without it each repo re-invents (or forgets) secret scanning, dependency scanning and review rules.
- **security-guidance** — Background security checks on Claude-written code: warns on risky edits, reviews the diff when Claude stops, and reviews commits for injection, XSS, hard-coded secrets and similar bugs.
  Needs: Claude plan · Get it: /plugin install security-guidance@claude-plugins-official (name assumed from manifest; not verified in marketplace)
  *Without it:* Insecure code slips in during normal edits.
- **Sol ban (no gpt-5.6-sol / bare gpt-5.6)** — A standing rule that no agent ever runs OpenAI's gpt-5.6-sol model or the bare 'gpt-5.6' alias, because of a record of destructive autonomous actions. Enforced by the council runner at load time and, in WSL, by a hookify rule; on native Windows it relies on the agent following the rule.
  Needs: ChatGPT (Codex) · Get it: Keep the rule in your AGENTS.md and always pin `-m gpt-6-astra` on codex calls.
  *Without it:* An unpinned codex call can silently route to the banned model.
- **User-level npm 7-day package-age floor (~/.npmrc min-release-age=7)** — One line in your home .npmrc stops npm from installing any package version published less than 7 days ago. This protects you from freshly hijacked packages. To install a real security fix right away, override it once with --min-release-age=0.
  Needs: Free tool · Get it: Run: npm config set min-release-age 7 --location=user (needs npm 11.10.0 or later). Per-package exclusions (min-release-age-exclude) need npm 11.17.0 or later.
  *Without it:* The per-repo .npmrc only protects that repo. Without the user-level file, any other project or ad-hoc install can pull a compromised version published within the last few days. Note that npm ci ignores the floor, so the committed lockfile is still the real gate.

### Intermediate

- **claude-security** — A team of security agents that maps your code, hunts for exploitable flaws, challenges each finding, and helps fix them; includes scan, triage, threat-model and attack-surface skills.
  Needs: Claude plan · Get it: `/plugin install claude-security@claude-plugins-official`
  *Without it:* Vulnerabilities reach production unnoticed.
- **CODEOWNERS for security-sensitive paths** — A .github/CODEOWNERS file that makes the owner's review mandatory for workflows, hooks, scanner ignore files, .npmrc and reviewer configs.
  Needs: Free tool · Get it: Create .github/CODEOWNERS with '/.github/ @your-login' (and the recommended extra lines), then turn on 'Require review from Code Owners' in the ruleset.
  *Without it:* A pull request can edit the workflow to skip its own scans (a skipped job counts as passing); only required review of .github/ stops that.
- **GitGuardian Security Checks (GitHub App)** — A free GitHub App that scans every pull request for leaked secrets and shows the result as a PR check. If it flags something that is clearly not a secret, you mark it as a false positive on the check page and the check becomes 'skipped'. A real secret is never marked: rotate it and set the PR back to draft.
  Needs: Free tool · Runs: On every PR push · Get it: `Install the GitGuardian app from the GitHub Marketplace (free tier) on your account or org.`
  *Without it:* It is a server-side secret check that catches what slips past the local hook. Without the false-positive procedure, agents either leave PRs blocked or mark real secrets without thinking.
- **Global git hooks folder (core.hooksPath)** — One shared folder of git hooks (small scripts git runs automatically on commit/push) that every repository on the machine uses. The pre-commit hook scans each commit for leaked secrets and, when dependencies change, checks them with Snyk; the other hooks just hand off to a repo's own hooks.
  Needs: Free tool · Get it: Copy Scripts/githooks from https://github.com/Chameleon-Labs-LLC/secure-repo-template to a folder, then git config --global core.hooksPath <that folder>; self-test with sh Scripts/githooks/test-pre-commit.sh
  *Without it:* It is the only gate that stops a secret before it enters git history; server-side scans only find it after it has already been pushed. Never skip it with --no-verify.
- **hookify** — Lets you create simple rules (hooks) that block or warn on unwanted agent actions, such as a dangerous command, without writing code.
  Needs: Claude plan · Get it: `/plugin install hookify@claude-plugins-official`
  *Without it:* Agents repeat a harmful action that a rule could have stopped.
- **hookify plugin** — Official Claude Code plugin that lets you write simple rule files (markdown with a pattern) that warn about or block certain commands, without writing hook code.
  Needs: Claude plan · Get it: `/plugin install hookify@claude-plugins-official`
  *Without it:* It is the engine the block-unpinned-codex-rescue rule runs on.
- **hookify rule: block-unpinned-codex-rescue** — Blocks any 'codex exec' or Codex rescue command that names the banned gpt-5.6-sol model (or the bare gpt-5.6 alias), and tells the agent to use gpt-6-astra instead. Comes with a test script.
  Needs: ChatGPT (Codex) · Get it: Copy from lelandg/.claude_code claude/hookify-rules/ and symlink into a project's .claude/ folder; test with bash ~/.claude/hookify-rules/test-codex-guard.sh
  *Without it:* The Sol model has a record of destructive autonomous actions; this is the only automatic stop. On native Windows there is no equivalent rule, so the ban relies on the agent following instructions.
- **new-repo** — Creates every new repository the safe way: private, from a secure template, with settings applied and code arriving through a PR. Can also adopt a local-only folder onto GitHub after scanning its history for leaked secrets.
  Needs: Free tool · Get it: Copy claude/skills/new-repo from github.com/lelandg/.claude_code. Needs gh and gitleaks; point it at your own template repository.
  *Without it:* New repos start public or without secret scanning and branch protection.
- **new_repo.py (new-repo skill)** — Creates a new GitHub repository the safe way: private by default, from the secure starter template, with security settings applied. 'adopt' puts a local-only project on GitHub after a full-history secret scan; 'check' audits an existing repo's settings.
  Needs: Free tool · Get it: Copy claude/skills/new-repo from https://github.com/lelandg/.claude_code; python new_repo.py check OWNER/NAME (read-only until --apply). Template: https://github.com/Chameleon-Labs-LLC/secure-repo-template
  *Without it:* Repos created by hand miss Dependabot, branch rules and reviewer setup, or get pushed with all code in one commit no reviewer saw.
- **osv-scanner** — Google's free tool that checks your lockfiles and manifests (package-lock.json, requirements, pyproject) against the public vulnerability database and lists known-vulnerable dependencies.
  Needs: Free tool · Get it: winget install Google.OSVScanner; Linux/WSL: release binary from https://github.com/google/osv-scanner/releases; brew install osv-scanner
  *Without it:* Without it, a dependency with a published CVE ships unnoticed; the house rule is to apply the fixed version in the same session it is found.
- **runbook repo git hooks (template secret gate)** — The per-repository version of the secret gate that ships with repos made from the secure template: gitleaks on the staged changes for commits, automatic merges and git am, plus warn-only Snyk checks. Has its own installer and a self-test.
  Needs: Free tool · Get it: In a repo that has Scripts/githooks: sh Scripts/githooks/install.sh (all repos) or --repo (this repo only); test: sh Scripts/githooks/test-pre-commit.sh. Same files come from Chameleon-Labs-LLC/secure-repo-template
  *Without it:* Lets a single repo carry its own fail-closed secret scan even on a machine without the global hooks.
- **Snyk CLI (snyk test / snyk code test)** — Commercial scanner with a free tier: 'snyk test' checks dependencies when a commit changes them, and 'snyk code test' does static analysis of your own source for security bugs (injection, unsafe file access). Free tier has a monthly test cap, so it is run sparingly.
  Needs: Free tool · Get it: Installer from https://docs.snyk.io/snyk-cli/install-or-update-the-snyk-cli (or npm install -g snyk), then snyk auth
  *Without it:* Catches vulnerable dependencies with fixes available and security bugs in your own code that the free dependency scanners cannot see.
- **snyk-code-pr.sh** — A wrapper that runs Snyk Code once per branch, right before a pull request opens, and skips the scan when nothing scannable changed. It remembers results per commit so the monthly Snyk allowance is not wasted. Exit 3 means it did not scan and must not be reported as a pass.
  Needs: Free tool · Get it: `Installed by tools/githooks/install.sh; run: sh ~/.githooks/snyk-code-pr.sh [-C <repo>] [<base ref>]`
  *Without it:* Running Snyk Code on every commit used up the monthly quota in a week, after which nothing was scanned at all.
- **uv / pip package-age pattern (--exclude-newer)** — Python has no global setting for the 7-day rule. With uv you pass --exclude-newer set to a date 7 days ago, so uv ignores newer releases. For pip and poetry you check publish dates by hand.
  Needs: Free tool · Get it: uv pip install --exclude-newer=<UTC timestamp 7 days ago> <pkg>  (uv is free; winget astral-sh.uv or the official installer)
  *Without it:* Without it, Python installs have no supply-chain delay at all, so the house 7-day rule is only a convention.

### Advanced

- **Codex hooks (config-secrets-guard on Codex)** — A Codex PreToolUse hook that runs the same config-secrets-guard.py script Claude Code uses, blocking shell or file reads that would expose secret-bearing config files.
  Needs: ChatGPT (Codex) · Get it: `Copy hooks.json shape and the guard script from the public .claude_code mirror; adjust the python path.`
  *Without it:* Without it, a Codex session could cat a .env or credentials file into a log or transcript.
- **config-secrets-guard Pi extension** — A TypeScript port of the secret guard for the Pi agent CLI.
  Needs: Free tool · Get it: `Copy claude/tools/config-secrets-guard.pi.ts from lelandg/.claude_code into ~/.pi/agent/extensions/`
  *Without it:* Only needed if you use Pi. The script's own header says the 2026-10-23 additions (AWS, Stripe, env-dump blocks) are not yet ported, so it is weaker than the Python guard.
- **Scanner-suppression ledger (expiring accept entries)** — Rule: you may silence a scanner finding only when it has no fix and cannot be reached. Even then you must write a ledger entry with the reachability evidence, the condition that clears it, and an expiry of about 30 days, and recheck it at each renewal.
  Needs: Free tool · Get it: Adopt the four-tier rule from security-scanning.md. No shared ledger file or template exists yet, so each repo has to decide where its entries go.
  *Without it:* Without an expiring record, silenced findings stay silenced forever and nobody checks again whether they have become reachable.
- **zizmor** — Security linter for GitHub Actions workflows. In this setup it fails only on known-vulnerable actions, impostor commits and actions not pinned to a full commit SHA.
  Needs: Free tool · Get it: pipx install zizmor, or brew install zizmor; CI: digest-verified release binary as in secure-repo-template security.yml
  *Without it:* A compromised or misconfigured workflow can leak every repo secret (the classic pull_request_target and tj-actions compromises).

## PR & shipping

### Starter

- **commit-commands** — Slash commands to commit, push and open a pull request, and to clean up branches that were deleted on GitHub.
  Needs: Free tool · Get it: `/plugin install commit-commands@claude-plugins-official`
  *Without it:* Gives one-step, consistent commits and PRs instead of hand-typed git commands.
- **GitHub CLI (gh)** — Command-line access to GitHub: create repos, open draft pull requests, read review comments, list Dependabot alerts. Agents use it for nearly every GitHub step.
  Needs: Free tool · Get it: winget install GitHub.cli; Linux: https://github.com/cli/cli/blob/trunk/docs/install_linux.md; brew install gh; then gh auth login
  *Without it:* The landing tool, new-repo tool and Dependabot sweep all call gh; without it agents cannot open or finish PRs.
- **GitHub MCP server (hosted, api.githubcopilot.com)** — Lets Claude read and act on GitHub (issues, pull requests, files, Actions) through GitHub's official hosted MCP endpoint. MCP (Model Context Protocol) is the plug-in standard that gives an AI agent extra tools.
  Needs: Free tool · Get it: claude mcp add-json github '{"type":"http","url":"https://api.githubcopilot.com/mcp/","headers":{"Authorization":"Bearer ${GITHUB_PERSONAL_ACCESS_TOKEN}"}}' --scope user  (set GITHUB_PERSONAL_ACCESS_TOKEN in your environment first; never paste the token into the command)
  *Without it:* Without it the agent can still use the gh CLI, but has no structured GitHub tools; the mirror README marks the older npm package @modelcontextprotocol/server-github (still in the owner's mcp.json) as archived and unmaintained, so new users should use the hosted endpoint.
- **Standard GitHub issue labels and needs-info / test flow** — Four labels every repo should have: needs-info (waiting on the reporter), test (fixed and ready to verify), no-agent (bots skip this issue), agent-investigated (added by an issue bot). After a fix, comment on the issue, label it test, and close it once verified.
  Needs: Free tool · Get it: gh label create needs-info --color FF6F00; gh label create test --color 77FFAC; gh label create no-agent --color 6E7781
  *Without it:* The issue workflow tells agents to apply these labels. On a repo without them, labeling fails, and nobody can tell which issues are waiting on the reporter or ready to test.

### Intermediate

- **Branch ruleset 'default branch: PR + security checks'** — A GitHub ruleset on the default branch: no deletion or force-push, changes only through a pull request, and seven required checks (gitleaks, osv-scanner, zizmor, npm audit, npm audit signatures, hook test suite, shellcheck), plus code-owner review and stale-approval dismissal.
  Needs: Free tool · Get it: GitHub Settings -> Rules -> Rulesets, or the 'gh api -X POST repos/OWNER/REPO/rulesets' command in agent-guide.md 7.3. Private repos depend on GitHub plan. Owner's go-ahead required.
  *Without it:* A failing check that does not block merging is only a warning. An admin bypass skips all required checks, which is why the house rules forbid --admin.
- **github** — GitHub's official MCP server: issues, PRs, code search from inside Claude.
  Needs: Free tool · Get it: `/plugin install github@claude-plugins-official`
  *Without it:* Disabled here because the gh CLI does the same work; an alternative for people who do not use gh.
- **land-pr** — Finishes pull requests: sorts every open PR by readiness, and for ready ones bumps the version, checks CI, merges, tags, and closes outdated auto-fix drafts. Read-only until you add --apply.
  Needs: Claude plan · Get it: `/plugin install repo-hygiene@chameleon-labs; needs the gh CLI signed in`
  *Without it:* Open PRs pile up and finished work never reaches main.
- **PR lander (pr_tool.py, land-pr skill)** — Finishes pull requests: classifies every open PR, and for a ready one bumps the version, waits for checks, merges, tags and cleans up the branch. Also checks CodeRabbit's hourly review allowance. Read-only unless you add --apply.
  Needs: Free tool · Get it: Copy claude/skills/land-pr from https://github.com/lelandg/.claude_code into ~/.claude/skills; run python pr_tool.py status --repo OWNER/NAME
  *Without it:* Without it PRs pile up half-finished (37 were open at one point, 17 already green), and version numbers collide between PRs.
- **repo-hygiene (plugin)** — Keeps each repo's agent setup healthy: version-manager (version bumps and changelogs), land-pr (finish and merge PRs), repo-doctor (audit), claude-md-optimizer, unify-agents-md.
  Needs: Claude plan · Get it: `/plugin install repo-hygiene@chameleon-labs`
  *Without it:* Versioning, merging and instruction files drift without them.
- **version-manager** — Bumps a project's version and writes the changelog entry, automatically finding where the version number lives (package.json, pyproject, VERSION file, etc.). Dry-run by default.
  Needs: Claude plan · Get it: `/plugin install repo-hygiene@chameleon-labs`
  *Without it:* Version numbers and changelogs drift out of step with the code.
- **version_tool.py (version-manager skill)** — Finds where a project keeps its version number (package.json, pyproject, VERSION file and so on), bumps it, and writes the changelog entry. Has a one-time 'backfill' to repair old history. Dry run unless --apply.
  Needs: Free tool · Get it: Copy claude/skills/version-manager from https://github.com/lelandg/.claude_code; python version_tool.py --repo <path> check
  *Without it:* Hand-edited version numbers go stale or conflict; the lander calls this at merge time so only one PR claims each version.

### Advanced

- **'no-ai-review' / 'no-greptile' labels** — GitHub labels that skip AI review on one PR. They must exist in the repo and be on the PR when it opens.
  Needs: Free tool · Get it: `gh label create no-ai-review -c ededed -d "Skip all automated AI code review on this PR" --force`
  *Without it:* 'gh pr create --label' fails and no PR is created if the label does not exist.
- **/feature-team** — For big multi-part work: runs a plan task by task with a fresh sub-agent each time, a spec review and a quality review after each task, cheap models for simple edits and stronger ones for harder work, then a single build, the review council, and a PR. Says to skip itself for small work.
  Needs: Claude plan · Get it: `Copy from lelandg/.claude_code claude/commands/ into ~/.claude/commands/; needs the superpowers plugin`
  *Without it:* Keeps large changes reviewed step by step and avoids wasting the most expensive model on mechanical edits.
- **Agent test environment (pattern)** — A separate copy of your app, with its own database and fake test accounts, that the AI agent may build, reset and tear down on its own. Large or risky changes (framework upgrades, auth, migrations) are tested there end to end before they merge, and production is never used for that testing.
  Needs: Other paid account · Get it: Create a staging deployment of your app with its own database, no production secrets, password protection, and a smoke-test command the agent can run.
  *Without it:* The shipping rules require an end-to-end run for new features, auth, billing, migrations and infrastructure changes. Without a dedicated test environment the agent must either skip that gate or test against production, which can break live data.
- **github-stacked-prs** — Splits a feature too big for one review into a chain of smaller pull requests that build on each other (stacked PRs).
  Needs: Free tool · Get it: `Copy from github.com/lelandg/.claude_code claude/skills/github-stacked-prs`
  *Without it:* Huge PRs get poor reviews and long merge delays.
- **gitlab** — GitLab integration: merge requests, pipelines, issues.
  Needs: Free tool · Get it: `/plugin install gitlab@claude-plugins-official`
  *Without it:* Only for GitLab users.
- **PR-owner ledger (pattern)** — A running log where the hourly PR-owner routine writes, for each run, what it landed, what it left open and why. Agents read it before touching a PR so they do not repeat an approach that already failed.
  Needs: Claude plan · Runs: Written by the PR-owner routine on each run · Get it: `Template: a file headed '# PR owner ledger'; the routine appends one section per run.`
  *Without it:* Orphaned PRs need an owner with memory. Without the log, the routine retries the same failing fixes every hour.
- **unify-agents-global-git-config** — Makes git and commit rules identical across all your repos: scans every repo, shows conflicts as a few questions, then applies one managed block per repo through each repo's normal commit/PR rules.
  Needs: Claude plan · Get it: Copy from github.com/lelandg/.claude_code claude/skills/unify-agents-global-git-config (uses a Workflow script under ~/.claude/workflows)
  *Without it:* Agents in different repos follow different commit and branching rules.

## Code review

### Intermediate

- **code-review** — A review command built into Claude Code. It reads a diff and reports likely bugs, and from medium effort up it also reports broken CLAUDE.md rules. You choose how thorough it is (low to max). Use it with an explicit range, for example /code-review origin/main...HEAD, so it covers every commit in the pull request.
  Needs: Claude plan · Get it: `/plugin install code-review@claude-plugins-official`
  *Without it:* Claude Code now has a built-in /code-review that the house rules prefer, so this plugin is optional.
- **code-simplifier** — An agent that tidies code for clarity and consistency without changing what it does.
  Needs: Claude plan · Get it: `/plugin install code-simplifier@claude-plugins-official`
  *Without it:* Covered by the built-in /simplify; optional.
- **coderabbit** — AI pull-request reviewer installed as a GitHub App. The config sets a 'chill' profile, re-reviews every push, never auto-approves, fails visibly on an errored review, and skips drafts and Dependabot PRs. Agents only merge when its check title says 'Finished'.
  Needs: Free tool · Get it: `Install coderabbit from the Claude plugin directory, then /coderabbit:setup`
  *Without it:* The automated PR reviewer's findings are not acted on.
- **CodeRabbit connector / plugin MCP** — Connects Claude to CodeRabbit, the automated pull-request reviewer, so the agent can read review findings and apply fixes.
  Needs: Free tool · Get it: `claude.ai > Settings > Connectors > CodeRabbit, or install the coderabbit plugin and run /coderabbit:setup`
  *Without it:* The house PR flow waits for the automated reviewer and requires every finding to be fixed or answered; this gives the agent direct access to those findings.
- **Council member list (council.toml)** — Lists the reviewer models. Default council: astra (Codex, gpt-6-astra, effort high) and neon (agy, gemini-4-neon, high). 'security' council for auth/billing/data-migration: astra-x and neon-x at xhigh plus claude (opus, high). 'agy-review' and 'agy-security' councils pair fable (Claude, fable alias) with astra/astra-x. 'quick' council: astra only. Optional copilot member (gpt-6.1-terra). Subscriptions needed: ChatGPT plan for astra, Google Antigravity access for neon, Claude plan for claude/fable, Copilot plan for copilot.
  Needs: ChatGPT (Codex) · Get it: Copy config/council.toml from the public mirror; delete members whose subscription you lack (e.g. a Claude-only user seats just 'claude').
  *Without it:* Who reviews is data, not rules; editing this file is how a beginner adapts the council to the subscriptions they actually have.
- **greptile** — Second AI pull-request reviewer. Config holds every review at the cheapest tier (effort: base), reviews once when a PR opens, skips drafts, bots and lockfiles. Not a merge gate: if it runs out of credits the PR carries on.
  Needs: Other paid account · Get it: `/plugin install greptile@claude-plugins-official then /greptile:login`
  *Without it:* Optional second automated reviewer.
- **playwright** — Microsoft's browser automation: Claude can open pages, click, fill forms and take screenshots to test a site.
  Needs: Free tool · Get it: `/plugin install playwright@claude-plugins-official`
  *Without it:* End-to-end checks and the multi-viewport site verification rule need a real browser.
- **pr-review-toolkit** — A /review-pr command plus six specialist review agents (code quality, tests, silent failures, comments, type design, simplification).
  Needs: Claude plan · Get it: `/plugin install pr-review-toolkit@claude-plugins-official`
  *Without it:* PRs ship with bugs a single generic review misses.
- **shellcheck** — Lint tool for shell scripts that catches quoting bugs, portability problems and common mistakes before they bite. Required for any change to the git hook scripts.
  Needs: Free tool · Get it: `winget install koalaman.shellcheck; sudo apt install shellcheck; brew install shellcheck`
  *Without it:* The security hooks are POSIX sh that must run on Linux, WSL and Git Bash; a shell bug there silently disables the secret gate.

### Advanced

- **/deep-review** — Runs a multi-specialist review of your committed branch before a PR (a context pack, then Codex and Antigravity specialists, then a verifier from a different model family), fixes confirmed issues in one batch, and rechecks.
  Needs: Claude plan · Get it: Copy claude/commands/deep-review.md from lelandg/.claude_code into ~/.claude/commands/ and keep a checkout of that repo for tools/deep-review
  *Without it:* Catches bugs before the PR so the automated reviewer (CodeRabbit) needs only one or two passes. Specialists are best with Codex and Antigravity subscriptions; check the tool for degraded behavior without them.
- **CodeRabbit CLI and Claude Code plugin** — Command-line CodeRabbit ('coderabbit' / 'cr') for reviewing local changes before pushing, plus a Claude Code plugin with code-review, autofix and config skills.
  Needs: Other paid account · Get it: `CodeRabbit's CLI installer; '/plugin install coderabbit' in Claude Code, then authorize via /mcp.`
  *Without it:* Lets you catch review findings locally without spending the PR reviewer's hourly allowance.
- **Per-repo pre-PR reviewer (pattern)** — A repository can ship its own review script and skill. Before a pull request opens, the script runs Claude on the committed branch in a read-only copy, saves the findings, and later scores them against what the automated PR reviewer found. When a repo has one, it runs alongside the general review council; it never replaces it.
  Needs: Claude plan · Get it: Add Scripts/pre-pr-review.sh: create a detached git worktree at HEAD, write the diff into it, and run 'claude -p' limited to Read/Grep/Glob. Add a matching project skill and name it in the repo's AGENTS.md.
  *Without it:* A reviewer that knows the repo catches project-specific problems before paid automated-review rounds are spent. Agents are told to prefer a repo's own reviewer, so without the pattern each repo falls back to generic review only.

## Scheduled routines

### Starter

- **Weekly backup of files outside git (pattern)** — A weekly job that copies config and notes that are not in any git repo to cloud storage.
  Needs: Free tool · Runs: Weekly (Task Scheduler or cron) · Get it: `Google Drive for desktop backup, or a Task Scheduler / cron entry running your own copy script.`
  *Without it:* Config and notes outside git are lost with the disk otherwise.
- **Organize screenshots weekly (Claude cloud routine)** — A weekly scheduled task that runs the organize-screenshots skill to file a screenshots folder into per-month subfolders.
  Needs: Claude plan · Runs: Weekly (Claude scheduled task) · Get it: Install the organize-screenshots plugin skill, then /schedule a weekly run pointing at your own screenshots folder.
  *Without it:* Agents are told to read 'the newest screenshot'; a tidy folder keeps that fast and unambiguous.
- **Runbook Server (Task Scheduler \Runbook\Server)** — Keeps the local runbook web page (http://127.0.0.1:8765) running; the scheduler restarts it if it stops.
  Needs: Free tool · Runs: Windows Task Scheduler, repeat every 5 min (PT5M), one instance, plus a Startup-folder launcher. macOS: LaunchAgent KeepAlive; Linux: systemd user service Restart=always. · Get it: `Installed by runbook's install.py (same repo as the Processor).`
  *Without it:* The page is how you see and answer everything agents are waiting on.
- **Weekly security workflow (GitHub Actions security.yml)** — A GitHub Actions workflow copied into every repo from the secure-repo-template. It runs free scanners (gitleaks for leaked secrets, npm audit / osv-scanner style dependency checks) on every PR, every push to main, and once a week on a timer so newly published advisories against unchanged code are still caught.
  Needs: Free tool · Runs: GitHub schedule: cron '17 11 * * 1' (Mondays 11:17 UTC) in most repos; '23 11 * * 1' (Mondays 11:23 UTC) in ~22 copies. Plus pull_request, push to main, workflow_dispatch. · Get it: Start new repos from secure-repo-template, or copy .github/workflows/security.yml from it (actions pinned to SHAs; uses pull_request, never pull_request_target).
  *Without it:* Vulnerabilities get published against code nobody touched; a weekly timer catches them.

### Intermediate

- **CI security workflow (.github/workflows/security.yml)** — A GitHub Actions workflow with five checks: gitleaks, osv-scanner, zizmor, npm audit and npm audit signatures. It runs on every pull request, every push to main, weekly, and on demand. Actions are pinned to commit SHAs and it ignores any suppression a pull request tries to add.
  Needs: Free tool · Runs: GitHub schedule: weekly, Mondays 11:17 UTC (plus every PR, push to main, and workflow_dispatch) · Get it: Copy from secure-repo-template; change 'push: branches: [main]' if the default branch is master. Needs .nvmrc at the root.
  *Without it:* Catches secrets from contributors without the hook, vulnerable dependencies and vulnerable GitHub Actions; the weekly run catches new advisories against unchanged code.
- **CodeQL weekly scan (c64cast)** — GitHub's free code-scanning (CodeQL) workflow, run weekly in one repo to find security bugs in the source code.
  Needs: Free tool · Runs: GitHub schedule: cron '24 3 * * 1' (Mondays 03:24 UTC). · Get it: `GitHub repo > Security > Code scanning > Set up CodeQL (default setup) or add the codeql.yml workflow.`
  *Without it:* Catches injection and similar bugs that dependency scanners cannot see.
- **Docs freshness pass (Claude cloud routine)** — A monthly Claude cloud task that compares your docs or knowledge-base repo with what actually shipped in the product repo, and updates stale pages.
  Needs: Claude plan · Runs: Monthly, last day of the month (Claude cloud routine) · Get it: `Create with /schedule, attach your docs repo and product repo as sources.`
  *Without it:* Docs drift away from the code; a monthly pass keeps runbooks trustworthy.
- **One-shot follow-up reminders (Claude cloud run-once tasks)** — Short-lived cloud tasks an agent schedules for itself to check back later, e.g. 're-request a CodeRabbit review after the rate limit resets' or 'check whether the deploy succeeded'. They fire once and switch off.
  Needs: Claude plan · Runs: Run-once at a set time; all five found have already fired (ended_reason run_once_fired). · Get it: `Built into Claude Code: the agent creates them with the /schedule skill (one-time run).`
  *Without it:* Lets an agent wait out a rate limit or deploy without you having to remember to come back.
- **Runbook Processor (Task Scheduler \Runbook\Processor)** — Runs the runbook tool's processor every hour. It starts Claude Code headless (claude -p) to check which waiting-on-a-human items you marked done and verifies them.
  Needs: Claude plan · Runs: Windows Task Scheduler, repeat every 1 hour (PT1H) from 2026-12-05 00:00; also runs on demand when Submit is pressed on the page (--reason submit). macOS: LaunchAgent StartInterval 3600; Linux: systemd user timer. · Get it: `git clone https://github.com/lelandg/runbook ; python install.py --dry-run then python install.py`
  *Without it:* Without it, finished human steps are never verified and the queue of things waiting on you goes stale.

### Advanced

- **Bump plugin SHAs (claude-plugins-official fork workflow)** — A scheduled workflow in a fork of the official Claude plugins marketplace that bumps pinned plugin commit SHAs weekly.
  Needs: Free tool · Runs: GitHub schedule: cron '23 7 * * 1' (Mondays 07:23 UTC) + workflow_dispatch. · Get it: `Comes with the upstream claude-plugins-official repo; not something a beginner needs.`
  *Without it:* Upstream maintenance workflow; listed for completeness.
- **Config drift check (pattern)** — Compares infrastructure and app configuration with the expected state each weekday morning. Silent when clean; opens a GitHub issue and posts a chat message when something changed.
  Needs: Free tool · Runs: Weekdays, morning (systemd timer or cloud routine) · Get it: `Run on an always-on machine (systemd timer or a Claude cloud routine); report through GitHub issues.`
  *Without it:* Unreviewed config changes are how outages and security holes slip in.
- **Production error triage (pattern)** — Reads production logs every weekday for new error patterns and files a GitHub issue for each new one.
  Needs: Free tool · Runs: Weekdays, morning · Get it: `Run on an always-on machine or as a Claude cloud routine with read-only log access.`
  *Without it:* New production errors otherwise go unnoticed until a customer complains.
- **Stale-PR digest (pattern)** — Scans open PRs across your repos a few times a day and posts a digest when one is stale, blocked, or targets the wrong branch.
  Needs: Free tool · Runs: Three times a day · Get it: `A small script or Claude cloud routine using gh; post to your team chat.`
  *Without it:* Created after PRs rotted open or merged into dead branches unnoticed.
- **doc-all-projects** — Sweeps every registered project and regenerates its user docs if they are stale, one parallel agent per project, then commits the results.
  Needs: Claude plan · Runs: Not verified as scheduled; designed to be run as a sweep · Get it: `Copy from github.com/lelandg/.claude_code; needs your own ~/.claude/my-projects.yaml`
  *Without it:* Docs across many repos go stale one by one.
- **Hook test workflow (.github/workflows/githooks.yml)** — Runs the git hooks' own test suite and shellcheck in CI on every change, so a broken hook is noticed before it silently stops protecting commits.
  Needs: Free tool · Runs: Every PR and push to main; manual · Get it: `Copy from secure-repo-template together with Scripts/githooks/.`
  *Without it:* Git silently skips hooks it cannot run; a hook regression would otherwise look like 'no secrets found'.
- **Machine updates routine (Claude cloud routine)** — A scheduled Claude task that updates software you already have installed (pinned npm globals, 'claude update', OS packages where allowed) on your PC, WSL and any remote dev boxes, and reports problems. Anything new, destructive or security-related (users, keys, firewall, DNS) is handed back to you.
  Needs: Claude plan · Runs: Daily or monthly (Claude cloud routine) · Get it: `Create with /schedule; needs an environment that can SSH to your own hosts.`
  *Without it:* Outdated tools are a common source of vulnerabilities and odd breakage across machines.
- **PR owner routine (security sweep + PR landing)** — A recurring Claude Code session run by the Claude desktop app. Each run checks every repo for new security alerts (Dependabot, code scanning, secret scanning, advisories, Snyk), opens fix PRs, and then lands every green pull request you or your own bots opened, using land-pr. PRs opened by anyone else are written up for you instead of merged. It keeps a ledger between runs.
  Needs: Claude plan · Runs: Every 1-2 hours (Claude desktop scheduled task) · Get it: Create it in Claude desktop Scheduled tasks (or /schedule) from the prompt in the mirror; needs gh signed in and the land-pr skill.
  *Without it:* Without it, green PRs sit open and rot, and new security alerts wait until someone happens to look.
- **Recurring repo security sweep (pattern)** — A read-only loop over all your repos that counts open high/critical Dependabot alerts, secret-scanning alerts and Dependabot PRs, so a scheduled agent can fix what has a fix under the same merge gates.
  Needs: Free tool · Runs: Pattern only; whether a live schedule runs it was not verified in this area · Get it: `Copy the gh loop from agent-guide 9.6 into a scheduled agent; add a lock and a notes file.`
  *Without it:* Alerts with no Dependabot PR (transitive deps, no fixed version) are otherwise never seen.
- **Remote host updates (pattern)** — Agents also keep remote Linux machines up to date over SSH: Claude Code, global npm tools, and OS packages (apt full-upgrade) where the login has sudo. Some hosts are reached through a small per-host admin wrapper command. Production hosts reboot only when their runbook allows. A daily 'Machine updates' routine does this work.
  Needs: Free tool · Runs: With the machine-updates routine · Get it: List your hosts in ~/.ssh/config, then have the machine-updates routine SSH in and run claude update, pinned npm i -g, and apt-get full-upgrade.
  *Without it:* Remote dev and ops boxes drift and miss security patches unless someone updates them regularly. The rule makes agents responsible for these updates while leaving new machine-scope installs, user/key/firewall changes and production reboots to the human.
- **Security sweep (Claude cloud routine)** — A Claude cloud scheduled task (formerly called a routine) that runs the same security sweep in the cloud: it reads Dependabot, code scanning, secret scanning and Snyk results for all your repos, fixes what it can through PRs, and lands ready PRs. A ledger file is its memory between runs.
  Needs: Claude plan · Runs: Weekly or more often (Claude cloud routine) · Get it: `Create with /schedule or claude.ai scheduled tasks; give it an environment with gh and snyk.`
  *Without it:* Keeps the security sweep running even when the desktop PC is asleep or off.
- **Security-sweep ledger (pattern)** — A working folder plus ledger.md that the scheduled security sweep reads and writes. It holds a RUNNING lock line, the last-finished time, a table of open alerts carried forward, and the worktrees and clones the sweep created. A sibling runbook.md lists the steps waiting on the human.
  Needs: Claude plan · Runs: Written by the security sweep on each run · Get it: `Template: an empty ledger.md with a 'Last sweep finished' line and an open-items table.`
  *Without it:* The routine uses the ledger to avoid overlapping runs, to know what is new since the last sweep, and to carry unfinished alerts forward. Without it, every run starts from zero or two runs collide.

## Multi-model (Codex/Antigravity/Copilot)

### Intermediate

- **codex (OpenAI Codex plugin)** — Connects Claude Code to OpenAI's Codex CLI so a second model family can review or rescue work; adds review, adversarial-review, rescue, status and setup commands.
  Needs: ChatGPT (Codex) · Get it: /plugin marketplace add openai/codex-plugin-cc then /plugin install codex@openai-codex; needs the codex CLI signed in
  *Without it:* A reviewer from a different model family catches mistakes the author model shares.
- **Codex CLI (OpenAI)** — OpenAI's coding agent CLI. Here it is used as the 'astra' reviewer (model gpt-6-astra) in the review council, and occasionally for 'rescue' jobs where Codex investigates or fixes something on a clean, committed tree.
  Needs: ChatGPT (Codex) · Get it: Install Codex CLI from OpenAI (npm @openai/codex or the Codex app), then `codex login` with a ChatGPT plan. Astra needs >= 0.153.1.
  *Without it:* A second model family catches mistakes Claude shares with itself. Usage comes from the ChatGPT plan, not the Claude plan, so reviews save Claude allowance. Auth expires silently (401) until `codex login` is re-run.
- **Codex config (~/.codex/config.toml)** — Codex settings: default model and reasoning effort, default sandbox, and plugin toggles. Every scripted call still pins the model and effort, so this is only a backstop.
  Needs: ChatGPT (Codex) · Get it: Create with: model = "gpt-6-astra", model_reasoning_effort = "high". Strip project paths and app-specific notify paths before sharing.
  *Without it:* Without a pinned default, Codex may fall back to a model the rules ban (gpt-5.6-sol / bare gpt-5.6), which has a record of destructive autonomous actions.
- **Codex desktop app** — OpenAI's Codex app for Windows, with bundled plugins (browser, documents, spreadsheets, computer use). It shares ~/.codex with the CLI.
  Needs: ChatGPT (Codex) · Get it: `Install the Codex app from OpenAI / Microsoft Store and sign in with ChatGPT.`
  *Without it:* Optional GUI; not required for the council, which uses the CLI.
- **config-secrets-guard for Antigravity (agy)** — The secret-blocking script run in Antigravity's hook format (the --agy flag switches it to Antigravity's input and output style).
  Needs: Gemini / Antigravity · Get it: `Add a hook running 'python3 ~/.claude/tools/config-secrets-guard.py --agy' to ~/.gemini/config/hooks.json`
  *Without it:* Antigravity reviews and edits code too; without this it has no secret guard.
- **config-secrets-guard for Codex CLI** — The same secret-blocking script, wired into Codex's own hooks file so Codex is stopped from printing secrets just like Claude Code.
  Needs: ChatGPT (Codex) · Get it: Add a PreToolUse command entry running 'python ~/.claude/tools/config-secrets-guard.py' to ~/.codex/hooks.json (Codex uses the same hook protocol as Claude Code)
  *Without it:* A guard on only one CLI leaves every other agent free to leak the same secret.
- **council.toml (reviewer line-up)** — Settings file listing which AI models sit on the review council, through which CLI, at what effort. Default is Codex and Gemini; named councils include 'security' (three members at higher effort) and 'quick' (one member).
  Needs: Free tool · Get it: Copy config/council.toml from https://github.com/lelandg/.claude_code to ~/.config/agents/council.toml and remove members whose CLI you do not have
  *Without it:* Swapping a reviewer model is one edit here instead of a hunt through every rule file; without it the runner falls back to the repo's default config.
- **GitHub Copilot CLI** — GitHub's Copilot agent in the terminal. It is a defined but not-seated council member ('copilot', default model gpt-6.1-terra); it can be added to a review with --members. It serves its own model catalog (no Astra, Opus or Neon on this account).
  Needs: GitHub Copilot · Get it: npm install -g @github/copilot, then sign in with a GitHub account that has a Copilot plan. Pick models with `copilot` then `/model`.
  *Without it:* Useful fallback reviewer when Codex or agy is unavailable. Copilot also reads a repo's CLAUDE.md and GEMINI.md, so 'Claude-only' text there reaches it. Unset COPILOT_ALLOW_ALL* env vars for reviews or the read-only deny rules are undone.
- **openai-codex (marketplace)** — OpenAI's marketplace for the Codex plugin, which lets Claude Code call Codex for reviews or delegated tasks.
  Needs: ChatGPT (Codex) · Get it: `/plugin marketplace add openai/codex-plugin-cc`
  *Without it:* Required for the codex plugin.

### Advanced

- **Antigravity CLI (agy)** — Google's Antigravity agent CLI. It runs the 'neon' council reviewer (Gemini 4 Neon). Reviews run in read-only plan + sandbox mode with shell commands explicitly denied; it reads the diff from a file.
  Needs: Gemini / Antigravity · Get it: Install Antigravity from Google and sign in with a Google account that has Antigravity/Gemini access; `agy models` lists ids (gemini-4-neon-low|medium|high|xhigh).
  *Without it:* Third model family in the council. Gotchas: headless runs exit 0 with an empty answer when a tool is denied (an empty answer is a failed review, never 'no findings'); it truncates rule files at 22,035 bytes.
- **Antigravity IDE** — Google's Antigravity editor app; installed alongside the agy CLI (folders ~/.antigravity and ~/.gemini/antigravity-ide).
  Needs: Gemini / Antigravity · Get it: `Install from Google Antigravity's site. Not used by any script here; usage unverified.`
  *Without it:* Optional; the council only needs the agy CLI.
- **Gemini CLI** — Google's open-source Gemini command-line agent. It only reads GEMINI.md, which imports the shared AGENTS.md with an @ line. Installed but not part of the council and noted as 'not tested' in the guide.
  Needs: Gemini / Antigravity · Get it: `npm install -g @google/gemini-cli (respect the 7-day package-age floor).`
  *Without it:* Optional. If used, GEMINI.md must keep '@AGENTS.md' as line 1 or it runs without the house rules.
- **Pi coding agent** — A small open-source coding agent that can use many model providers (including a Copilot subscription), with a port of the config-secrets guard. Optional; not part of the review council.
  Needs: GitHub Copilot · Get it: Install pi (managed installer, needs Node.js); `pi auth` to sign in to a provider. Not part of the council.
  *Without it:* Optional extra agent. Note: in WSL the `pi` on PATH is the Windows binary and fails with 'node: not found', so Pi effectively works only on Windows right now.
- **Review council runner (council.py)** — A Python script that, before every pull request, sends the committed diff to several AI reviewers from different companies at once, read-only, and collects their findings in one folder (summary.md plus one result.md per reviewer). Exit 0 = all answered, 10 = someone could not review, 20 = could not start.
  Needs: ChatGPT (Codex) · Get it: Clone https://github.com/lelandg/.claude_code; python tools/council/council.py list, then review --repo <repo>. Works with whichever member CLIs you have; a Claude-only council works with just a Claude subscription.
  *Without it:* Every PR is reviewed by it before it opens; exit 10 means a member failed and must be named, never reported as clean.

## Docs & knowledge

### Starter

- **Agents README and documentation** — Reference documents about how Claude Code sub-agents work and how to install them; not agents themselves.
  Needs: Free tool · Get it: `Read in lelandg/.claude_code claude/agents/`
  *Without it:* Explains to newcomers what an agent file is before they write one.
- **context7** — Fetches current, version-specific documentation for libraries and frameworks so the agent does not code from stale memory. Available both as a claude.ai connector and as an HTTP MCP server added in Claude Code.
  Needs: Free tool · Get it: `/plugin install context7@claude-plugins-official`
  *Without it:* Training data goes stale. Without current docs Claude writes calls that no longer exist.
- **docs-toolkit (plugin)** — Bundle of documentation skills: project-documenter, technical-documenter, feature-documenter, raginclude-generator, update-code-map.
  Needs: Claude plan · Get it: `/plugin install docs-toolkit@chameleon-labs`
  *Without it:* Docs fall behind the code.
- **feature-documenter** — Reads a codebase and produces a Features.md listing what the product does, for users.
  Needs: Claude plan · Get it: `/plugin install docs-toolkit@chameleon-labs`
  *Without it:* Nobody has a current list of what the product can do.
- **html-plan** — Writes an implementation plan as one interactive HTML page, with mockups, diagrams and code proving each step.
  Needs: Claude plan · Get it: `/plugin marketplace add anthropics/claude-plugins-community then /plugin install html-plan@claude-community`
  *Without it:* Plans are easier to review as a page.
- **Security setup guides (docs/security-setup.md, docs/agent-guide.md)** — Two guides: one for people (what each piece does, what it costs, how to undo it) and one for AI agents (step-by-step adoption, repo settings, the exact merge policy, how to handle each kind of finding, a verification checklist).
  Needs: Free tool · Get it: `Copy into the repo's docs folder; AGENTS.md points at them.`
  *Without it:* Agents follow the written rules. Without them they guess merge gates, add suppressions to get green, or act on injected 'vulnerability reports'.
- **update-code-map** — Creates or refreshes Docs/CodeMap.md, a navigation map of the codebase with file and line references, so agents and people find code quickly.
  Needs: Claude plan · Get it: `/plugin install docs-toolkit@chameleon-labs`
  *Without it:* Agents waste tokens searching the whole repo for every task.
- **yt-transcript** — Turns a YouTube link into notes: summary, chapters, timestamped transcript, and optional screenshots of key moments, saved in the project's Notes folder.
  Needs: Free tool · Get it: `/plugin install yt-transcript@chameleon-labs`
  *Without it:* Talks and tutorials are lost instead of becoming searchable notes.

### Intermediate

- **claude-md-management** — Audit and improve CLAUDE.md files and record lessons from a session.
  Needs: Claude plan · Get it: `/plugin install claude-md-management@claude-plugins-official`
  *Without it:* Replaced here by repo-hygiene's claude-md-optimizer.
- **claude-md-optimizer** — Audits and trims CLAUDE.md / AGENTS.md and skill files so they cost fewer tokens: cuts rules the model can judge on its own, moves detail into on-demand files, and removes duplicates.
  Needs: Claude plan · Get it: `/plugin install repo-hygiene@chameleon-labs (marketplace Chameleon-Labs-LLC/plugins)`
  *Without it:* Bloated instruction files slow every session and use up your plan's limits faster.
- **project-documenter** — Writes user-facing feature docs, a Google sitemap.xml and a site map for a project, using parallel agents.
  Needs: Claude plan · Get it: `/plugin install docs-toolkit@chameleon-labs`
  *Without it:* User docs lag behind features.
- **repo-doctor** — A read-only health check of a repo's agent-facing docs: instruction-file layout, how many tokens are always loaded, whether the CodeMap is stale or its line numbers wrong, broken links, and changelog drift. It then tells you which fix skill to run.
  Needs: Claude plan · Get it: `/plugin install repo-hygiene@chameleon-labs`
  *Without it:* Agents work from outdated maps and wrong pointers without anyone noticing.
- **repo-doctor audit.py** — Read-only health check of a repository's agent instruction files: how big the always-loaded files are, whether the code map is stale or has wrong line numbers, broken pointers, and changelog drift. Tells you which fix skill to run in what order.
  Needs: Free tool · Get it: `Copy claude/skills/repo-doctor from https://github.com/lelandg/.claude_code; python audit.py --repo <path>`
  *Without it:* Bloated or stale agent docs waste tokens on every session and steer agents with wrong information.
- **technical-documenter** — Writes developer and support documentation: API endpoints, data models, error handling, configuration and architecture.
  Needs: Claude plan · Get it: `/plugin install docs-toolkit@chameleon-labs`
  *Without it:* New developers and support staff have nothing to read.
- **unify-agents-md** — Reorganizes a project's AI instruction files so a single AGENTS.md is the main guide that every coding assistant (Claude Code, Codex, Copilot, Antigravity, Gemini, Pi) reads, with CLAUDE.md and GEMINI.md reduced to pointers.
  Needs: Claude plan · Get it: `/plugin marketplace add Chameleon-Labs-LLC/plugins then /plugin install repo-hygiene@chameleon-labs`
  *Without it:* Each assistant otherwise gets its own diverging copy of the rules.

### Advanced

- **graphify** — Turns code, docs, papers or images into a knowledge graph with clustered topics, saved as HTML, JSON and an audit report.
  Needs: Claude plan · Get it: `Copy from github.com/lelandg/.claude_code claude/skills/graphify`
  *Without it:* Large codebases or document sets are hard to grasp as a whole.
- **mintlify** — Build documentation sites with Mintlify.
  Needs: Other paid account · Get it: `/plugin install mintlify@claude-plugins-official`
  *Without it:* Optional.
- **Model delegation guide (model-delegation.md)** — The full playbook for using non-Claude models: model ratings, which reasoning effort to use when, which models may write vs only review, exact Codex/agy/Copilot commands, and how to handle auth failures.
  Needs: Free tool · Get it: `Copy from the public .claude_code mirror.`
  *Without it:* Encodes hard-won gotchas (Astra rejects effort none/minimal; agy empty output = failed review; never Sol) that otherwise cost hours to rediscover.
- **obsidian-cli** — Read and manage Obsidian notes through the official Obsidian CLI.
  Needs: Free tool · Get it: `/plugin install obsidian-cli@obsidian-cli-skill`
  *Without it:* Only for Obsidian users.
- **obsidian-cli-skill (marketplace)** — Third-party git marketplace for the Obsidian CLI skill.
  Needs: Claude plan · Get it: `/plugin marketplace add https://github.com/pablo-mano/Obsidian-CLI-skill.git`
  *Without it:* Only needed for obsidian-cli, which is installed but disabled.
- **raginclude-generator** — Creates a .raginclude file that lists which project files feed an AI support chatbot's knowledge base.
  Needs: Claude plan · Get it: `/plugin install docs-toolkit@chameleon-labs`
  *Without it:* A support bot indexes the wrong files or private ones.
- **Ref (ref.tools) documentation MCP** — A hosted documentation-search MCP server, similar in purpose to Context7, that finds API docs and reads only the relevant part to save tokens.
  Needs: Free tool · Get it: `claude mcp add --transport http Ref https://api.ref.tools/mcp  (see ref.tools for auth)`
  *Without it:* Optional; only used in two projects. Context7 covers the same need for most users.
- **typesafe** — Reference skills for the TypeSafe API.
  Needs: Claude plan · Get it: `/plugin marketplace add typesafe-ai/skills then /plugin install typesafe@typesafe-ai`
  *Without it:* Project-specific; only relevant if you use that API.

## Writing & content

### Starter

- **anthropic-skills (synced org skills)** — Anthropic's document and creative skills synced from claude.ai: docx, pdf, pptx, xlsx, canvas-design, skill-creator, mcp-builder, web-artifacts-builder, deep-research, browser and computer use, and more.
  Needs: Claude plan · Get it: `Synced automatically with a Claude subscription; or /plugin marketplace add anthropics/skills`
  *Without it:* Office files and PDFs cannot be produced well without them.
- **discord-post** — Drafts a Discord announcement or release recap for the current project and saves it as a markdown file; it never posts anything itself.
  Needs: Claude plan · Get it: `Copy from github.com/lelandg/.claude_code claude/skills/discord-post`
  *Without it:* Community updates get skipped because writing them takes time.
- **document-skills** — Read and create Word, Excel, PowerPoint and PDF files.
  Needs: Claude plan · Get it: `/plugin marketplace add anthropics/skills then /plugin install document-skills@anthropic-agent-skills`
  *Without it:* Office documents and PDFs come up constantly in business work.
- **explanatory-output-style** — Makes Claude explain why it chose each approach as it works. Good for learning.
  Needs: Claude plan · Get it: `/plugin install explanatory-output-style@claude-plugins-official`
  *Without it:* Beginners learn the codebase and the reasoning, not just the end result.
- **html-doc** — Turns a report, explainer, summary or markdown notes into a polished standalone HTML page you can share.
  Needs: Claude plan · Get it: `Copy from github.com/lelandg/.claude_code claude/skills/html-doc`
  *Without it:* Long markdown reports are hard for non-developers to read.
- **humanizer** — Removes the tell-tale signs of AI writing and rewrites text in a chosen personal voice; a setup skill builds your voice profile.
  Needs: Claude plan · Get it: `/plugin install humanizer@chameleon-labs, then run humanizer-setup to build your own voice`
  *Without it:* Posts and emails read as obviously machine-written.
- **learning-output-style** — Learning mode: at key decision points Claude asks you to write a small piece of code yourself.
  Needs: Claude plan · Get it: `/plugin install learning-output-style@claude-plugins-official`
  *Without it:* Keeps a learner's hands on the keyboard instead of watching passively.

### Intermediate

- **adobe-for-creativity / canva** — Adobe and Canva design plugins: edit photos and video, make designs from templates, resize for social media, brand checks.
  Needs: Other paid account · Get it: `/plugin install adobe-for-creativity@claude-plugins-official / canva@claude-plugins-official`
  *Without it:* Optional, for visual content.

### Advanced

- **adobe-for-creativity** — Adobe Creative Cloud tools: image edits, background removal, design templates, PDFs, fonts and video cuts.
  Needs: Other paid account · Get it: `/plugin install adobe-for-creativity@claude-plugins-official`
  *Without it:* Optional; creative work only.
- **canva** — Create, edit, resize and brand-check Canva designs through Canva's MCP server.
  Needs: Other paid account · Get it: `/plugin install canva@claude-plugins-official`
  *Without it:* Optional; design work only.
- **Creative connectors (Adobe for creativity, Canva, Suno, PCBBrew)** — claude.ai connectors for design and media: Adobe (images, PDFs, Express designs), Canva (designs), Suno (music generation) and PCBBrew (circuit-board design catalogue).
  Needs: Free tool · Get it: `claude.ai > Settings > Connectors`
  *Without it:* Optional content tooling; the owner disables Adobe in code repos where it is noise.

## Environment

### Starter

- **_screenshots symlink convention** — Each project gets a link called _screenshots that points at your screenshots folder. When you tell the agent 'look at the screenshot', it opens the newest image there. Keep the link out of git.
  Needs: Free tool · Get it: In a WSL/Linux shell at the repo root: ln -s <your screenshots folder> _screenshots, then add _screenshots to .gitignore. On Windows, use mklink /D _screenshots <folder>.
  *Without it:* Without it, the agent can't find what you just captured, and you end up pasting paths. If the link isn't gitignored it can be committed by mistake, and it points at a path that exists only on your machine.
- **claude update** — Updates the Claude Code command-line app to the latest version. Run it on every machine where you use Claude Code.
  Needs: Claude plan · Get it: `Comes with Claude Code (https://claude.com/claude-code). Run: claude update`
  *Without it:* Without it, Windows, WSL and remote hosts fall behind one another, and skills or settings that need newer features fail there.
- **disk-doctor** — Finds what is filling your disk (caches, junk, tools installed in the wrong place) and writes a cleanup plan for you to approve.
  Needs: Free tool · Get it: `Copy from github.com/lelandg/.claude_code claude/skills/disk-doctor`
  *Without it:* Dev caches quietly fill the drive.
- **JetBrains IDEs (PyCharm, Rider, WebStorm, via Toolbox)** — The owner's code editors: PyCharm for Python, Rider for .NET/C#, WebStorm for web. Installed and kept updated through JetBrains Toolbox. CLion and IntelliJ IDEA are also installed.
  Needs: Free tool · Get it: `winget install JetBrains.Toolbox, then install the IDEs from Toolbox.`
  *Without it:* Optional; any editor works. Listed so newcomers can match the owner's setup.
- **Node.js + nvm** — JavaScript runtime; pin a line that is in LTS via .nvmrc and switch with 'nvm use'. Update with 'nvm install --lts --reinstall-packages-from=default'.
  Needs: Free tool · Get it: nvm-windows or nvm (Linux), then 'nvm install --lts'. Update global tools with pinned versions only (npm i -g pkg@ver), never 'npm update -g'.
  *Without it:* The CI npm jobs read .nvmrc and fail without it; EOL Node lines get no security fixes.
- **Python with split venv convention (.venv on Windows, .venv_linux in WSL)** — Python 3.12 on Windows ('python', project venv '.venv'), Python 3.12 in WSL ('python3', venv '.venv_linux'). Never use one runtime's venv from the other. Pick the newest Python minor your dependencies support; 3.10 is end-of-life.
  Needs: Free tool · Get it: `python.org or winget install Python.Python.3.12 --scope user; WSL ships python3. Create venvs per repo.`
  *Without it:* A Windows venv used from WSL (or the reverse) breaks with confusing path and binary errors.
- **Statusline script** — Custom two-line status bar under the Claude Code prompt: user, folder, git branch and worktree on line 1; model, context-window use, rate limits, open PR number, session name and vim mode on line 2.
  Needs: Free tool · Get it: Copy the script to ~/.claude/ and set statusLine in settings.json: {"type":"command","command":"bash ~/.claude/statusline-command.sh"} (or pwsh -NoProfile -File ... on Windows)
  *Without it:* Without it you cannot see at a glance how full the context window is, which branch you are on, or when you are near a rate limit.
- **uv tool install (user-scope Python CLIs)** — uv is a fast Python package tool. 'uv tool install' puts a Python command-line program in its own private environment under your home folder, so it never touches system Python.
  Needs: Free tool · Get it: winget install --scope user astral-sh.uv (Windows) or the official installer at https://docs.astral.sh/uv (Linux/WSL)
  *Without it:* A global pip install is machine scope and stays with the human. uv tool install lets agents add Python tools such as pip-audit safely.
- **Windows Terminal** — Tabbed terminal app for PowerShell, Git Bash and WSL shells side by side; the owner runs most servers from PowerShell here.
  Needs: Free tool · Get it: `winget install Microsoft.WindowsTerminal (preinstalled on Windows 11).`
  *Without it:* Convenience; makes working across PowerShell and WSL practical.
- **winget (user scope)** — The Windows package manager. With '--scope user' it installs and upgrades tools for your account only, without administrator rights. The agent may run these installs and updates on its own.
  Needs: Free tool · Get it: `Built into Windows 11 (App Installer). Usage: winget install --scope user <id>; winget upgrade <id>`
  *Without it:* The 'updates are yours to run' rule only lets agents do user-scope installs. Machine-scope installs (--scope machine, elevated) stay with the human. Without a user-scope path, every tool install needs an admin prompt.

### Intermediate

- **Chrome DevTools MCP** — Lets the agent drive and inspect a real Chrome browser (console, network, screenshots, performance) to check that a web change actually works. Runs locally via npx.
  Needs: Free tool · Get it: claude mcp add chrome-devtools -- npx chrome-devtools-mcp@latest  (owner's copy sets env CDP_HOST / CDP_PORT to reach a Chrome started with remote debugging; needs Node.js)
  *Without it:* Without a browser tool the agent cannot verify site UI changes across viewports, which the house rules require for every site change.
- **Chrome with remote debugging (port 9222)** — Windows Chrome started with --remote-debugging-port=9222 so DevTools and agents can inspect and drive a web app while debugging.
  Needs: Free tool · Get it: Install Chrome; start it with the flag (use a separate profile so the debug port never exposes your everyday browser).
  *Without it:* Lets agents verify site UI across sizes and read console errors instead of guessing.
- **jq** — Small command-line JSON filter, handy for reading gh API output such as Dependabot alert lists.
  Needs: Free tool · Get it: `winget install jqlang.jq; sudo apt install jq`
  *Without it:* Optional convenience; gh has a built-in --jq flag for most uses.
- **Pinned global npm installs (npm i -g <pkg>@<version>)** — Installs or upgrades Node.js command-line tools for your user with an exact version number. Never use 'npm update -g': together with the minimum-release-age setting it can downgrade tools.
  Needs: Free tool · Get it: `Comes with Node.js (https://nodejs.org). Usage: npm install -g <pkg>@<exact-version>`
  *Without it:* Pinning a version keeps updates predictable and holds to the 7-day package-age floor. Unpinned global updates can silently downgrade or pull a brand-new compromised release.
- **pipx** — Installs Python command-line apps into isolated per-user environments. It does the same job as 'uv tool install'.
  Needs: Free tool · Get it: sudo apt install pipx (WSL/Linux; the apt step is machine scope, so the human runs it). On Windows, use uv tool install instead.
  *Without it:* The rules list it as an approved user-scope install path. Windows has no pipx, so use uv there.
- **Playwright MCP** — Microsoft's browser-automation server: the agent can open pages, click, fill forms and take screenshots in a scripted browser. Runs locally via npx.
  Needs: Free tool · Get it: `claude mcp add playwright -- npx @playwright/mcp@latest  (needs Node.js; first run downloads browsers)`
  *Without it:* An alternative to Chrome DevTools MCP for end-to-end checks; the owner has it configured but currently disabled in the two main web projects in favour of Chrome DevTools, so beginners only need one of the two.
- **pyright-lsp** — Gives Claude real Python type checking and go-to-definition through the Pyright language server.
  Needs: Free tool · Get it: `/plugin install pyright-lsp@claude-plugins-official (needs pyright installed, e.g. npm i -g pyright)`
  *Without it:* Claude sees type errors as it edits instead of after a failed run.
- **Scoop** — Another Windows package manager. It installs command-line tools into a folder in your home directory, with no administrator rights. Here it provides GNU grep and Gradle.
  Needs: Free tool · Get it: `https://scoop.sh (installed per user from PowerShell)`
  *Without it:* Some Unix-style tools have no good winget package. Scoop keeps them user-scoped, which fits the rule that agents never do machine-scope installs.
- **screenshot-reader (catalog only, not installed)** — Keeps screenshots out of the expensive model's context: a cheaper subagent reads each image and reports back.
  Needs: Claude plan · Get it: `/plugin install screenshot-reader@chameleon-labs`
  *Without it:* Saves usage when you paste many screenshots.
- **session-report** — Makes an HTML report of where your Claude Code usage went: tokens, cache, subagents, costliest prompts.
  Needs: Claude plan · Get it: `/plugin install session-report@claude-plugins-official`
  *Without it:* Helps beginners see what burns through their subscription limits.
- **typescript-lsp** — Gives Claude TypeScript/JavaScript type errors and code navigation through the TypeScript language server.
  Needs: Free tool · Get it: `/plugin install typescript-lsp@claude-plugins-official (needs typescript-language-server installed)`
  *Without it:* Catches type errors in web projects while editing.
- **uv and pipx** — Fast Python package and tool managers, used to install CLI tools like pip-audit in user scope without touching system Python.
  Needs: Free tool · Get it: winget install astral-sh.uv --scope user; 'pipx' via the distro package or 'python3 -m pip install --user pipx'.
  *Without it:* User-scope installs are allowed for agents; global pip installs are not.
- **WSL 2 (Ubuntu)** — Linux running inside Windows. Agents in WSL use python3 and .venv_linux. AWS admin tools live only here, and the shared repos are reached at /mnt/d/Documents/Code/GitHub.
  Needs: Free tool · Get it: `'wsl --install -d Ubuntu' from an elevated PowerShell (machine-scope, owner runs it).`
  *Without it:* The hooks and many scripts are POSIX sh; WSL is also the only place AWS credentials are allowed under the house rules.

### Advanced

- **agent-config-sync** — A small Python tool plus Claude skill that keeps the rules files identical between Windows and WSL and regenerates each CLI's copy of AGENTS.md (Codex, Copilot, Gemini/agy). It checks first and only writes after you approve.
  Needs: Claude plan · Get it: `Copy from github.com/lelandg/.claude_code claude/skills/agent-config-sync`
  *Without it:* An agent on one side of the machine follows stale rules and does something the other side forbids.
- **aws-admin** — A local command-line tool for AWS admin chores, mainly managing AWS Amplify environment variables without the secret values ever appearing in a terminal, prompt or AI conversation. You type values into an editor; they go to an encrypted local snapshot and then to AWS.
  Needs: Other paid account · Get it: https://github.com/Chameleon-Labs-LLC/AWS-Admin (Python 3.12+, AWS credentials in ~/.aws). Keep AWS credentials on one side only (WSL).
  *Without it:* The normal 'aws amplify get-app' prints every secret into your terminal and any AI transcript; this tool shows key names only.
- **aws-agents** — Skills to build, deploy and harden AI agents on AWS (Bedrock AgentCore).
  Needs: Other paid account · Get it: `/plugin install aws-agents@claude-plugins-official`
  *Without it:* Only for agent deployments on AWS.
- **aws-amplify** — Guided workflows for AWS Amplify Gen 2 apps (auth, data, storage, functions).
  Needs: Other paid account · Get it: `/plugin install aws-amplify@claude-plugins-official`
  *Without it:* Largely covered by aws-core's Amplify skill. Install only for Amplify-heavy work.
- **aws-core** — Official AWS plugin: skills for CDK, CloudFormation, Amplify, IAM, databases and more, plus the AWS MCP server for running AWS calls.
  Needs: Other paid account · Get it: `/plugin install aws-core@claude-plugins-official`
  *Without it:* Only for AWS work. House rules keep AWS admin credentials on the WSL side.
- **clangd-lsp** — C/C++ language server (clangd) for code intelligence.
  Needs: Free tool · Get it: `/plugin install clangd-lsp@claude-plugins-official`
  *Without it:* Only for C/C++ projects.
- **csharp-lsp** — C# language server for code intelligence.
  Needs: Free tool · Get it: `/plugin install csharp-lsp@claude-plugins-official`
  *Without it:* Only for C# projects.
- **databases-on-aws** — Guidance for AWS databases: schema design, queries, migrations.
  Needs: Other paid account · Get it: `/plugin install databases-on-aws@claude-plugins-official`
  *Without it:* Optional; disabled here.
- **Docker (in WSL)** — Container runtime available inside WSL for running services and isolated builds.
  Needs: Free tool · Get it: `Distro package or Docker Desktop (machine-scope, owner installs).`
  *Without it:* Optional; used for throwaway environments (e.g. reproducing a reported vulnerability with no credentials).
- **JetBrains IDE MCP** — JetBrains IDEs (PyCharm, CLion and others) can host a built-in MCP server so the agent can use the IDE's code navigation, inspections and run configurations.
  Needs: Free tool · Get it: In the JetBrains IDE: Settings > Tools > MCP Server > enable, then use its 'Auto-configure for Claude Code' button (the port is assigned by the IDE).
  *Without it:* Optional; if the IDE isn't running it just shows a harmless connection error.
- **sentry** — Read Sentry error reports and stack traces from production.
  Needs: Other paid account · Get it: `/plugin install sentry@claude-plugins-official`
  *Without it:* Optional.
- **serena** — Code-understanding MCP server built on language servers: finds symbols and references and supports refactoring across a codebase.
  Needs: Free tool · Get it: `/plugin install serena@claude-plugins-official`
  *Without it:* Faster, more precise navigation in large repos.
- **sync-claude-config** — Shortcut that pushes this machine's Claude Code and cross-CLI setup (rules files, agents, skills, settings, statusline, guard hooks, plugins, MCP servers) to another machine over SSH.
  Needs: Claude plan · Get it: `Copy from github.com/lelandg/.claude_code claude/skills/sync-claude-config; needs SSH hosts in ~/.ssh/config`
  *Without it:* Without it, a second machine slowly drifts from the main one and agents behave differently there.
- **update-hermes** — Shortcut that updates the open-source Hermes Agent safely: backs up local changes first, then updates, verifies, and restores customizations if they were lost.
  Needs: Free tool · Get it: `Copy from github.com/lelandg/.claude_code; only useful if you run Hermes Agent`
  *Without it:* A bare update can wipe local customizations.

## Business ops

### Starter

- **data / design (org plugins)** — Anthropic knowledge-work plugins: data (SQL, analysis, dashboards, charts) and design (critique, accessibility audit, UX copy, research synthesis, handoff).
  Needs: Claude plan · Get it: `Available from the Claude plugin directory (claude.ai); some connectors need separate sign-in`
  *Without it:* Non-coding work otherwise gets no structured help.
- **Google Workspace connectors (Gmail, Calendar, Drive, Docs, Sheets, Slides)** — claude.ai connectors that let Claude read and (with approval) act on your Gmail, Google Calendar, Drive files and Docs/Sheets/Slides. Connected once in the claude.ai web app, they then appear in Claude Code sessions too.
  Needs: Claude plan · Get it: `claude.ai > Settings > Connectors > connect each Google service (OAuth sign-in, done by you)`
  *Without it:* Lets the agent pull meeting context, draft mail and update shared docs without copy-paste; the owner disables Gmail and Calendar in the repos-root project to keep code sessions focused.

### Intermediate

- **data (knowledge-work)** — Write SQL, explore datasets, build charts and dashboards, and check an analysis before sharing it.
  Needs: Claude plan · Get it: claude.ai > Customize > Plugins > data (the official-marketplace plugin named 'data' is a different, Airflow-focused plugin)
  *Without it:* Optional; for analytics work.
- **product-manager** — A product-management helper: prioritization, roadmaps, PRDs and other product documents, and product analysis.
  Needs: Claude plan · Get it: `Copy from github.com/lelandg/.claude_code claude/skills/product-manager`
  *Without it:* Feature decisions happen without a written plan.
- **runbook CLI and page** — A small local tool that keeps one list of everything waiting on the human: commands to run, decisions to make, notes for agents. Agents add items with 'runbook add', and a page at http://127.0.0.1:8765 shows them; a processor uses Claude Code to verify finished items.
  Needs: Claude plan · Get it: Clone https://github.com/lelandg/runbook, copy config.example.json to config.json, run python install.py; stdlib-only Python
  *Without it:* Steps that need a human otherwise get lost in chat transcripts; the house rule is that if it is not on the runbook, nothing is waiting on you.

### Advanced

- **discord** — Discord bridge: talk to Claude from Discord, with pairing and allow-lists to control who can reach it.
  Needs: Free tool · Get it: `/plugin install discord@claude-plugins-official (needs your own Discord bot token, kept out of chat)`
  *Without it:* Optional remote access to an agent from your phone.
- **stripe** — Stripe payment integration guidance: best practices, docs lookup, test cards, error explanations, API upgrades.
  Needs: Other paid account · Get it: `/plugin install stripe@claude-plugins-official`
  *Without it:* Only for apps taking payments.
- **Stripe connector** — Lets Claude look up Stripe objects and docs (customers, payments, error codes) for apps that take payments.
  Needs: Other paid account · Get it: `claude.ai > Settings > Connectors > Stripe, or the stripe@claude-plugins-official plugin`
  *Without it:* Only for projects with billing; house rules forbid live Stripe actions without asking, so use test mode.
- **Wispr Flow connector** — Gives Claude access to meeting notes, transcripts and calendar info stored in Wispr Flow, and can add follow-ups to meeting notes.
  Needs: Other paid account · Get it: `claude.ai > Settings > Connectors > Wispr Flow`
  *Without it:* Optional; personal productivity.

## Other

### Starter

- **/rename-code** — Safely renames a name or string across the codebase: finds every reference, checks scope, applies the change, then builds and greps to prove nothing was missed. Hands the mechanical work to the cheap Haiku model.
  Needs: Claude plan · Get it: `Copy from lelandg/.claude_code claude/commands/ into ~/.claude/commands/`
  *Without it:* Hand renames often leave stragglers that break the build later.
- **astrocade-game-creation** — Helps design, refine and ship casual games on the Astrocade AI game platform.
  Needs: Free tool · Get it: `Copy from github.com/lelandg/.claude_code claude/skills/astrocade-game-creation`
  *Without it:* Niche; only for Astrocade users.
- **Explanatory and Learning output-style plugins** — Official plugins that make Claude explain its choices as it works (Explanatory) or pause to let you write parts yourself (Learning). Very helpful for beginners.
  Needs: Claude plan · Get it: /plugin install explanatory-output-style@claude-plugins-official and learning-output-style@claude-plugins-official
  *Without it:* Turns agent sessions into teaching sessions for newer developers.
- **organize-screenshots** — Moves loose screenshots into monthly subfolders by date.
  Needs: Free tool · Get it: `Personal skill; copy the idea or ask Claude to write one for your screenshots folder.`
  *Without it:* Screenshot folders become unsearchable.
- **time (skill)** — Times each step of a task and prints a timing summary when a prompt starts with the word 'time'.
  Needs: Claude plan · Get it: In github.com/lelandg/.claude_code claude/skills/time.md; needs to be placed as ~/.claude/skills/time/SKILL.md
  *Without it:* Minor; helps measure slow steps.

### Intermediate

- **design (knowledge-work)** — Design critique, design systems, UX writing, accessibility audits and research synthesis.
  Needs: Claude plan · Get it: `claude.ai > Customize > Plugins > design`
  *Without it:* Its accessibility audit supports the site UI verification rule.
- **example-skills** — Anthropic's sample skills (art, branding, MCP building, and more).
  Needs: Claude plan · Get it: `/plugin install example-skills@anthropic-agent-skills`
  *Without it:* Reference material; the same skills already come through claude.ai's anthropic-skills.
- **feature-dev** — Guided feature-development workflow with agents for exploring the code, designing the architecture and reviewing quality.
  Needs: Claude plan · Get it: `/plugin install feature-dev@claude-plugins-official`
  *Without it:* Overlaps with superpowers; disabled here.
- **frontend-design** — Helps Claude build polished, distinctive web interfaces instead of generic-looking ones.
  Needs: Claude plan · Get it: `/plugin install frontend-design@claude-plugins-official`
  *Without it:* Better-looking UI on the first try.
- **model-registry** — Wires a project to a daily-refreshed public list of current AI model IDs (Claude, GPT, Gemini) so code stops hard-coding model names that go out of date.
  Needs: Free tool · Get it: `/plugin install model-registry@chameleon-labs; clients at github.com/Chameleon-Labs-LLC/model-registry-client`
  *Without it:* Apps break when a hard-coded model ID is retired.
- **modern-web-guidance** — Google Chrome team's guidance so Claude uses current web platform best practices, including for Chrome extensions.
  Needs: Free tool · Get it: `/plugin marketplace add GoogleChrome/modern-web-guidance then install modern-web-guidance@googlechrome`
  *Without it:* Agents write outdated web code.
- **Output styles: GenUI, HTML, Technical Quality** — Three custom output styles that change how Claude answers: GenUI makes every answer a self-contained styled HTML page and opens it; HTML focuses on standards and accessibility for web work; Technical Quality gives thorough, best-practice-focused analysis.
  Needs: Claude plan · Get it: Copy from lelandg/.claude_code claude/output-styles/ into ~/.claude/output-styles/ and pick one with /output-style
  *Without it:* Optional; no default style is set in either settings.json, so these are used on demand.
- **playground** — Builds single-file interactive HTML playgrounds with controls and a live preview.
  Needs: Claude plan · Get it: `/plugin install playground@claude-plugins-official`
  *Without it:* Optional.

### Advanced

- **agent-spawner (catalog only, not installed)** — Scaffolds and deploys Claude agents with chat adapters (Telegram, Slack, Discord) and signed bridges.
  Needs: Claude plan · Get it: `/plugin install agent-spawner@chameleon-labs`
  *Without it:* Optional. Not part of the everyday workflow on this machine.
- **atomic-agents** — Workflow for building AI agents with the Atomic Agents framework.
  Needs: Claude plan · Get it: `/plugin install atomic-agents@claude-plugins-official`
  *Without it:* Optional.
- **aws-core / aws-agents** — AWS's official skills for building and operating on AWS (CDK, Amplify, Lambda, IAM, databases, cost) and for building and deploying AI agents on AWS, plus the AWS MCP server.
  Needs: Other paid account · Get it: `/plugin install aws-core@claude-plugins-official and aws-agents@claude-plugins-official`
  *Without it:* Only relevant for AWS users.
- **blueprint** — Spec-driven workflow: requirements, architecture, planning and git conventions.
  Needs: Claude plan · Get it: `/plugin install blueprint@owainlewis-blueprint`
  *Without it:* Overlaps with superpowers; disabled.
- **blueprint / typesafe (WSL-only plugins)** — blueprint: spec-driven workflow (requirements, architecture, plan, branch, commit, Linear issues). typesafe: skills for the TypeSafe System One API.
  Needs: Claude plan · Get it: `Third-party marketplaces owainlewis-blueprint and typesafe-ai (repo URLs not verified)`
  *Without it:* Optional; typesafe enabled on WSL, blueprint installed but not enabled.
- **cli-anything (marketplace)** — Method for wrapping a GUI application in a scriptable command-line interface.
  Needs: Claude plan · Get it: `/plugin marketplace add HKUDS/CLI-Anything`
  *Without it:* Only needed for cli-anything, which is installed but disabled.
- **Health-data connectors (PubMed, NPI Registry, CMS Coverage, ICD-10 Codes, Era Context)** — claude.ai connectors for medical literature and US healthcare reference data (provider registry, coverage rules, diagnosis codes).
  Needs: Claude plan · Get it: `claude.ai > Settings > Connectors`
  *Without it:* Domain-specific (health products); not part of the general developer workflow. 'Era Context' purpose was not verified.
- **huggingface-skills** — Build, train and use open-source AI models, datasets and Spaces on Hugging Face.
  Needs: Free tool · Get it: `/plugin install huggingface-skills@claude-plugins-official`
  *Without it:* Optional.
- **imageai-cli** — Cheat-sheet for driving the ImageAI command line: image, video and page-layout generation across Gemini, OpenAI and other providers.
  Needs: Gemini / Antigravity · Get it: `Clone the ImageAI repo; the skill lives in its .claude/skills`
  *Without it:* Only relevant to ImageAI users.
- **license-validator (plugin)** — Shared license check used by Chameleon Labs paid plugins (status, troubleshoot, set/rotate license).
  Needs: Other paid account · Get it: `/plugin install license-validator@chameleon-labs (only needed with paid plugins)`
  *Without it:* Paid plugins will not run without it.
- **owainlewis-blueprint (marketplace)** — Third-party marketplace for the blueprint spec-driven workflow plugin.
  Needs: Claude plan · Get it: `/plugin marketplace add owainlewis/blueprint`
  *Without it:* Only needed for blueprint, which is disabled on WSL.
- **ralph-loop** — Runs Claude on the same task over and over (the 'Ralph Wiggum' technique) until it is done.
  Needs: Claude plan · Get it: `/plugin install ralph-loop@claude-plugins-official`
  *Without it:* Long unattended loops spend a lot of usage. Not for beginners.
- **typesafe-ai (marketplace)** — Third-party marketplace for the TypeSafe API skills plugin.
  Needs: Claude plan · Get it: `/plugin marketplace add typesafe-ai/skills`
  *Without it:* Only needed if you work with the TypeSafe API.

