# tools.py - Step 4a: the librarian's tools, written once as plain Python functions.
# mcp_server.py (for AI apps) and api.py (for websites and other programs) both use these.
#
# The tools:
#   list_companies  - which companies and reports we have
#   search_filings  - find the best cards for a question (text and tables)
#   get_table       - find the best TABLES for a question (for exact numbers)
#   compare_years   - the best table on one topic from each yearly report, side by side
#   get_card        - read one card in full by its id
#
# Security rule: the ROLE is never a tool argument. An AI could be tricked into saying
# "I am an analyst", so the role is fixed by whoever starts the server (MCP) or by the
# caller's secret key (API). Every tool then searches only what that role may see.
import json
import os
import secrets

from search import ROLE_ACCESS, FilingSearch, cite

MANIFEST = os.path.join("data", "filings", "manifest.json")
MAX_QUESTION = 500     # characters; longer questions are cut
MAX_TEXT = 1500        # characters of each nearby card we send back

_search = None


def engine():
    """Load the search once (about 15 seconds) and reuse it for every tool call."""
    global _search
    if _search is None:
        _search = FilingSearch()
    return _search


def check_role(role):
    return role if role in ROLE_ACCESS else "intern"


def known_tickers():
    with open(MANIFEST) as f:
        return sorted({x["ticker"] for x in json.load(f)})


def clean_ticker(ticker):
    if ticker in (None, ""):
        return None
    t = str(ticker).strip().upper()
    if t not in known_tickers():
        raise ValueError(f"Unknown company '{ticker}'. Known: {', '.join(known_tickers())}")
    return t


def slim(card):
    """The parts of a card an AI needs: where it came from, and the words."""
    return {
        "id": card["id"],
        "citation": card["citation"],
        "kind": card["kind"],
        "access": card["access"],
        "score": card["score"],
        "text": card["text"],
        "nearby": [{"id": n["id"], "citation": n["citation"], "text": n["text"][:MAX_TEXT]}
                   for n in card.get("nearby", [])],
    }


# ---------- the tools ----------

def list_companies():
    """List the companies and SEC reports the librarian can search."""
    with open(MANIFEST) as f:
        filings = json.load(f)
    companies = {}
    for x in filings:
        c = companies.setdefault(x["ticker"], {"ticker": x["ticker"], "company": x["company"],
                                               "sector": x["sector"], "reports": []})
        c["reports"].append(f'{x["form"]} for period ending {x["period"]}')
    return {"companies": list(companies.values())}


def search_filings(role, question, ticker=None, year=None, form=None, k=5):
    """Find the k best cards (text or tables) for a question, with citations."""
    results = engine().search(str(question)[:MAX_QUESTION], role=check_role(role),
                              k=max(1, min(int(k), 10)), ticker=clean_ticker(ticker),
                              year=year, form=form)
    return {"role": check_role(role), "results": [slim(r) for r in results]}


def get_table(role, question, ticker=None, year=None, form=None, k=3):
    """Find the best TABLES for a question. Use for exact numbers like revenue or profit."""
    results = engine().search(str(question)[:MAX_QUESTION], role=check_role(role),
                              k=max(1, min(int(k), 5)), ticker=clean_ticker(ticker),
                              year=year, form=form, kind="table")
    return {"role": check_role(role), "tables": [slim(r) for r in results]}


def compare_years(role, ticker, topic):
    """For one company, the best table about a topic from EACH yearly report (10-K), newest first."""
    t = clean_ticker(ticker)
    if t is None:
        raise ValueError("compare_years needs a company ticker, like AAPL")
    with open(MANIFEST) as f:
        years = sorted({int(x["period"][:4]) for x in json.load(f)
                        if x["ticker"] == t and x["form"] == "10-K"}, reverse=True)
    out = []
    for y in years:
        found = engine().search(str(topic)[:MAX_QUESTION], role=check_role(role), k=1,
                                ticker=t, year=y, form="10-K", kind="table")
        if found:
            out.append({"year": y, **slim(found[0])})
    return {"role": check_role(role), "ticker": t, "topic": topic, "by_year": out}


def get_card(role, card_id):
    """Read one card in full by its id (ids come from the other tools)."""
    s = engine()
    access = ROLE_ACCESS[check_role(role)]
    for c in s.cards:
        if c["id"] == card_id and c["access"] in access:
            card = dict(c)
            card["citation"] = cite(card)
            return {k: card[k] for k in ("id", "citation", "kind", "access", "source_url", "text")}
    # Same answer for "doesn't exist" and "not allowed", so nobody can probe for secret ids.
    return {"error": "No card with that id is available to you."}


# ---------- secret keys for the web API ----------

def api_keys():
    """Secret keys from .env: one for interns, one for analysts. Made automatically the first time."""
    wanted = {"INTERN_API_KEY": "intern", "ANALYST_API_KEY": "analyst"}
    values = {}
    if os.path.exists(".env"):
        with open(".env") as f:
            for line in f:
                if "=" in line and not line.lstrip().startswith("#"):
                    k, v = line.split("=", 1)
                    values[k.strip()] = v.strip()
    missing = [k for k in wanted if not values.get(k)]
    if missing:
        with open(".env", "a") as f:
            for k in missing:
                values[k] = secrets.token_urlsafe(24)
                f.write(f"\n{k}={values[k]}")
            f.write("\n")
    return {values[k]: role for k, role in wanted.items()}
