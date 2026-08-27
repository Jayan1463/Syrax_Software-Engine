from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class SymbolKind(str, Enum):
    FUNCTION = "function"
    CLASS = "class"
    METHOD = "method"
    MODULE = "module"


@dataclass(frozen=True)
class Symbol:
    """
    A statically discovered program symbol.

    A symbol is uniquely identified within a project by its
    module and qualified name.
    """

    module: str
    qualified_name: str
    name: str
    kind: SymbolKind
    file: str
    line: int
    column: int

    @property
    def identifier(self) -> str:
        return f"{self.module}:{self.qualified_name}"


@dataclass(frozen=True)
class SymbolReference:
    """
    A reference to a symbol found at a call site.
    """

    name: str
    file: str
    line: int
    column: int


@dataclass(frozen=True)
class ResolvedCall:
    """
    A resolved CALLS relationship.
    """

    caller: Symbol
    callee: Symbol
    source_file: str
    source_line: int
    source_column: int
    confidence: float
    resolution: str