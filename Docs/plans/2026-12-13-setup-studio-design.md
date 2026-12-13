# Setup Studio — design (draft)

Date: 2026-12-13
Status: draft
Related: `claude/skills/getting-started/`, `Docs/tool-inventory.md`

## Goal

Help any developer work the way we do: a Claude subscription at the core, with
Codex (ChatGPT) and Antigravity/agy (Gemini) or Copilot added when they already
pay for them. Beginners get a guided, visual setup; nothing changes on their
machine without a preview, a yes, and an undo.

## Three pieces

1. **The tool inventory** (`Docs/tool-inventory.md`, generated) — every skill,
   plugin, agent, hook, MCP server, scheduled routine, CLI, scanner and repo
   setting the system relies on, each with a plain description, what it needs
   (Claude only / Codex / agy / Copilot / free tool), tier (starter /
   intermediate / advanced), and whether it is shareable.
2. **getting-started, extended** — new optional "packs" the interview can offer
   after Step 4: *Security routines*, *PR & landing routines*, *Review council*
   (multi-model), *Memory & notes*, *Docs & code map*. Each pack is a list of
   inventory entries plus the routines that keep them running.
3. **Setup Studio artifact** — an interactive page that shows the proposed
   changes visually, explains each one (asking Claude on the viewer's own
   subscription), and records an approval history with undo.

## What an artifact can and cannot do (checked 2026-12-13, runtime contract 0.2.110)

| Need | Capability | Works for |
|---|---|---|
| Explain a tool, tailor a plan, answer "what does this do?" | `sample` — calls Claude on the **viewer's** subscription; consent asked on first call | anyone signed in to claude.ai |
| Remember choices, approval history, per-person | `db` — per-person rows, survives visits and devices | anyone signed in |
| Read the user's files / write config / run commands | `desktop` with `"full-access"` — only once installed as an app from the Claude desktop app | **only people in our own organization**, or an Anthropic-approved owner. Outsiders get a notice with no Allow. |
| Download a generated file | `downloads` | anyone |

Consequence: for strangers the artifact **cannot touch their disk**. So the
artifact plans and records; a local agent applies.

## Apply / undo design

```
Setup Studio (browser)            Claude Code on their machine
------------------------          -----------------------------
pick packs, see diff   ──plan──▶  /getting-started apply <plan>
approve each change               1. snapshot  (git commit in ~/.claude-setup-history)
history + undo buttons ◀─status── 2. apply one change, verify
                                  3. record change id → snapshot id
undo #N  ──"undo N" prompt──────▶ /getting-started undo N  (git revert of that change)
```

- The plan is a small JSON document (schema below) the page shows as a copyable
  prompt / downloadable file. The local skill refuses anything not in the plan.
- **Snapshots:** before the first change the skill copies every file it will
  touch into a private git repo (`~/.claude-setup-history`, never pushed), one
  commit per change. Undo = restore that commit's "before" files. History = `git log`.
- **Security grants:** each change carries a risk level (read-only, writes
  config, installs software, schedules a routine, needs a secret). Secrets are
  never typed into the page; the skill asks the human to set them in their own
  terminal.
- **Same-org fast path:** inside our organization, the installed desktop app
  with `full-access` can do the snapshot/apply/undo itself, same JSON plan, same
  history repo — so both paths share one undo log.

## Plan schema (v0)

```json
{
  "version": 0,
  "created": "2026-12-13T09:40",
  "subscriptions": ["claude-pro", "chatgpt-plus"],
  "platform": "windows",
  "changes": [
    {
      "id": "c1",
      "entry": "gitleaks pre-commit hook",
      "kind": "hook",
      "risk": "writes-config",
      "files": ["~/.config/git/hooks/pre-commit"],
      "commands": ["winget install --id Gitleaks.Gitleaks -e --version <pinned>"],
      "verify": "gitleaks version"
    }
  ]
}
```

## Open questions

- For teammates inside our claude.ai organization, ship the desktop
  full-access path too, or keep everyone on the plan-file path?
- Which routines are safe to offer strangers on a schedule (cloud routines cost
  usage; local Task Scheduler needs the machine on)?
