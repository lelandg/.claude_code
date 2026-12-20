#!/usr/bin/env python3
"""Snapshot isolation, config loading, CLI drivers, and strict JSON validation.

Mirrors ``tools/council/council.py``'s security model (base-branch-only config
overlays and rules, isolated commit-blob snapshot, read-only CLI flags, and
atomic run-folder reservation) while exposing a clean driver interface so a
Phase 2 cloud/API runner can plug in without changing the review pipeline.
"""
from __future__ import annotations

import json
import math
import os
import re
import shutil
import signal
import subprocess
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Protocol

REPO = Path(__file__).resolve().parents[2]
BUNDLED_CONFIG = REPO / "config" / "council.toml"
USER_CONFIG = Path.home() / ".config" / "agents" / "council.toml"
PROJECT_OVERLAY = Path(".agents") / "council.toml"
GLOBAL_RULES = Path.home() / ".config" / "agents" / "AGENTS.md"
INSTRUCTIONS = Path.home() / ".claude" / "instructions"

EXIT_OK, EXIT_FINDINGS, EXIT_MEMBER_FAILED, EXIT_ERROR = 0, 2, 10, 20
EFFORTS = ("low", "medium", "high", "xhigh", "max")
NAME = re.compile(r"[a-z][a-z0-9_-]{0,31}")
MODEL = re.compile(r"[A-Za-z0-9][A-Za-z0-9._-]{0,79}")
BANNED_MODEL = re.compile(
    r"(?<![A-Za-z0-9])gpt-5\.6(?![A-Za-z0-9._-])|(?<![A-Za-z0-9])sol(?![A-Za-z0-9])",
    re.IGNORECASE,
)
AGY_EFFORT_SUFFIX = re.compile(r"-(?:" + "|".join(EFFORTS) + r")$", re.IGNORECASE)
MEMBER_KEYS = {"cli", "model", "effort", "timeout"}
OVERLAY_KEYS = {"schema_version", "default", "councils", "focus"}
VERDICTS = ("clean", "findings", "incomplete")
SEVERITIES = ("critical", "major", "minor")
VERIFIER_DECISIONS = ("confirmed", "upgraded", "rejected")
RECHECK_STATUSES = ("fixed", "partial", "unfixed")
FINDING_TEXT = ("title", "file", "detail")
PLACEHOLDER = re.compile(r"\{\{([A-Z_]+)\}\}")
DEFAULT_TIMEOUT = 1800

# agy runs the commands in <folder>/hooks.json outside its sandbox. Never in the
# snapshot, not even the base's copy: a base hook can call a script the head changed.
HOOK_FOLDERS = (".agents", ".agent", "_agents", "_agent")
AUTOLOADED = (
    "AGENTS.md",
    "AGENTS.override.md",
    "CLAUDE.md",
    "CLAUDE.local.md",
    "GEMINI.md",
    ".github/copilot-instructions.md",
    ".claude/settings.json",
    ".claude/settings.local.json",
    ".mcp.json",
    ".vscode/mcp.json",
    ".codex",
    ".gemini",
    ".copilot",
    *HOOK_FOLDERS,
)
MATERIAL = ".deep-review"
RESERVED_NAMES = {
    "tree",
    "rules",
    "changed-autoloaded",
    "context-pack",
    "con",
    "prn",
    "aux",
    "nul",
    *(f"com{i}" for i in range(1, 10)),
    *(f"lpt{i}" for i in range(1, 10)),
}
MAX_ARG_PROMPT = 28000
RULE_NAMES = ("AGENTS.md", "CLAUDE.md", "GEMINI.md")
CMD_UNSAFE = re.compile(r'["&|<>^%\r\n]')
AGY_READ_RULE = '{"permissions":{"allow":["read_file(*)"],"deny":["command(*)"]}}'


class DeepReviewError(Exception):
    """Condition that stops a run before or during setup."""


@dataclass
class Member:
    name: str
    cli: str
    model: str
    effort: str | None = None
    timeout: int = DEFAULT_TIMEOUT


@dataclass
class Config:
    members: dict[str, Member]
    default: list[str]
    councils: dict[str, list[str]]
    focus: str = ""
    repo_focus: str = ""
    sources: list[str] = field(default_factory=list)


@dataclass
class Job:
    """One isolated review invocation."""

    member: Member
    repo: Path
    out: Path
    shared: Path
    prompt: str


@dataclass
class Invocation:
    argv: list[str]
    stdin: str | None = None
    cwd: Path | None = None
    result_file: Path | None = None
    env_drop: tuple[str, ...] = ()


class Driver(Protocol):
    """Extensible driver protocol for local CLIs and future cloud backends."""

    def __call__(self, job: Job) -> Invocation: ...


# --------------------------------------------------------------------------
# Drivers
# --------------------------------------------------------------------------

def drive_codex(job: Job) -> Invocation:
    m = job.member
    result = job.out / "result.md"
    argv = ["codex", "exec", "-m", m.model]
    if m.effort:
        argv += ["-c", f"model_reasoning_effort={m.effort}"]
    argv += [
        "-c",
        "mcp_servers={}",
        "-s",
        "read-only",
        "-C",
        str(job.repo),
        "--skip-git-repo-check",
        "--ephemeral",
        "-o",
        str(result),
        "-",
    ]
    return Invocation(argv, stdin=job.prompt, cwd=job.repo, result_file=result)


def drive_agy(job: Job) -> Invocation:
    m = job.member
    model = f"{m.model}-{m.effort}" if m.effort else m.model
    if len(job.prompt) > MAX_ARG_PROMPT:
        raise DeepReviewError(
            f"the prompt is {len(job.prompt):,} characters; agy takes it as a command-line "
            f"argument and the limit is {MAX_ARG_PROMPT:,}. Shorten --purpose or --focus"
        )
    argv = [
        "agy",
        "--model",
        model,
        "--mode",
        "plan",
        "--sandbox",
        "--settings",
        AGY_READ_RULE,
        "--add-dir",
        str(job.repo),
        "--add-dir",
        str(job.shared),
        "--print-timeout",
        f"{m.timeout}s",
        f"-p={job.prompt}",
    ]
    return Invocation(argv, cwd=job.repo)


def drive_copilot(job: Job) -> Invocation:
    m = job.member
    argv = [
        "copilot",
        "-C",
        str(job.repo),
        "-s",
        "--no-color",
        "--no-auto-update",
        "--no-ask-user",
        "--disable-builtin-mcps",
        "--no-custom-instructions",
        "--stream",
        "off",
        "--model",
        m.model,
    ]
    if m.effort:
        argv += ["--reasoning-effort", m.effort]
    argv += [
        "--deny-tool=write",
        "--deny-tool=shell",
        "--deny-tool=memory",
        "--allow-tool=read",
        "--add-dir",
        str(job.shared),
    ]
    return Invocation(
        argv,
        stdin=job.prompt,
        cwd=job.repo,
        env_drop=("COPILOT_ALLOW_ALL", "COPILOT_ALLOW_ALL_TOOLS", "COPILOT_ALLOW_ALL_PATHS"),
    )


def drive_claude(job: Job) -> Invocation:
    m = job.member
    argv = ["claude", "-p", "--model", m.model]
    if m.effort:
        argv += ["--effort", m.effort]
    argv += [
        "--tools",
        "Read",
        "Grep",
        "Glob",
        "--strict-mcp-config",
        "--mcp-config",
        '{"mcpServers":{}}',
        "--setting-sources",
        "user",
        "--no-session-persistence",
        "--add-dir",
        str(job.shared),
    ]
    return Invocation(argv, stdin=job.prompt, cwd=job.repo)


DRIVERS: dict[str, Driver] = {
    "codex": drive_codex,
    "agy": drive_agy,
    "copilot": drive_copilot,
    "claude": drive_claude,
}


# --------------------------------------------------------------------------
# Config
# --------------------------------------------------------------------------

def _read_toml(path: Path) -> dict:
    try:
        with path.open("rb") as fh:
            return tomllib.load(fh)
    except FileNotFoundError:
        raise DeepReviewError(f"config not found: {path}") from None
    except tomllib.TOMLDecodeError as exc:
        raise DeepReviewError(f"{path}: not valid TOML ({exc})") from None


def _names(value, where: str) -> list[str]:
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        raise DeepReviewError(f"{where}: expected a list of member names")
    return list(value)


def _member(name: str, raw, where: str) -> Member:
    if not NAME.fullmatch(name) or name in RESERVED_NAMES:
        raise DeepReviewError(
            f"{where}: member name {name!r} must be lowercase letters, digits, - or _, "
            "and not a reserved folder or Windows device name"
        )
    if not isinstance(raw, dict):
        raise DeepReviewError(f"{where}: [members.{name}] must be a table")
    unknown = set(raw) - MEMBER_KEYS
    if unknown:
        raise DeepReviewError(f"{where}: member {name!r} has unknown keys: {', '.join(sorted(unknown))}")
    cli, model = raw.get("cli"), raw.get("model")
    if not isinstance(cli, str) or cli not in DRIVERS:
        raise DeepReviewError(f"{where}: member {name!r} has cli {cli!r}; known CLIs: {', '.join(sorted(DRIVERS))}")
    if not isinstance(model, str) or not MODEL.fullmatch(model):
        raise DeepReviewError(f"{where}: member {name!r} needs a plain model id")
    if BANNED_MODEL.search(model):
        raise DeepReviewError(f"{where}: member {name!r} names {model!r}, which no agent may run")
    if cli == "agy" and AGY_EFFORT_SUFFIX.search(model):
        raise DeepReviewError(
            f"{where}: member {name!r} model {model!r} ends in an effort suffix; give the "
            'model without it and set the effort (effort = "..." or @effort)'
        )
    effort = raw.get("effort")
    if effort is not None and effort not in EFFORTS:
        raise DeepReviewError(f"{where}: member {name!r} effort {effort!r} is not one of {', '.join(EFFORTS)}")
    timeout = raw.get("timeout", DEFAULT_TIMEOUT)
    if not isinstance(timeout, int) or isinstance(timeout, bool) or not 30 <= timeout <= 7200:
        raise DeepReviewError(f"{where}: member {name!r} timeout must be 30 to 7200 seconds")
    return Member(name, cli, model, effort, timeout)


def _councils(raw, where: str) -> dict[str, list[str]]:
    if not isinstance(raw, dict):
        raise DeepReviewError(f"{where}: [councils] must be a table")
    out = {}
    for name, body in raw.items():
        if not NAME.fullmatch(name):
            raise DeepReviewError(f"{where}: council name {name!r} is not valid")
        if not isinstance(body, dict) or set(body) != {"members"}:
            raise DeepReviewError(f"{where}: [councils.{name}] takes exactly one key, members = [...]")
        out[name] = _names(body["members"], f"{where} councils.{name}.members")
    return out


def find_config(explicit: str | None, env: dict[str, str] | None = None) -> Path:
    env = os.environ if env is None else env
    if explicit:
        return Path(explicit)
    for var in ("AGENT_DEEP_REVIEW_CONFIG", "AGENT_COUNCIL_CONFIG"):
        if env.get(var):
            return Path(env[var])
    return USER_CONFIG if USER_CONFIG.is_file() else BUNDLED_CONFIG


def load_config(path: Path, overlay: tuple[str, str] | None = None) -> Config:
    """Load the user's config. overlay is (text, label) of a repo's base-branch overlay, or None."""
    raw = _read_toml(path)
    where = str(path)
    members_raw = raw.get("members")
    if not isinstance(members_raw, dict) or not members_raw:
        raise DeepReviewError(f"{where}: no [members.*] defined")
    cfg = Config(
        members={n: _member(n, body, where) for n, body in members_raw.items()},
        default=_names(raw.get("default", []), f"{where} default"),
        councils=_councils(raw.get("councils", {}), where),
        focus=str(raw.get("focus", "")),
        sources=[where],
    )
    if overlay:
        text, label = overlay
        try:
            apply_overlay(cfg, tomllib.loads(text), label)
        except tomllib.TOMLDecodeError as exc:
            raise DeepReviewError(f"{label}: not valid TOML ({exc})") from None
    for label, names in [("default", cfg.default), *((f"councils.{k}", v) for k, v in cfg.councils.items())]:
        for n in names:
            if n not in cfg.members:
                raise DeepReviewError(
                    f"{label} names {n!r}, which is not a defined member (defined: {', '.join(sorted(cfg.members))})"
                )
    return cfg


def apply_overlay(cfg: Config, raw: dict, where: str) -> None:
    extra = set(raw) - OVERLAY_KEYS
    if extra:
        raise DeepReviewError(
            f"{where}: a project council file may set only "
            f"{', '.join(sorted(OVERLAY_KEYS - {'schema_version'}))}; found {', '.join(sorted(extra))}"
        )
    if "default" in raw:
        cfg.default = list(dict.fromkeys([*cfg.default, *_names(raw["default"], f"{where} default")]))
    if "councils" in raw:
        for name, names in _councils(raw["councils"], where).items():
            if name in cfg.councils:
                raise DeepReviewError(
                    f"{where}: council {name!r} is already defined in the user's config; "
                    "a repository may add councils, not redefine them"
                )
            cfg.councils[name] = names
    if "focus" in raw:
        cfg.repo_focus = str(raw["focus"])
    cfg.sources.append(where)


def check_effort(effort: str, where: str = "--effort") -> str:
    if effort not in EFFORTS:
        raise DeepReviewError(f"{where}: effort {effort!r} is not one of {', '.join(EFFORTS)}")
    return effort


def split_effort(spec: str) -> tuple[str, str | None]:
    head, at, effort = spec.rpartition("@")
    return (head, effort) if at else (spec, None)


def adhoc_member(spec: str) -> Member:
    where = f"--member {spec!r}"
    name, eq, rest = spec.partition("=")
    if not eq:
        name, rest = "", spec
    cli, colon, model = rest.partition(":")
    if not colon:
        raise DeepReviewError(f"{where}: expected [name=]cli:model[@effort], e.g. codex:gpt-6-astra@xhigh")
    model, effort = split_effort(model)
    if effort is not None:
        check_effort(effort, where)
    if not name:
        name = re.sub(r"[^a-z0-9_-]+", "-", (f"{model}-{effort}" if effort else model).lower()).strip("-")
        name = name if name[:1].isalpha() else f"{cli}-{name}"
        name = name[:32].rstrip("-")
    raw = {"cli": cli, "model": model, **({"effort": effort} if effort else {})}
    return _member(name.strip(), raw, where)


# --------------------------------------------------------------------------
# Executable discovery & execution
# --------------------------------------------------------------------------

def strip_dot_slash(path: str) -> str:
    """Normalize separators and drop leading "./" prefixes, keeping dot-directories.

    str.lstrip("./") would turn ".claude/x" into "claude/x"; this does not.
    """
    return re.sub(r"^(?:\./)+", "", path.replace("\\", "/"))


def find_cli(name: str, env: dict[str, str] | None = None) -> str | None:
    """Resolve a CLI executable, checking common per-user Windows locations."""
    if name == "ast-grep":
        found = shutil.which("ast-grep")
        if found:
            return found
        if os.name == "nt":
            # ast-grep's short alias. Only trusted on Windows: on Linux and WSL
            # /usr/bin/sg is the shadow-utils set-group command.
            return shutil.which("sg") or _windows_extra_cli("ast-grep", env)
        return None
    found = shutil.which(name)
    if found:
        return found
    if os.name == "nt":
        return _windows_extra_cli(name, env)
    return None


def _windows_extra_cli(name: str, env: dict[str, str] | None = None) -> str | None:
    if os.name != "nt":
        return None
    env = os.environ if env is None else env
    local_app = Path(env.get("LOCALAPPDATA") or (Path.home() / "AppData" / "Local"))
    roaming_app = Path(env.get("APPDATA") or (Path.home() / "AppData" / "Roaming"))
    user_home = Path(env.get("USERPROFILE") or Path.home())
    candidates: dict[str, list[Path]] = {
        "agy": [local_app / "agy" / "bin" / "agy.exe", local_app / "agy" / "bin" / "agy.cmd"],
        "codex": [
            local_app / "Programs" / "OpenAI" / "Codex" / "bin" / "codex.exe",
            roaming_app / "npm" / "codex.cmd",
        ],
        "claude": [user_home / ".local" / "bin" / "claude.exe"],
        "copilot": [roaming_app / "npm" / "copilot.cmd"],
        "ast-grep": [roaming_app / "npm" / "ast-grep.cmd", roaming_app / "npm" / "sg.cmd"],
    }
    for path in candidates.get(name, []):
        if path.is_file():
            return str(path)
    return None


def resolve(argv: list[str]) -> list[str]:
    """Find the CLI executable and wrap npm .cmd/.ps1 shims safely on Windows."""
    exe = find_cli(argv[0])
    if exe is None:
        raise FileNotFoundError(argv[0])
    low = exe.lower()
    if low.endswith((".cmd", ".bat")) and any(CMD_UNSAFE.search(a) for a in argv[1:]):
        ps1, pwsh = Path(exe).with_suffix(".ps1"), shutil.which("pwsh")
        if not (ps1.is_file() and pwsh):
            raise DeepReviewError(
                f"{argv[0]} is a .cmd shim and an argument cannot pass through cmd.exe safely "
                "(a native executable, or the .ps1 shim plus PowerShell 7, is needed)"
            )
        return [pwsh, "-NoProfile", "-NonInteractive", "-File", str(ps1), *argv[1:]]
    if low.endswith(".ps1"):
        pwsh = shutil.which("pwsh")
        if not pwsh and any(CMD_UNSAFE.search(a) for a in argv[1:]):
            raise DeepReviewError(
                f"{argv[0]} is a .ps1 shim and an argument needs PowerShell 7 (pwsh) to pass intact"
            )
        shell = pwsh or shutil.which("powershell") or "powershell"
        return [shell, "-NoProfile", "-NonInteractive", "-File", exe, *argv[1:]]
    return [exe, *argv[1:]]


def _kill_tree(proc: subprocess.Popen) -> None:
    """Kill the reviewer and its children; fall back to the direct process."""
    tree_killed = False
    try:
        if os.name == "nt":
            res = subprocess.run(["taskkill", "/T", "/F", "/PID", str(proc.pid)], capture_output=True, timeout=30)
            tree_killed = res.returncode == 0
        else:
            os.killpg(proc.pid, signal.SIGKILL)
            tree_killed = True
    except (OSError, subprocess.SubprocessError):
        pass
    if not tree_killed and proc.poll() is None:
        try:
            proc.kill()
        except OSError:
            pass


def execute(inv: Invocation, timeout: int) -> tuple[int, str, str]:
    env = {k: v for k, v in os.environ.items() if k.upper() not in inv.env_drop}
    proc = subprocess.Popen(
        resolve(inv.argv),
        stdin=subprocess.PIPE if inv.stdin is not None else subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
        cwd=inv.cwd,
        env=env,
        start_new_session=(os.name != "nt"),
    )
    try:
        out, err = proc.communicate(inv.stdin, timeout=timeout + 60)
    except subprocess.TimeoutExpired as exc:
        _kill_tree(proc)
        try:
            proc.communicate(timeout=30)
        except subprocess.TimeoutExpired:
            raise subprocess.TimeoutExpired(
                exc.cmd, exc.timeout, output=f"reviewer pid {proc.pid} may still be running: cleanup not confirmed"
            ) from exc
        raise
    return proc.returncode, out, err


def shown_argv(argv: list[str], prompt: str) -> list[str]:
    return ["-p=<prompt.md>" if a == f"-p={prompt}" else "<prompt.md>" if a == prompt else a for a in argv]


def last_line(text: str) -> str:
    lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    return lines[-1][:300] if lines else ""


# --------------------------------------------------------------------------
# Git & Snapshot Isolation
# --------------------------------------------------------------------------

# Variables that point git at a repository. Hooks (pre-push, pre-commit) set
# GIT_DIR, and `git -C <repo>` does not override it, so every git call here
# runs without them and acts on the repository it names.
GIT_LOCATION_VARS = (
    "GIT_DIR",
    "GIT_WORK_TREE",
    "GIT_INDEX_FILE",
    "GIT_COMMON_DIR",
    "GIT_OBJECT_DIRECTORY",
    "GIT_ALTERNATE_OBJECT_DIRECTORIES",
    "GIT_NAMESPACE",
    "GIT_PREFIX",
)


def git_env() -> dict[str, str]:
    return {k: v for k, v in os.environ.items() if k.upper() not in GIT_LOCATION_VARS}


def git(repo: Path, *args: str, check: bool = True) -> str:
    proc = subprocess.run(
        ["git", "-C", str(repo), *args],
        capture_output=True,
        env=git_env(),
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    if proc.returncode != 0:
        if not check:
            return ""
        raise DeepReviewError(f"git {' '.join(args)} failed: {proc.stderr.strip() or proc.stdout.strip()}")
    return proc.stdout


def default_base(repo: Path) -> str:
    head = git(repo, "symbolic-ref", "--quiet", "--short", "refs/remotes/origin/HEAD", check=False).strip()
    if head:
        return head
    for ref in ("origin/main", "origin/master", "main", "master"):
        if git(repo, "rev-parse", "--verify", "--quiet", f"{ref}^{{commit}}", check=False).strip():
            return ref
    raise DeepReviewError("cannot find the base branch; pass --base <remote>/<branch>")


def resolve_base(repo: Path, base: str | None) -> tuple[str, str]:
    base = base or default_base(repo)
    if base.startswith("-"):
        raise DeepReviewError("base and head must be refs, not options")
    return base, git(repo, "rev-parse", "--verify", f"{base}^{{commit}}").strip()


def resolve_range(repo: Path, base: str | None, head: str) -> tuple[str, str, str, str]:
    if head.startswith("-"):
        raise DeepReviewError("base and head must be refs, not options")
    base, base_sha = resolve_base(repo, base)
    head_sha = git(repo, "rev-parse", "--verify", f"{head}^{{commit}}").strip()
    return base, base_sha, git(repo, "merge-base", base_sha, head_sha).strip(), head_sha


def base_overlay(repo: Path, base_sha: str) -> tuple[str, str] | None:
    path = PROJECT_OVERLAY.as_posix()
    if not git(repo, "ls-tree", "--name-only", base_sha, "--", path, check=False).strip():
        return None
    return git(repo, "show", f"{base_sha}:{path}"), f"{path} at base {base_sha[:12]}"


def collect_change(
    repo: Path,
    base: str | None,
    head: str,
    shared: Path,
    resolved: tuple[str, str, str, str] | None = None,
    diff_filename: str = "change.diff",
    allow_empty: bool = False,
) -> dict:
    base, base_tip, merge_base, head_sha = resolved or resolve_range(repo, base, head)
    proc = subprocess.run(
        [
            "git",
            "-C",
            str(repo),
            "diff",
            "--no-color",
            "--no-ext-diff",
            "--no-textconv",
            "--ignore-submodules=none",
            "--submodule=short",
            # Fixed prefixes: the parser strips "a/" and "b/", and a user's
            # diff.noprefix or diff.mnemonicPrefix would otherwise change them.
            "--src-prefix=a/",
            "--dst-prefix=b/",
            f"{merge_base}..{head_sha}",
        ],
        capture_output=True,
        env=git_env(),
    )
    if proc.returncode != 0:
        raise DeepReviewError(f"git diff failed: {proc.stderr.decode('utf-8', 'replace').strip()}")
    diff = proc.stdout
    if not diff.strip() and not allow_empty:
        # A recheck passes allow_empty: fixes that restore the base tree leave
        # an empty full diff but still have a delta worth checking.
        raise DeepReviewError(f"nothing to review: {base}...{head} is empty")
    log = git(repo, "log", "--no-decorate", "--format=%h %s%n%n%b", f"{merge_base}..{head_sha}").strip()
    (shared / diff_filename).write_bytes(diff)
    (shared / "commits.txt").write_text(log + "\n", encoding="utf-8", newline="\n")
    return {
        "base": base,
        "head": head,
        "base_sha": merge_base,
        "base_tip": base_tip,
        "head_sha": head_sha,
        "branch": git(repo, "rev-parse", "--abbrev-ref", head, check=False).strip() or head,
        "subject": git(repo, "log", "-1", "--format=%s", head_sha).strip(),
        "diff_bytes": len(diff),
        "uncommitted_work_not_reviewed": bool(git(repo, "status", "--porcelain").strip()),
    }


def collect_delta(repo: Path, prev_head: str, head_sha: str, shared: Path) -> bytes:
    """Write delta.diff between prev_head and head_sha."""
    proc = subprocess.run(
        [
            "git",
            "-C",
            str(repo),
            "diff",
            "--no-color",
            "--no-ext-diff",
            "--no-textconv",
            "--ignore-submodules=none",
            "--submodule=short",
            "--src-prefix=a/",
            "--dst-prefix=b/",
            f"{prev_head}..{head_sha}",
        ],
        capture_output=True,
        env=git_env(),
    )
    if proc.returncode != 0:
        raise DeepReviewError(f"git diff {prev_head}..{head_sha} failed: {proc.stderr.decode('utf-8', 'replace').strip()}")
    (shared / "delta.diff").write_bytes(proc.stdout)
    log = git(repo, "log", "--no-decorate", "--format=%h %s%n%n%b", f"{prev_head}..{head_sha}", check=False).strip()
    (shared / "delta-commits.txt").write_text((log + "\n") if log else "(no new commits)\n", encoding="utf-8", newline="\n")
    return proc.stdout


def _ls_tree(repo: Path, rev: str, paths: list[str] | None = None) -> list[tuple[str, str, bytes]]:
    proc = subprocess.run(
        ["git", "-C", str(repo), "ls-tree", "-r", "-z", rev, "--", *(paths or [])],
        capture_output=True,
        env=git_env(),
    )
    if proc.returncode != 0:
        raise DeepReviewError(
            f"git ls-tree failed for {rev[:12]}: {proc.stderr.decode('utf-8', 'replace').strip()}"
        )
    out = []
    for entry in proc.stdout.split(b"\0"):
        if entry:
            meta, _, path = entry.partition(b"\t")
            mode, kind, oid = meta.decode("ascii").split()
            if kind == "blob":
                out.append((mode, oid, path))
    return out


def _export(repo: Path, rev: str, paths: list[str], dest: Path) -> list[str]:
    entries = _ls_tree(repo, rev, paths)
    if not entries:
        return []
    proc = subprocess.Popen(
        ["git", "-C", str(repo), "cat-file", "--batch"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        env=git_env(),
    )
    skipped: list[str] = []
    root = os.path.abspath(dest)
    assert proc.stdin is not None and proc.stdout is not None
    try:
        for _mode, oid, raw_path in entries:
            proc.stdin.write(oid.encode("ascii") + b"\n")
            proc.stdin.flush()
            header = proc.stdout.readline().split()
            if len(header) != 3 or header[1] != b"blob":
                raise DeepReviewError(f"git cat-file could not read {oid} while exporting {rev[:12]}")
            size = int(header[2])
            data = proc.stdout.read(size)
            if len(data) != size or proc.stdout.read(1) != b"\n":
                # A short read means cat-file died mid-blob: never write a
                # truncated file a reviewer would take for the committed one.
                raise DeepReviewError(f"git cat-file returned a truncated blob {oid} while exporting {rev[:12]}")
            name = raw_path.decode("utf-8", "surrogateescape")
            parts = name.split("/")
            try:
                if any(part in ("", ".", "..") or "\\" in part or ":" in part or "\0" in part for part in parts):
                    raise OSError("unsafe path")
                target = dest.joinpath(*parts)
                if os.path.commonpath([root, os.path.abspath(target)]) != root:
                    raise OSError("unsafe path")
                if target.exists():
                    raise OSError("name collision")
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(data)
            except (OSError, ValueError):
                skipped.append(name.encode("utf-8", "backslashreplace").decode("ascii", "backslashreplace"))
    finally:
        proc.stdin.close()
        code = proc.wait()
    if code != 0:
        raise DeepReviewError(f"git cat-file exited {code} while exporting {rev[:12]}")
    return skipped


def _tracked(repo: Path, rev: str, path: str) -> bool:
    return bool(git(repo, "ls-tree", "--name-only", rev, "--", path, check=False).strip())


def snapshot(repo: Path, change: dict, shared: Path, also_since: str | None = None) -> tuple[Path, list[str]]:
    """Export HEAD into shared/tree, keeping HEAD copies of changed auto-loaded files aside.

    also_since: a recheck's previous head. Files the fix delta touched count as
    changed too, even when the full base..head range shows no difference.
    """
    tree = shared / "tree"
    tree.mkdir()
    head, base = change["head_sha"], change["base_tip"]
    skipped = _export(repo, head, [], tree)
    removed = []
    for entry in list(tree.iterdir()):
        if entry.name.lower() == MATERIAL:
            if entry.is_dir():
                shutil.rmtree(entry)
            else:
                entry.unlink()
            removed.append(entry.name)

    def autoloaded(path: str) -> str | None:
        low = path.lower()
        return next((p for p in AUTOLOADED if low == p.lower() or low.startswith(p.lower() + "/")), None)

    changed = git(repo, "diff", "--name-only", "--no-renames", "-z", change["base_sha"], head).split("\0")
    if also_since:
        changed += git(repo, "diff", "--name-only", "--no-renames", "-z", also_since, head).split("\0")
    touched = sorted({a for a in map(autoloaded, changed) if a}, key=AUTOLOADED.index)
    kept = shared / "changed-autoloaded"
    wanted = {p.lower() for p in AUTOLOADED}
    for entry in list(tree.iterdir()) + [
        e
        for d in tree.iterdir()
        if d.is_dir() and d.name.lower() in (".github", ".claude", ".vscode")
        for e in d.iterdir()
    ]:
        rel = entry.relative_to(tree).as_posix()
        if rel.lower() not in wanted or not entry.exists():
            continue
        if autoloaded(rel) in touched:
            target = kept / rel
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(entry), str(target))
        elif entry.is_dir():
            shutil.rmtree(entry)
        else:
            entry.unlink()

    at_base = [
        path.decode("utf-8", "surrogateescape")
        for _m, _o, path in _ls_tree(repo, base)
        if autoloaded(path.decode("utf-8", "surrogateescape")) not in (None, *HOOK_FOLDERS)
    ]
    for path in at_base:
        for parent in reversed(Path(path).parents[:-1]):
            blocker = tree / parent
            if blocker.exists() and not blocker.is_dir():
                target = kept / parent
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.move(str(blocker), str(target))
    if at_base:
        unrestored = _export(repo, base, at_base, tree)
        if unrestored:
            raise DeepReviewError(
                "could not put the base branch's version of these auto-loaded files into "
                "the snapshot, so no reviewer was started: " + ", ".join(unrestored)
            )
    change["snapshot_skipped"] = skipped
    change["snapshot_reserved_removed"] = removed
    return tree, touched


def rule_files(repo: Path, shared: Path, base_tip: str) -> list[Path]:
    rules = shared / "rules"
    rules.mkdir(exist_ok=True)
    out: list[Path] = []
    if GLOBAL_RULES.is_file():
        shutil.copyfile(GLOBAL_RULES, rules / "global-AGENTS.md")
        out.append(rules / "global-AGENTS.md")
    if INSTRUCTIONS.is_dir():
        (rules / "instructions").mkdir(exist_ok=True)
        for f in sorted(INSTRUCTIONS.glob("*.md")):
            shutil.copyfile(f, rules / "instructions" / f.name)
    for name in RULE_NAMES:
        if _tracked(repo, base_tip, name):
            copy = rules / f"project-{name}"
            copy.write_text(git(repo, "show", f"{base_tip}:{name}"), encoding="utf-8", newline="\n")
            out.append(copy)
    return out


def stage_material(shared: Path, tree: Path, rules: list[Path]) -> tuple[Path, list[Path]]:
    """Mirror review material inside <tree>/.deep-review for sandboxed CLIs."""
    material = tree / MATERIAL
    material.mkdir(exist_ok=True)
    for name in ("change.diff", "commits.txt", "delta.diff", "delta-commits.txt", "candidates.json", "prior-findings.json"):
        src = shared / name
        if src.is_file():
            shutil.copyfile(src, material / name)
    for name in ("rules", "changed-autoloaded", "context-pack"):
        src_dir = shared / name
        dst_dir = material / name
        if src_dir.is_dir():
            if dst_dir.exists():
                shutil.rmtree(dst_dir)
            shutil.copytree(src_dir, dst_dir)
    return material, [material / p.relative_to(shared) for p in rules]


def reserve(out: Path) -> None:
    """Atomically claim a fresh output folder outside any git checkout."""
    for parent in out.parents:
        if (parent / ".deep-review-run").exists():
            raise DeepReviewError(f"results folder {out} is inside another run's folder ({parent})")
    existing = next(p for p in (out, *out.parents) if p.exists())
    inside = subprocess.run(
        ["git", "-C", str(existing), "rev-parse", "--show-toplevel"], capture_output=True, text=True, env=git_env()
    )
    if inside.returncode == 0:
        raise DeepReviewError(
            f"results folder {out} is inside a git checkout ({inside.stdout.strip()}); "
            "the reviewers' CLIs would load that checkout's rule files. Use a folder outside it"
        )
    if out.exists():
        if (out / ".deep-review-run").exists():
            raise DeepReviewError(f"results folder is already in use or was used before: {out}")
        if any(out.iterdir()):
            raise DeepReviewError(f"results folder is not empty: {out} (each run needs its own)")
    out.mkdir(parents=True, exist_ok=True)
    try:
        os.close(os.open(out / ".deep-review-run", os.O_CREAT | os.O_EXCL | os.O_WRONLY))
    except FileExistsError:
        raise DeepReviewError(f"results folder is already in use or was used before: {out}") from None
    if os.name != "nt":
        out.chmod(0o700)


# --------------------------------------------------------------------------
# Strict JSON Parsing & Output Validation
# --------------------------------------------------------------------------

def _no_constant(name: str):
    raise ValueError(f"{name} is not valid JSON")


def _finite_float(text: str) -> float:
    value = float(text)
    if not math.isfinite(value):
        raise ValueError(f"{text} is out of range")
    return value


def parse_answer(text: str, required_key: str = "verdict") -> dict | None:
    """Extract the last top-level JSON object containing ``required_key``, or None."""
    decoder = json.JSONDecoder(strict=False, parse_constant=_no_constant, parse_float=_finite_float)
    body = re.sub(r"^\s*```(?:json)?", "", text).lstrip()
    if body.startswith("["):
        return None
    # Walk top-level JSON values only. A whole array is decoded and skipped,
    # so an object nested in one ("prose... [0, {...}, 0]") never counts as
    # the answer; an object next to a "[" or "," is an array element and
    # rejects the reply.
    found, pos = None, 0
    opener = re.compile(r"[\[{]")
    while True:
        m = opener.search(text, pos)
        if m is None:
            break
        start = m.start()
        try:
            obj, end = decoder.raw_decode(text, start)
        except (ValueError, RecursionError):
            if text[start] == "{":
                return None
            pos = start + 1  # a "[" in prose, not JSON
            continue
        if isinstance(obj, dict) and required_key in obj:
            before, after = text[:start].rstrip(), text[end:].lstrip()
            if before.endswith(("[", ",")) or after.startswith(("]", ",")):
                return None
            found = obj
        pos = end
    return found


def _check_reviewed_head(answer: dict, head_sha: str) -> str | None:
    reviewed = answer.get("reviewed_head")
    if not (isinstance(reviewed, str) and re.fullmatch(r"[0-9a-f]{7,40}", reviewed) and head_sha.startswith(reviewed)):
        shown = str(reviewed)[:60] if reviewed else "no commit"
        return f"answer is about {shown}, not {head_sha[:12]}"
    return None


def _validate_finding_list(findings: object) -> str | None:
    if not isinstance(findings, list):
        return "answer has no findings list"
    for f in findings:
        if not (
            isinstance(f, dict)
            and all(isinstance(f.get(k), str) and f[k].strip() for k in FINDING_TEXT)
            and str(f.get("severity")).lower() in SEVERITIES
        ):
            return "a finding lacks a severity (critical, major or minor) or one of: " + ", ".join(FINDING_TEXT)
        line = f.get("line")
        if isinstance(line, float) and not math.isfinite(line):
            return "a finding has a line number that is not a finite number"
    return None


def judge_specialist(code: int | None, text: str, err: str, head_sha: str) -> tuple[str, str, dict | None]:
    if code != 0:
        return "failed", f"exit {code}: {last_line(err) or 'no error text'}", None
    if not text.strip():
        return "failed", f"empty answer: {last_line(err) or 'no error text'}", None
    answer = parse_answer(text, "verdict")
    if answer is None:
        return "failed", "answer has no complete JSON object with a verdict (truncated or off-format)", None
    verdict = str(answer.get("verdict", "")).strip().lower()
    if verdict not in VERDICTS:
        return "failed", f"unknown verdict {verdict!r}", answer
    not_reviewed = answer.get("not_reviewed")
    if not isinstance(not_reviewed, list):
        return "failed", "not_reviewed is missing or not a list", answer
    if verdict == "incomplete":
        why = "; ".join(str(x) for x in not_reviewed) or "no reason given"
        return "failed", f"review incomplete: {why[:300]}", answer
    head_err = _check_reviewed_head(answer, head_sha)
    if head_err:
        return "failed", head_err, answer
    find_err = _validate_finding_list(answer.get("findings"))
    if find_err:
        return "failed", find_err, answer
    findings = answer["findings"]
    if verdict == "clean" and findings:
        return "failed", "verdict is clean but findings are listed", answer
    if verdict == "clean" and not_reviewed:
        why = "; ".join(str(x) for x in not_reviewed)
        return "failed", f"verdict is clean but material was not reviewed: {why[:300]}", answer
    if verdict == "findings" and not findings:
        return "failed", "verdict is findings but none are listed", answer
    return "ok", "", answer


def judge_verifier(code: int | None, text: str, err: str, head_sha: str) -> tuple[str, str, dict | None]:
    if code != 0:
        return "failed", f"exit {code}: {last_line(err) or 'no error text'}", None
    if not text.strip():
        return "failed", f"empty answer: {last_line(err) or 'no error text'}", None
    answer = parse_answer(text, "verified")
    if answer is None:
        return "failed", "answer has no complete JSON object with verified list", None
    head_err = _check_reviewed_head(answer, head_sha)
    if head_err:
        return "failed", head_err, answer
    verified = answer.get("verified")
    if not isinstance(verified, list):
        return "failed", "verified is missing or not a list", answer
    seen_ids: set[str] = set()
    for item in verified:
        if not isinstance(item, dict):
            return "failed", "verified entry is not an object", answer
        cid = item.get("id")
        if isinstance(cid, str):
            if cid.strip() in seen_ids:
                # Two decisions for one candidate: list order must not settle it.
                return "failed", f"verified lists candidate {cid.strip()} more than once", answer
            seen_ids.add(cid.strip())
        decision = str(item.get("decision", "")).lower()
        reason = item.get("reason")
        if not (isinstance(cid, str) and cid.strip() and decision in VERIFIER_DECISIONS and isinstance(reason, str) and reason.strip()):
            return "failed", "verified entry lacks id, valid decision (confirmed/upgraded/rejected), or reason", answer
        if decision in ("confirmed", "upgraded"):
            if not (
                all(isinstance(item.get(k), str) and item[k].strip() for k in FINDING_TEXT)
                and str(item.get("severity")).lower() in SEVERITIES
            ):
                return "failed", f"verified entry {cid} ({decision}) lacks severity, file, title, or detail", answer
            line = item.get("line")
            if isinstance(line, float) and not math.isfinite(line):
                return "failed", f"verified entry {cid} has non-finite line number", answer
    return "ok", "", answer


def judge_recheck(code: int | None, text: str, err: str, head_sha: str) -> tuple[str, str, dict | None]:
    if code != 0:
        return "failed", f"exit {code}: {last_line(err) or 'no error text'}", None
    if not text.strip():
        return "failed", f"empty answer: {last_line(err) or 'no error text'}", None
    answer = parse_answer(text, "prior_findings")
    if answer is None:
        return "failed", "answer has no complete JSON object with prior_findings", None
    verdict = str(answer.get("verdict", "")).strip().lower()
    if verdict not in VERDICTS:
        return "failed", f"unknown verdict {verdict!r}", answer
    not_reviewed = answer.get("not_reviewed")
    if not isinstance(not_reviewed, list):
        return "failed", "not_reviewed is missing or not a list", answer
    if verdict == "incomplete":
        why = "; ".join(str(x) for x in not_reviewed) or "no reason given"
        return "failed", f"recheck incomplete: {why[:300]}", answer
    head_err = _check_reviewed_head(answer, head_sha)
    if head_err:
        return "failed", head_err, answer
    prior = answer.get("prior_findings")
    if not isinstance(prior, list):
        return "failed", "prior_findings is missing or not a list", answer
    for item in prior:
        if not isinstance(item, dict):
            return "failed", "prior_findings entry is not an object", answer
        fid = item.get("id")
        status = str(item.get("status", "")).strip().lower()
        ev = item.get("evidence")
        if not (isinstance(fid, str) and fid.strip() and status in RECHECK_STATUSES and isinstance(ev, str) and ev.strip()):
            return "failed", "prior_findings entry lacks id, valid status (fixed/partial/unfixed), or evidence", answer
        item["status"] = status  # callers compare case-sensitively
    new_findings = answer.get("new_findings", [])
    find_err = _validate_finding_list(new_findings)
    if find_err:
        return "failed", f"new_findings invalid: {find_err}", answer
    all_fixed = all(item["status"] == "fixed" for item in prior)
    if verdict == "clean" and (new_findings or not all_fixed):
        return "failed", "verdict is clean but a prior finding is not fixed or new findings are listed", answer
    if not_reviewed:
        # Whatever the verdict, a recheck that skipped material is incomplete.
        why = "; ".join(str(x) for x in not_reviewed)
        return "failed", f"material was not reviewed: {why[:300]}", answer
    return "ok", "", answer


def missing_recheck_ids(answer: dict | None, expected_ids: list[str]) -> list[str]:
    """Prior finding IDs the recheck answer did not report on."""
    got = {str(item.get("id", "")).strip() for item in (answer or {}).get("prior_findings") or [] if isinstance(item, dict)}
    return [fid for fid in expected_ids if fid not in got]
