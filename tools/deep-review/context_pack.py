#!/usr/bin/env python3
"""Stage 1: Deterministic pre-review context pack (zero LLM cost).

Parses the unified diff, detects risk signals, selects a review profile,
extracts changed AST symbols / SQL tables / config keys, maps cross-file
callers & reader/writer asymmetries, runs read-only static sweeps, loads
base-branch learnings, and shards large multi-file diffs by subsystem.
"""
from __future__ import annotations

import ast
import fnmatch
import json
import os
import re
import shutil
import subprocess
import tempfile
import tomllib
from dataclasses import dataclass, field
from pathlib import Path

from drivers import MATERIAL, find_cli, git, strip_dot_slash

LEARNINGS_PATH = ".agents/review-learnings.toml"
GITLEAKS_SETTINGS_FILES = {".gitleaks.toml", ".gitleaksignore"}

SECURITY_RE = re.compile(
    r"\b(?:auth|login|token|secret|perm(?:ission)?s?|access|grant|visibility|acl|rbac|"
    r"billing|stripe|payment|migration|schema|sql|crypto|password|session|cookie|"
    r"sanitize|escape|clone|subprocess|exec|eval|cors|csrf|webhook)\b",
    re.IGNORECASE,
)
CONCURRENCY_RE = re.compile(
    r"\b(?:asyncio|Lock|Semaphore|shield|cancel(?:led)?|transaction|BEGIN|COMMIT|"
    r"WAL|threading|mutex|atomic|cache|rmtree|rename)\b"
)

SQL_HINT_RE = re.compile(r"\b(?:SELECT|INSERT|UPDATE|DELETE|CREATE\s+TABLE|ALTER\s+TABLE|DROP\s+TABLE)\b", re.IGNORECASE)
SQL_STOPWORDS = {
    "all", "another", "any", "app", "before", "both", "column", "data", "each", "file", "from",
    "github", "here", "index", "into", "its", "line", "more", "most", "now", "one", "only",
    "other", "repo", "row", "select", "some", "such", "system", "table", "than", "that", "the",
    "then", "there", "this", "user", "values", "what", "when", "where", "which", "while", "with",
    "null",
}

SQL_TABLE_RE = re.compile(
    r"\b(?:FROM|INTO|UPDATE|JOIN|TABLE(?:\s+IF\s+(?:NOT\s+)?EXISTS)?)\s+`?\"?([A-Za-z_][A-Za-z0-9_]{2,})`?\"?",
    re.IGNORECASE,
)
SQL_WRITE_TABLE_RE = re.compile(
    r"\b(?:INSERT\s+(?:OR\s+\w+\s+)?INTO|UPDATE|DELETE\s+FROM|REPLACE\s+INTO|ALTER\s+TABLE|CREATE\s+TABLE(?:\s+IF\s+NOT\s+EXISTS)?)\s+`?\"?([A-Za-z_][A-Za-z0-9_]{2,})`?\"?",
    re.IGNORECASE,
)
SQL_READ_TABLE_RE = re.compile(
    r"\b(?:SELECT\b[\s\S]{0,160}?\bFROM|JOIN)\s+`?\"?([A-Za-z_][A-Za-z0-9_]{2,})`?\"?",
    re.IGNORECASE,
)

SETTING_CALL_RE = re.compile(
    r"""\b(get_setting|set_setting|getenv|environ\.get)\s*\(\s*["']([A-Za-z0-9_.-]{3,64})["']"""
)
EXCEPTION_NAME_RE = re.compile(r"\b([A-Z][A-Za-z0-9_]*(?:Error|Exception))\b")

SKIP_DIRS = {".git", "node_modules", ".venv", ".venv_linux", "__pycache__", ".mypy_cache", ".pytest_cache", MATERIAL}
DOC_EXTS = {".md", ".rst", ".txt"}
CODE_EXTS = {".py", ".ts", ".tsx", ".js", ".jsx", ".mjs", ".cjs", ".go", ".rs", ".cs", ".java", ".sh", ".ps1"}

NON_PY_DEF_PATTERNS = {
    ".ts": re.compile(r"^\s*(?:export\s+)?(?:async\s+)?(?:function|class|interface|type)\s+([A-Za-z_$][A-Za-z0-9_$]*)"),
    ".tsx": re.compile(r"^\s*(?:export\s+)?(?:async\s+)?(?:function|class|interface|type)\s+([A-Za-z_$][A-Za-z0-9_$]*)"),
    ".js": re.compile(r"^\s*(?:export\s+)?(?:async\s+)?(?:function|class)\s+([A-Za-z_$][A-Za-z0-9_$]*)"),
    ".jsx": re.compile(r"^\s*(?:export\s+)?(?:async\s+)?(?:function|class)\s+([A-Za-z_$][A-Za-z0-9_$]*)"),
    ".mjs": re.compile(r"^\s*(?:export\s+)?(?:async\s+)?(?:function|class)\s+([A-Za-z_$][A-Za-z0-9_$]*)"),
    ".cjs": re.compile(r"^\s*(?:export\s+)?(?:async\s+)?(?:function|class)\s+([A-Za-z_$][A-Za-z0-9_$]*)"),
    ".go": re.compile(r"^\s*(?:func\s+(?:\([^)]*\)\s+)?|type\s+)([A-Za-z_][A-Za-z0-9_]*)"),
    ".rs": re.compile(r"^\s*(?:pub(?:\([^)]*\))?\s+)?(?:async\s+)?(?:fn|struct|enum|trait)\s+([A-Za-z_][A-Za-z0-9_]*)"),
    ".cs": re.compile(r"^\s*(?:public|private|internal|protected|static|async|\s)+\s+(?:class|interface|struct|record|void|[A-Za-z0-9_<>\[\]?]+)\s+([A-Za-z_][A-Za-z0-9_]*)\s*(?:\(|<|\{|$)"),
    ".java": re.compile(r"^\s*(?:public|private|protected|static|final|\s)+\s+(?:class|interface|enum|record|[A-Za-z0-9_<>\[\]]+)\s+([A-Za-z_][A-Za-z0-9_]*)\s*(?:\(|<|\{|$)"),
    ".sh": re.compile(r"^\s*(?:function\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*\(\s*\)"),
}


@dataclass
class Hunk:
    new_start: int
    new_count: int
    header: str
    text: str


@dataclass
class ChangedFile:
    path: str
    old_path: str | None
    status: str  # A | M | D | R
    added_lines: int
    removed_lines: int
    hunks: list[Hunk] = field(default_factory=list)
    raw_diff: str = ""

    @property
    def is_test(self) -> bool:
        return is_test_path(self.path)

    @property
    def is_doc(self) -> bool:
        low = self.path.lower()
        return Path(low).suffix in DOC_EXTS or low.startswith(("docs/", "notes/", "plans/"))


def is_test_path(rel: str) -> bool:
    """The one test-file classifier, for changed files and wiring hits alike."""
    low = rel.replace("\\", "/").lower()
    name = low.rsplit("/", 1)[-1]
    return (
        low.startswith(("tests/", "__tests__/"))
        or "/tests/" in low
        or "/__tests__/" in low
        or name.startswith("test_")
        or name.endswith(("_test.py", "_test.go"))
        or ".test." in name
        or ".spec." in name
    )


@dataclass
class ExtractedSymbols:
    path: str
    changed_symbols: list[str] = field(default_factory=list)
    sql_tables: list[str] = field(default_factory=list)
    setting_keys: list[str] = field(default_factory=list)
    exceptions: list[str] = field(default_factory=list)


@dataclass
class Shard:
    shard_id: str
    files: list[str]
    changed_lines: int
    diff_relpath: str


_GIT_C_ESCAPES = {"a": 7, "b": 8, "t": 9, "n": 10, "v": 11, "f": 12, "r": 13, '"': 34, "\\": 92}


def _unquote_git_path(token: str) -> str:
    """Undo git's C-style path quoting ("caf\\303\\251.py" -> "café.py").

    The octal escapes are bytes of the UTF-8 name, so they are collected as
    bytes and decoded once, with the same policy the snapshot export uses.
    """
    token = token.strip()
    if token.startswith('"') and token.endswith('"') and len(token) >= 2:
        body = token[1:-1]
        raw = bytearray()
        i = 0
        while i < len(body):
            ch = body[i]
            if ch == "\\" and i + 1 < len(body):
                octal = body[i + 1 : i + 4]
                if len(octal) == 3 and all(c in "01234567" for c in octal):
                    raw.append(int(octal, 8))
                    i += 4
                    continue
                if body[i + 1] in _GIT_C_ESCAPES:
                    raw.append(_GIT_C_ESCAPES[body[i + 1]])
                    i += 2
                    continue
            raw.extend(ch.encode("utf-8"))
            i += 1
        token = raw.decode("utf-8", "surrogateescape")
    return token[2:] if token.startswith(("a/", "b/")) else token


def parse_unified_diff(diff_text: str) -> list[ChangedFile]:
    """Parse ``git diff`` output into structured ChangedFile entries."""
    files: list[ChangedFile] = []
    cur: ChangedFile | None = None
    cur_lines: list[str] = []
    hunk_lines: list[str] = []
    cur_hunk: Hunk | None = None

    def flush_hunk() -> None:
        nonlocal cur_hunk, hunk_lines
        if cur is not None and cur_hunk is not None:
            cur_hunk.text = "\n".join(hunk_lines)
            cur.hunks.append(cur_hunk)
        cur_hunk = None
        hunk_lines = []

    def flush_file() -> None:
        nonlocal cur, cur_lines
        flush_hunk()
        if cur is not None:
            cur.raw_diff = "\n".join(cur_lines) + "\n"
            files.append(cur)
        cur = None
        cur_lines = []

    hunk_re = re.compile(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,(\d+))? @@(.*)$")
    for line in diff_text.splitlines():
        if line.startswith("diff --git "):
            flush_file()
            rest = line[len("diff --git "):]
            if ' "b/' in rest:  # quoted (non-ASCII or special) path
                parts = rest.split(' "b/', 1)
                new_raw = '"b/' + parts[1]
            else:
                parts = rest.split(" b/", 1)
                new_raw = "b/" + parts[1] if len(parts) == 2 else ""
            old_tok = _unquote_git_path(parts[0]) if parts else ""
            new_tok = _unquote_git_path(new_raw) if new_raw else old_tok
            cur = ChangedFile(path=new_tok, old_path=old_tok if old_tok != new_tok else None, status="M",
                              added_lines=0, removed_lines=0)
            cur_lines = [line]
            continue
        if cur is None:
            continue
        cur_lines.append(line)
        m = hunk_re.match(line)
        if m:
            flush_hunk()
            cur_hunk = Hunk(
                new_start=int(m.group(1)),
                new_count=int(m.group(2)) if m.group(2) is not None else 1,
                header=m.group(3).strip(),
                text="",
            )
            hunk_lines = [line]
            continue
        if cur_hunk is not None:
            # Inside a hunk every line is content: a "+++ x" here is an added
            # line "++ x", never a file header, so it must not touch cur.path.
            hunk_lines.append(line)
            if line.startswith("+"):
                cur.added_lines += 1
            elif line.startswith("-"):
                cur.removed_lines += 1
            continue
        # Extended headers: only between "diff --git" and the first hunk.
        if line.startswith("new file mode "):
            cur.status = "A"
        elif line.startswith("deleted file mode "):
            cur.status = "D"
        elif line.startswith("rename from "):
            cur.status = "R"
            cur.old_path = _unquote_git_path(line[len("rename from "):])
        elif line.startswith("rename to "):
            cur.path = _unquote_git_path(line[len("rename to "):])
        elif line.startswith("+++ ") and not line.startswith("+++ /dev/null"):
            cur.path = _unquote_git_path(line[4:])
        elif line.startswith("--- ") and not line.startswith("--- /dev/null") and cur.status == "D":
            cur.path = _unquote_git_path(line[4:])
    flush_file()
    return files


def _normalize_ident_text(text: str) -> str:
    """Break snake_case, kebab-case, paths, and camelCase into words for boundary matching."""
    text = re.sub(r"([a-z0-9])([A-Z])", r"\1 \2", text)
    return re.sub(r"[_/\\.-]+", " ", text)


def detect_risk_signals(changed_files: list[ChangedFile]) -> dict:
    """Identify security, concurrency, and docs-only signals from paths and diffs."""
    sec_files: list[str] = []
    conc_files: list[str] = []
    sec_hits: set[str] = set()
    conc_hits: set[str] = set()

    for cf in changed_files:
        if cf.is_test or cf.is_doc:
            continue
        norm_path = _normalize_ident_text(cf.path)
        norm_diff = _normalize_ident_text(cf.raw_diff)
        path_sec = SECURITY_RE.findall(norm_path)
        diff_sec = SECURITY_RE.findall(norm_diff)
        if path_sec or diff_sec:
            sec_files.append(cf.path)
            sec_hits.update(m.lower() for m in (*path_sec, *diff_sec[:10]))
        diff_conc = CONCURRENCY_RE.findall(norm_diff)
        if diff_conc:
            conc_files.append(cf.path)
            conc_hits.update(diff_conc[:10])

    docs_only = bool(changed_files) and all(cf.is_doc for cf in changed_files)
    total_added = sum(cf.added_lines for cf in changed_files)
    total_removed = sum(cf.removed_lines for cf in changed_files)
    source_files = [cf for cf in changed_files if not cf.is_test and not cf.is_doc]
    return {
        "security_files": sec_files,
        "security_keywords": sorted(sec_hits)[:15],
        "concurrency_files": conc_files,
        "concurrency_keywords": sorted(conc_hits)[:15],
        "docs_only": docs_only,
        "total_added": total_added,
        "total_removed": total_removed,
        "total_changed_lines": total_added + total_removed,
        "source_file_count": len(source_files),
    }


def choose_profile(changed_files: list[ChangedFile], requested: str = "auto", signals: dict | None = None) -> str:
    """Pick auto | fast | standard | deep | security."""
    if requested and requested != "auto":
        return requested
    signals = signals or detect_risk_signals(changed_files)
    if signals["docs_only"]:
        return "fast"
    if signals["security_files"]:
        return "security"
    if signals["total_changed_lines"] > 400 or signals["source_file_count"] > 6:
        return "deep"
    if signals["total_changed_lines"] <= 80 and len(changed_files) <= 3:
        return "fast"
    return "standard"


def _hunk_ranges(cf: ChangedFile) -> list[tuple[int, int]]:
    out = []
    for h in cf.hunks:
        start = max(1, h.new_start)
        end = max(start, h.new_start + max(1, h.new_count) - 1)
        out.append((start, end))
    return out


def _overlaps_hunks(start: int, end: int, ranges: list[tuple[int, int]]) -> bool:
    return any(not (end < rs or start > re_) for rs, re_ in ranges)


def _extract_python_symbols(text: str, cf: ChangedFile) -> ExtractedSymbols:
    res = ExtractedSymbols(path=cf.path)
    ranges = _hunk_ranges(cf)
    try:
        module = ast.parse(text)
    except SyntaxError:
        return res

    seen_syms: set[str] = set()
    seen_tables: set[str] = set()
    seen_keys: set[str] = set()
    seen_excs: set[str] = set()

    class Visitor(ast.NodeVisitor):
        def __init__(self) -> None:
            self.class_stack: list[str] = []

        def visit_ClassDef(self, node: ast.ClassDef) -> None:
            end = getattr(node, "end_lineno", node.lineno)
            if _overlaps_hunks(node.lineno, end, ranges) and node.name not in seen_syms:
                seen_syms.add(node.name)
                res.changed_symbols.append(node.name)
            self.class_stack.append(node.name)
            self.generic_visit(node)
            self.class_stack.pop()

        def _visit_func(self, node: ast.FunctionDef | ast.AsyncFunctionDef) -> None:
            end = getattr(node, "end_lineno", node.lineno)
            if _overlaps_hunks(node.lineno, end, ranges):
                qname = f"{self.class_stack[-1]}.{node.name}" if self.class_stack else node.name
                if qname not in seen_syms:
                    seen_syms.add(qname)
                    res.changed_symbols.append(qname)
                if node.name not in seen_syms:
                    seen_syms.add(node.name)
                    res.changed_symbols.append(node.name)
            self.generic_visit(node)

        def visit_FunctionDef(self, node: ast.FunctionDef) -> None:
            self._visit_func(node)

        def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> None:
            self._visit_func(node)

        def visit_Constant(self, node: ast.Constant) -> None:
            if isinstance(node.value, str) and len(node.value) <= 4000 and SQL_HINT_RE.search(node.value):
                if _overlaps_hunks(node.lineno, getattr(node, "end_lineno", node.lineno), ranges):
                    for tbl in SQL_TABLE_RE.findall(node.value):
                        if tbl.lower() not in SQL_STOPWORDS and tbl not in seen_tables:
                            seen_tables.add(tbl)
                            res.sql_tables.append(tbl)

        def visit_Call(self, node: ast.Call) -> None:
            if _overlaps_hunks(node.lineno, getattr(node, "end_lineno", node.lineno), ranges):
                fname = ""
                if isinstance(node.func, ast.Name):
                    fname = node.func.id
                elif isinstance(node.func, ast.Attribute):
                    fname = node.func.attr
                if fname in ("get_setting", "set_setting", "getenv", "get") and node.args:
                    arg0 = node.args[0]
                    if isinstance(arg0, ast.Constant) and isinstance(arg0.value, str):
                        if 3 <= len(arg0.value) <= 64 and re.fullmatch(r"[A-Za-z0-9_.-]+", arg0.value):
                            if fname != "get" or (
                                isinstance(node.func, ast.Attribute)
                                and isinstance(node.func.value, ast.Attribute)
                                and node.func.value.attr == "environ"
                            ):
                                if arg0.value not in seen_keys:
                                    seen_keys.add(arg0.value)
                                    res.setting_keys.append(arg0.value)
            self.generic_visit(node)

    Visitor().visit(module)
    for m in EXCEPTION_NAME_RE.findall(cf.raw_diff):
        if m not in seen_excs:
            seen_excs.add(m)
            res.exceptions.append(m)
    return res


AST_GREP_PATTERNS: dict[str, tuple[str, list[str]]] = {
    ".ts": ("typescript", ["function $NAME($$$) { $$$ }", "class $NAME { $$$ }", "const $NAME = ($$$) => $$$"]),
    ".tsx": ("tsx", ["function $NAME($$$) { $$$ }", "class $NAME { $$$ }", "const $NAME = ($$$) => $$$"]),
    ".js": ("javascript", ["function $NAME($$$) { $$$ }", "class $NAME { $$$ }", "const $NAME = ($$$) => $$$"]),
    ".jsx": ("javascript", ["function $NAME($$$) { $$$ }", "class $NAME { $$$ }", "const $NAME = ($$$) => $$$"]),
    ".mjs": ("javascript", ["function $NAME($$$) { $$$ }", "class $NAME { $$$ }"]),
    ".cjs": ("javascript", ["function $NAME($$$) { $$$ }", "class $NAME { $$$ }"]),
    ".go": ("go", ["func $NAME($$$) { $$$ }", "func ($R $T) $NAME($$$) { $$$ }", "type $NAME struct { $$$ }"]),
    ".rs": ("rust", ["fn $NAME($$$) { $$$ }", "struct $NAME { $$$ }"]),
    ".cs": ("c_sharp", ["class $NAME { $$$ }", "interface $NAME { $$$ }"]),
    ".java": ("java", ["class $NAME { $$$ }", "interface $NAME { $$$ }"]),
}


def _parse_ast_grep_json(raw_json: str, ranges: list[tuple[int, int]]) -> list[str]:
    """Extract matched $NAME symbols from ``ast-grep --json=compact`` output."""
    if not raw_json.strip():
        return []
    try:
        matches = json.loads(raw_json)
    except ValueError:
        return []
    if not isinstance(matches, list):
        return []
    out: list[str] = []
    seen: set[str] = set()
    for item in matches:
        if not isinstance(item, dict):
            continue
        rng = item.get("range") or {}
        start = ((rng.get("start") or {}).get("line", 0)) + 1
        end = ((rng.get("end") or {}).get("line", start - 1)) + 1
        if ranges and not _overlaps_hunks(start, end, ranges):
            continue
        name = (((item.get("metaVariables") or {}).get("single") or {}).get("NAME") or {}).get("text", "")
        if isinstance(name, str) and name and name not in seen:
            seen.add(name)
            out.append(name)
    return out


def _extract_with_ast_grep(target: Path, ext: str, ranges: list[tuple[int, int]]) -> list[str]:
    spec = AST_GREP_PATTERNS.get(ext)
    sg_exe = find_cli("ast-grep")
    if not spec or not sg_exe:
        return []
    lang, patterns = spec
    out: list[str] = []
    seen: set[str] = set()
    for pat in patterns:
        try:
            proc = subprocess.run(
                [sg_exe, "run", "--lang", lang, "--pattern", pat, "--json=compact", str(target)],
                capture_output=True,
                stdin=subprocess.DEVNULL,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=10,
            )
            if proc.returncode not in (0, 1):
                continue
            for name in _parse_ast_grep_json(proc.stdout, ranges):
                if name not in seen:
                    seen.add(name)
                    out.append(name)
        except (OSError, subprocess.SubprocessError):
            continue
    return out


def _extract_non_py_symbols(text: str, cf: ChangedFile, target: Path | None = None) -> ExtractedSymbols:
    res = ExtractedSymbols(path=cf.path)
    ext = Path(cf.path).suffix.lower()
    pat = NON_PY_DEF_PATTERNS.get(ext)
    ranges = _hunk_ranges(cf)
    seen: set[str] = set()
    if target is not None:
        for sym in _extract_with_ast_grep(target, ext, ranges):
            if sym not in seen:
                seen.add(sym)
                res.changed_symbols.append(sym)
    if pat:
        lines = text.splitlines()
        for idx, line in enumerate(lines, start=1):
            if not _overlaps_hunks(max(1, idx - 2), idx + 20, ranges):
                continue
            m = pat.match(line)
            if m:
                sym = m.group(1)
                if sym not in {"if", "for", "while", "switch", "return", "catch"} and sym not in seen:
                    seen.add(sym)
                    res.changed_symbols.append(sym)
    for h in cf.hunks:
        if h.header:
            m = re.search(r"\b([A-Za-z_][A-Za-z0-9_]{2,})\s*\(", h.header)
            if m and m.group(1) not in seen:
                seen.add(m.group(1))
                res.changed_symbols.append(m.group(1))
    for _fn, key in SETTING_CALL_RE.findall(cf.raw_diff):
        if key not in res.setting_keys:
            res.setting_keys.append(key)
    for tbl in SQL_TABLE_RE.findall(cf.raw_diff):
        if tbl not in res.sql_tables:
            res.sql_tables.append(tbl)
    for exc in EXCEPTION_NAME_RE.findall(cf.raw_diff):
        if exc not in res.exceptions:
            res.exceptions.append(exc)
    return res


def contained_path(root: Path, rel: str) -> Path | None:
    """Resolve rel under root; None when it is empty, absolute, or escapes root.

    Changed-file paths come from an untrusted diff, so every join with the
    snapshot tree goes through here before anything is read or copied.
    """
    if not rel or Path(rel).is_absolute() or re.match(r"^[A-Za-z]:|^[\\/]", rel):
        return None
    root_res = root.resolve()
    target = (root_res / rel).resolve()
    try:
        target.relative_to(root_res)
    except ValueError:
        return None
    return target


def extract_symbols(tree: Path, changed_file: ChangedFile) -> ExtractedSymbols:
    target = contained_path(tree, changed_file.path)
    if target is None or not target.is_file():
        res = ExtractedSymbols(path=changed_file.path)
        for h in changed_file.hunks:
            if h.header:
                m = re.search(r"\b(?:def|class|function|func|fn)\s+([A-Za-z_][A-Za-z0-9_]*)", h.header)
                if m and m.group(1) not in res.changed_symbols:
                    res.changed_symbols.append(m.group(1))
        return res
    text = target.read_text(encoding="utf-8", errors="replace")
    if Path(changed_file.path).suffix.lower() == ".py":
        return _extract_python_symbols(text, changed_file)
    return _extract_non_py_symbols(text, changed_file, target=target)


def _iter_repo_text_files(tree: Path) -> list[Path]:
    out: list[Path] = []
    for root, dirs, files in os.walk(tree):
        dirs[:] = sorted(d for d in dirs if d not in SKIP_DIRS and not d.startswith("."))
        for fname in sorted(files):
            p = Path(root) / fname
            if p.suffix.lower() in CODE_EXTS or p.suffix.lower() in DOC_EXTS or p.suffix.lower() in {".toml", ".yaml", ".yml", ".json", ".sql"}:
                out.append(p)
    return out


def _search_fixed(tree: Path, needle: str, max_hits: int = 30) -> list[tuple[str, int, str]]:
    """Return [(relpath, line_no, line_text)] for matches in tree (word-scoped for identifiers)."""
    rg_exe = find_cli("rg")
    is_ident = bool(re.fullmatch(r"[A-Za-z0-9_]+", needle))
    hits: list[tuple[str, int, str]] = []
    if rg_exe:
        cmd = [
            rg_exe,
            "--no-heading",
            "--line-number",
            "--fixed-strings",
            # .gitignore/.ignore must not hide tracked callers: the Python
            # fallback reads every file, and both backends must agree.
            "--no-ignore",
            *(["--word-regexp"] if is_ident else []),
            "--max-count",
            "8",
            "--glob",
            f"!{MATERIAL}/**",
            "--glob",
            "!.git/**",
            "--glob",
            "!node_modules/**",
            "--glob",
            "!.venv/**",
            "--glob",
            "!.venv_linux/**",
            "--",
            needle,
            ".",
        ]
        try:
            proc = subprocess.run(
                cmd,
                cwd=tree,
                capture_output=True,
                stdin=subprocess.DEVNULL,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=15,
            )
        except (OSError, subprocess.SubprocessError):
            proc = None  # rg missing or timed out: fall back to the Python scan below
        if proc is not None:
            for line in proc.stdout.splitlines():
                parts = line.split(":", 2)
                if len(parts) == 3 and parts[1].isdigit():
                    rel = strip_dot_slash(parts[0])
                    hits.append((rel, int(parts[1]), parts[2].strip()[:140]))
                    if len(hits) >= max_hits:
                        break
            return hits

    word_re = re.compile(r"\b" + re.escape(needle) + r"\b") if is_ident else None
    for p in _iter_repo_text_files(tree):
        try:
            text = p.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        if needle not in text:
            continue
        rel = p.relative_to(tree).as_posix()
        for i, ln in enumerate(text.splitlines(), start=1):
            if (word_re.search(ln) if word_re else needle in ln):
                hits.append((rel, i, ln.strip()[:140]))
                if len(hits) >= max_hits:
                    return hits
    return hits


def _is_test_relpath(rel: str) -> bool:
    return is_test_path(rel)


def _is_code_relpath(rel: str) -> bool:
    low = rel.lower()
    if low.endswith(".backup") or low.startswith(("docs/", "notes/", "plans/")):
        return False
    return Path(low).suffix in CODE_EXTS


def build_wiring_graph(
    tree: Path,
    changed_files: list[ChangedFile],
    max_symbols: int = 30,
    max_hits_per_symbol: int = 12,
) -> dict:
    """Find external callers, paired tests/docs, and writer/reader asymmetries."""
    changed_set = {cf.path for cf in changed_files}
    extracted = [extract_symbols(tree, cf) for cf in changed_files if not cf.is_doc]

    symbols_to_trace: list[tuple[str, str]] = []
    seen_sym: set[str] = set()
    sql_tables: set[str] = set()
    setting_keys: set[str] = set()
    for es in extracted:
        for s in es.changed_symbols:
            bare = s.split(".")[-1]
            if len(bare) >= 4 and not bare.startswith("__") and bare not in seen_sym:
                seen_sym.add(bare)
                symbols_to_trace.append((bare, es.path))
        sql_tables.update(es.sql_tables)
        setting_keys.update(es.setting_keys)

    callers: dict[str, list[dict]] = {}
    for sym, defined_in in symbols_to_trace[:max_symbols]:
        hits = _search_fixed(tree, sym, max_hits=max_hits_per_symbol + 20)
        ext_hits = [
            {"file": f, "line": ln, "snippet": snip}
            for f, ln, snip in hits
            if f != defined_in and not f.startswith(MATERIAL + "/") and _is_code_relpath(f)
        ][:max_hits_per_symbol]
        if ext_hits:
            callers[f"{sym} ({defined_in})"] = ext_hits

    asymmetries: list[dict] = []
    for key in sorted(setting_keys):
        hits = _search_fixed(tree, key, max_hits=40)
        prod_hits = [(f, ln, snip) for f, ln, snip in hits if _is_code_relpath(f) and not _is_test_relpath(f)]
        writers = [f"{f}:{ln}" for f, ln, snip in prod_hits if re.search(r"\bset_setting\b|=\s*", snip) and "get_setting" not in snip]
        readers = [f"{f}:{ln}" for f, ln, snip in prod_hits if re.search(r"\b(?:get_setting|getenv|environ\.get)\b", snip)]
        if writers and not readers:
            asymmetries.append({"kind": "setting_key", "name": key, "issue": "written in prod with 0 readers found", "writers": writers[:5], "readers": []})
        elif readers and not writers:
            asymmetries.append({"kind": "setting_key", "name": key, "issue": "read in prod with 0 writers found", "writers": [], "readers": readers[:5]})

    for tbl in sorted(sql_tables):
        hits = _search_fixed(tree, tbl, max_hits=50)
        prod_hits = [(f, ln, snip) for f, ln, snip in hits if _is_code_relpath(f) and not _is_test_relpath(f)]
        writers = [f"{f}:{ln}" for f, ln, snip in prod_hits if SQL_WRITE_TABLE_RE.search(snip)]
        readers = [f"{f}:{ln}" for f, ln, snip in prod_hits if SQL_READ_TABLE_RE.search(snip) or re.search(r"\bSELECT\b", snip, re.I)]
        if writers and not readers:
            asymmetries.append({"kind": "sql_table", "name": tbl, "issue": "written in prod with 0 readers found", "writers": writers[:5], "readers": []})
        elif readers and not writers:
            asymmetries.append({"kind": "sql_table", "name": tbl, "issue": "read in prod with 0 writers found", "writers": [], "readers": readers[:5]})

    # Paired test files
    all_files = [p.relative_to(tree).as_posix() for p in _iter_repo_text_files(tree)]
    test_files = [p for p in all_files if _is_test_relpath(p)]
    paired_tests: dict[str, list[str]] = {}
    for cf in changed_files:
        if cf.is_test or cf.is_doc:
            continue
        stem = Path(cf.path).stem.lower()
        matches = [t for t in test_files if stem in Path(t).stem.lower() and t not in changed_set]
        if matches:
            paired_tests[cf.path] = matches[:8]

    return {
        "extracted": [
            {
                "path": es.path,
                "changed_symbols": es.changed_symbols[:15],
                "sql_tables": es.sql_tables,
                "setting_keys": es.setting_keys,
                "exceptions": es.exceptions[:10],
            }
            for es in extracted
        ],
        "external_callers": callers,
        "asymmetries": asymmetries,
        "paired_tests": paired_tests,
    }


def _tool_failure(proc: subprocess.CompletedProcess) -> str:
    """One sanitized line saying why a scanner did not complete."""
    why = (proc.stderr or "").strip().splitlines()
    detail = why[-1][:200] if why else "no error text"
    return f"failed (exit {proc.returncode}: {detail})"


def run_static_sweep(
    tree: Path, changed_files: list[ChangedFile], enabled: bool = True, proposed: Path | None = None
) -> dict:
    """Run available fast read-only linters/scanners on changed files.

    The tree is an untrusted head snapshot: no scanner may load code or
    executable settings from it, file names are passed after "--", and a
    scanner that does not finish is reported as failed, never as clean.
    """
    report: dict = {"enabled": enabled, "tools": {}, "diagnostics": []}
    if not enabled:
        return report

    # Changed paths that resolve inside the snapshot, as clean relative paths,
    # each with the file holding its HEAD content. For an auto-loaded file
    # the snapshot holds the BASE copy; its proposed copy is under
    # `proposed` (changed-autoloaded/), and that is what must be scanned.
    tree_res = tree.resolve()
    inside: list[tuple[ChangedFile, str, Path]] = []
    for cf in changed_files:
        target = contained_path(tree, cf.path)
        if target is None:
            continue
        rel = target.relative_to(tree_res).as_posix()
        head_copy = contained_path(proposed, rel) if proposed is not None and proposed.is_dir() else None
        if head_copy is not None and head_copy.is_file():
            inside.append((cf, rel, head_copy))
        elif target.is_file():
            inside.append((cf, rel, target))
    # ruff and mypy read the tree in place, so only unswapped files go to them.
    py_files = [rel for _cf, rel, src in inside if rel.endswith(".py") and src.is_relative_to(tree_res)]

    ruff_exe = find_cli("ruff")
    if ruff_exe and py_files:
        try:
            proc = subprocess.run(
                # --isolated: the branch's ruff.toml/pyproject could otherwise
                # ignore the very rules this independent sweep reports.
                [ruff_exe, "check", "--isolated", "--no-cache", "--no-fix", "--output-format", "json", "--", *py_files],
                cwd=tree,
                capture_output=True,
                stdin=subprocess.DEVNULL,
                text=True,
                encoding="utf-8",
                errors="replace",
                timeout=30,
            )
            # ruff: 0 clean, 1 violations found, 2 config/usage error.
            if proc.returncode not in (0, 1) or not proc.stdout.strip().startswith("["):
                report["tools"]["ruff"] = _tool_failure(proc)
            else:
                diags = json.loads(proc.stdout)
                report["tools"]["ruff"] = f"{len(diags)} issue(s)"
                for d in diags[:30]:
                    loc = d.get("location") or {}
                    report["diagnostics"].append(
                        {
                            "tool": "ruff",
                            "code": d.get("code", ""),
                            "file": d.get("filename", ""),
                            "line": loc.get("row", 0),
                            "message": d.get("message", ""),
                        }
                    )
        except (OSError, subprocess.SubprocessError, ValueError) as exc:
            report["tools"]["ruff"] = f"skipped ({exc})"

    gitleaks_exe = find_cli("gitleaks")
    existing_changed = [(rel, src) for cf, rel, src in inside if cf.status != "D"]
    if gitleaks_exe and existing_changed:
        with tempfile.TemporaryDirectory(prefix="dr-gl-") as tmp:
            # Scan source and trusted settings live side by side, never mixed:
            # gitleaks reads <source>/.gitleaks.toml when no --config is given,
            # and a .gitleaksignore next to the files, so a branch could
            # otherwise switch off the rules that would catch its own secrets.
            sub = Path(tmp) / "src"
            trusted = Path(tmp) / "trusted"
            sub.mkdir()
            trusted.mkdir()
            trusted_cfg = trusted / "gitleaks.toml"
            trusted_cfg.write_text("[extend]\nuseDefault = true\n", encoding="utf-8")
            for rel, src in existing_changed:
                if rel.rsplit("/", 1)[-1].lower() in GITLEAKS_SETTINGS_FILES:
                    continue  # settings, not scan material; see above
                dst = sub / rel  # rel is normalized and contained, so dst stays in sub
                dst.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(src, dst)
            rpt = trusted / "report.json"
            try:
                proc = subprocess.run(
                    [
                        gitleaks_exe,
                        "detect",
                        "--no-git",
                        "--source",
                        str(sub),
                        "--config",
                        str(trusted_cfg),
                        "--gitleaks-ignore-path",
                        str(trusted),
                        "--report-format",
                        "json",
                        "--report-path",
                        str(rpt),
                        "--no-banner",
                        "--redact",
                    ],
                    cwd=trusted,
                    capture_output=True,
                    stdin=subprocess.DEVNULL,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=30,
                )
                findings = json.loads(rpt.read_text(encoding="utf-8")) if rpt.is_file() else None
                # gitleaks: 0 no leaks, 1 leaks found -- but fatal errors also
                # exit 1, so exit 1 only counts with findings in the report.
                if (
                    not isinstance(findings, list)
                    or proc.returncode not in (0, 1)
                    or (proc.returncode == 1 and not findings)
                ):
                    report["tools"]["gitleaks"] = _tool_failure(proc)
                else:
                    report["tools"]["gitleaks"] = f"{len(findings)} finding(s)"
                    for f in findings[:20]:
                        # Never include Secret / Match text in the report
                        report["diagnostics"].append(
                            {
                                "tool": "gitleaks",
                                "code": f.get("RuleID", "secret"),
                                "file": f.get("File", ""),
                                "line": f.get("StartLine", 0),
                                "message": f"Potential secret detected by rule {f.get('RuleID', 'unknown')} (value redacted)",
                            }
                        )
            except (OSError, subprocess.SubprocessError, ValueError) as exc:
                report["tools"]["gitleaks"] = f"skipped ({exc})"

    mypy_exe = find_cli("mypy")
    pyproject = tree / "pyproject.toml"
    has_mypy_cfg = (tree / "mypy.ini").is_file() or (
        pyproject.is_file() and "[tool.mypy]" in pyproject.read_text(encoding="utf-8", errors="replace")
    )
    if mypy_exe and py_files and has_mypy_cfg:
        # The repo's own mypy config is only the opt-in signal. It is never
        # loaded: its plugins and python_executable settings would run
        # head-controlled code on this machine. A trusted empty config does.
        with tempfile.TemporaryDirectory(prefix="dr-mypy-") as tmp:
            trusted_cfg = Path(tmp) / "mypy.ini"
            trusted_cfg.write_text("[mypy]\n", encoding="utf-8")
            try:
                proc = subprocess.run(
                    [
                        mypy_exe,
                        "--config-file",
                        str(trusted_cfg),
                        "--cache-dir",
                        str(Path(tmp) / "cache"),
                        "--no-color-output",
                        "--follow-imports=silent",
                        "--ignore-missing-imports",
                        "--",
                        *py_files[:20],
                    ],
                    cwd=tree,
                    capture_output=True,
                    stdin=subprocess.DEVNULL,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                    timeout=30,
                )
                # mypy: 0 clean, 1 type errors, 2 crash or usage error.
                if proc.returncode not in (0, 1):
                    report["tools"]["mypy"] = _tool_failure(proc)
                else:
                    lines = [ln for ln in proc.stdout.splitlines() if ": error:" in ln][:20]
                    report["tools"]["mypy"] = f"{len(lines)} error(s)"
                    for ln in lines:
                        parts = ln.split(":", 3)
                        if len(parts) >= 4:
                            report["diagnostics"].append(
                                {
                                    "tool": "mypy",
                                    "code": "type-error",
                                    "file": parts[0].strip(),
                                    "line": int(parts[1]) if parts[1].strip().isdigit() else 0,
                                    "message": parts[3].strip(),
                                }
                            )
            except (OSError, subprocess.SubprocessError) as exc:
                report["tools"]["mypy"] = f"skipped ({exc})"

    return report


def load_base_learnings(repo: Path, base_tip: str, changed_paths: list[str]) -> list[dict]:
    """Load path-scoped learnings from the BASE commit only (never head)."""
    if not git(repo, "ls-tree", "--name-only", base_tip, "--", LEARNINGS_PATH, check=False).strip():
        return []
    raw_text = git(repo, "show", f"{base_tip}:{LEARNINGS_PATH}", check=False)
    if not raw_text.strip():
        return []
    try:
        data = tomllib.loads(raw_text)
    except tomllib.TOMLDecodeError:
        return []
    entries = data.get("learnings")
    if not isinstance(entries, list):
        return []
    matched: list[dict] = []
    for item in entries:
        if not isinstance(item, dict):
            continue
        globs = item.get("paths") or ["*"]
        summary = str(item.get("summary", "")).strip()
        if not summary or not isinstance(globs, list):
            continue
        hit_files = [
            p
            for p in changed_paths
            if any(fnmatch.fnmatch(p, str(g)) or fnmatch.fnmatch(p.rsplit("/", 1)[-1], str(g)) for g in globs)
        ]
        if hit_files:
            matched.append(
                {
                    "id": str(item.get("id", f"L{len(matched) + 1}")),
                    "paths": [str(g) for g in globs],
                    "matched_files": hit_files,
                    "summary": summary,
                    "source": str(item.get("source", "")),
                }
            )
    return matched


def _cluster_key(path: str) -> str:
    parts = path.split("/")
    top = parts[0] if len(parts) > 1 else ""
    stem = Path(path).stem.lower()
    prefix = stem.split("_")[0] if "_" in stem else stem.split("-")[0]
    return f"{top}/{prefix}" if top else prefix


def build_shards(
    changed_files: list[ChangedFile],
    shards_dir: Path,
    profile: str,
    max_lines: int = 350,
    max_files: int = 5,
) -> list[Shard]:
    """Cluster source files into focused shard diffs for deep/security profiles."""
    source = [cf for cf in changed_files if not cf.is_test and not cf.is_doc]
    total_src_lines = sum(cf.added_lines + cf.removed_lines for cf in source)
    if profile not in ("deep", "security") or (total_src_lines <= 400 and len(source) <= 6):
        return []

    shards_dir.mkdir(parents=True, exist_ok=True)
    clusters: dict[str, list[ChangedFile]] = {}
    for cf in source:
        clusters.setdefault(_cluster_key(cf.path), []).append(cf)

    buckets: list[list[ChangedFile]] = []
    current: list[ChangedFile] = []
    cur_lines = 0

    for _key in sorted(clusters):
        group = clusters[_key]
        group_lines = sum(c.added_lines + c.removed_lines for c in group)
        if current and (len(current) + len(group) > max_files or cur_lines + group_lines > max_lines):
            buckets.append(current)
            current = []
            cur_lines = 0
        for cf in group:
            cf_lines = cf.added_lines + cf.removed_lines
            if current and (len(current) >= max_files or cur_lines + cf_lines > max_lines):
                buckets.append(current)
                current = []
                cur_lines = 0
            current.append(cf)
            cur_lines += cf_lines
    if current:
        buckets.append(current)

    if len(buckets) <= 1:
        return []

    shards: list[Shard] = []
    for idx, bucket in enumerate(buckets, start=1):
        sid = f"shard-{idx}"
        rel = f"context-pack/shards/{sid}.diff"
        diff_content = "".join(cf.raw_diff for cf in bucket)
        (shards_dir / f"{sid}.diff").write_text(diff_content, encoding="utf-8", errors="backslashreplace", newline="\n")
        shards.append(
            Shard(
                shard_id=sid,
                files=[cf.path for cf in bucket],
                changed_lines=sum(cf.added_lines + cf.removed_lines for cf in bucket),
                diff_relpath=rel,
            )
        )
    return shards


def generate_context_pack(
    repo: Path,
    tree: Path,
    change: dict,
    shared: Path,
    diff_filename: str = "change.diff",
    requested_profile: str = "auto",
    enable_static: bool = True,
) -> dict:
    """Build all Stage 1 context-pack artifacts under ``shared/context-pack``."""
    pack_dir = shared / "context-pack"
    pack_dir.mkdir(parents=True, exist_ok=True)
    diff_text = (shared / diff_filename).read_text(encoding="utf-8", errors="replace")
    changed_files = parse_unified_diff(diff_text)
    signals = detect_risk_signals(changed_files)
    profile = choose_profile(changed_files, requested_profile, signals)
    wiring = build_wiring_graph(tree, changed_files)
    static_report = run_static_sweep(
        tree, changed_files, enabled=enable_static, proposed=shared / "changed-autoloaded"
    )
    learnings = load_base_learnings(repo, change["base_tip"], [cf.path for cf in changed_files])
    shards = build_shards(changed_files, pack_dir / "shards", profile)

    # 1. overview.md
    ov_lines = [
        f"# Change Overview ({change['head_sha'][:12]})",
        "",
        f"- **Profile:** `{profile}` (requested: `{requested_profile}`)",
        f"- **Files changed:** {len(changed_files)} (+{signals['total_added']} / -{signals['total_removed']} lines)",
        f"- **Security signals:** {', '.join(signals['security_keywords']) or 'none'}",
        f"- **Concurrency signals:** {', '.join(signals['concurrency_keywords']) or 'none'}",
        "",
        "## Changed files",
        "| Status | Path | + / - | Kind |",
        "|---|---|---|---|",
    ]
    for cf in changed_files:
        kind = "doc" if cf.is_doc else "test" if cf.is_test else "source"
        ov_lines.append(f"| {cf.status} | `{cf.path}` | +{cf.added_lines}/-{cf.removed_lines} | {kind} |")
    if shards:
        ov_lines += ["", "## Shards"]
        for sh in shards:
            ov_lines.append(f"- `{sh.shard_id}` ({sh.changed_lines} lines, `{sh.diff_relpath}`): " + ", ".join(f"`{f}`" for f in sh.files))
    (pack_dir / "overview.md").write_text("\n".join(ov_lines) + "\n", encoding="utf-8", errors="backslashreplace", newline="\n")

    # 2. wiring-graph.md
    wg_lines = ["# Cross-File Wiring & Asymmetry Graph", ""]
    if wiring["asymmetries"]:
        wg_lines += ["## Reader / Writer Asymmetries (HIGH SIGNAL)", ""]
        for a in wiring["asymmetries"]:
            wg_lines.append(
                f"- **{a['kind']} `{a['name']}`**: {a['issue']} "
                f"(writers={a['writers'] or ['none']}, readers={a['readers'] or ['none']})"
            )
        wg_lines.append("")
    if wiring["external_callers"]:
        wg_lines += ["## External Callers & References Outside the Changed File", ""]
        for sym, hits in wiring["external_callers"].items():
            wg_lines.append(f"### `{sym}`")
            for h in hits:
                wg_lines.append(f"- `{h['file']}:{h['line']}` `{h['snippet']}`")
            wg_lines.append("")
    else:
        wg_lines += ["No external callers found for changed symbols.", ""]
    if wiring["paired_tests"]:
        wg_lines += ["## Paired Test Files", ""]
        for src, tests in wiring["paired_tests"].items():
            wg_lines.append(f"- `{src}` -> " + ", ".join(f"`{t}`" for t in tests))
    (pack_dir / "wiring-graph.md").write_text("\n".join(wg_lines) + "\n", encoding="utf-8", errors="backslashreplace", newline="\n")

    # 3. static-analysis.md
    st_lines = ["# Static Analysis Sweep", ""]
    if static_report["tools"]:
        for tool, summary in static_report["tools"].items():
            st_lines.append(f"- **{tool}:** {summary}")
    else:
        st_lines.append("No static tools ran (disabled or none applicable).")
    if static_report["diagnostics"]:
        st_lines += ["", "## Diagnostics"]
        for d in static_report["diagnostics"]:
            st_lines.append(f"- `[{d['tool']}:{d['code']}]` `{d['file']}:{d['line']}` — {d['message']}")
    (pack_dir / "static-analysis.md").write_text("\n".join(st_lines) + "\n", encoding="utf-8", errors="backslashreplace", newline="\n")

    # 4. learnings.md
    lr_lines = ["# Path-Scoped Repository Learnings", ""]
    if learnings:
        for lr in learnings:
            src = f" *(from {lr['source']})*" if lr["source"] else ""
            lr_lines.append(f"- **{lr['id']}** ({', '.join(lr['matched_files'])}){src}: {lr['summary']}")
    else:
        lr_lines.append("No base-branch learnings matched the changed files.")
    (pack_dir / "learnings.md").write_text("\n".join(lr_lines) + "\n", encoding="utf-8", errors="backslashreplace", newline="\n")

    meta = {
        "profile": profile,
        "requested_profile": requested_profile,
        "signals": signals,
        "changed_files": [{"path": cf.path, "status": cf.status, "added": cf.added_lines, "removed": cf.removed_lines, "is_test": cf.is_test, "is_doc": cf.is_doc} for cf in changed_files],
        "shards": [{"shard_id": sh.shard_id, "files": sh.files, "changed_lines": sh.changed_lines, "diff_relpath": sh.diff_relpath} for sh in shards],
        "learnings_count": len(learnings),
        "asymmetries_count": len(wiring["asymmetries"]),
        "static_diagnostics_count": len(static_report["diagnostics"]),
    }
    (pack_dir / "meta.json").write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    return meta
