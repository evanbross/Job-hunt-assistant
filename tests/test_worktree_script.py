# =============================================================================
# Copyright (c) 2026 ZombieTech LLC. All rights reserved.
#
# SPDX-License-Identifier: PolyForm-Strict-1.0.0
# See LICENSE in the project root for the full terms.
#
# Licensing inquiries: license@zombietech.biz
# =============================================================================

# ai: claude-opus-5-5 | 2026-12-11
"""scripts/worktree.py: real links on the real filesystem. The one property that
must never break is that unlinking a worktree leaves this checkout's packages."""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path
from types import ModuleType

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
SCRIPTS = REPO_ROOT / "scripts"


@pytest.fixture(scope="module")
def worktree() -> ModuleType:
    sys.path.insert(0, str(SCRIPTS))  # the script imports release, as it does when run
    try:
        spec = importlib.util.spec_from_file_location("worktree_script", SCRIPTS / "worktree.py")
        assert spec is not None and spec.loader is not None
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module
    finally:
        sys.path.remove(str(SCRIPTS))


def _source_and_worktree(tmp_path: Path, projects: tuple[str, ...]) -> tuple[Path, Path]:
    source, tree = tmp_path / "main", tmp_path / "wt"
    for project in projects:
        (source / project / "node_modules" / "pkg").mkdir(parents=True)
        (source / project / "node_modules" / "pkg" / "index.js").write_text("x")
        (tree / project).mkdir(parents=True)
    return source, tree


def test_links_every_node_project_and_unlinking_keeps_the_packages(worktree: ModuleType, tmp_path: Path) -> None:
    source, tree = _source_and_worktree(tmp_path, worktree.NODE_PROJECTS)

    worktree.link_node_modules(tree, source_root=source)
    for project in worktree.NODE_PROJECTS:
        assert worktree.is_link(tree / project / "node_modules")
        assert (tree / project / "node_modules" / "pkg" / "index.js").read_text() == "x"

    worktree.link_node_modules(tree, source_root=source)  # a second run is a no-op
    worktree.unlink_node_modules(tree)
    for project in worktree.NODE_PROJECTS:
        assert not (tree / project / "node_modules").exists()
        assert (source / project / "node_modules" / "pkg" / "index.js").read_text() == "x"


def test_leaves_a_worktrees_own_node_modules_alone(worktree: ModuleType, tmp_path: Path) -> None:
    source, tree = _source_and_worktree(tmp_path, worktree.NODE_PROJECTS)
    own = tree / worktree.NODE_PROJECTS[0] / "node_modules"
    own.mkdir()

    worktree.link_node_modules(tree, source_root=source)
    worktree.unlink_node_modules(tree)

    assert own.is_dir() and not worktree.is_link(own)


def test_remove_link_refuses_a_real_directory(worktree: ModuleType, tmp_path: Path) -> None:
    real = tmp_path / "node_modules"
    real.mkdir()
    with pytest.raises(worktree.WorktreeError):
        worktree.remove_link(real)
    assert real.is_dir()


def test_default_path_drops_the_branch_prefix(worktree: ModuleType) -> None:
    assert worktree.default_path("evan-date-only-format") == REPO_ROOT.parent / "JHA-wt-date-only-format"


def test_add_refuses_a_branch_without_the_prefix(worktree: ModuleType, tmp_path: Path) -> None:
    with pytest.raises(worktree.WorktreeError):
        worktree.add("some-fix", "HEAD", tmp_path / "wt")
    assert not (tmp_path / "wt").exists()
