"""Tests for new_repo.py's configuration: owner, template, root and checks.

None of these touch GitHub: `gh` is replaced where a test needs it.

    python -m pytest ~/.claude/skills/new-repo/tests/ -q
"""
from __future__ import annotations

import importlib
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import new_repo  # noqa: E402

ENV = ("NEW_REPO_TEMPLATE", "NEW_REPO_OWNER", "NEW_REPO_ROOT", "NEW_REPO_CHECKS")


@pytest.fixture
def nr(monkeypatch):
    """A fresh import of the module with none of its variables set."""
    for k in ENV:
        monkeypatch.delenv(k, raising=False)
    return importlib.reload(new_repo)


def test_defaults(nr):
    assert nr.TEMPLATE == "Chameleon-Labs-LLC/secure-repo-template"
    assert nr.CHECKS == nr.DEFAULT_CHECKS
    assert nr.root() == Path.cwd()


def test_env_overrides(monkeypatch, tmp_path, nr):
    monkeypatch.setenv("NEW_REPO_TEMPLATE", "acme/template")
    monkeypatch.setenv("NEW_REPO_CHECKS", " lint , test ,,")
    monkeypatch.setenv("NEW_REPO_ROOT", str(tmp_path))
    m = importlib.reload(new_repo)
    assert m.TEMPLATE == "acme/template"
    assert m.CHECKS == ["lint", "test"]
    assert m.root() == tmp_path
    body = json.loads(m.ruleset_body())
    checks = [r for r in body["rules"] if r["type"] == "required_status_checks"][0]
    assert [c["context"] for c in checks["parameters"]["required_status_checks"]] == ["lint", "test"]


def test_bare_name_uses_owner_env(monkeypatch, nr):
    monkeypatch.setenv("NEW_REPO_OWNER", "octo-org")
    monkeypatch.setattr(nr, "gh", lambda *a, **k: pytest.fail("gh must not be called"))
    assert nr.full_name("tool") == "octo-org/tool"


def test_bare_name_falls_back_to_gh_login(monkeypatch, nr):
    monkeypatch.setattr(nr, "gh", lambda *a, **k: (0, "octo-user\n"))
    assert nr.full_name("tool") == "octo-user/tool"


def test_bare_name_without_any_owner_refuses(monkeypatch, nr):
    monkeypatch.setattr(nr, "gh", lambda *a, **k: (1, "not logged in"))
    with pytest.raises(SystemExit, match="NEW_REPO_OWNER"):
        nr.full_name("tool")


def test_full_name_passes_through_and_validates(nr):
    assert nr.full_name("acme/tool") == "acme/tool"
    with pytest.raises(SystemExit, match="not OWNER/NAME"):
        nr.full_name("acme/bad name")
