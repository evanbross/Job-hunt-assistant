# =============================================================================
# Copyright (c) 2026 ZombieTech LLC. All rights reserved.
#
# SPDX-License-Identifier: PolyForm-Strict-1.0.0
# See LICENSE in the project root for the full terms.
#
# Licensing inquiries: license@zombietech.biz
# =============================================================================

# ai: claude-opus-5-5 | 2026-12-11
"""Create and remove development worktrees that can run the full pre-push gate.

    uv run python scripts/worktree.py add evan-some-fix [--base main] [--path ../JHA-wt-x]
    uv run python scripts/worktree.py link ../JHA-wt-x      # an existing worktree
    uv run python scripts/worktree.py remove ../JHA-wt-x

A fresh worktree has neither .env (git-ignored; the tests need its local test
database settings) nor node_modules, so scripts/check.py --all fails at the first
npm step. `add` copies .env and links each Node project's node_modules to this
checkout's (a directory junction on Windows, a symlink elsewhere), so the gate
tests the same installed packages a push from here would. A branch that changes
package-lock.json needs its own `npm ci` instead: remove the link first.

Always remove a worktree with `remove`, not by deleting its folder: it unlinks the
node_modules links before `git worktree remove`, so nothing can follow a link and
delete this checkout's packages. scripts/release.py keeps its own clean `npm ci`;
a release must not depend on whatever is installed here.
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

from release import NODE_PROJECTS

REPO_ROOT = Path(__file__).resolve().parent.parent
_BRANCH_PREFIX = "evan-"


class WorktreeError(RuntimeError):
    """A worktree step refused or failed; the message says which and why."""


def _git(*args: str) -> None:
    result = subprocess.run(["git", *args], cwd=REPO_ROOT, check=False)
    if result.returncode != 0:
        raise WorktreeError(f"`git {' '.join(args)}` failed (exit {result.returncode})")


def default_path(branch: str) -> Path:
    """../JHA-wt-<branch without the evan- prefix>, beside this checkout."""
    name = branch.removeprefix(_BRANCH_PREFIX).replace("/", "-")
    return REPO_ROOT.parent / f"JHA-wt-{name}"


def is_link(path: Path) -> bool:
    return path.is_symlink() or path.is_junction()


def make_link(link: Path, target: Path) -> None:
    """A directory junction on Windows (no admin or developer mode needed),
    a symlink elsewhere."""
    if os.name == "nt":
        result = subprocess.run(
            ["cmd", "/c", "mklink", "/J", str(link), str(target)], capture_output=True, text=True, check=False
        )
        if result.returncode != 0:
            raise WorktreeError(f"mklink /J {link} failed: {result.stderr.strip() or result.stdout.strip()}")
    else:
        link.symlink_to(target, target_is_directory=True)


def remove_link(link: Path) -> None:
    """Removes only the link itself, never what it points to."""
    if not is_link(link):
        raise WorktreeError(f"{link} is not a link; refusing to delete it")
    if os.name == "nt":
        os.rmdir(link)  # removes a junction or directory symlink, not its target's contents
    else:
        link.unlink()


def link_node_modules(worktree: Path, source_root: Path = REPO_ROOT) -> None:
    for project in NODE_PROJECTS:
        target = source_root / project / "node_modules"
        link = worktree / project / "node_modules"
        if not target.is_dir():
            print(f"skip {project}: {target} is not installed")
            continue
        if is_link(link):
            print(f"ok   {project}: already linked")
            continue
        if link.exists():
            print(f"skip {project}: the worktree has its own node_modules")
            continue
        make_link(link, target)
        print(f"link {project}/node_modules -> {target}")


def unlink_node_modules(worktree: Path) -> None:
    for project in NODE_PROJECTS:
        link = worktree / project / "node_modules"
        if is_link(link):
            remove_link(link)
            print(f"unlinked {project}/node_modules")


def add(branch: str, base: str, path: Path) -> None:
    if not branch.startswith(_BRANCH_PREFIX):
        raise WorktreeError(f"branch names start with {_BRANCH_PREFIX!r} (COMMON_CODING_STANDARDS.md Git Workflow)")
    _git("worktree", "add", "-b", branch, str(path), base)
    env_file = REPO_ROOT / ".env"
    if env_file.exists():
        shutil.copy2(env_file, path / ".env")
        print("copied .env")
    link_node_modules(path)
    print(f"\nReady: {path}\nRun uv there with VIRTUAL_ENV= cleared, so it uses the worktree's own .venv.")


def remove(path: Path) -> None:
    unlink_node_modules(path)
    _git("worktree", "remove", str(path))  # no --force: refuses if anything is uncommitted


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    commands = parser.add_subparsers(dest="command", required=True)
    add_cmd = commands.add_parser("add", help="new branch in a new worktree, ready for the gate")
    add_cmd.add_argument("branch")
    add_cmd.add_argument("--base", default="HEAD", help="commit to branch from (default: HEAD)")
    add_cmd.add_argument("--path", type=Path, help="default: ../JHA-wt-<branch>")
    link_cmd = commands.add_parser("link", help="link node_modules into an existing worktree")
    link_cmd.add_argument("path", type=Path)
    remove_cmd = commands.add_parser("remove", help="unlink node_modules, then remove the worktree")
    remove_cmd.add_argument("path", type=Path)
    args = parser.parse_args(argv)
    try:
        if args.command == "add":
            add(args.branch, args.base, (args.path or default_path(args.branch)).resolve())
        elif args.command == "link":
            link_node_modules(args.path.resolve())
        else:
            remove(args.path.resolve())
    except WorktreeError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
