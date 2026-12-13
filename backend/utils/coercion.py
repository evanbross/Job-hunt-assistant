# =============================================================================
# Copyright (c) 2026 ZombieTech LLC. All rights reserved.
#
# SPDX-License-Identifier: PolyForm-Strict-1.0.0
# See LICENSE in the project root for the full terms.
#
# Licensing inquiries: license@zombietech.biz
# =============================================================================

# ai: claude-opus-5-5 | 2026-12-12
"""Coercing values of unknown type: request bodies, AI output, stored settings.

A leaf module (no project imports) so config.py can use it too.
"""

from __future__ import annotations


def int_from_untyped(value: object) -> int:
    """int(value) for a value whose type isn't known. Raises ValueError, never
    TypeError, when it is not an int, a float or a numeric string, so callers
    catch one exception and apply their own fallback."""
    if isinstance(value, (int, float, str, bytes, bytearray)):
        return int(value)
    raise ValueError(f"expected a number, got {type(value).__name__}")
