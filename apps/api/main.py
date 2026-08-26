from __future__ import annotations

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from syrax.engine import SyraxEngine


app = FastAPI(
    title="Syrax",
    description=(
        "Autonomous Software System Understanding "
        "and Failure Prediction Engine"
    ),
    version="0.1.0",
)

engine = SyraxEngine()


class RepositoryAnalysisRequest(BaseModel):
    repository: str = Field(
        ...,
        min_length=1,
        description="Absolute or relative repository path.",
    )


@app.get("/health")
def health() -> dict[str, str]:
    return {
        "status": "healthy",
        "service": "syrax-api",
    }


@app.post("/api/v1/analysis/repository")
def analyze_repository(
    request: RepositoryAnalysisRequest,
):
    try:
        return engine.analyze_repository(
            request.repository
        )

    except FileNotFoundError as exc:
        raise HTTPException(
            status_code=404,
            detail=str(exc),
        ) from exc

    except NotADirectoryError as exc:
        raise HTTPException(
            status_code=400,
            detail=str(exc),
        ) from exc

    except PermissionError as exc:
        raise HTTPException(
            status_code=403,
            detail="Repository cannot be accessed.",
        ) from exc