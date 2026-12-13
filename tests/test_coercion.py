# =============================================================================
# Copyright (c) 2026 ZombieTech LLC. All rights reserved.
#
# SPDX-License-Identifier: PolyForm-Strict-1.0.0
# See LICENSE in the project root for the full terms.
#
# Licensing inquiries: license@zombietech.biz
# =============================================================================

# ai: claude-opus-5-5 | 2026-12-12
"""int_from_untyped: int() for a value of unknown type, raising only ValueError."""

from __future__ import annotations

import pytest

from backend.utils.coercion import int_from_untyped


@pytest.mark.parametrize(("value", "expected"), [(7, 7), ("42", 42), (" 3 ", 3), (9.9, 9), (True, 1), (b"5", 5)])
def test_numbers_and_numeric_strings_become_ints(value: object, expected: int) -> None:
    assert int_from_untyped(value) == expected


@pytest.mark.parametrize("value", [None, [1], {"a": 1}, object(), "", "seven", "1.5"])
def test_anything_else_raises_value_error_not_type_error(value: object) -> None:
    with pytest.raises(ValueError):
        int_from_untyped(value)
