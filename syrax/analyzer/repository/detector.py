from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from syrax.analyzer.repository.scanner import RepositoryScanResult


@dataclass(frozen=True, slots=True)
class TechnologyDetection:
    name: str
    category: str
    confidence: float
    evidence: tuple[str, ...]


class TechnologyDetector:
    """Detect languages and common frameworks from repository evidence."""

    LANGUAGE_FILES: dict[str, str] = {
        ".py": "Python",
        ".js": "JavaScript",
        ".jsx": "JavaScript",
        ".ts": "TypeScript",
        ".tsx": "TypeScript",
        ".java": "Java",
        ".go": "Go",
        ".rs": "Rust",
        ".cpp": "C++",
        ".cc": "C++",
        ".c": "C",
        ".cs": "C#",
        ".rb": "Ruby",
        ".php": "PHP",
        ".kt": "Kotlin",
        ".swift": "Swift",
    }

    MANIFEST_DETECTORS: dict[str, tuple[str, str]] = {
        "pyproject.toml": ("Python", "Python project manifest"),
        "requirements.txt": ("Python", "Python dependency manifest"),
        "Pipfile": ("Python", "Pipenv manifest"),
        "poetry.lock": ("Poetry", "Poetry lockfile"),
        "package.json": ("Node.js", "Node.js package manifest"),
        "package-lock.json": ("npm", "npm lockfile"),
        "yarn.lock": ("Yarn", "Yarn lockfile"),
        "pnpm-lock.yaml": ("pnpm", "pnpm lockfile"),
        "pom.xml": ("Maven", "Maven project manifest"),
        "build.gradle": ("Gradle", "Gradle build file"),
        "build.gradle.kts": ("Gradle", "Gradle Kotlin build file"),
        "go.mod": ("Go", "Go module manifest"),
        "Cargo.toml": ("Rust", "Cargo manifest"),
        "Gemfile": ("Ruby", "Ruby dependency manifest"),
        "composer.json": ("PHP", "Composer manifest"),
    }

    FRAMEWORK_SIGNATURES: dict[str, tuple[str, str]] = {
        "fastapi": ("FastAPI", "Python framework"),
        "django": ("Django", "Python framework"),
        "flask": ("Flask", "Python framework"),
        "express": ("Express", "Node.js framework"),
        "nestjs": ("NestJS", "Node.js framework"),
        "next": ("Next.js", "React framework"),
        "react": ("React", "Frontend framework"),
        "vue": ("Vue", "Frontend framework"),
        "angular": ("Angular", "Frontend framework"),
    }

    def detect(
        self,
        scan: RepositoryScanResult,
    ) -> list[TechnologyDetection]:
        detections: list[TechnologyDetection] = []

        language_evidence: dict[str, list[str]] = {}

        for file in scan.files:
            language = self.LANGUAGE_FILES.get(file.extension)

            if language:
                language_evidence.setdefault(language, []).append(
                    file.relative_path
                )

        total_source_files = sum(
            len(files)
            for files in language_evidence.values()
        )

        for language, evidence in language_evidence.items():
            confidence = (
                len(evidence) / total_source_files
                if total_source_files
                else 0.0
            )

            detections.append(
                TechnologyDetection(
                    name=language,
                    category="language",
                    confidence=round(confidence, 4),
                    evidence=tuple(evidence[:20]),
                )
            )

        filenames = {
            Path(file.relative_path).name
            for file in scan.files
        }

        for manifest, (name, category) in self.MANIFEST_DETECTORS.items():
            if manifest in filenames:
                detections.append(
                    TechnologyDetection(
                        name=name,
                        category="runtime/build",
                        confidence=1.0,
                        evidence=(manifest,),
                    )
                )

        detections.extend(
            self._detect_frameworks(scan)
        )

        return sorted(
            detections,
            key=lambda item: (
                item.category,
                -item.confidence,
                item.name,
            ),
        )

    def _detect_frameworks(
        self,
        scan: RepositoryScanResult,
    ) -> list[TechnologyDetection]:
        detections: list[TechnologyDetection] = []

        searchable_files = [
            file
            for file in scan.files
            if file.extension
            in {".py", ".js", ".jsx", ".ts", ".tsx", ".json"}
        ]

        for file in searchable_files:
            try:
                content = file.path.read_text(
                    encoding="utf-8",
                    errors="ignore",
                ).lower()
            except OSError:
                continue

            for signature, (name, category) in self.FRAMEWORK_SIGNATURES.items():
                if signature in content:
                    detections.append(
                        TechnologyDetection(
                            name=name,
                            category=category,
                            confidence=0.8,
                            evidence=(file.relative_path,),
                        )
                    )

        # Remove duplicate framework detections while preserving evidence.
        merged: dict[str, TechnologyDetection] = {}

        for detection in detections:
            existing = merged.get(detection.name)

            if existing is None:
                merged[detection.name] = detection
                continue

            evidence = tuple(
                dict.fromkeys(
                    existing.evidence + detection.evidence
                )
            )

            merged[detection.name] = TechnologyDetection(
                name=existing.name,
                category=existing.category,
                confidence=max(
                    existing.confidence,
                    detection.confidence,
                ),
                evidence=evidence[:20],
            )

        return list(merged.values())