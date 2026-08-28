from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class Neo4jSettings:
    uri: str
    username: str
    password: str
    database: str
    max_transaction_retry_time: float


@dataclass(frozen=True, slots=True)
class SyraxSettings:
    neo4j: Neo4jSettings


def load_settings() -> SyraxSettings:
    password = os.getenv(
        "SYRAX_NEO4J_PASSWORD"
    )

    if not password:
        raise ValueError(
            "SYRAX_NEO4J_PASSWORD must be set"
        )

    return SyraxSettings(
        neo4j=Neo4jSettings(
            uri=os.getenv(
                "SYRAX_NEO4J_URI",
                "bolt://neo4j:7687",
            ),
            username=os.getenv(
                "SYRAX_NEO4J_USERNAME",
                "neo4j",
            ),
            password=password,
            database=os.getenv(
                "SYRAX_NEO4J_DATABASE",
                "neo4j",
            ),
            max_transaction_retry_time=float(
                os.getenv(
                    "SYRAX_NEO4J_MAX_TRANSACTION_RETRY_TIME",
                    "15.0",
                )
            ),
        )
    )
