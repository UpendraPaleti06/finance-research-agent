# companies.py - the companies whose SEC filings we study.
# CIK = the SEC's ID number for a company (each one checked against SEC's own records).
# Change this list any time; download_filings.py reads it.

COMPANIES = [
    # ticker, company name,          CIK,     sector
    ("AAPL", "Apple Inc.",            320193,  "Technology"),
    ("MSFT", "Microsoft Corp.",       789019,  "Technology"),
    ("NVDA", "NVIDIA Corp.",          1045810, "Semiconductors"),
    ("AMZN", "Amazon.com Inc.",       1018724, "Retail / Cloud"),
    ("TSLA", "Tesla Inc.",            1318605, "Automotive"),
    ("JPM",  "JPMorgan Chase & Co.",  19617,   "Banking"),
]

# Which filings to fetch for each company:
#   10-K = the yearly report (long, detailed)   10-Q = the quarterly report (shorter)
WANT = {"10-K": 2, "10-Q": 1}  # the 2 newest 10-Ks and the newest 10-Q
