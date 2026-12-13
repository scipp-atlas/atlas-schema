"""
Typing helpers.
"""

from __future__ import annotations

from typing import Annotated, Literal, Self, TypeAlias

import awkward

Behavior: TypeAlias = dict[str | tuple[Literal["*"]], type[awkward.Record]]

__all__ = ("Annotated", "Behavior", "Self")
