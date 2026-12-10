#!/usr/bin/env python3
"""Deep pre-PR multi-specialist review CLI.

Sibling to ``tools/council/council.py``: adds a deterministic Context Pack,
specialized parallel reviewers across model families, a skeptical cross-family
verifier, incremental fix-regression rechecks, and path-scoped repo learnings.
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import tempfile
import tomllib
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from context_pack import LEARNINGS_PATH, generate_context_pack, parse_unified_diff  # noqa: E402
from drivers import (  # noqa: E402
    DRIVERS,
    EXIT_ERROR,
    EXIT_FINDINGS,
    EXIT_MEMBER_FAILED,
    EXIT_OK,
    Config,
    DeepReviewError,
    Job,
    Member,
    adhoc_member,
    base_overlay,
    check_effort,
    collect_change,
    collect_delta,
    execute,
    find_cli,
    find_config,
    judge_recheck,
    missing_recheck_ids,
    judge_specialist,
    judge_verifier,
    load_config,
    reserve,
    resolve_range,
    rule_files,
    shown_argv,
    snapshot,
    stage_material,
)
from specialists import (  # noqa: E402
    _pick_member,
    build_prompt,
    compose_focus,
    detect_available_clis,
    load_prompt_template,
    plan_specialists,
)
from synthesis import (  # noqa: E402
    compute_readiness,
    deduplicate_findings,
    keep_assigned_decisions,
    merge_verification,
    prior_coverage_gaps,
    scope_gaps,
    plan_verifiers,
    render_claude_fix_prompt,
    render_summary_md,
)


def _text_arg(value: str | None) -> str:
    if not value:
        return ""
    return Path(value[1:]).read_text(encoding="utf-8") if value.startswith("@") else value


def _run_job(job: Job, judge_fn, head_sha: str, runner=execute) -> dict:
    m = job.member
    code, text, err, early = None, "", "", ""
    try:
        job.out.mkdir(parents=True, exist_ok=True)
        inv = DRIVERS[m.cli](job)
        (job.out / "cmd.txt").write_text(" ".join(shown_argv(inv.argv, job.prompt)) + "\n", encoding="utf-8")
        (job.out / "prompt.md").write_text(job.prompt, encoding="utf-8", errors="backslashreplace", newline="\n")
        code, text, err = runner(inv, m.timeout)
        if inv.result_file is not None:
            text = inv.result_file.read_text(encoding="utf-8", errors="replace") if inv.result_file.is_file() else ""
        (job.out / "result.md").write_text(text, encoding="utf-8", errors="backslashreplace")
        (job.out / "err.txt").write_text(err, encoding="utf-8", errors="backslashreplace")
    except FileNotFoundError:
        early = f"{m.cli} is not installed or not on PATH"
    except subprocess.TimeoutExpired as exc:
        early = f"timed out after {m.timeout}s"
        if isinstance(exc.output, str) and exc.output:
            early += f"; {exc.output}"
    except DeepReviewError as exc:
        early = str(exc)[:300]
    except Exception as exc:
        early = f"{type(exc).__name__}: {exc}"[:300]

    status, detail, answer = ("failed", early, None) if early else judge_fn(code, text, err, head_sha)
    return {
        "member": m.name,
        "cli": m.cli,
        "model": m.model,
        "effort": m.effort,
        "status": status,
        "detail": detail,
        "answer": answer,
        "result": str(job.out / "result.md"),
    }


def run_review(
    cfg: Config,
    repo: Path,
    base: str | None,
    head: str,
    out: Path,
    profile: str = "auto",
    focus: str = "",
    purpose: str = "",
    members: str | None = None,
    extra_members: list[str] | tuple[str, ...] = (),
    effort: str | None = None,
    adversarial: bool = False,
    allow_max: bool = False,
    verify: bool = True,
    static_sweep: bool = True,
    fallback: bool = True,
    dry_run: bool = False,
    runner=execute,
    resolved: tuple[str, str, str, str] | None = None,
    available_override: dict[str, str | None] | None = None,
) -> dict:
    reserve(out)
    change = collect_change(repo, base, head, out, resolved)
    rules = rule_files(repo, out, change["base_tip"])
    tree, touched = snapshot(repo, change, out)
    change["autoloaded_files_changed"] = touched

    meta = generate_context_pack(
        repo,
        tree,
        change,
        out,
        diff_filename="change.diff",
        requested_profile=profile,
        enable_static=static_sweep,
    )
    material, staged_rules = stage_material(out, tree, rules)

    available = available_override if available_override is not None else detect_available_clis()
    effective_profile = meta["profile"]
    tasks = plan_specialists(
        cfg,
        effective_profile,
        meta["shards"],
        available,
        fallback=fallback,
        effort_override=effort,
        docs_only=meta["signals"]["docs_only"],
        explicit_members=members,
        adhoc_members=list(extra_members),
    )

    if not allow_max and any(t.member.effort == "max" for t in tasks):
        raise DeepReviewError('a planned specialist uses effort "max"; pass --allow-max once approved')

    base_focus = compose_focus(cfg, focus, adversarial or effective_profile == "security")
    spec_jobs: list[tuple] = []
    for t in tasks:
        tpl = load_prompt_template(t.prompt_name)
        combined_focus = "\n".join(p for p in (base_focus, t.focus_extra) if p)
        prompt = build_prompt(
            tpl,
            repo,
            change,
            material,
            staged_rules,
            touched,
            tree,
            focus=combined_focus,
            purpose=purpose,
            diff_relpath=t.diff_relpath,
        )
        job = Job(t.member, tree, out / "specialists" / t.task_id, material, prompt)
        spec_jobs.append((t, job))

    specialist_results: list[dict] = []
    if dry_run:
        for t, job in spec_jobs:
            job.out.mkdir(parents=True, exist_ok=True)
            (job.out / "prompt.md").write_text(job.prompt, encoding="utf-8", errors="backslashreplace", newline="\n")
            argv = shown_argv(DRIVERS[t.member.cli](job).argv, job.prompt)
            specialist_results.append(
                {
                    "task_id": t.task_id,
                    "role": t.role,
                    "member": t.member.name,
                    "cli": t.member.cli,
                    "model": t.member.model,
                    "effort": t.member.effort,
                    "status": "dry-run",
                    "detail": "",
                    "findings": None,
                    "argv": argv,
                }
            )
    else:
        with ThreadPoolExecutor(max_workers=max(1, len(spec_jobs))) as pool:
            raw_res = list(pool.map(lambda pair: _run_job(pair[1], judge_specialist, change["head_sha"], runner), spec_jobs))
        for (t, _job), res in zip(spec_jobs, raw_res):
            ans = res.pop("answer") or {}
            res["task_id"] = t.task_id
            res["role"] = t.role
            res["verdict"] = str(ans.get("verdict", "")).lower() or None if res["status"] == "ok" else None
            res["findings"] = ans.get("findings") if res["status"] == "ok" else None
            res["summary"] = str(ans.get("summary", "")) if res["status"] == "ok" else ""
            res["not_reviewed"] = (ans.get("not_reviewed") or []) if res["status"] == "ok" else []
            specialist_results.append(res)

    candidates = deduplicate_findings(specialist_results) if not dry_run else []
    (out / "candidates.json").write_text(json.dumps(candidates, indent=2) + "\n", encoding="utf-8")
    (material / "candidates.json").write_text(json.dumps(candidates, indent=2) + "\n", encoding="utf-8")

    verifier_results: list[dict] = []
    if verify and candidates and not dry_run:
        v_jobs_spec = plan_verifiers(cfg, candidates, available, fallback=fallback, effort_override=effort)
        if not allow_max and any(m.effort == "max" for _vid, m, _items in v_jobs_spec):
            raise DeepReviewError('a planned verifier uses effort "max"; pass --allow-max once approved')
        v_tpl = load_prompt_template("verifier.md")
        v_jobs: list[tuple[str, Job, list[dict]]] = []
        for vid, member, items in v_jobs_spec:
            v_dir = out / "verifiers" / vid
            v_dir.mkdir(parents=True, exist_ok=True)
            cand_file = material / f"{vid}-candidates.json"
            cand_file.write_text(json.dumps(items, indent=2) + "\n", encoding="utf-8")
            prompt = build_prompt(
                v_tpl,
                repo,
                change,
                material,
                staged_rules,
                touched,
                tree,
                focus=base_focus,
                purpose=purpose,
                extra_values={"CANDIDATES_FILE": str(cand_file)},
            )
            v_jobs.append((vid, Job(member, tree, v_dir, material, prompt), items))

        with ThreadPoolExecutor(max_workers=max(1, len(v_jobs))) as pool:
            v_raw = list(pool.map(lambda triple: _run_job(triple[1], judge_verifier, change["head_sha"], runner), v_jobs))
        for (vid, _job, items), res in zip(v_jobs, v_raw):
            ans = res.pop("answer") or {}
            res["verifier_id"] = vid
            verified = ans.get("verified") if res["status"] == "ok" else None
            if verified is not None:
                verified, stray = keep_assigned_decisions(verified, items)
                if stray:
                    res["ignored_ids"] = stray
            res["verified"] = verified
            res["summary"] = str(ans.get("summary", "")) if res["status"] == "ok" else ""
            verifier_results.append(res)

    merged = merge_verification(candidates, verifier_results)
    readiness = "DRY_RUN" if dry_run else compute_readiness(specialist_results, verifier_results, merged, change)

    run_data = {
        "repo": str(repo),
        "out": str(out),
        "config": cfg.sources,
        "change": change,
        "context_pack": meta,
        "specialists": specialist_results,
        "candidates": candidates,
        "verifiers": verifier_results,
        "merged": merged,
        "readiness": readiness,
    }
    (out / "findings.json").write_text(json.dumps(merged, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    (out / "summary.json").write_text(json.dumps(run_data, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    (out / "summary.md").write_text(render_summary_md(run_data), encoding="utf-8", errors="backslashreplace", newline="\n")
    (out / "claude-fix-prompt.md").write_text(
        render_claude_fix_prompt(run_data), encoding="utf-8", errors="backslashreplace", newline="\n"
    )
    return run_data


def run_recheck(
    cfg: Config,
    prev_dir: Path,
    repo: Path | None,
    head: str,
    out: Path,
    member_spec: str | None = None,
    effort: str | None = None,
    allow_max: bool = False,
    dry_run: bool = False,
    runner=execute,
    available_override: dict[str, str | None] | None = None,
) -> dict:
    prev_summary_path = prev_dir / "summary.json"
    prev_findings_path = prev_dir / "findings.json"
    if not prev_summary_path.is_file() or not prev_findings_path.is_file():
        raise DeepReviewError(f"previous run directory lacks summary.json or findings.json: {prev_dir}")

    prev_summary = json.loads(prev_summary_path.read_text(encoding="utf-8"))
    prev_merged = json.loads(prev_findings_path.read_text(encoding="utf-8"))
    if prev_summary.get("readiness") == "DRY_RUN":
        raise DeepReviewError(
            f"{prev_dir} is a dry run: no reviewer saw the change. Run the full review, then recheck against that run"
        )
    prev_change = prev_summary["change"]
    prev_head = prev_change["head_sha"]
    base_ref = prev_change["base"]
    target_repo = (repo or Path(prev_summary["repo"])).resolve()

    resolved = resolve_range(target_repo, base_ref, head)
    head_sha = resolved[3]
    if head_sha == prev_head:
        raise DeepReviewError(
            f"HEAD ({head_sha[:12]}) is identical to the previous reviewed commit; commit your fixes before rechecking"
        )

    reserve(out)
    change = collect_change(target_repo, base_ref, head, out, resolved, allow_empty=True)
    delta = collect_delta(target_repo, prev_head, head_sha, out)
    if not delta.strip():
        raise DeepReviewError(f"no diff between {prev_head[:12]} and {head_sha[:12]}")

    rules = rule_files(target_repo, out, change["base_tip"])
    tree, touched = snapshot(target_repo, change, out, also_since=prev_head)
    change["autoloaded_files_changed"] = touched
    meta = generate_context_pack(
        target_repo,
        tree,
        change,
        out,
        diff_filename="delta.diff",
        requested_profile="standard",
        enable_static=True,
    )

    prior_active = prev_merged.get("active") or []
    (out / "prior-findings.json").write_text(json.dumps(prior_active, indent=2) + "\n", encoding="utf-8")
    material, staged_rules = stage_material(out, tree, rules)

    available = available_override if available_override is not None else detect_available_clis()
    if member_spec:
        if ":" in member_spec:
            m = adhoc_member(member_spec)
            if m.effort is None and effort:
                m = Member(m.name, m.cli, m.model, check_effort(effort, "--effort"), m.timeout)
            members = [m]
        else:
            name, own_eff = (member_spec.split("@", 1) + [None])[:2] if "@" in member_spec else (member_spec, None)
            if name not in cfg.members:
                raise DeepReviewError(f"unknown member {name!r}")
            m = cfg.members[name]
            if own_eff or effort:
                eff = check_effort(own_eff or effort or "", "--effort")
                m = Member(m.name, m.cli, m.model, eff, m.timeout)
            members = [m]
    else:
        m1 = _pick_member(cfg, ["astra", "claude"], available, fallback=True, effort_override=effort)
        m2 = _pick_member(cfg, ["neon", "claude"], available, fallback=True, effort_override=effort)
        members = [m1] if (m1.cli == m2.cli and m1.model == m2.model) else [m1, m2]

    if not allow_max and any(m.effort == "max" for m in members):
        raise DeepReviewError('a recheck reviewer uses effort "max"; pass --allow-max once approved')

    tpl = load_prompt_template("recheck.md")
    jobs: list[Job] = []
    for m in members:
        prompt = build_prompt(
            tpl,
            target_repo,
            change,
            material,
            staged_rules,
            touched,
            tree,
            extra_values={
                "PREV_HEAD": prev_head,
                "DELTA_DIFF_FILE": str(material / "delta.diff"),
                "DELTA_LOG_FILE": str(material / "delta-commits.txt"),
                "PRIOR_FINDINGS_FILE": str(material / "prior-findings.json"),
            },
        )
        jobs.append(Job(m, tree, out / f"recheck-{m.name}", material, prompt))

    results: list[dict] = []
    if dry_run:
        for job in jobs:
            job.out.mkdir(parents=True, exist_ok=True)
            (job.out / "prompt.md").write_text(job.prompt, encoding="utf-8", errors="backslashreplace", newline="\n")
            results.append(
                {
                    "member": job.member.name,
                    "cli": job.member.cli,
                    "model": job.member.model,
                    "status": "dry-run",
                    "argv": shown_argv(DRIVERS[job.member.cli](job).argv, job.prompt),
                }
            )
    else:
        with ThreadPoolExecutor(max_workers=max(1, len(jobs))) as pool:
            raw = list(pool.map(lambda j: _run_job(j, judge_recheck, head_sha, runner), jobs))
        expected_ids = [str(f.get("id", "")) for f in prior_active if f.get("id")]
        for res in raw:
            ans = res.pop("answer") or {}
            if res["status"] == "ok":
                missing = missing_recheck_ids(ans, expected_ids)
                if missing:
                    res["status"] = "failed"
                    res["detail"] = f"prior finding(s) not reported: {', '.join(missing)}"
            res["verdict"] = str(ans.get("verdict", "")).lower() or None if res["status"] == "ok" else None
            res["prior_findings"] = ans.get("prior_findings") if res["status"] == "ok" else None
            res["new_findings"] = ans.get("new_findings") if res["status"] == "ok" else None
            res["summary"] = str(ans.get("summary", "")) if res["status"] == "ok" else ""
            results.append(res)

    recheck_data = {
        "repo": str(target_repo),
        "out": str(out),
        "prev_run": str(prev_dir),
        "prev_head": prev_head,
        "head_sha": head_sha,
        "context_pack": meta,
        "reviewers": results,
        # Files the snapshot could not export: no reviewer saw them, so a
        # recheck with any of these cannot pass, whatever the replies say.
        "snapshot_skipped": list(change.get("snapshot_skipped") or []),
        # What the earlier run never reviewed. A recheck covers only the fix
        # delta, so it cannot pass while these stand: rerun the full review.
        "prior_coverage_gaps": prior_coverage_gaps(prev_summary)
        + scope_gaps(
            prev_summary,
            change["base_sha"],
            # Decoded as the context pack decodes diffs (errors="replace"), so a
            # path matches its record from the earlier run, and no lone
            # surrogate reaches the path unquoting.
            [f.path for f in parse_unified_diff((out / "change.diff").read_text(encoding="utf-8", errors="replace"))],
            [f.path for f in parse_unified_diff(delta.decode("utf-8", "replace"))],
        ),
    }
    md_lines = [
        f"# Deep Review Recheck: `{prev_head[:12]}..{head_sha[:12]}`",
        "",
        f"- **Previous run:** `{prev_dir}` ({len(prior_active)} active finding(s))",
        "",
        "| Reviewer | Model | Status | Verdict | New Findings |",
        "|---|---|---|---|---|",
    ]
    if recheck_data["prior_coverage_gaps"]:
        md_lines[2:2] = [
            "> **Incomplete:** the previous run left these unreviewed. A recheck covers only the fix delta;"
            " run the full review again to cover them:",
            *[f"> - {g}" for g in recheck_data["prior_coverage_gaps"]],
            "",
        ]
    if recheck_data["snapshot_skipped"]:
        md_lines[2:2] = [
            "> **Incomplete:** these tracked files could not be exported to the snapshot, so no reviewer saw them:",
            *[f"> - {p}" for p in recheck_data["snapshot_skipped"]],
            "",
        ]
    for r in results:
        if r["status"] == "dry-run":
            md_lines.append(f"| {r['member']} | {r['model']} | dry-run | | |")
            continue
        st = "ok" if r["status"] == "ok" else f"FAILED: {r['detail']}"
        nf = "" if r.get("new_findings") is None else str(len(r["new_findings"]))
        md_lines.append(f"| {r['member']} | {r['model']} | {st} | {r.get('verdict') or ''} | {nf} |")
    md_lines.append("")
    for r in results:
        if r["status"] != "ok":
            continue
        md_lines.append(f"## {r['member']} ({r['model']})")
        for pf in r.get("prior_findings") or []:
            md_lines.append(f"- **{pf['id']}**: `{pf['status']}` — {pf['evidence']}")
        for nf in r.get("new_findings") or []:
            md_lines.append(f"- **NEW [{nf.get('severity', '?')}]** `{nf.get('file', '?')}:{nf.get('line', '?')}` {nf.get('title', '')} — {nf.get('detail', '')}")
        md_lines.append("")

    (out / "recheck.json").write_text(json.dumps(recheck_data, indent=2, allow_nan=False) + "\n", encoding="utf-8")
    (out / "recheck-summary.md").write_text("\n".join(md_lines), encoding="utf-8", errors="backslashreplace", newline="\n")
    return recheck_data


# --------------------------------------------------------------------------
# Harvest learnings
# --------------------------------------------------------------------------

_TOML_ESCAPES = {"\\": "\\\\", '"': '\\"', "\b": "\\b", "\t": "\\t", "\n": "\\n", "\f": "\\f", "\r": "\\r"}


def _toml_str(value: str) -> str:
    """A TOML basic string that parses back to exactly `value`.

    TOML forbids raw control characters (U+0000-U+001F except tab, and U+007F)
    in basic strings: one of them makes the whole file unparseable.
    """
    out = []
    for ch in value:
        if ch in _TOML_ESCAPES:
            out.append(_TOML_ESCAPES[ch])
        elif ord(ch) < 0x20 or ord(ch) == 0x7F:
            out.append(f"\\u{ord(ch):04X}")
        else:
            out.append(ch)
    return '"' + "".join(out) + '"'


CODERABBIT_LOGIN = "coderabbitai[bot]"


def parse_coderabbit_comments_for_learnings(comments: list[dict], pr_num: int) -> list[dict]:
    """Extract learnings blocks and major resolved findings from GitHub PR comment dicts."""
    out: list[dict] = []
    block_re = re.compile(
        r"Learnt from:[^\n]+\nRepo:[^\n]+\nFile:\s*([^\n:]+)[^\n]*\nTimestamp:[^\n]+\nLearning:\s*(.+?)(?=\n```)",
        re.DOTALL,
    )
    major_re = re.compile(r"\*\*(?:Critical|Major)\*\*\s*·\s*\*\*[^*]+\*\*[\s\S]{0,200}?\n\n\*\*([^*\n]+)\*\*", re.M)
    for c in comments:
        # Anyone can comment on a public PR: only CodeRabbit's own comments
        # may become learnings, or a stranger could seed future review prompts.
        login = str((c.get("user") or {}).get("login", ""))
        if login != CODERABBIT_LOGIN:
            continue
        body = str(c.get("body", ""))
        path = str(c.get("path", "")).strip()
        for m in block_re.finditer(body):
            fpath = m.group(1).strip() or path
            summary = " ".join(m.group(2).split())
            if fpath and summary:
                out.append({"paths": [fpath], "summary": summary, "source": f"PR #{pr_num}"})
        if "Addressed" in body or "Confirmed as addressed" in body:
            m_maj = major_re.search(body)
            if m_maj and path:
                out.append({"paths": [path], "summary": m_maj.group(1).strip(), "source": f"PR #{pr_num}"})
    return out


def _fetch_pr_comments_via_gh(owner_repo: str, pr_nums: list[int], limit: int) -> list[tuple[int, list[dict]]]:
    gh_exe = find_cli("gh")
    if not gh_exe:
        raise DeepReviewError("gh CLI is required for --from-prs")
    if not pr_nums:
        proc = subprocess.run(
            [gh_exe, "pr", "list", "-R", owner_repo, "--state", "all", "--limit", str(limit), "--json", "number"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=30,
        )
        if proc.returncode != 0:
            raise DeepReviewError(f"gh pr list failed: {proc.stderr.strip()}")
        pr_nums = [int(item["number"]) for item in json.loads(proc.stdout)]
    out: list[tuple[int, list[dict]]] = []
    for num in pr_nums:
        proc = subprocess.run(
            [gh_exe, "api", f"repos/{owner_repo}/pulls/{num}/comments", "--paginate", "--slurp"],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=30,
        )
        if proc.returncode != 0:
            raise DeepReviewError(f"gh api failed for PR #{num}: {proc.stderr.strip()}")
        # --slurp wraps every page in one outer array: [[page1...], [page2...]]
        pages = json.loads(proc.stdout)
        if isinstance(pages, list):
            out.append((num, [c for page in pages if isinstance(page, list) for c in page]))
    return out


def harvest_learnings(
    repo: Path,
    from_run: Path | None = None,
    from_prs: str | None = None,
    pr_numbers: list[int] | None = None,
    limit: int = 10,
    apply: bool = False,
    pr_fetcher=_fetch_pr_comments_via_gh,
) -> dict:
    """Collect, deduplicate, and optionally write .agents/review-learnings.toml."""
    proposed: list[dict] = []
    if from_run is not None:
        fpath = from_run / "findings.json"
        if not fpath.is_file():
            raise DeepReviewError(f"findings.json not found in {from_run}")
        merged = json.loads(fpath.read_text(encoding="utf-8"))
        for item in merged.get("active") or []:
            if str(item.get("severity", "")).lower() in ("critical", "major"):
                proposed.append(
                    {
                        "paths": [str(item.get("file", "*"))],
                        "summary": f"{item.get('title', '').strip()} — {item.get('fix_brief', item.get('detail', '')).strip()}",
                        "source": f"deep-review {from_run.name}",
                    }
                )
    if from_prs:
        for num, comments in pr_fetcher(from_prs, pr_numbers or [], limit):
            proposed.extend(parse_coderabbit_comments_for_learnings(comments, num))

    target = repo / LEARNINGS_PATH
    existing: list[dict] = []
    if target.is_file():
        data = tomllib.loads(target.read_text(encoding="utf-8"))
        if isinstance(data.get("learnings"), list):
            existing = list(data["learnings"])

    seen = {(tuple(e.get("paths") or []), str(e.get("summary", "")).strip().lower()) for e in existing}
    added: list[dict] = []
    next_id = len(existing) + 1
    for p in proposed:
        key = (tuple(p["paths"]), p["summary"].strip().lower())
        if not p["summary"].strip() or key in seen:
            continue
        seen.add(key)
        entry = {"id": f"L{next_id}", "paths": p["paths"], "summary": p["summary"].strip(), "source": p.get("source", "")}
        next_id += 1
        existing.append(entry)
        added.append(entry)

    lines = [
        "# Path-scoped review invariants read from the base branch by tools/deep-review.",
        "schema_version = 1",
        "",
    ]
    for e in existing:
        lines.append("[[learnings]]")
        lines.append(f"id = {_toml_str(str(e['id']))}")
        paths_toml = ", ".join(_toml_str(str(p)) for p in e["paths"])
        lines.append(f"paths = [{paths_toml}]")
        lines.append(f"summary = {_toml_str(str(e['summary']))}")
        if e.get("source"):
            lines.append(f"source = {_toml_str(str(e['source']))}")
        lines.append("")
    toml_text = "\n".join(lines)

    # Never write a file the reader cannot load: an invalid learnings file
    # makes the context pack drop every learning, not just the new ones.
    try:
        reparsed = tomllib.loads(toml_text).get("learnings", [])
    except tomllib.TOMLDecodeError as exc:
        raise DeepReviewError(f"generated {LEARNINGS_PATH} is not valid TOML: {exc}") from exc
    expected = []
    for e in existing:
        item = {"id": str(e["id"]), "paths": [str(p) for p in e["paths"]], "summary": str(e["summary"])}
        if e.get("source"):
            item["source"] = str(e["source"])
        expected.append(item)
    if reparsed != expected:
        raise DeepReviewError(f"generated {LEARNINGS_PATH} does not round-trip its learnings; nothing written")

    if apply:
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(toml_text, encoding="utf-8", newline="\n")

    return {"target": str(target), "added": added, "total": len(existing), "applied": apply, "toml": toml_text}


# --------------------------------------------------------------------------
# Doctor
# --------------------------------------------------------------------------

def cmd_doctor(cfg: Config) -> int:
    print("Config sources: " + " + ".join(cfg.sources))
    print("\nInstalled CLIs:")
    for cli in ("agy", "codex", "claude", "copilot", "rg", "ast-grep", "ruff", "mypy", "gitleaks", "gh"):
        loc = find_cli(cli)
        print(f"  {cli:<10} {loc or 'NOT FOUND'}")
    print("\nConfigured members:")
    available = detect_available_clis()
    for name, m in cfg.members.items():
        st = "ready" if available.get(m.cli) else "CLI missing"
        print(f"  {name:<12} {m.cli:<8} {m.model:<20} effort={m.effort or '-':<7} ({st})")
    print("\nProfile specialist counts (auto-routed):")
    for prof in ("fast", "standard", "deep", "security"):
        tasks = plan_specialists(cfg, prof, [], available, fallback=True)
        summary = ", ".join(f"{t.task_id}->{t.member.name}" for t in tasks)
        print(f"  {prof:<10} {summary}")
    return EXIT_OK


# --------------------------------------------------------------------------
# Main CLI
# --------------------------------------------------------------------------

def main(argv: list[str] | None = None, runner=execute) -> int:
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")

    ap = argparse.ArgumentParser(prog="deep_review", description="Pre-PR multi-specialist code review engine.")
    ap.add_argument("--config", help="council.toml to use instead of ~/.config/agents/council.toml")
    sub = ap.add_subparsers(dest="cmd", required=True)

    rv = sub.add_parser("review", help="run 3-stage deep pre-PR review on a committed branch")
    rv.add_argument("--repo", default=".", help="repository path (default: .)")
    rv.add_argument("--base", help="base ref (default: remote default branch)")
    rv.add_argument("--head", default="HEAD", help="head ref (default: HEAD)")
    rv.add_argument("--profile", default="auto", choices=["auto", "fast", "standard", "deep", "security"])
    rv.add_argument("--members", help="comma-separated config member names (optional override)")
    rv.add_argument("--member", action="append", default=[], metavar="[NAME=]CLI:MODEL[@EFFORT]")
    rv.add_argument("--effort", help="override effort for all specialists/verifiers")
    rv.add_argument("--purpose", help="PR title/description; @path reads from file")
    rv.add_argument("--focus", help="extra review focus; @path reads from file")
    rv.add_argument("--adversarial", action="store_true", help="enable adversarial security prompt framing")
    rv.add_argument("--out", help="results folder outside any git repo (default: temp dir)")
    rv.add_argument("--no-verify", action="store_true", help="skip Stage 3 cross-family verification")
    rv.add_argument("--no-static", action="store_true", help="skip Stage 1 static sweeps (ruff/gitleaks/mypy)")
    rv.add_argument("--no-fallback", action="store_true", help="do not substitute unavailable CLIs")
    rv.add_argument("--allow-max", action="store_true", help="allow effort=max")
    rv.add_argument("--fail-on-findings", action="store_true", help="exit 2 when confirmed findings remain")
    rv.add_argument("--dry-run", action="store_true", help="build context pack & prompts without calling models")

    rc = sub.add_parser("recheck", help="verify fixes in new commits against a prior deep-review run")
    rc.add_argument("--prev", required=True, help="path to previous deep-review output folder")
    rc.add_argument("--repo", help="repository path (defaults to prev run's repo)")
    rc.add_argument("--head", default="HEAD", help="new head ref (default: HEAD)")
    rc.add_argument("--member", help="optional single reviewer member or cli:model")
    rc.add_argument("--effort", help="effort override")
    rc.add_argument("--out", help="results folder outside any git repo (default: temp dir)")
    rc.add_argument("--allow-max", action="store_true")
    rc.add_argument("--fail-on-findings", action="store_true")
    rc.add_argument("--dry-run", action="store_true")

    hl = sub.add_parser("harvest-learnings", help="extract path-scoped invariants into .agents/review-learnings.toml")
    hl.add_argument("--repo", default=".", help="target repository path")
    hl.add_argument("--from-run", help="promote critical/major findings from a local deep-review run dir")
    hl.add_argument("--from-prs", help="GitHub owner/repo to harvest CodeRabbit learnings from")
    hl.add_argument("--prs", help="comma-separated PR numbers (optional)")
    hl.add_argument("--limit", type=int, default=10, help="recent PRs to scan when --prs is omitted")
    hl.add_argument("--apply", action="store_true", help="write .agents/review-learnings.toml (default: dry-run)")

    sub.add_parser("doctor", help="check installed CLIs, config, and specialist routing")

    args = ap.parse_args(argv)

    try:
        if args.cmd == "doctor":
            cfg = load_config(find_config(args.config))
            return cmd_doctor(cfg)

        if args.cmd == "harvest-learnings":
            repo = Path(args.repo).resolve()
            pr_nums = [int(x.strip()) for x in args.prs.split(",") if x.strip()] if args.prs else []
            res = harvest_learnings(
                repo,
                from_run=Path(args.from_run).resolve() if args.from_run else None,
                from_prs=args.from_prs,
                pr_numbers=pr_nums,
                limit=args.limit,
                apply=args.apply,
            )
            print(f"Target: {res['target']} (added {len(res['added'])}, total {res['total']}, applied={res['applied']})")
            if not args.apply:
                print("\n--- Dry-run preview (pass --apply to write) ---")
                print(res["toml"])
            return EXIT_OK

        if args.cmd == "review":
            repo = Path(args.repo).resolve()
            resolved = resolve_range(repo, args.base, args.head)
            overlay = base_overlay(repo, resolved[1])
            cfg = load_config(find_config(args.config), overlay)
            out = (
                Path(args.out).resolve()
                if args.out
                else Path(tempfile.mkdtemp(prefix="deep-review-" + datetime.now().strftime("%Y%m%d-%H%M%S-")))
            )
            run_data = run_review(
                cfg,
                repo,
                args.base,
                args.head,
                out,
                profile=args.profile,
                focus=_text_arg(args.focus),
                purpose=_text_arg(args.purpose),
                members=args.members,
                extra_members=args.member,
                effort=args.effort,
                adversarial=args.adversarial,
                allow_max=args.allow_max,
                verify=not args.no_verify,
                static_sweep=not args.no_static,
                fallback=not args.no_fallback,
                dry_run=args.dry_run,
                runner=runner,
                resolved=resolved,
            )
            print((out / "summary.md").read_text(encoding="utf-8"))
            if args.dry_run:
                for r in run_data["specialists"]:
                    print(f"{r['task_id']}: {' '.join(r['argv'])}")
                return EXIT_OK
            any_failed = any(r["status"] == "failed" for r in run_data["specialists"]) or any(
                r["status"] == "failed" for r in run_data.get("verifiers") or []
            )
            if any_failed:
                return EXIT_MEMBER_FAILED
            if args.fail_on_findings and run_data["merged"]["active"]:
                return EXIT_FINDINGS
            return EXIT_OK

        if args.cmd == "recheck":
            prev_dir = Path(args.prev).resolve()
            prev_summary = json.loads((prev_dir / "summary.json").read_text(encoding="utf-8"))
            target_repo = Path(args.repo).resolve() if args.repo else Path(prev_summary["repo"]).resolve()
            resolved = resolve_range(target_repo, prev_summary["change"]["base"], args.head)
            overlay = base_overlay(target_repo, resolved[1])
            cfg = load_config(find_config(args.config), overlay)
            out = (
                Path(args.out).resolve()
                if args.out
                else Path(tempfile.mkdtemp(prefix="deep-recheck-" + datetime.now().strftime("%Y%m%d-%H%M%S-")))
            )
            rc_data = run_recheck(
                cfg,
                prev_dir,
                target_repo,
                args.head,
                out,
                member_spec=args.member,
                effort=args.effort,
                allow_max=args.allow_max,
                dry_run=args.dry_run,
                runner=runner,
            )
            print((out / "recheck-summary.md").read_text(encoding="utf-8"))
            if args.dry_run:
                for r in rc_data["reviewers"]:
                    print(f"{r['member']}: {' '.join(r['argv'])}")
                return EXIT_OK
            if (
                any(r["status"] == "failed" for r in rc_data["reviewers"])
                or rc_data["snapshot_skipped"]
                or rc_data["prior_coverage_gaps"]
            ):
                return EXIT_MEMBER_FAILED
            if args.fail_on_findings:
                for r in rc_data["reviewers"]:
                    if r.get("new_findings") or any(pf.get("status") != "fixed" for pf in r.get("prior_findings") or []):
                        return EXIT_FINDINGS
            return EXIT_OK
    except (DeepReviewError, OSError, ValueError) as exc:
        print(f"deep-review: {exc}", file=sys.stderr)
        return EXIT_ERROR
    return EXIT_OK


if __name__ == "__main__":
    sys.exit(main())
