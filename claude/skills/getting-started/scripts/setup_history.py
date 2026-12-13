#!/usr/bin/env python3
"""Snapshot, history and undo for /getting-started apply.

Every change a setup plan makes is recorded in a private git repository
(default ~/.claude-setup-history, never pushed). Before a change, the files it
will touch are copied in; after it, their new state is copied in too. Undo puts
the "before" copies back, and refuses when a file has been edited since.

The helper never runs a plan's commands. Claude shows each command, waits for
the person's yes and runs it; this script only guards the files.

    setup_history.py validate PLAN.json
    setup_history.py snapshot PLAN.json CHANGE_ID     # prints the history number N
    setup_history.py done N --status applied|failed
    setup_history.py undo N [--force]
    setup_history.py list [--json]
    setup_history.py check

Standard library only. Works with python3 on Linux/macOS/WSL and python on Windows.
"""
from __future__ import annotations

import argparse
import fnmatch
import hashlib
import json
import os
import shutil
import subprocess
import sys
from datetime import datetime
from pathlib import Path

SCHEMA_VERSION = 0
KINDS_RISK = {"adds-instructions", "installs-or-connects", "runs-by-itself",
              "read-only", "writes-config", "installs-software",
              "schedules-routine", "needs-secret"}

# Files that may hold a secret. A plan that touches one is refused: a snapshot
# would copy the secret into the history repo, and a secret is the person's to
# type in their own terminal, never an agent's.
SECRET_NAMES = [
    ".env", ".env.*", "*.pem", "*.key", "*.p12", "*.pfx", "id_rsa*", "id_ed25519*",
    "id_ecdsa*", "*credential*", ".pgpass", ".netrc", ".npmrc", ".pypirc",
    "auth.json", "*token*", "*secret*", "*api_key*", "*apikey*", "*password*",
]


class PlanError(Exception):
    """The plan or the request is not safe or not valid. Nothing was changed."""


# ---------------------------------------------------------------- paths

def default_history() -> Path:
    return Path(os.environ.get("SETUP_HISTORY_DIR") or Path.home() / ".claude-setup-history")


def expand(raw: str, home: Path) -> Path:
    if raw == "~" or raw.startswith("~/") or raw.startswith("~\\"):
        raw = str(home) + raw[1:]
    return Path(raw)


def is_secret_path(path: Path) -> bool:
    name = path.name.lower()
    return any(fnmatch.fnmatch(name, pat) for pat in SECRET_NAMES)


def _resolved(path: Path) -> Path:
    return Path(os.path.realpath(path))


def check_file_allowed(raw: str, home: Path, history: Path) -> Path:
    path = expand(raw, home)
    if not path.is_absolute():
        raise PlanError(f"{raw}: use an absolute path or one starting with ~")
    real, real_home = _resolved(path), _resolved(home)
    if real != real_home and real_home not in real.parents:
        raise PlanError(f"{raw}: outside your home folder; a setup plan may only change files under ~")
    real_hist = _resolved(history)
    if real == real_hist or real_hist in real.parents:
        raise PlanError(f"{raw}: inside the history repository itself")
    # Check the name given and the file it really is: a harmless-looking
    # symlink must not reach a secret.
    if is_secret_path(path) or is_secret_path(real):
        raise PlanError(f"{raw}: looks like a file that holds a secret; set it yourself, not through a plan")
    if real.is_dir():
        raise PlanError(f"{raw}: is a folder; list the files inside it instead")
    if real.exists() and not real.is_file():
        raise PlanError(f"{raw}: is not a regular file")
    return real


# ---------------------------------------------------------------- plan

def load_plan(plan_path: Path) -> dict:
    try:
        plan = json.loads(Path(plan_path).read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        raise PlanError(f"cannot read the plan: {exc}") from exc
    return plan


def validate_plan(plan: dict, home: Path, history: Path) -> list[dict]:
    if not isinstance(plan, dict) or plan.get("version") != SCHEMA_VERSION:
        raise PlanError(f"plan version must be {SCHEMA_VERSION}")
    changes = plan.get("changes")
    if not isinstance(changes, list) or not changes:
        raise PlanError("plan has no changes")
    seen = set()
    for ch in changes:
        if not isinstance(ch, dict):
            raise PlanError("each change must be an object")
        cid = ch.get("id")
        if not isinstance(cid, str) or not cid or cid in seen:
            raise PlanError(f"change id missing or repeated: {cid!r}")
        seen.add(cid)
        if not isinstance(ch.get("entry"), str) or not ch["entry"].strip():
            raise PlanError(f"{cid}: entry (what it is) is required")
        risk = str(ch.get("risk", "")).strip().lower().replace(" ", "-")
        if risk not in KINDS_RISK:
            raise PlanError(f"{cid}: risk must be one of {sorted(KINDS_RISK)}")
        for key in ("files", "commands"):
            val = ch.get(key, [])
            if not isinstance(val, list) or not all(isinstance(v, str) for v in val):
                raise PlanError(f"{cid}: {key} must be a list of strings")
        for raw in ch.get("files", []):
            check_file_allowed(raw, home, history)
    return changes


# ---------------------------------------------------------------- git

# Variables that would point git at a different repository than -C names.
_GIT_LOCATION_VARS = ("GIT_DIR", "GIT_WORK_TREE", "GIT_COMMON_DIR", "GIT_INDEX_FILE",
                      "GIT_OBJECT_DIRECTORY", "GIT_ALTERNATE_OBJECT_DIRECTORIES",
                      "GIT_NAMESPACE", "GIT_CEILING_DIRECTORIES", "GIT_DISCOVERY_ACROSS_FILESYSTEM")


def git_env() -> dict:
    """The caller's environment minus anything that redirects git to another repo."""
    return {k: v for k, v in os.environ.items() if k not in _GIT_LOCATION_VARS}


def _git_run(history: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["git", "-C", str(history), *args], capture_output=True, text=True, env=git_env())


def git(history: Path, *args: str) -> str:
    out = _git_run(history, *args)
    if out.returncode != 0:
        raise PlanError(f"git {' '.join(args)} failed: {out.stderr.strip() or out.stdout.strip()}")
    return out.stdout.strip()


def _is_journal(history: Path) -> bool:
    """Only the repository's own (local) marker counts, never an inherited value."""
    out = _git_run(history, "config", "--local", "--get", "setup-history.localOnly")
    return out.stdout.strip() == "true"


def ensure_repo(history: Path) -> None:
    """Use a dedicated history repository: a new one, or one this helper made.
    Never an ordinary project, whose files a rollback would reset."""
    if not (history / ".git").exists():
        if history.exists() and any(history.iterdir()):
            raise PlanError(f"{history} already has files and is not a setup history; choose a new folder")
        history.mkdir(parents=True, exist_ok=True)
        git(history, "init", "-q")
        git(history, "config", "--local", "setup-history.localOnly", "true")  # new-repo adopt refuses this repo
        git(history, "config", "user.name", "setup-history")
        git(history, "config", "user.email", "setup-history@localhost")
        (history / "README.md").write_text(
            "Private undo log for /getting-started apply. Never push this repository.\n",
            encoding="utf-8")
        commit(history, "start setup history")
    elif not _is_journal(history):
        raise PlanError(f"{history} is a git repository but not a setup history "
                        "(no local setup-history.localOnly marker); choose a new folder")
    if git(history, "remote"):
        raise PlanError(f"{history} has a git remote; this history must stay on this machine. Remove the remote first.")
    if os.name != "nt":
        os.chmod(history, 0o700)  # copies of config files: owner only, every time


def commit(history: Path, message: str) -> str:
    """Commit everything, or put the repository back as it was and raise."""
    try:
        git(history, "add", "-A")
        git(history, "commit", "-q", "--allow-empty", "-m", message)
    except PlanError:
        _git_run(history, "reset", "-q", "--hard", "HEAD")
        _git_run(history, "clean", "-fdq")
        raise
    return git(history, "rev-parse", "--short", "HEAD")


def recheck_files(manifest: dict, history: Path) -> None:
    """Paths recorded at snapshot time must still be the same safe files."""
    home = Path(manifest["home"])
    for path in manifest["files"]:
        if str(check_file_allowed(path, home, history)) != path:
            raise PlanError(f"{path}: now points somewhere else (a link changed); refusing to touch it")


# ---------------------------------------------------------------- records

def _entries_dir(history: Path) -> Path:
    return history / "changes"


def _entry_dir(history: Path, n: int) -> Path:
    return _entries_dir(history) / f"{n:04d}"


def _read_manifest(history: Path, n: int) -> dict:
    path = _entry_dir(history, n) / "manifest.json"
    if not path.exists():
        raise PlanError(f"no change number {n} in the history")
    return json.loads(path.read_text(encoding="utf-8"))


def _write_manifest(history: Path, n: int, manifest: dict) -> None:
    path = _entry_dir(history, n) / "manifest.json"
    path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")


def _next_number(history: Path) -> int:
    root = _entries_dir(history)
    nums = [int(p.name) for p in root.iterdir() if p.name.isdigit()] if root.exists() else []
    return max(nums, default=0) + 1


def _copy_state(files: list[str], dest: Path) -> list[bool]:
    dest.mkdir(parents=True, exist_ok=True)
    existed = []
    for i, path in enumerate(files):
        p = Path(path)
        if p.is_file():
            shutil.copy2(p, dest / str(i))
            existed.append(True)
        else:
            existed.append(False)
    return existed


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M")


def snapshot(plan_path: Path, change_id: str, home: Path, history: Path) -> int:
    plan = load_plan(plan_path)
    changes = validate_plan(plan, home, history)
    change = next((c for c in changes if c["id"] == change_id), None)
    if change is None:
        raise PlanError(f"change {change_id!r} is not in the plan; only planned changes can be applied")
    ensure_repo(history)
    files = [str(check_file_allowed(f, home, history)) for f in change.get("files", [])]
    # A file stays reserved while a change to it is unfinished, so two sessions
    # cannot interleave writes and record each other's work as their own.
    mine = {os.path.normcase(f) for f in files}
    for other in history_list(history):
        if other["status"] == "started" and mine & {os.path.normcase(f) for f in other["files"]}:
            raise PlanError(f"#{other['n']} ({other['entry']}) is still in progress on the same files; "
                            "finish or undo it first")
    n = _next_number(history)
    try:
        existed = _copy_state(files, _entry_dir(history, n) / "before")
    except OSError as exc:
        shutil.rmtree(_entry_dir(history, n), ignore_errors=True)
        raise PlanError(f"could not copy the files for #{n}: {exc}; nothing was recorded") from exc
    manifest = {
        "n": n, "id": change_id, "home": str(_resolved(home)),
        "plan": str(Path(plan_path).resolve()),
        "plan_sha256": hashlib.sha256(Path(plan_path).read_bytes()).hexdigest(), "entry": change["entry"], "kind": change.get("kind", ""),
        "risk": str(change["risk"]).strip().lower().replace(" ", "-"), "files": files, "existed_before": existed,
        "commands": change.get("commands", []), "verify": change.get("verify", ""),
        "status": "started", "started": _now(),
    }
    try:
        _write_manifest(history, n, manifest)
    except OSError as exc:
        shutil.rmtree(_entry_dir(history, n), ignore_errors=True)
        raise PlanError(f"could not write the record for #{n}: {exc}; nothing was recorded") from exc
    commit(history, f"#{n} before: {change['entry']}")
    return n


def done(n: int, status: str, history: Path) -> dict:
    if status not in ("applied", "failed"):
        raise PlanError("status must be applied or failed")
    ensure_repo(history)
    manifest = _read_manifest(history, n)
    if manifest["status"] != "started":
        raise PlanError(f"#{n} is already {manifest['status']}")
    recheck_files(manifest, history)
    manifest["exists_after"] = _copy_state(manifest["files"], _entry_dir(history, n) / "after")
    manifest["status"], manifest["finished"] = status, _now()
    _write_manifest(history, n, manifest)
    commit(history, f"#{n} {status}: {manifest['entry']}")
    return manifest


def _same(a: Path, b: Path) -> bool:
    return a.read_bytes() == b.read_bytes()


def edited_since(manifest: dict, history: Path) -> list[str]:
    """Files whose current state differs from what the change left behind."""
    if "exists_after" not in manifest:
        return []
    after = _entry_dir(history, manifest["n"]) / "after"
    changed = []
    for i, path in enumerate(manifest["files"]):
        p, existed = Path(path), manifest["exists_after"][i]
        if p.exists() and not p.is_file():
            changed.append(path)
        elif existed != p.is_file() or (existed and not _same(p, after / str(i))):
            changed.append(path)
    return changed


def later_changes_touching(manifest: dict, history: Path) -> list[int]:
    later = []
    root = _entries_dir(history)
    for d in sorted(root.iterdir()):
        if d.name.isdigit() and int(d.name) > manifest["n"] and (d / "manifest.json").exists():
            other = _read_manifest(history, int(d.name))
            mine = {os.path.normcase(f) for f in manifest["files"]}
            if other["status"] != "undone" and mine & {os.path.normcase(f) for f in other["files"]}:
                later.append(other["n"])
    return later


def undo(n: int, history: Path, force: bool = False) -> dict:
    ensure_repo(history)
    manifest = _read_manifest(history, n)
    if manifest["status"] == "undone":
        raise PlanError(f"#{n} is already undone")
    recheck_files(manifest, history)
    if manifest["status"] == "started" and not force:
        raise PlanError(f"#{n} never finished, so edits since it began cannot be told apart from the change; "
                        "check the files with the person, then pass --force to put the before-copies back")
    if not force:
        later = later_changes_touching(manifest, history)
        if later:
            raise PlanError(f"#{n} shares files with later change(s) {later}; undo those first, newest first (or pass --force)")
        edited = edited_since(manifest, history)
        if edited:
            raise PlanError(f"#{n}: edited since the change: {edited}. Undo would discard those edits (pass --force to accept)")
    before = _entry_dir(history, n) / "before"
    for i, path in enumerate(manifest["files"]):
        p = Path(path)
        if p.exists() and not p.is_file():
            raise PlanError(f"{path}: is now a folder or special file; restore it by hand")
        if manifest["existed_before"][i]:
            p.parent.mkdir(parents=True, exist_ok=True)
            missing = not p.exists()
            if missing:
                # Recreate it owner-only before any content lands, then give it
                # back the permissions it had when the snapshot was taken.
                os.close(os.open(p, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600))
            # Content only: an existing file keeps its current permissions, so
            # undo never loosens access someone tightened after the change.
            shutil.copyfile(before / str(i), p)
            if missing:
                shutil.copymode(before / str(i), p)
        elif p.is_file():
            p.unlink()
    manifest["status"], manifest["undone"] = "undone", _now()
    _write_manifest(history, n, manifest)
    commit(history, f"#{n} undone: {manifest['entry']}")
    return manifest


def history_list(history: Path) -> list[dict]:
    root = _entries_dir(history)
    if not root.exists():
        return []
    return [_read_manifest(history, int(d.name)) for d in sorted(root.iterdir())
            if d.name.isdigit() and (d / "manifest.json").exists()]


class HistoryLock:
    """One writer at a time: two sessions must not share a history number or
    roll back each other's work. The lock file sits beside the repository."""

    def __init__(self, history: Path):
        self.path = Path(str(history) + ".lock")
        self.fd = None

    def __enter__(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        try:
            self.fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            raise PlanError(f"another session is writing the setup history ({self.path} exists). "
                            "Wait for it; delete that file only if no other session is running.") from None
        os.write(self.fd, str(os.getpid()).encode())
        return self

    def __exit__(self, *exc):
        os.close(self.fd)
        self.path.unlink(missing_ok=True)
        return False


# ---------------------------------------------------------------- CLI

def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--history", type=Path, default=None, help="history repo (default ~/.claude-setup-history)")
    ap.add_argument("--home", type=Path, default=None, help=argparse.SUPPRESS)
    sub = ap.add_subparsers(dest="cmd", required=True)
    v = sub.add_parser("validate"); v.add_argument("plan", type=Path)
    s = sub.add_parser("snapshot"); s.add_argument("plan", type=Path); s.add_argument("change_id")
    d = sub.add_parser("done"); d.add_argument("n", type=int); d.add_argument("--status", required=True)
    u = sub.add_parser("undo"); u.add_argument("n", type=int); u.add_argument("--force", action="store_true")
    li = sub.add_parser("list"); li.add_argument("--json", action="store_true")
    sub.add_parser("check")
    args = ap.parse_args(argv)
    history = Path(os.path.realpath(args.history or default_history()))  # one lock per real repository
    home = Path(os.path.abspath(args.home or Path.home()))
    try:
        if args.cmd in ("snapshot", "done", "undo", "check"):
            with HistoryLock(history):
                return _run(args, history, home)
        return _run(args, history, home)
    except PlanError as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 2


def _run(args, history: Path, home: Path) -> int:
    if args.cmd == "validate":
        changes = validate_plan(load_plan(args.plan), home, history)
        for ch in changes:
            print(f"{ch['id']}: {ch['entry']} [{ch['risk']}] files={len(ch.get('files', []))} commands={len(ch.get('commands', []))}")
        print(f"OK: {len(changes)} change(s)")
    elif args.cmd == "snapshot":
        print(snapshot(args.plan, args.change_id, home, history))
    elif args.cmd == "done":
        m = done(args.n, args.status, history)
        print(f"#{m['n']} {m['status']}: {m['entry']}")
    elif args.cmd == "undo":
        m = undo(args.n, history, args.force)
        print(f"#{m['n']} undone: {m['entry']}")
        if m["commands"]:
            print("Files are restored. These commands were part of the change and are not undone by this.")
            print("Check whether each one actually ran, and that what it made is still from this change, before reversing it:")
            for c in m["commands"]:
                print(f"  {c}")
    elif args.cmd == "list":
        items = history_list(history)
        if args.json:
            print(json.dumps(items, indent=2))
        elif not items:
            print("No changes recorded yet.")
        for m in ([] if args.json else items):
            print(f"#{m['n']:<4} {m['status']:<8} {m.get('started', ''):<16} {m['entry']}")
    elif args.cmd == "check":
        ensure_repo(history)
        print(f"OK: {history} exists, has no remote, {len(history_list(history))} change(s) recorded")
    return 0


if __name__ == "__main__":
    sys.exit(main())
