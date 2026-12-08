# download_filings.py - Step 1: download SEC filings (10-K and 10-Q reports) from EDGAR.
#
# Run it from the Terminal, inside the finance-research-agent folder:
#     .venv/bin/python download_filings.py
#
# What it does:
#   1. For each company in companies.py, asks SEC for its list of filings.
#   2. Picks the newest 10-Ks and 10-Q (see WANT in companies.py).
#   3. Saves each report to data/filings/<TICKER>/ and writes data/filings/manifest.json,
#      a list that says what every file is (company, form, dates, link). Later steps read it.
#
# SEC's rule: every program must say who it is, with a real name and email, or SEC blocks it.
# Put yours in the private file .env (git never uploads it):
#     SEC_USER_AGENT=Your Name your.email@example.com
import json
import os
import sys
import time

import runhere  # noqa: F401  (run in this folder, with this project's Python)

import requests

from companies import COMPANIES, WANT

OUT = os.path.join("data", "filings")
MANIFEST = os.path.join(OUT, "manifest.json")
PAUSE = 0.15  # seconds between requests; SEC allows at most 10 per second


def user_agent():
    """Read SEC_USER_AGENT from .env (or the environment). Stops with a clear message if it's missing."""
    value = os.environ.get("SEC_USER_AGENT", "")
    if not value and os.path.exists(".env"):
        with open(".env") as f:
            for line in f:
                if line.strip().startswith("SEC_USER_AGENT="):
                    value = line.split("=", 1)[1].strip().strip('"').strip("'")
    if "@" not in value or " " not in value.strip():
        sys.exit("Stop: SEC needs your name and email first.\n"
                 "Open the file .env and fill in this line, then save (Cmd+S):\n"
                 "    SEC_USER_AGENT=Your Name your.email@example.com")
    return value


def get(session, url, tries=3):
    """Download one URL politely. Waits and tries again if SEC says 'slow down' or has a hiccup."""
    for attempt in range(tries):
        time.sleep(PAUSE)
        r = session.get(url, timeout=60)
        if r.status_code == 200:
            return r
        if r.status_code == 403:
            raise RuntimeError("SEC refused (403). Check that SEC_USER_AGENT in .env has your real name and email.")
        if r.status_code in (429, 500, 502, 503) and attempt < tries - 1:
            time.sleep(2 * (attempt + 1))
            continue
        r.raise_for_status()
    raise RuntimeError(f"Gave up on {url}")


def pick_filings(session, submissions):
    """From SEC's filing list, choose the newest filings we WANT. Returns a list of dicts.
    Busy filers (like banks) push older reports onto extra pages, so read those too if needed."""
    pages = [submissions["filings"]["recent"]]
    left = dict(WANT)
    chosen = []
    extra = [f["name"] for f in submissions["filings"].get("files", [])]
    while pages:
        recent = pages.pop(0)
        chosen += take(recent, left)
        if any(left.values()) and extra:
            pages.append(get(session, "https://data.sec.gov/submissions/" + extra.pop(0)).json())
    return chosen


def take(recent, left):
    chosen = []
    for i, form in enumerate(recent["form"]):
        if left.get(form, 0) > 0:
            left[form] -= 1
            chosen.append({
                "form": form,
                "filing_date": recent["filingDate"][i],   # the day it was sent to SEC
                "period": recent["reportDate"][i],         # the period it reports on
                "accession": recent["accessionNumber"][i], # SEC's ID for this filing
                "document": recent["primaryDocument"][i],  # the main report file
            })
    return chosen


def document_url(cik, f):
    return f"https://www.sec.gov/Archives/edgar/data/{cik}/{f['accession'].replace('-', '')}/{f['document']}"


def download_all(session):
    manifest = []
    problems = []
    for ticker, name, cik, sector in COMPANIES:
        try:
            info = get(session, f"https://data.sec.gov/submissions/CIK{cik:010d}.json").json()
        except Exception as e:
            problems.append(f"{ticker}: couldn't get filing list ({e})")
            continue
        for f in pick_filings(session, info):
            url = document_url(cik, f)
            ext = os.path.splitext(f["document"])[1] or ".htm"
            path = os.path.join(OUT, ticker, f"{ticker}_{f['form']}_{f['period']}{ext}")
            entry = dict(ticker=ticker, company=name, cik=cik, sector=sector, **f, url=url, path=path)
            if os.path.exists(path) and os.path.getsize(path) > 10_000:
                print(f"  already have  {path}")
            else:
                try:
                    data = get(session, url).content
                except Exception as e:
                    problems.append(f"{ticker} {f['form']} {f['period']}: {e}")
                    continue
                os.makedirs(os.path.dirname(path), exist_ok=True)
                with open(path, "wb") as out:
                    out.write(data)
                print(f"  saved  {path}  ({len(data) / 1e6:.1f} MB)")
            entry["size_mb"] = round(os.path.getsize(path) / 1e6, 2)
            manifest.append(entry)
    return manifest, problems


if __name__ == "__main__":
    session = requests.Session()
    session.headers.update({"User-Agent": user_agent(), "Accept-Encoding": "gzip, deflate"})
    print(f"Downloading filings for {len(COMPANIES)} companies...")
    manifest, problems = download_all(session)
    os.makedirs(OUT, exist_ok=True)
    with open(MANIFEST, "w") as f:
        json.dump(manifest, f, indent=2)
    print(f"\nDone: {len(manifest)} filings, {sum(m['size_mb'] for m in manifest):.1f} MB, list saved to {MANIFEST}")
    for p in problems:
        print("  problem:", p)
    if problems and not manifest:
        sys.exit(1)
