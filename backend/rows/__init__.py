# =============================================================================
# Copyright (c) 2026 ZombieTech LLC. All rights reserved.
#
# SPDX-License-Identifier: PolyForm-Strict-1.0.0
# See LICENSE in the project root for the full terms.
#
# Licensing inquiries: license@zombietech.biz
# =============================================================================

# ai: claude-opus-5-5 | 2026-12-13
"""Typed rows: one frozen dataclass per table (or per narrowed query) that a
repository returns, in place of a dict keyed by column name.

A leaf package with no project imports, so anything -- the repositories, the
scoring helpers they themselves import, routes -- can name a row type without
an import cycle through backend/db/__init__.py."""
