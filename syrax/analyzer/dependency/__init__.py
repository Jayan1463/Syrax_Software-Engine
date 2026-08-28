"""Dependency analysis."""

from syrax.analyzer.dependency.extractor import (
    Dependency,
    DependencyExtractor,
)
from syrax.analyzer.dependency.external import (
    ExternalDependencyAnalyzer,
    ExternalDependencyDetection,
)

__all__ = [
    "Dependency",
    "DependencyExtractor",
    "ExternalDependencyAnalyzer",
    "ExternalDependencyDetection",
]
