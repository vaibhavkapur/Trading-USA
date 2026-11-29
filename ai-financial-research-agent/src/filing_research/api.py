"""Local read-only API. The operator chooses the snapshot when starting the server."""

import os
from datetime import date
from typing import Optional

from fastapi import FastAPI, Query, Request
from fastapi.responses import JSONResponse

from .domain import ResearchError
from .report import evidence, generate
from .service import build_index

app = FastAPI(title="Filing Research", version="1.0.0")


@app.exception_handler(ResearchError)
def reject(request: Request, exc: ResearchError):
    return JSONResponse(
        status_code=422, content={"schema_version": 1, "error": str(exc)}
    )


def index_for(company, as_of):
    return build_index(company, as_of, os.getenv("RESEARCH_SNAPSHOT"))


@app.get("/v1/reports/{company}")
def report(company: str, as_of: str, unit: str = "USD"):
    return generate(index_for(company, as_of), unit)


@app.get("/v1/search/{company}")
def search(
    company: str,
    as_of: str,
    q: str = Query(min_length=1, max_length=1000),
    limit: int = Query(default=3, ge=1, le=20),
):
    index = index_for(company, as_of)
    return {
        "schema_version": 1,
        "matches": [
            dict(id=c.id, **evidence(index, c.id)) for c in index.search(q, limit=limit)
        ],
    }


@app.get("/v1/facts/{company}")
def fact(
    company: str,
    as_of: str,
    concept: str,
    unit: str,
    end: date,
    start: Optional[date] = None,
):
    index = index_for(company, as_of)
    found = index.fact(concept, unit, start, end)
    return {
        "schema_version": 1,
        "fact": dict(id=found.id, **evidence(index, found.id)) if found else None,
    }
