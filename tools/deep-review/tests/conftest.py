"""Shared pytest fixtures for deep-review tests. Never calls a live model."""
from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

import drivers  # noqa: E402

SAMPLE_CONFIG = """
schema_version = 1
default = ["astra", "neon"]

[members.astra]
cli = "codex"
model = "gpt-6-astra"
effort = "high"

[members.neon]
cli = "agy"
model = "gemini-4-neon"
effort = "high"

[members.astra-x]
cli = "codex"
model = "gpt-6-astra"
effort = "xhigh"

[members.neon-x]
cli = "agy"
model = "gemini-4-neon"
effort = "xhigh"

[members.claude]
cli = "claude"
model = "claude-opus-5-5"
effort = "high"

[members.copilot]
cli = "copilot"
model = "gpt-6.1-terra"
effort = "low"
timeout = 600

[councils.security]
members = ["astra-x", "neon-x", "claude"]
"""


def git_sh(repo: Path, *args: str) -> str:
    return subprocess.run(
        ["git", "-C", str(repo), *args],
        # Without GIT_DIR and friends, so a suite run from a git hook cannot
        # reconfigure the developer's own repository.
        env=drivers.git_env(),
        check=True,
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    ).stdout


def init_test_repo(tmp_path: Path, name: str = "repo") -> Path:
    r = tmp_path / name
    r.mkdir()
    git_sh(r, "init", "-q", "-b", "main")
    git_sh(r, "config", "user.email", "test@example.com")
    git_sh(r, "config", "user.name", "Test User")
    git_sh(r, "config", "commit.gpgsign", "false")
    no_hooks = tmp_path / f"no-hooks-{name}"
    no_hooks.mkdir(exist_ok=True)
    git_sh(r, "config", "core.hooksPath", str(no_hooks))
    return r


@pytest.fixture
def cfg_file(tmp_path: Path) -> Path:
    p = tmp_path / "council.toml"
    p.write_text(SAMPLE_CONFIG, encoding="utf-8")
    return p


class FakeRunner:
    """Deterministic fake CLI runner mapping argv[0] -> callable(inv) or static (code, out, err)."""

    def __init__(self, handler):
        self.handler = handler
        self.calls: list[drivers.Invocation] = []

    def __call__(self, inv: drivers.Invocation, timeout: int):
        self.calls.append(inv)
        res = self.handler(inv) if callable(self.handler) else self.handler[inv.argv[0]]
        if isinstance(res, BaseException):
            raise res
        code, out, err = res
        if inv.result_file is not None:
            inv.result_file.write_text(out, encoding="utf-8")
            out = ""
        return code, out, err


def specialist_reply(head: str, verdict: str = "clean", findings=None, **extra) -> str:
    payload = {
        "verdict": verdict,
        "reviewed_head": head,
        "findings": findings or [],
        "not_reviewed": [],
        "summary": "reviewed",
        **extra,
    }
    return "```json\n" + json.dumps(payload) + "\n```\n"


def verifier_reply(head: str, verified=None) -> str:
    payload = {
        "reviewed_head": head,
        "verified": verified or [],
        "summary": "verified",
    }
    return "```json\n" + json.dumps(payload) + "\n```\n"


def recheck_reply(head: str, prior_findings=None, new_findings=None, verdict: str = "clean", not_reviewed=None) -> str:
    payload = {
        "verdict": verdict,
        "reviewed_head": head,
        "prior_findings": prior_findings or [],
        "new_findings": new_findings or [],
        "not_reviewed": not_reviewed or [],
        "summary": "rechecked",
    }
    return "```json\n" + json.dumps(payload) + "\n```\n"
