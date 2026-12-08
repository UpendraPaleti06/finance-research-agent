# api.py - Step 4c: the same tools as a small web service (FastAPI).
#
# Websites and other programs call it over the internet with a secret key in the
# header "X-API-Key". The key decides the role: intern key -> intern, analyst key -> analyst.
# The keys are made automatically and stored in the private file .env.
# You don't run this file yourself; test_step4.py tries every route.
# (To serve it for real later: uvicorn api:app --port 8000)
from typing import Optional

import runhere  # noqa: F401  (run in this folder, with this project's Python)

from fastapi import Depends, FastAPI, Header, HTTPException
from pydantic import BaseModel, Field

import tools

app = FastAPI(title="Finance Research API", version="0.1",
              description="Search SEC filings with citations. Access depends on your key.")
KEYS = tools.api_keys()


def role_from_key(x_api_key: str = Header(default="")) -> str:
    """The badge check: no valid key, no access."""
    role = KEYS.get(x_api_key)
    if role is None:
        raise HTTPException(status_code=401, detail="Missing or wrong X-API-Key")
    return role


class SearchRequest(BaseModel):
    question: str = Field(max_length=500)
    ticker: Optional[str] = None
    year: Optional[int] = None
    form: Optional[str] = None
    k: int = Field(default=5, ge=1, le=10)


class CompareRequest(BaseModel):
    ticker: str
    topic: str = Field(max_length=500)


@app.get("/health")
def health():
    return {"status": "ok"}


@app.get("/companies")
def companies(role: str = Depends(role_from_key)):
    return tools.list_companies()


@app.post("/search")
def search(req: SearchRequest, role: str = Depends(role_from_key)):
    try:
        return tools.search_filings(role, req.question, req.ticker, req.year, req.form, req.k)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/tables")
def tables(req: SearchRequest, role: str = Depends(role_from_key)):
    try:
        return tools.get_table(role, req.question, req.ticker, req.year, req.form)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.post("/compare")
def compare(req: CompareRequest, role: str = Depends(role_from_key)):
    try:
        return tools.compare_years(role, req.ticker, req.topic)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@app.get("/cards/{card_id}")
def card(card_id: str, role: str = Depends(role_from_key)):
    result = tools.get_card(role, card_id)
    if "error" in result:
        raise HTTPException(status_code=404, detail=result["error"])
    return result
