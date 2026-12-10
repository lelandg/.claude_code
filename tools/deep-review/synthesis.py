#!/usr/bin/env python3
"""Stage 3: Finding deduplication, cross-family verification, and report rendering."""
from __future__ import annotations

import re
from dataclasses import replace
from pathlib import Path

from drivers import Config, Member, strip_dot_slash

SEVERITY_RANK = {"critical": 0, "major": 1, "minor": 2}
WORD_RE = re.compile(r"[a-z0-9_]{2,}")


def _norm_file(path: str) -> str:
    # Case is kept: on Linux app/User.py and app/user.py are different files.
    return strip_dot_slash(path)


def _tokens(f: dict) -> set[str]:
    text = f"{f.get('title', '')} {f.get('detail', '')}".lower()
    return set(WORD_RE.findall(text))


def _jaccard(a: set[str], b: set[str]) -> float:
    if not a or not b:
        return 0.0
    return len(a & b) / len(a | b)


def _line_int(val) -> int:
    try:
        return int(val)
    except (TypeError, ValueError):
        return 0


def deduplicate_findings(specialist_results: list[dict]) -> list[dict]:
    """Merge overlapping findings across specialists and assign C1..CN IDs."""
    clusters: list[dict] = []
    for res in specialist_results:
        if res.get("status") != "ok":
            continue
        reporter = f"{res['task_id']} ({res['cli']}:{res['model']})"
        for raw in res.get("findings") or []:
            if not isinstance(raw, dict):
                continue
            nf = _norm_file(str(raw.get("file", "")))
            ln = _line_int(raw.get("line"))
            sev = str(raw.get("severity", "minor")).lower()
            if sev not in SEVERITY_RANK:
                sev = "minor"
            toks = _tokens(raw)

            merged = False
            for c in clusters:
                if _norm_file(c["file"]) != nf:
                    continue
                c_ln = _line_int(c.get("line"))
                if abs(c_ln - ln) <= 15 and _jaccard(c["_tokens"], toks) >= 0.45:
                    if SEVERITY_RANK[sev] < SEVERITY_RANK[c["severity"]]:
                        c["severity"] = sev
                    if len(str(raw.get("detail", ""))) > len(c["detail"]):
                        c["detail"] = str(raw["detail"]).strip()
                    if not c.get("evidence") and raw.get("evidence"):
                        c["evidence"] = str(raw["evidence"]).strip()
                    if not c.get("cwe") and raw.get("cwe"):
                        c["cwe"] = str(raw["cwe"]).strip()
                    if reporter not in c["reported_by"]:
                        c["reported_by"].append(reporter)
                    if res["cli"] not in c["source_clis"]:
                        c["source_clis"].append(res["cli"])
                    c["_tokens"] |= toks
                    merged = True
                    break
            if not merged:
                clusters.append(
                    {
                        "severity": sev,
                        "category": str(raw.get("category", "correctness")).lower(),
                        "cwe": str(raw.get("cwe", "")).strip(),
                        "file": str(raw.get("file", "")).strip(),
                        "line": ln if ln > 0 else raw.get("line"),
                        "outside_diff": bool(raw.get("outside_diff", False)),
                        "title": str(raw.get("title", "")).strip(),
                        "evidence": str(raw.get("evidence", "")).strip(),
                        "detail": str(raw.get("detail", "")).strip(),
                        "confidence": str(raw.get("confidence", "high")).lower(),
                        "reported_by": [reporter],
                        "source_clis": [res["cli"]],
                        "_tokens": set(toks),
                    }
                )

    clusters.sort(key=lambda x: (SEVERITY_RANK.get(x["severity"], 9), _norm_file(x["file"]), _line_int(x.get("line"))))
    out: list[dict] = []
    for idx, c in enumerate(clusters, start=1):
        c.pop("_tokens", None)
        c["id"] = f"C{idx}"
        out.append(c)
    return out


def plan_verifiers(
    cfg: Config,
    candidates: list[dict],
    available: dict[str, str | None],
    fallback: bool = True,
    effort_override: str | None = None,
) -> list[tuple[str, Member, list[dict]]]:
    """Group candidates so each group is verified by a DIFFERENT CLI family."""
    if not candidates:
        return []

    # Every CLI that reported a candidate is excluded from verifying it, so a
    # finding two families agreed on still goes to a third. When no other CLI
    # is available the candidate stays active as "unverified" rather than
    # being confirmed by a model that already believes it.
    prefs = {
        frozenset({"codex"}): ("verify-by-neon", ["neon", "claude", "copilot", "astra"]),
        frozenset({"agy"}): ("verify-by-astra", ["astra", "claude", "copilot", "neon"]),
    }
    jobs: list[tuple[str, Member, list[dict]]] = []
    for c in candidates:
        sources = frozenset(c.get("source_clis") or [])
        jid, order = prefs.get(sources, ("verify-other", ["astra", "neon", "claude", "copilot"]))
        order = order + [n for n in cfg.members if n not in order]
        m = next(
            (cfg.members[n] for n in order
             if n in cfg.members and cfg.members[n].cli not in sources and available.get(cfg.members[n].cli)),
            None,
        )
        if m is None:
            continue
        for idx, (ojid, om, oitems) in enumerate(jobs):
            if (om.cli, om.model) == (m.cli, m.model):
                jobs[idx] = (ojid, om, oitems + [c])
                break
        else:
            # One job per distinct verifier, each with its own ID: the ID names
            # the candidates file and output folder, so two jobs must not share it.
            taken = {j[0] for j in jobs}
            base_jid, n = jid, 2
            while jid in taken:
                jid, n = f"{base_jid}-{n}", n + 1
            jobs.append((jid, m, [c]))

    if effort_override:
        jobs = [(jid, replace(m, effort=effort_override), items) for jid, m, items in jobs]
    return jobs


def keep_assigned_decisions(verified: list[dict], assigned: list[dict]) -> tuple[list[dict], list[str]]:
    """Keep a verifier's decisions on the candidates it was given; return the rest's IDs.

    A decision on any other ID is dropped: it could reject a finding the
    verifier's own CLI reported, or one assigned to another verifier.
    """
    ids = {str(c.get("id", "")).strip() for c in assigned}
    kept = [v for v in verified if str(v.get("id", "")).strip() in ids]
    stray = [str(v.get("id", "")) for v in verified if str(v.get("id", "")).strip() not in ids]
    return kept, stray


def merge_verification(candidates: list[dict], verifier_results: list[dict]) -> dict:
    """Combine deduplicated candidates with cross-family verifier decisions."""
    cand_map = {c["id"]: c for c in candidates}
    decisions: dict[str, tuple[dict, str]] = {}
    for vr in verifier_results:
        if vr.get("status") != "ok":
            continue
        who = f"{vr['verifier_id']} ({vr['cli']}:{vr['model']})"
        for item in vr.get("verified") or []:
            cid = item.get("id")
            if cid in cand_map and cid not in decisions:
                decisions[cid] = (item, who)

    confirmed: list[dict] = []
    upgraded: list[dict] = []
    rejected: list[dict] = []
    unverified: list[dict] = []

    for c in candidates:
        cid = c["id"]
        if cid not in decisions:
            entry = {**c, "decision": "unverified", "root_cause_group": c.get("category", "general"), "fix_brief": c["detail"]}
            unverified.append(entry)
            continue
        item, who = decisions[cid]
        dec = str(item.get("decision", "confirmed")).lower()
        if dec == "rejected":
            rejected.append(
                {
                    "candidate_id": cid,
                    "file": c["file"],
                    "line": c.get("line"),
                    "title": c["title"],
                    "severity": c["severity"],
                    "reason": str(item.get("reason", "")).strip(),
                    "verified_by": who,
                    "reported_by": c["reported_by"],
                }
            )
            continue

        merged_entry = {
            "candidate_id": cid,
            "decision": dec,
            "severity": str(item.get("severity", c["severity"])).lower(),
            "category": str(item.get("category", c["category"])).lower(),
            "cwe": c.get("cwe", ""),
            "file": str(item.get("file", c["file"])).strip(),
            "line": item.get("line", c.get("line")),
            "title": str(item.get("title", c["title"])).strip(),
            "evidence": c.get("evidence", ""),
            "detail": str(item.get("detail", c["detail"])).strip(),
            "verification_reason": str(item.get("reason", "")).strip(),
            "root_cause_group": str(item.get("root_cause_group", "")).strip() or c.get("category", "general"),
            "fix_brief": str(item.get("fix_brief", "")).strip() or str(item.get("detail", c["detail"])).strip(),
            "reported_by": c["reported_by"],
            "verified_by": who,
        }
        if dec == "upgraded":
            upgraded.append(merged_entry)
        else:
            confirmed.append(merged_entry)

    active = confirmed + upgraded + unverified
    active.sort(key=lambda x: (SEVERITY_RANK.get(x["severity"], 9), _norm_file(x["file"]), _line_int(x.get("line"))))
    for idx, f in enumerate(active, start=1):
        f["id"] = f"F{idx}"

    return {
        "active": active,
        "confirmed": [f for f in active if f["decision"] == "confirmed"],
        "upgraded": [f for f in active if f["decision"] == "upgraded"],
        "unverified": [f for f in active if f["decision"] == "unverified"],
        "rejected": rejected,
    }


def coverage_gaps(specialist_results: list[dict], change: dict | None = None) -> list[str]:
    """Material no reviewer saw: what specialists declared not_reviewed, plus
    tracked files the snapshot could not export."""
    gaps: list[str] = []
    for r in specialist_results:
        for item in r.get("not_reviewed") or []:
            gaps.append(f"{r.get('task_id', r.get('member', '?'))}: {item}")
    for path in (change or {}).get("snapshot_skipped") or []:
        gaps.append(f"snapshot: {path} (could not be exported)")
    return gaps


def prior_coverage_gaps(prev_summary: dict) -> list[str]:
    """What an earlier run left unreviewed: failed specialists and coverage gaps.

    A recheck reviews only the fix delta and the prior findings, so it cannot
    recover this coverage; only a full rerun can.
    """
    specialists = prev_summary.get("specialists") or []
    # Anything but a completed review is missing coverage: failed, dry-run, skipped.
    gaps = [
        f"{r.get('task_id', r.get('member', '?'))}: specialist {r.get('status') or 'did not run'}"
        f" ({r.get('detail') or 'no detail'})"
        for r in specialists
        if r.get("status") != "ok"
    ]
    if not specialists:
        gaps.append("no specialist reviewed this change")
    return gaps + coverage_gaps(specialists, prev_summary.get("change"))


def scope_gaps(
    prev_summary: dict, merge_base: str, full_paths: list[str], delta_paths: list[str]
) -> list[str]:
    """What the current branch diff holds that no review covered.

    With the same merge base, the current diff is exactly the earlier diff plus
    the fix delta, so the two reviews cover it line for line. A moved merge base
    (the branch was rebased onto or merged with its base) breaks that: changes
    can enter scope inside files either review saw, so only a full rerun can
    establish coverage. Paths are compared exactly as git gave them.
    """
    prev_base = (prev_summary.get("change") or {}).get("base_sha")
    if prev_base and prev_base != merge_base:
        return [
            f"scope: the merge base moved ({prev_base[:12]} -> {merge_base[:12]}); "
            "a recheck covers only the fix delta, so run the full review again"
        ]
    prior = {f.get("path", "") for f in (prev_summary.get("context_pack") or {}).get("changed_files") or []}
    seen = prior | set(delta_paths)
    return [
        f"scope: {p} is in the current diff but was in neither the earlier run's diff nor the fix delta"
        for p in sorted(set(full_paths) - seen)
    ]


def compute_readiness(
    specialist_results: list[dict], verifier_results: list[dict], merged: dict, change: dict | None = None
) -> str:
    any_failed = any(r.get("status") == "failed" for r in specialist_results) or any(
        r.get("status") == "failed" for r in verifier_results
    )
    if merged["active"]:
        return "FIX_BEFORE_PR"
    if any_failed or coverage_gaps(specialist_results, change):
        return "INCOMPLETE_REVIEW"
    return "READY_FOR_PR"


def render_summary_md(run_data: dict) -> str:
    c = run_data["change"]
    meta = run_data["context_pack"]
    merged = run_data["merged"]
    readiness = run_data["readiness"]

    lines = [
        f"# Deep Pre-PR Review: {c['base']}...{c['head']}",
        "",
        f"- **Readiness:** `{readiness}`",
        f"- **Profile:** `{meta['profile']}` ({len(meta['changed_files'])} files, +{meta['signals']['total_added']}/-{meta['signals']['total_removed']} lines)",
        f"- **Repository:** `{run_data['repo']}`",
        f"- **Head:** `{c['head_sha'][:12]}` | **Out:** `{run_data['out']}`",
        "",
    ]
    if c.get("uncommitted_work_not_reviewed"):
        lines += [
            "> **Note:** The working tree has uncommitted or untracked changes; only committed work at "
            f"`{c['head_sha'][:12]}` was reviewed.",
            "",
        ]
    gaps = coverage_gaps(run_data["specialists"], c)
    if gaps:
        lines += ["> **Not reviewed:** this material was not covered, so the review cannot claim it:"]
        lines += [f"> - {g}" for g in gaps]
        lines += [""]
    if meta.get("asymmetries_count"):
        lines += [
            f"> **Wiring Alert:** Stage 1 detected **{meta['asymmetries_count']}** writer/reader asymmetry(s) "
            "in `context-pack/wiring-graph.md`.",
            "",
        ]

    lines += [
        "## Reviewers",
        "| Stage / Task | Member | Model | Status | Findings |",
        "|---|---|---|---|---|",
    ]
    for r in run_data["specialists"]:
        if r["status"] == "dry-run":
            lines.append(f"| {r['task_id']} | {r['member']} | {r['model']} | dry-run | |")
            continue
        model = r["model"] + (f" ({r['effort']})" if r.get("effort") else "")
        status = "ok" if r["status"] == "ok" else f"FAILED: {r['detail']}"
        cnt = "" if r.get("findings") is None else str(len(r["findings"]))
        lines.append(f"| {r['task_id']} | {r['member']} | {model} | {status} | {cnt} |")
    for vr in run_data.get("verifiers") or []:
        if vr["status"] == "dry-run":
            lines.append(f"| {vr['verifier_id']} | {vr['member']} | {vr['model']} | dry-run | |")
            continue
        model = vr["model"] + (f" ({vr['effort']})" if vr.get("effort") else "")
        status = "ok" if vr["status"] == "ok" else f"FAILED: {vr['detail']}"
        cnt = "" if vr.get("verified") is None else str(len(vr["verified"]))
        lines.append(f"| {vr['verifier_id']} | {vr['member']} | {model} | {status} | {cnt} |")
    lines.append("")

    active = merged["active"]
    lines += [
        f"## Actionable Findings ({len(active)})",
        "",
    ]
    if not active:
        if readiness == "DRY_RUN":
            lines.append("Dry run only; no models were called.")
        elif readiness == "READY_FOR_PR":
            lines.append("No confirmed findings.")
        else:
            lines.append("No active findings, though at least one reviewer stage failed.")
        lines.append("")
    else:
        for f in active:
            loc = f"{f['file']}:{f.get('line') or '?'}"
            tag = f" [{f['decision'].upper()}]" if f["decision"] != "confirmed" else ""
            cwe = f" ({f['cwe']})" if f.get("cwe") else ""
            lines += [
                f"### {f['id']} [{f['severity'].upper()}]{tag} `{loc}` — {f['title']}{cwe}",
                f"- **Category:** {f['category']} | **Group:** `{f['root_cause_group']}`",
                f"- **Reported by:** {', '.join(f['reported_by'])}"
                + (f" | **Verified by:** {f['verified_by']}" if f.get("verified_by") else ""),
                f"- **Detail:** {f['detail']}",
            ]
            if f.get("evidence"):
                lines.append(f"- **Evidence:** `{f['evidence'][:260]}`")
            lines.append(f"- **Fix brief:** {f['fix_brief']}")
            lines.append("")

    rejected = merged["rejected"]
    if rejected:
        lines += [f"## Rejected False Positives ({len(rejected)})", ""]
        for r in rejected:
            loc = f"{r['file']}:{r.get('line') or '?'}"
            lines.append(f"- **{r['candidate_id']}** [{r['severity']}] `{loc}` {r['title']} — *Rejected by {r['verified_by']}:* {r['reason']}")
        lines.append("")

    return "\n".join(lines)


def render_claude_fix_prompt(run_data: dict) -> str:
    """Render an actionable fix checklist grouped by root_cause_group for Claude Code."""
    active = run_data["merged"]["active"]
    c = run_data["change"]
    if not active:
        readiness = run_data["readiness"]
        if readiness == "READY_FOR_PR":
            return (
                f"# No fixes needed for `{c['head_sha'][:12]}`\n\n"
                f"Readiness: `{readiness}`. Proceed with PR creation / un-drafting.\n"
            )
        if readiness == "DRY_RUN":
            return (
                f"# Dry run for `{c['head_sha'][:12]}`: no review ran\n\n"
                "No model was called, so there are no findings to fix. Do not treat this as a pass.\n"
            )
        return (
            f"# Review incomplete for `{c['head_sha'][:12]}`\n\n"
            f"Readiness: `{readiness}`. No findings were reported, but at least one specialist or verifier "
            "failed (see summary.md). Fix the failed stage and run the review again before opening the PR.\n"
        )

    groups: dict[str, list[dict]] = {}
    for f in active:
        groups.setdefault(f.get("root_cause_group") or "general", []).append(f)

    script_path = Path(__file__).resolve().with_name("deep_review.py")
    lines = [
        f"# Fix Plan for `{c['head_sha'][:12]}` ({len(active)} finding(s))",
        "",
        "Verify each finding below against the repository code, fix every valid root cause in one batch, "
        "add regression tests, commit, and run:",
        "",
        f"```bash\npython \"{script_path}\" recheck --prev \"{run_data['out']}\"\n```",
        "",
    ]
    unreviewed = prior_coverage_gaps(run_data)
    if unreviewed:
        # A recheck covers only the fix delta; it cannot recover this coverage.
        lines[2:6] = [
            "Verify each finding below against the repository code, fix every valid root cause in one batch, "
            "add regression tests, and commit. This run also left material unreviewed, so a recheck cannot "
            "clear it: run the full review again instead.",
            "",
            *[f"> - {g}" for g in unreviewed],
            "",
        ]
    for grp, items in groups.items():
        lines.append(f"## Group: `{grp}`")
        for f in items:
            loc = f"{f['file']}:{f.get('line') or '?'}"
            lines.append(f"- [ ] **{f['id']} [{f['severity'].upper()}] `{loc}`**: {f['title']}")
            lines.append(f"  - Root issue: {f['detail']}")
            lines.append(f"  - Action: {f['fix_brief']}")
        lines.append("")
    return "\n".join(lines)
