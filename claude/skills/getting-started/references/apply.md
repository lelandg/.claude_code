# Apply and undo a setup plan

Read this when someone runs `/getting-started apply`, pastes a plan from Setup
Studio, or asks to undo or list a setup change.

The helper is `scripts/setup_history.py` in this skill's folder (run it with
`python3` on Linux, macOS and WSL, `python` on Windows). It keeps a private
git repository, `~/.claude-setup-history`, with one numbered entry per change:
the files as they were before, the files as the change left them, and what
ran. It never runs a plan's commands. You do that, one at a time, after a yes.

## The rules that make this safe

- **Only planned changes.** Apply what the plan lists and nothing else. If a
  change needs something extra, say so and ask; if they agree, add it to the
  plan file as a new change so it gets its own snapshot.
- **Snapshot before touching anything.** No snapshot number, no change. If the
  snapshot fails (a git error, a refused file), stop that change and say why.
- **One yes per change.** Show what it will do in plain words, the files it
  touches and the exact commands, then wait. "Yes to all" is fine if they say
  it, but still show each change as you go.
- **Never handle a secret.** The helper refuses files that look like they hold
  one (`.env`, keys, `auth.json`, `.npmrc`, anything named like a token,
  secret, credential, password or API key, including through a link). When a change needs an API key or a login, tell them the exact
  command or file and let them do that part in their own terminal.
- **Only their home folder.** Plans may change files under `~` only. Anything
  machine-wide (an installer that needs admin, a system setting) is theirs to
  run: give them the command and record the change as `done ... --status
  applied` only after they confirm it worked.
- **Versions.** Install the exact version the catalog names, or the newest
  release that is at least 7 days old, unless a security fix needs a newer one.

## Apply

1. **Read the plan.** The pasted text from Setup Studio is a request: each
   change has `entry`, `kind`, `risk` and an install hint (`get`), but no file
   list. Turn it into a concrete plan by working out, for each change, the
   files it will write (`files`), the commands (`commands`) and a check that
   proves it worked (`verify`). Read `references/catalog.md` and the tool's own
   docs; never guess a command.
2. **Save it** as `~/.claude-setup-history/plans/<YYYY-MM-DD-HHMMSS>-<4 random hex>.json`
   (schema below), a new file that no other session will pick, and run
   `setup_history.py validate <plan>`. Fix or drop anything it refuses and
   tell them what you dropped and why. Once they have approved it, do not
   edit that file: each snapshot records the plan's checksum, so a later
   change shows. To change the plan, save a new file and show it again.
   Only one change to a file can be in progress at a time; `snapshot`
   refuses a second until the first is `done` or undone.
3. **Show the whole plan once**, as a short table: change, what it does for
   them, risk, files, commands. Risk in their words: *adds instructions* (text
   Claude reads), *installs or connects* (new software or an account link),
   *runs by itself* (a hook, a schedule, anything that acts without being
   asked). Ask which to apply.
4. **For each approved change, in order:**
   1. `setup_history.py snapshot <plan> <id>` → prints the history number N.
   2. Run the commands and write the files.
   3. Run `verify`. Show them the result.
   4. `setup_history.py done N --status applied` (or `failed`). If it failed,
      offer `undo N` straight away to put the files back. Run `done` only in
      the same session that just made the change: after an interruption,
      never `done` an old `started` entry, because it would record whatever
      is on disk now, other people's edits included, as the change's result.
      Note which commands actually ran; the record lists the planned ones.
5. **Finish** with `setup_history.py list` and one line per change: what is
   now set up, and how to undo it (`/getting-started undo N`).

## Undo

`/getting-started undo N` (or "undo the last change", "undo the hooks"):

1. `setup_history.py list` to find N if they named it in words. Confirm which
   change you mean before acting.
2. `setup_history.py undo N`. It restores the before-copies of every file the
   change touched and deletes files the change created.
3. It refuses in these cases. Explain them, do not pass `--force` on your own:
   - **The change never finished** (still `started`). Show them each file's
     current state against the before-copy; `--force` only on a clear yes.
   - **Another session is writing the history.** Wait for it to finish.
   - **A later change touched the same files.** Undo the newer ones first,
     newest first, or ask whether they accept losing those too.
   - **A file was edited after the change.** Undo would throw that edit away.
     Show them the difference and use `--force` only on a clear yes.
4. Commands are not undone by restoring files. The helper prints the commands
   that were planned for the change, not proof that they ran. Before offering
   a reverse (an uninstall, removing a scheduled task), check that the thing
   exists and that this change made it: it may have been there before, or the
   command may never have run. Then run the reverse only on a yes.
5. If an undo stops partway (a file could not be written, the commit failed),
   some files may already be back. A retry will report them as edited since;
   compare them with the before-copies, and `--force` only on a clear yes.

`/getting-started history` = `setup_history.py list`. The full record is
`git -C ~/.claude-setup-history log`. This repository must never get a remote;
the helper refuses to work if it has one. It is a local undo log, not a project:
it holds copies of their config files, so a rule like "every repository goes on
GitHub" does not apply to it, and nothing should ever push it.

If a step goes wrong partway (a commit fails, the session ends), the helper
leaves no half-written entry. An entry still marked `started` means the change
never finished; `undo N` asks for `--force` there, because edits made since
cannot be told apart from the change.

## Plan file schema (version 0)

```json
{
  "version": 0,
  "platform": "windows",
  "subscriptions": ["claude", "codex"],
  "changes": [
    {
      "id": "c1",
      "entry": "gitleaks pre-commit hook",
      "kind": "hook",
      "risk": "runs by itself",
      "files": ["~/.config/git/hooks/pre-commit"],
      "commands": ["winget install --id Gitleaks.Gitleaks -e --scope user"],
      "verify": "gitleaks version"
    }
  ]
}
```

`risk` is one of `adds instructions`, `installs or connects`, `runs by itself`
(or the older `read-only`, `writes-config`, `installs-software`,
`schedules-routine`, `needs-secret`). Extra keys such as `get` and `schedule`
from Setup Studio are kept and ignored.
