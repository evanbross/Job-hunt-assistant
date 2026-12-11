# =============================================================================
# Copyright (c) 2026 ZombieTech LLC. All rights reserved.
#
# SPDX-License-Identifier: PolyForm-Strict-1.0.0
# See LICENSE in the project root for the full terms.
#
# Licensing inquiries: license@zombietech.biz
# =============================================================================

# ai: claude-opus-5-5 | 2026-12-10
"""One-off codemod: rename the jobs.status column to jobs.job_queue_status.

"status" is also the name of the stage, task, suggestion and HTTP statuses, so
a text replace can't do this. The script reads Python with `ast` and sorts every
"status" reference into JOB (rename it), OTHER (leave it) or REVIEW (decide):

    uv run python scripts/rename_job_queue_status.py scan
        Writes tmp/rename_job_queue_status.tsv, one row per reference, and prints
        a summary. Change REVIEW to JOB or OTHER in the decision column (any row
        may be overridden).
    uv run python scripts/rename_job_queue_status.py apply
        Scans again, takes each row's decision from the TSV and rewrites the JOB
        rows. Refuses to run if the code changed since the scan (positions would
        be stale) or a REVIEW row is left.

What it covers, in Python under backend/, routes/, web/, scripts/, tests/ and
app.py:
  key     x["status"], x.get("status"), x.pop("status"), by what x is named
  dict    {"status": ...}, by its other keys, its value and where it goes
  sql     status inside a SQL string, by the tables and aliases in that string
  literal a bare "status" string (column lists)
  kwarg   status=... in a call (the callee's parameter may need renaming too)
  attr    job.status attribute access (reported only, never rewritten)

A name is judged by where it came from in its function when it was assigned
there (row = repos["jobs"].get_by_id(...), for job in jobs: ..., jobs =
PostgresJobRepository(conn)), and by its spelling otherwise.

Not covered, done by hand: the RENAME COLUMN migration itself and the frontend
(rename the Job interface's field with PyCharm, then let tsc list the rest). The
browser extension and userscripts never read jobs.status (no queue status value
appears in their code), so they aren't scanned.
"""

from __future__ import annotations

import argparse
import ast
import csv
import re
import sys
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TSV = ROOT / "tmp" / "rename_job_queue_status.tsv"
NEW = "job_queue_status"

PY_ROOTS = ("backend", "routes", "web", "scripts", "tests", "app.py")
SKIP_DIRS = {"__pycache__", "node_modules", ".venv", "dist", "build", "coverage", "htmlcov"}
SELF = Path(__file__).resolve()

QUEUE_KEYS = {"pending_review", "triage", "possible_duplicate", "applied", "skipped"}
STAGE_ROW_KEYS = {"job_id", "date"}  # a dict with these is an application_stages row
# Files whose bare "status" literals and table-less SQL fragments are jobs'.
JOB_FILES = {"backend/db/job_columns.py", "backend/db/repositories/jobs.py"}

JOB, OTHER, REVIEW = "JOB", "OTHER", "REVIEW"

_OTHER_NAME = re.compile(
    r"stage|suggestion|lead|contact|outreach|task|run|verdict|progress|state|result|resp|"
    r"body|payload|args|capture|email|session|health|backup|invite|interaction|history|scan",
    re.IGNORECASE,
)
_SQLISH = re.compile(
    r"\b(SELECT|UPDATE|INSERT|DELETE|WHERE|FROM|JOIN|SET|ALTER|CREATE|INDEX|RETURNING)\b"
    r"|\w\.status\b|\bstatus\s*(=|<>|!=|IN\b|IS\b|NOT\b|ASC\b|DESC\b)"
    r"|[,(]\s*status\s*[,)]"  # a column list, e.g. concat_ws(..., status, ...)
)
_TABLE = re.compile(
    r"\b(?:FROM|JOIN|UPDATE|INTO|ON|TABLE(?:\s+IF\s+(?:NOT\s+)?EXISTS)?)\s+"
    r"([a-z_][a-z0-9_]*)\b(?![.(])(?:\s+(?:AS\s+)?([a-z][a-z0-9_]*)\b(?!\.))?"
)
_NOT_ALIAS = {"where", "set", "on", "using", "join", "left", "right", "inner", "outer", "order", "group",
              "limit", "values", "returning", "and", "or", "for", "select", "as", "do", "cross", "full"}
_WORD = re.compile(r"\bstatus\b")


@dataclass
class Hit:
    file: str
    line: int
    col: int
    kind: str
    decision: str
    reason: str
    snippet: str
    start: int  # byte offsets of the word "status" to replace (start == end: never rewritten)
    end: int

    @property
    def key(self) -> tuple[str, int, int, str]:
        return (self.file, self.line, self.col, self.kind)


def classify_name(name: str) -> tuple[str, str]:
    if _OTHER_NAME.search(name):
        return OTHER, f"named {name!r}"
    if "job" in name.lower():
        return JOB, f"named {name!r}"
    return REVIEW, f"named {name!r}: can't tell"


def expr_name(node: ast.AST) -> str:
    """The identifier that best names *node*: x, self.x -> x, x[0] -> x, f(...) -> f,
    and x["jobs"][0] -> jobs (a string key names what it holds)."""
    while True:
        if isinstance(node, ast.Name):
            return node.id
        if isinstance(node, ast.Attribute):
            return node.attr
        if isinstance(node, ast.Subscript):
            if isinstance(node.slice, ast.Constant) and isinstance(node.slice.value, str):
                return node.slice.value
            node = node.value
        elif isinstance(node, ast.Call):
            node = node.func
        else:
            return type(node).__name__


_REPO_NAMES = {"jobs", "jobs_repo", "job_repo", "job_repository", "jobs_repository"}
_REPO_CLASS = "PostgresJobRepository"
REPO = "REPO"  # a scope-map value: the name holds a jobs repository


def is_jobs_repo(node: ast.AST, rel: str, scope: dict[str, str]) -> bool:
    """repos["jobs"], PostgresJobRepository(conn), a name assigned one of those,
    jobs_repo / self._jobs, or self inside the jobs repository."""
    if isinstance(node, ast.Subscript) and isinstance(node.slice, ast.Constant):
        return node.slice.value == "jobs"
    if isinstance(node, ast.Call):
        return expr_name(node.func) == _REPO_CLASS
    name = expr_name(node)
    if isinstance(node, ast.Name) and name in scope:
        return scope[name] == REPO
    if name == "self":
        return rel in JOB_FILES
    return name.lstrip("_") in _REPO_NAMES


def is_jobs_repo_call(call: ast.AST, rel: str, scope: dict[str, str]) -> bool:
    return (
        isinstance(call, ast.Call)
        and isinstance(call.func, ast.Attribute)
        and is_jobs_repo(call.func.value, rel, scope)
    )


class PyFile:
    def __init__(self, path: Path) -> None:
        self.path = path
        self.rel = path.relative_to(ROOT).as_posix()
        self.data = path.read_bytes()
        self.text = self.data.decode("utf-8")
        self.tree = ast.parse(self.data, filename=str(path))
        self.line_starts = [0]
        for i, byte in enumerate(self.data):
            if byte == 0x0A:
                self.line_starts.append(i + 1)
        self.parents: dict[ast.AST, ast.AST] = {}
        for parent in ast.walk(self.tree):
            for child in ast.iter_child_nodes(parent):
                self.parents[child] = parent
        self.scopes: dict[ast.AST, dict[str, str]] = {}
        self.functions: dict[str, ast.AST] = {}
        for node in ast.walk(self.tree):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                self.functions.setdefault(node.name, node)
        self.docstrings = {
            id(node.body[0].value)
            for node in ast.walk(self.tree)
            if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))
            and node.body and isinstance(node.body[0], ast.Expr) and isinstance(node.body[0].value, ast.Constant)
        }

    def scope_of(self, node: ast.AST) -> dict[str, str]:
        """Names assigned in *node*'s enclosing function (or the module), each mapped
        to REPO, JOB or OTHER by what was assigned to it; REVIEW when it varies."""
        owner = self.parents.get(node)
        while owner is not None and not isinstance(owner, (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda)):
            owner = self.parents.get(owner)
        owner = owner or self.tree
        if owner not in self.scopes:
            scope: dict[str, str] = {}
            self.scopes[owner] = scope
            if isinstance(owner, (ast.FunctionDef, ast.AsyncFunctionDef)):
                arguments = owner.args
                for arg in arguments.args + arguments.kwonlyargs + arguments.posonlyargs:
                    if arg.annotation is not None and _REPO_CLASS in ast.unparse(arg.annotation):
                        scope[arg.arg] = REPO
            pairs: list[tuple[ast.AST, ast.AST, bool]] = []  # (target, value, iterated)
            for child in ast.walk(owner):
                if isinstance(child, ast.Assign):
                    pairs.extend((target, child.value, False) for target in child.targets)
                elif isinstance(child, (ast.AnnAssign, ast.NamedExpr)) and child.value is not None:
                    pairs.append((child.target, child.value, False))
                elif isinstance(child, (ast.For, ast.AsyncFor, ast.comprehension)):
                    pairs.append((child.target, child.iter, True))
            for _ in range(3):  # a few rounds, so a name assigned from another name settles
                for target, value, _iterated in pairs:
                    if not isinstance(target, ast.Name):
                        continue
                    origin = self.origin(value, scope)
                    if origin is None:
                        continue
                    previous = scope.get(target.id)
                    scope[target.id] = origin if previous in (None, origin) else REVIEW
        return self.scopes[owner]

    def origin(self, value: ast.AST, scope: dict[str, str]) -> str | None:
        """REPO, JOB or OTHER for what *value* evaluates to (or an element of it)."""
        if isinstance(value, ast.Call):
            if expr_name(value.func) == _REPO_CLASS:
                return REPO
            if is_jobs_repo_call(value, self.rel, scope):
                return JOB
            name = expr_name(value.func)
            if name in {"dict", "list", "next", "iter", "sorted", "reversed", "enumerate"} and value.args:
                return self.origin(value.args[0], scope)
            decision, _ = classify_name(name)
            return None if decision == REVIEW else decision
        if isinstance(value, ast.Subscript):
            if is_jobs_repo(value, self.rel, scope):
                return REPO
            if isinstance(value.slice, ast.Constant) and isinstance(value.slice.value, str):
                # job["stages"] is a job's stages, not a job: judge it by its key.
                decision, _ = classify_name(value.slice.value)
                return None if decision == REVIEW else decision
            return self.origin(value.value, scope)  # rows[0], by_id[job_id]
        if isinstance(value, ast.Attribute):
            decision, _ = classify_name(value.attr)
            if decision != REVIEW:
                return decision
            return self.origin(value.value, scope)
        if isinstance(value, ast.Name):
            if classify_name(value.id)[0] == OTHER:
                return OTHER
            if value.id in scope:
                found = scope[value.id]
                return None if found == REVIEW else found
            decision, _ = classify_name(value.id)
            return None if decision == REVIEW else decision
        if isinstance(value, (ast.List, ast.Tuple, ast.ListComp, ast.GeneratorExp)):
            elements = value.elts if isinstance(value, (ast.List, ast.Tuple)) else [value.elt]
            origins = {self.origin(e, scope) for e in elements} - {None}
            return origins.pop() if len(origins) == 1 else None
        if isinstance(value, ast.Dict):
            keys = {k.value for k in value.keys if isinstance(k, ast.Constant)}
            return OTHER if keys & STAGE_ROW_KEYS else None
        return None

    def judge(self, receiver: ast.AST) -> tuple[str, str]:
        """JOB / OTHER / REVIEW for an expression whose ["status"] is read or written."""
        scope = self.scope_of(receiver)
        if is_jobs_repo_call(receiver, self.rel, scope):
            return JOB, "result of a jobs repository call"
        named = classify_name(expr_name(receiver))
        if named[0] == OTHER:
            return named  # a name that says stage/task/... wins over where it came from
        origin = self.origin(receiver, scope)
        if origin in (JOB, OTHER):
            return origin, f"{expr_name(receiver)!r} comes from {'a job' if origin == JOB else 'something else'}"
        return classify_name(expr_name(receiver))

    def offset(self, lineno: int, col: int) -> int:
        return self.line_starts[lineno - 1] + col

    def hit(self, kind: str, decision: str, reason: str, start: int, end: int) -> Hit:
        line = next(i for i in range(len(self.line_starts), 0, -1) if self.line_starts[i - 1] <= start)
        line_start = self.line_starts[line - 1]
        col = len(self.data[line_start:start].decode("utf-8"))
        line_end = self.data.find(b"\n", line_start)
        snippet = self.data[line_start : line_end if line_end >= 0 else None].decode("utf-8").strip()
        return Hit(self.rel, line, col + 1, kind, decision, reason, snippet[:160], start, end)

    def word_in(self, node: ast.AST) -> tuple[int, int]:
        """Byte span of the word status inside the string literal *node*."""
        start = self.offset(node.lineno, node.col_offset)
        segment = self.data[start : self.offset(node.end_lineno, node.end_col_offset)]
        index = segment.find(b"status")
        return start + index, start + index + len(b"status")

    def scan(self) -> list[Hit]:
        hits: list[Hit] = []
        seen_strings: set[int] = set()
        for node in ast.walk(self.tree):
            if isinstance(node, ast.JoinedStr):
                seen_strings.update(id(v) for v in node.values)
                hits.extend(self.sql_hits(node))
            elif isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in seen_strings:
                if id(node) in self.docstrings:
                    continue
                if node.value == "status":
                    hits.append(self.literal_hit(node))
                elif _WORD.search(node.value):
                    hits.extend(self.sql_hits(node))
            elif isinstance(node, ast.keyword) and node.arg == "status":
                call = self.parents[node]
                decision, reason = self.classify_kwarg(call)
                start = self.offset(node.lineno, node.col_offset)
                hits.append(self.hit("kwarg", decision, f"keyword to {expr_name(call.func)}(): {reason}", start, start + 6))
            elif isinstance(node, ast.Attribute) and node.attr == "status":
                decision, _ = classify_name(expr_name(node.value))
                if decision == JOB:
                    start = self.offset(node.end_lineno, node.end_col_offset) - 6
                    hits.append(self.hit("attr", REVIEW, "attribute on a job-named object: fix by hand", start, start))
        return hits

    def classify_kwarg(self, call: ast.Call) -> tuple[str, str]:
        """A status= keyword becomes a dict key only through **kwargs. A callee
        defined in this file with its own status parameter keeps it (its
        {"status": status} dict is found separately); one that takes **kwargs
        and writes jobs needs the keyword renamed."""
        name = expr_name(call.func)
        callee = self.functions.get(name)
        if callee is None:
            decision, reason = classify_name(name)
            return (OTHER, reason) if decision == OTHER else (REVIEW, "callee defined elsewhere")
        params = {a.arg for a in callee.args.args + callee.args.kwonlyargs + callee.args.posonlyargs}
        if "status" in params:
            return OTHER, "callee has its own status parameter (kept)"
        if callee.args.kwarg is None:
            return REVIEW, "callee takes no status parameter"
        writes_jobs = any(
            is_jobs_repo_call(n, self.rel, self.scope_of(n)) or "job" in expr_name(n.func).lower()
            for n in ast.walk(callee)
            if isinstance(n, ast.Call)
        )
        if writes_jobs:
            return JOB, "callee forwards **kwargs into a job"
        return REVIEW, "callee takes **kwargs, unclear where they go"

    def literal_hit(self, node: ast.Constant) -> Hit:
        start, end = self.word_in(node)
        parent = self.parents.get(node)
        if isinstance(parent, ast.Subscript) and parent.slice is node:
            decision, reason = self.judge(parent.value)
            return self.hit("key", decision, reason, start, end)
        if (
            isinstance(parent, ast.Call)
            and isinstance(parent.func, ast.Attribute)
            and parent.func.attr in {"get", "pop", "setdefault"}
            and parent.args and parent.args[0] is node
        ):
            decision, reason = self.judge(parent.func.value)
            return self.hit("key", decision, reason, start, end)
        if isinstance(parent, ast.Dict) and node in parent.keys:
            decision, reason = self.classify_dict(parent, parent.values[parent.keys.index(node)])
            return self.hit("dict", decision, reason, start, end)
        if self.rel in JOB_FILES:
            return self.hit("literal", JOB, "bare literal in a jobs file", start, end)
        return self.hit("literal", REVIEW, f"bare literal in a {type(parent).__name__}", start, end)

    def classify_dict(self, node: ast.Dict, value: ast.AST) -> tuple[str, str]:
        keys = {k.value for k in node.keys if isinstance(k, ast.Constant) and isinstance(k.value, str)}
        if keys & STAGE_ROW_KEYS:
            return OTHER, "dict with job_id/date: a stage row"
        if isinstance(value, ast.Constant) and value.value not in QUEUE_KEYS:
            return OTHER, f"value {value.value!r} is not a queue status"
        parent = self.parents.get(node)
        while isinstance(parent, (ast.keyword, ast.List, ast.Tuple, ast.Starred)):
            parent = self.parents.get(parent)
        scope = self.scope_of(node)
        if is_jobs_repo_call(parent, self.rel, scope):
            return JOB, "dict passed to a jobs repository method"
        if isinstance(parent, ast.Call):
            func = parent.func
            if isinstance(func, ast.Attribute) and func.attr in {"append", "update", "extend"}:
                decision, reason = self.judge(func.value)
                return decision, f"dict added to {reason}"
            decision, reason = classify_name(expr_name(func))
            if decision == JOB:
                return JOB, f"dict passed to {expr_name(func)}()"
            return REVIEW, f"dict passed to {expr_name(func)}()"
        if isinstance(parent, (ast.Assign, ast.AnnAssign)):
            target = parent.targets[0] if isinstance(parent, ast.Assign) else parent.target
            decision, reason = self.judge(target)
            return decision, f"dict assigned to {reason}"
        return REVIEW, f"dict in a {type(parent).__name__}"

    def sql_hits(self, node: ast.AST) -> list[Hit]:
        start = self.offset(node.lineno, node.col_offset)
        raw = self.data[start : self.offset(node.end_lineno, node.end_col_offset)].decode("utf-8")
        if not _SQLISH.search(raw):
            return []  # prose: a log message or prompt sentence
        tables: set[str] = set()
        aliases: dict[str, str] = {}
        for match in _TABLE.finditer(raw):
            table, alias = match.group(1), match.group(2)
            if table in _NOT_ALIAS:
                continue
            tables.add(table)
            aliases[table] = table
            if alias and alias not in _NOT_ALIAS:
                aliases[alias] = table
        hits = []
        for match in _WORD.finditer(raw):
            begin = start + len(raw[: match.start()].encode("utf-8"))
            before = raw[: match.start()]
            alias_match = re.search(r"([A-Za-z_][A-Za-z0-9_]*)\.$", before)
            if before.endswith("%("):
                decision, reason = REVIEW, "named query parameter: its dict key must match"
            elif alias_match:
                alias = alias_match.group(1)
                table = aliases.get(alias, "jobs" if alias == "jobs" else None)
                if table == "jobs":
                    decision, reason = JOB, f"{alias}.status, {alias} is jobs"
                elif table:
                    decision, reason = OTHER, f"{alias}.status, {alias} is {table}"
                else:
                    decision, reason = classify_name(alias)
                    reason = f"{alias}.status, alias not defined here: {reason}"
            elif tables == {"jobs"}:
                decision, reason = JOB, "bare status, the only table is jobs"
            elif tables and "jobs" not in tables:
                decision, reason = OTHER, f"bare status, tables {sorted(tables)}"
            elif tables:
                decision, reason = REVIEW, f"bare status, tables {sorted(tables)}"
            elif self.rel in JOB_FILES:
                decision, reason = JOB, "SQL fragment in a jobs file"
            else:
                decision, reason = REVIEW, "SQL fragment with no table"
            hits.append(self.hit("sql", decision, reason, begin, begin + 6))
        return hits


def files(roots: tuple[str, ...], suffix: str) -> list[Path]:
    found = []
    for root in roots:
        path = ROOT / root
        candidates = [path] if path.is_file() else path.rglob(f"*{suffix}")
        for candidate in candidates:
            if candidate.suffix == suffix and candidate.resolve() != SELF and not SKIP_DIRS & set(candidate.parts):
                found.append(candidate)
    return sorted(found)


_TOUCHES_JOBS = re.compile(
    r'repos\["jobs"\]|' + _REPO_CLASS + r"|\b(?:FROM|JOIN|UPDATE|INTO)\s+jobs\b|\bjobs?_repo\b"
)


def scan_all() -> list[Hit]:
    hits: list[Hit] = []
    for path in files(PY_ROOTS, ".py"):
        file = PyFile(path)
        file_hits = file.scan()
        # A file that never reaches the jobs table can't hold a jobs.status reference.
        if not _TOUCHES_JOBS.search(file.text) and not any(h.decision == JOB for h in file_hits):
            for h in file_hits:
                if h.decision == REVIEW and h.kind != "attr":
                    h.decision, h.reason = OTHER, f"file never touches jobs ({h.reason})"
        hits.extend(file_hits)
    return sorted(hits, key=lambda h: (h.file, h.start, h.kind))


def summarize(hits: list[Hit]) -> None:
    by = Counter((h.decision, h.kind) for h in hits)
    for (decision, kind), count in sorted(by.items()):
        print(f"  {decision:<6} {kind:<8} {count}")
    review = Counter(h.file for h in hits if h.decision == REVIEW)
    if review:
        print("REVIEW rows by file:")
        for file, count in review.most_common():
            print(f"  {count:>4}  {file}")


def write_tsv(hits: list[Hit]) -> None:
    TSV.parent.mkdir(exist_ok=True)
    with TSV.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle, delimiter="\t")
        writer.writerow(["decision", "kind", "file", "line", "col", "reason", "snippet"])
        for h in hits:
            writer.writerow([h.decision, h.kind, h.file, h.line, h.col, h.reason, h.snippet])


def read_decisions() -> dict[tuple[str, int, int, str], str]:
    if not TSV.exists():
        sys.exit(f"{TSV} not found: run scan first")
    with TSV.open(newline="", encoding="utf-8") as handle:
        return {
            (row["file"], int(row["line"]), int(row["col"]), row["kind"]): row["decision"].strip().upper()
            for row in csv.DictReader(handle, delimiter="\t")
        }


def apply(hits: list[Hit]) -> None:
    decisions = read_decisions()
    stale = [h for h in hits if h.key not in decisions]
    if stale or len(decisions) != len(hits):
        sys.exit(f"The code changed since the scan ({len(stale)} reference(s) not in the TSV): scan again.")
    for h in hits:
        h.decision = decisions[h.key]
    undecided = [h for h in hits if h.decision not in {JOB, OTHER}]
    if undecided:
        sys.exit(f"{len(undecided)} row(s) still REVIEW (or misspelled); first: {undecided[0].key}")
    by_file: dict[str, list[Hit]] = {}
    for h in hits:
        if h.decision == JOB:
            if h.start == h.end:
                sys.exit(f"{h.key} can't be rewritten by the script (kind {h.kind}): fix it by hand, mark it OTHER")
            by_file.setdefault(h.file, []).append(h)
    for file, file_hits in by_file.items():
        path = ROOT / file
        data = bytearray(path.read_bytes())
        for h in sorted(file_hits, key=lambda x: x.start, reverse=True):
            assert data[h.start : h.end] == b"status", h.key
            data[h.start : h.end] = NEW.encode()
        path.write_bytes(bytes(data))
        print(f"  {len(file_hits):>4}  {file}")
    print(f"Rewrote {sum(len(v) for v in by_file.values())} reference(s) in {len(by_file)} file(s).")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("command", choices=["scan", "apply"])
    command = parser.parse_args().command
    hits = scan_all()
    if command == "scan":
        write_tsv(hits)
        summarize(hits)
        print(f"Wrote {len(hits)} row(s) to {TSV.relative_to(ROOT)}")
    else:
        apply(hits)


if __name__ == "__main__":
    main()
