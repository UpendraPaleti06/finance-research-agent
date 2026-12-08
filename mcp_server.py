# mcp_server.py - Step 4b: the librarian's tools served over MCP (Model Context Protocol).
#
# MCP is the standard "plug" that lets any AI app (Claude, our own agent in Step 5, ...)
# discover and use tools. An AI app starts this file in the background and talks to it.
# You don't run this file yourself; test_step4.py starts it and tries every tool.
#
# The role is fixed when the server starts, from the setting FINANCE_ROLE
# (intern or analyst; intern if missing). The AI cannot change it.
import os

import runhere  # noqa: F401  (run in this folder, with this project's Python)

from mcp.server.mcpserver import MCPServer

import tools

ROLE = tools.check_role(os.environ.get("FINANCE_ROLE", "intern"))

server = MCPServer(
    name="finance-research",
    instructions=(
        "Search official SEC filings (10-K yearly and 10-Q quarterly reports) of six US companies. "
        "Always cite the 'citation' of every card you use. "
        f"You are serving a user with the role '{ROLE}'."
    ),
)


@server.tool()
def list_companies() -> dict:
    """List the companies and SEC reports that can be searched."""
    return tools.list_companies()


@server.tool()
def search_filings(question: str, ticker: str = "", year: int = 0, form: str = "", k: int = 5) -> dict:
    """Find the best passages and tables in SEC filings for a question.
    ticker: company like AAPL (optional). year: fiscal year like 2026 (optional).
    form: 10-K or 10-Q (optional). k: how many results, 1 to 10."""
    return tools.search_filings(ROLE, question, ticker or None, year or None, form or None, k)


@server.tool()
def get_table(question: str, ticker: str = "", year: int = 0, form: str = "") -> dict:
    """Find the best TABLES for a question. Use this for exact numbers (revenue, profit, costs)."""
    return tools.get_table(ROLE, question, ticker or None, year or None, form or None)


@server.tool()
def compare_years(ticker: str, topic: str) -> dict:
    """Compare one topic (like 'net sales by product' or 'research and development')
    across a company's yearly reports. Returns the best table from each year, newest first."""
    return tools.compare_years(ROLE, ticker, topic)


@server.tool()
def get_card(card_id: str) -> dict:
    """Read one card in full, by the id returned by the other tools."""
    return tools.get_card(ROLE, card_id)


if __name__ == "__main__":
    server.run()   # talks over stdin/stdout, the standard way for local MCP servers
