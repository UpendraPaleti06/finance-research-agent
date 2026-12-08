# test_step4.py - Step 4 check: tries every tool, the way real apps would use them.
#
# Run it: open this file in VS Code, then Command+Shift+P, "Run Python File". About 1 minute.
#
# Part A starts the MCP server twice (once as an intern, once as an analyst), exactly like an
# AI app would, and calls each tool. Part B calls the web API with the intern and analyst keys.
# Every check prints PASS or FAIL, and the summary goes to data/run_log.txt.
import asyncio
import datetime
import os
import sys

import runhere  # noqa: F401  (run in this folder, with this project's Python)

from fastapi.testclient import TestClient
from mcp import Client, StdioServerParameters

checks = []


def check(name, ok, detail=""):
    ok = bool(ok)
    checks.append(ok)
    print(f'  {"PASS" if ok else "FAIL"}: {name}' + (f" ({detail})" if detail else ""))


async def mcp_as(role):
    server = StdioServerParameters(command=sys.executable, args=["mcp_server.py"],
                                   env={"FINANCE_ROLE": role}, cwd=os.getcwd())
    async with Client(server, read_timeout_seconds=180) as client:
        names = sorted(t.name for t in (await client.list_tools()).tools)

        async def call(name, args):
            r = await client.call_tool(name, args)
            if r.structured_content:
                return r.structured_content
            import json
            return json.loads(r.content[0].text)   # results arrive as JSON text

        risk = await call("search_filings", {"question": "risk factors", "ticker": "TSLA", "k": 10})
        restricted = sum(1 for r in risk["results"] if r["access"] == "restricted")
        if role == "intern":
            check("MCP lists all 5 tools", names == ["compare_years", "get_card", "get_table",
                                                       "list_companies", "search_filings"], ", ".join(names))
            comps = await call("list_companies", {})
            check("list_companies returns 6 companies", len(comps["companies"]) == 6)
            found = await call("search_filings", {"question": "iPhone net sales 2026", "ticker": "AAPL", "k": 3})
            blob = str(found)
            check("search_filings finds Apple's iPhone sales ($254,098 million)", "254,098" in blob,
                  found["results"][0]["citation"] if found["results"] else "nothing found")
            tables = await call("get_table", {"question": "research and development expense", "ticker": "MSFT"})
            check("get_table returns only tables", tables["tables"] and all(t["kind"] == "table" for t in tables["tables"]),
                  tables["tables"][0]["citation"] if tables["tables"] else "")
            comp = await call("compare_years", {"ticker": "MSFT", "topic": "research and development"})
            check("compare_years gives one table per yearly report",
                  [x["year"] for x in comp["by_year"]] == [2026, 2025],
                  "; ".join(x["citation"] for x in comp["by_year"]))
            check("intern gets NO restricted cards when asking about risks", restricted == 0, f"{restricted} restricted")
            secret_id = next(c["id"] for c in tools_cards() if c["access"] == "restricted")
            card = await call("get_card", {"card_id": secret_id})
            check("intern cannot open a restricted card by its id", "error" in card)
        else:
            check("analyst DOES get restricted Risk Factors cards", restricted > 0, f"{restricted} restricted")


def tools_cards():
    import json
    with open(os.path.join("data", "chunks.jsonl"), encoding="utf-8") as f:
        return [json.loads(line) for line in f]


def api_checks():
    import api
    client = TestClient(api.app)
    intern = next(k for k, r in api.KEYS.items() if r == "intern")
    analyst = next(k for k, r in api.KEYS.items() if r == "analyst")
    check("API refuses a request with no key", client.get("/companies").status_code == 401)
    check("API refuses a wrong key", client.get("/companies", headers={"X-API-Key": "guess"}).status_code == 401)
    r = client.post("/search", json={"question": "Microsoft research and development", "ticker": "MSFT", "k": 3},
                    headers={"X-API-Key": intern})
    check("API search works with the intern key", r.status_code == 200 and r.json()["results"],
          r.json()["results"][0]["citation"] if r.status_code == 200 and r.json()["results"] else str(r.status_code))
    r = client.post("/search", json={"question": "anything", "ticker": "XYZ"}, headers={"X-API-Key": intern})
    check("API rejects an unknown company with a clear message", r.status_code == 400)
    secret_id = next(c["id"] for c in tools_cards() if c["access"] == "restricted")
    check("intern key cannot open a restricted card",
          client.get(f"/cards/{secret_id}", headers={"X-API-Key": intern}).status_code == 404)
    check("analyst key CAN open a restricted card",
          client.get(f"/cards/{secret_id}", headers={"X-API-Key": analyst}).status_code == 200)


def main():
    print("Part A: MCP server as an INTERN (the first call loads the search, about 20 seconds)")
    asyncio.run(mcp_as("intern"))
    print("\nPart A: MCP server as an ANALYST")
    asyncio.run(mcp_as("analyst"))
    print("\nPart B: web API (FastAPI) with secret keys")
    api_checks()

    passed = sum(checks)
    summary = f"{passed} of {len(checks)} checks passed"
    print(f"\nDone: {summary}." + (" Step 4 works." if passed == len(checks) else " Something needs fixing."))
    with open(os.path.join("data", "run_log.txt"), "a") as log:
        log.write(f"{datetime.datetime.now():%Y-%m-%d %H:%M} test_step4.py finished: {summary}\n")


if __name__ == "__main__":
    main()
