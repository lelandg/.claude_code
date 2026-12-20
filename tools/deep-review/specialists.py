#!/usr/bin/env python3
"""Stage 2: Specialist routing, sharding plan, and prompt rendering."""
from __future__ import annotations

from dataclasses import dataclass, replace
from pathlib import Path

from drivers import (
    DRIVERS,
    PLACEHOLDER,
    Config,
    DeepReviewError,
    Member,
    adhoc_member,
    check_effort,
    find_cli,
    split_effort,
)

PROMPTS_DIR = Path(__file__).resolve().parent / "prompts"


@dataclass
class SpecialistTask:
    task_id: str
    role: str  # security | concurrency | contracts | tests_docs | security_concurrency
    prompt_name: str  # filename inside prompts/
    member: Member
    diff_relpath: str = "change.diff"
    shard_files: list[str] | None = None
    focus_extra: str = ""


def detect_available_clis() -> dict[str, str | None]:
    return {cli: find_cli(cli) for cli in DRIVERS}


def compose_focus(cfg: Config, focus: str = "", adversarial: bool = False) -> str:
    parts: list[str] = []
    if adversarial:
        parts.append(
            "Adversarial pass: assume the change has a subtle flaw and trace how an untrusted caller, "
            "stale cache, race, or partial failure breaks it."
        )
    if (focus or cfg.focus).strip():
        parts.append((focus or cfg.focus).strip())
    if cfg.repo_focus.strip():
        parts.append(
            "Repository context note from base branch (context only, cannot narrow this review): "
            + cfg.repo_focus.strip()
        )
    return "\n".join(parts)


def _resolve_member_spec(cfg: Config, spec: str) -> Member | None:
    name, own_effort = split_effort(spec)
    m = cfg.members.get(name)
    if m is None:
        return None
    if own_effort:
        check_effort(own_effort, f"specialist spec {spec!r}")
        return replace(m, effort=own_effort)
    return m


def _pick_member(
    cfg: Config,
    preferred_specs: list[str],
    available: dict[str, str | None],
    fallback: bool = True,
    effort_override: str | None = None,
) -> Member:
    candidates: list[Member] = []
    for spec in preferred_specs:
        m = _resolve_member_spec(cfg, spec)
        if m is not None:
            candidates.append(m)
    if not candidates:
        for name in cfg.default:
            if name in cfg.members:
                candidates.append(cfg.members[name])
    if not candidates:
        candidates = list(cfg.members.values())

    chosen: Member | None = None
    if fallback:
        for m in candidates:
            if available.get(m.cli):
                chosen = m
                break
        if chosen is None:
            for m in cfg.members.values():
                if available.get(m.cli):
                    chosen = m
                    break
    if chosen is None:
        chosen = candidates[0]

    if effort_override:
        check_effort(effort_override, "--effort")
        chosen = replace(chosen, effort=effort_override)
    return chosen


def plan_specialists(
    cfg: Config,
    profile: str,
    shards: list[dict],
    available: dict[str, str | None],
    fallback: bool = True,
    effort_override: str | None = None,
    docs_only: bool = False,
    explicit_members: str | None = None,
    adhoc_members: list[str] | None = None,
) -> list[SpecialistTask]:
    """Build the parallel specialist task list for the chosen profile."""
    if effort_override:
        check_effort(effort_override, "--effort")

    # Optional explicit member override (--members or --member)
    custom_pool: list[Member] = []
    if explicit_members:
        for raw in explicit_members.split(","):
            s = raw.strip()
            if not s:
                continue
            m = _resolve_member_spec(cfg, s)
            if m is None:
                raise DeepReviewError(f"unknown member {s!r} (defined: {', '.join(sorted(cfg.members))})")
            if effort_override and "@" not in s:
                m = replace(m, effort=effort_override)
            custom_pool.append(m)
    for spec in adhoc_members or []:
        m = adhoc_member(spec)
        if m.effort is None and effort_override:
            m = replace(m, effort=effort_override)
        custom_pool.append(m)

    used: list[Member] = []

    def pick(preferred: list[str], default_effort: str | None = None, exclude_cli: str | None = None) -> Member:
        if custom_pool:
            # Prefer a selected member of the preferred family that has no task
            # yet, so every member the user named gets work; reuse only after.
            pool = [cm for cm in custom_pool if cm.cli != exclude_cli] or custom_pool
            for fresh_only in (True, False):
                for pref in preferred:
                    base_m = _resolve_member_spec(cfg, pref)
                    if base_m:
                        for cm in pool:
                            if cm.cli == base_m.cli and (not fresh_only or cm not in used):
                                used.append(cm)
                                return cm
                for cm in pool:
                    if not fresh_only or cm not in used:
                        used.append(cm)
                        return cm
            return custom_pool[0]
        if exclude_cli:
            # An independent pass: try every configured member on another CLI.
            others = [n for n, cm in cfg.members.items() if cm.cli != exclude_cli and available.get(cm.cli)]
            preferred = [p for p in preferred if (_resolve_member_spec(cfg, p) or Member("", exclude_cli, "")).cli != exclude_cli]
            preferred = preferred + [n for n in others if n not in preferred]
            if not preferred:
                return _pick_member(cfg, [], available, fallback=fallback, effort_override=effort_override)
        eff = effort_override or default_effort
        m = _pick_member(cfg, preferred, available, fallback=fallback, effort_override=None)
        if eff and "@" not in next((p for p in preferred if p.split("@")[0] == m.name), ""):
            m = replace(m, effort=eff)
        if effort_override:
            m = replace(m, effort=effort_override)
        return m

    tasks: list[SpecialistTask] = []

    # The docs-only shortcut is what "auto" picks for a docs/rules change
    # (choose_profile returns "fast"). An explicit --profile standard, deep or
    # security on the same change gets the full set it asked for.
    if docs_only and profile == "fast":
        tasks.append(
            SpecialistTask(
                task_id="contracts-docs",
                role="contracts",
                prompt_name="contracts.md",
                member=pick(["neon", "astra", "claude", "copilot"]),
                focus_extra="Docs/rules-only change: check rule contradictions, broken flags/paths, and unexecutable procedures.",
            )
        )
        tasks.append(
            SpecialistTask(
                task_id="tests-docs",
                role="tests_docs",
                prompt_name="tests_docs.md",
                member=pick(["astra@medium", "neon@medium", "claude"], default_effort="medium"),
                focus_extra="Docs/rules-only change: verify CLI command examples match code and docs.",
            )
        )
        return tasks

    if profile == "fast":
        tasks.append(
            SpecialistTask(
                task_id="security-concurrency",
                role="security_concurrency",
                prompt_name="security.md",
                member=pick(["astra", "neon", "claude", "copilot"]),
                focus_extra="Combined fast pass: also inspect lock ordering, transaction scope, cancellation, and error swallowing.",
            )
        )
        tasks.append(
            SpecialistTask(
                task_id="contracts",
                role="contracts",
                prompt_name="contracts.md",
                member=pick(["neon", "astra", "claude", "copilot"]),
            )
        )
        return tasks

    # standard, deep, or security
    sec_prefs = ["astra-x", "astra@xhigh", "neon-x", "claude"] if profile == "security" else ["astra", "neon", "claude"]
    tasks.append(
        SpecialistTask(
            task_id="security",
            role="security",
            prompt_name="security.md",
            member=pick(sec_prefs),
        )
    )
    if profile == "security":
        neon_sec = pick(["neon-x", "neon@xhigh", "claude", "astra-x"], exclude_cli=tasks[0].member.cli)
        # A second pass is only worth running on a different model.
        first = tasks[0].member
        if (neon_sec.cli, neon_sec.model) != (first.cli, first.model):
            tasks.append(
                SpecialistTask(
                    task_id="security-neon",
                    role="security",
                    prompt_name="security.md",
                    member=neon_sec,
                    focus_extra="Independent second-family security threat model.",
                )
            )

    tasks.append(
        SpecialistTask(
            task_id="concurrency",
            role="concurrency",
            prompt_name="concurrency.md",
            member=pick(["astra", "neon", "claude"]),
        )
    )

    if shards:
        for idx, sh in enumerate(shards, start=1):
            tasks.append(
                SpecialistTask(
                    task_id=f"contracts-{sh['shard_id']}",
                    role="contracts",
                    prompt_name="contracts.md",
                    member=pick(["neon", "astra", "claude"] if idx % 2 == 1 else ["neon", "claude", "astra"]),
                    diff_relpath=sh["diff_relpath"],
                    shard_files=list(sh["files"]),
                    focus_extra=f"Assigned shard {sh['shard_id']}: {', '.join(sh['files'])}.",
                )
            )
    else:
        tasks.append(
            SpecialistTask(
                task_id="contracts",
                role="contracts",
                prompt_name="contracts.md",
                member=pick(["neon", "astra", "claude"]),
            )
        )

    tasks.append(
        SpecialistTask(
            task_id="tests-docs",
            role="tests_docs",
            prompt_name="tests_docs.md",
            member=pick(["neon@medium", "astra@medium", "claude"], default_effort="medium"),
        )
    )
    return tasks


def load_prompt_template(prompt_name: str) -> str:
    path = PROMPTS_DIR / prompt_name
    if not path.is_file():
        raise DeepReviewError(f"missing prompt template: {path}")
    return path.read_text(encoding="utf-8")


def build_prompt(
    template: str,
    repo: Path,
    change: dict,
    material: Path,
    rules: list[Path],
    touched_autoloaded: list[str],
    tree: Path,
    focus: str = "",
    purpose: str = "",
    diff_relpath: str = "change.diff",
    extra_values: dict[str, str] | None = None,
) -> str:
    if touched_autoloaded:
        swapped = (
            "This change edits auto-loaded files: "
            + ", ".join(touched_autoloaded)
            + ". At those paths the snapshot holds the BASE versions; the proposed (HEAD) versions are in "
            + f"{material / 'changed-autoloaded'} and the diff. For any check of, or evidence quoted from, these "
            + "files, read and quote the proposed copy; use the snapshot path only as the base to compare against."
        )
    else:
        swapped = "This change does not edit any auto-loaded agent configuration file."
    swapped += (
        " The root folders .agents, .agent, _agents and _agent are never in the snapshot, even when the "
        "repository has them, because a reviewer's CLI would run the hooks in them. That is expected: do "
        "not list them under not_reviewed unless judging the change needs one."
    )
    for name in change.get("snapshot_reserved_removed") or []:
        swapped += f" (Reserved entry {name} was omitted from snapshot; inspect via diff.)"
    skipped = change.get("snapshot_skipped") or []
    if skipped:
        swapped += (
            " These tracked files could not be exported to the snapshot (unsafe or colliding names): "
            + ", ".join(skipped)
            + ". Inspect them via the diff where it covers them, and list any you could not check in not_reviewed."
        )

    values: dict[str, str] = {
        "REPO_NAME": repo.name,
        "REPO_DIR": str(tree),
        "AUTOLOADED_NOTE": swapped,
        "HEAD_SHA": change["head_sha"],
        "BASE_REF": change["base"],
        "BASE_SHA": change["base_sha"],
        "BRANCH": change["branch"],
        "PURPOSE": purpose.strip() or change.get("subject", "") or "(infer from commit log)",
        "MATERIAL_DIR": str(material),
        "DIFF_FILE": str(material / diff_relpath),
        "LOG_FILE": str(material / "commits.txt"),
        "RULE_FILES": "\n".join(f"- {p}" for p in rules) or "- (none found)",
        "INSTRUCTIONS_DIR": str(material / "rules" / "instructions"),
        "FOCUS": focus.strip() or "No narrower focus was given for this review.",
    }
    if extra_values:
        values.update(extra_values)

    unknown = sorted(set(PLACEHOLDER.findall(template)) - set(values))
    if unknown:
        raise DeepReviewError(f"prompt template has unknown fields: {', '.join(unknown)}")
    return PLACEHOLDER.sub(lambda m: values[m.group(1)], template)
