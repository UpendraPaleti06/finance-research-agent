# chunk_filings.py - Step 2: cut the SEC reports into labelled "index cards" (chunks).
#
# Run it: open this file in VS Code, then Command+Shift+P, "Run Python File".
#
# What it does, for each report listed in data/filings/manifest.json:
#   1. Reads the web page (HTML) with BeautifulSoup and keeps only the readable words.
#   2. Finds the chapters ("Item 1A. Risk Factors", "Item 7. Management's Discussion"...).
#   3. Cuts the text into cards of about 500 words, cutting between paragraphs,
#      and repeats the last sentences of the previous card (overlap) so no idea is cut in half.
#   4. Turns every money table into its own card, rows kept in order, cells separated by " | ".
#   5. Labels every card: company, form, year, chapter, page, and access level.
# All cards are saved to data/chunks.jsonl (one card per line). Step 3 searches them.
import json
import os
import re
import warnings
from collections import Counter

import runhere  # noqa: F401  (run in this folder, with this project's Python)

import tiktoken
from bs4 import BeautifulSoup, XMLParsedAsHTMLWarning

warnings.filterwarnings("ignore", category=XMLParsedAsHTMLWarning)

MANIFEST = os.path.join("data", "filings", "manifest.json")
OUT = os.path.join("data", "chunks.jsonl")

CARD_TOKENS = 650      # about 500 words per card
OVERLAP_TOKENS = 80    # about 60 words repeated from the previous card
TABLE_TOKENS = 900     # tables may be a bit bigger; huge ones are split by rows

# Chapters an intern may NOT read. Everything else is public.
# (These reports are public in real life; we pretend, to practise a bank's access rules.)
RESTRICTED = {"Risk Factors", "Legal Proceedings", "Cybersecurity"}

# Chapter title words -> short chapter name. First match wins, so order matters.
CHAPTERS = [
    ("risk factors", "Risk Factors"),
    ("unresolved staff", "Unresolved Staff Comments"),
    ("cybersecurity", "Cybersecurity"),
    ("legal proceedings", "Legal Proceedings"),
    ("mine safety", "Mine Safety"),
    ("quantitative and qualitative", "Market Risk"),
    ("management", "MD&A"),           # Management's Discussion and Analysis
    ("business", "Business"),
    ("properties", "Properties"),
    ("market for", "Stock and Dividends"),
    ("financial statements", "Financial Statements"),
    ("changes in and disagreements", "Accountant Changes"),
    ("controls and procedures", "Controls and Procedures"),
    ("other information", "Other Information"),
    ("foreign jurisdictions", "Foreign Inspections"),
    ("directors", "Directors and Governance"),
    ("executive compensation", "Executive Compensation"),
    ("security ownership", "Ownership"),
    ("certain relationships", "Related Transactions"),
    ("accountant fees", "Accountant Fees"),
    ("accounting fees", "Accountant Fees"),
    ("unregistered sales", "Share Sales and Buybacks"),
    ("defaults upon", "Defaults"),
    ("exhibit", "Exhibits"),
    ("form 10-k summary", "Summary"),
    ("reserved", "Reserved"),
]
HEADING = re.compile(r"^item\s*(\d{1,2}[a-c]?)\s*[.:\-—–]?\s*(.{3,})$", re.IGNORECASE)

enc = tiktoken.get_encoding("cl100k_base")


def count_tokens(text):
    return len(enc.encode(text, disallowed_special=()))


def clean(text):
    """Squash spaces, tabs and line breaks into single spaces."""
    return re.sub(r"\s+", " ", text.replace("\xa0", " ")).strip()


def chapter_name(title):
    low = title.lower().replace("’", "'")
    for words, name in CHAPTERS:
        if words in low:
            return name
    return None


def read_blocks(path):
    """Read one report and return its pieces in reading order:
    ("text", page, paragraph) or ("table", page, [rows]) or ("heading", page, chapter)."""
    with open(path, encoding="utf-8", errors="ignore") as f:
        soup = BeautifulSoup(f.read(), "lxml")
    for hidden in soup.find_all(re.compile(r"^ix:header$")):   # hidden XBRL data, not for reading
        hidden.decompose()

    blocks, page = [], 1
    for el in soup.find_all(["hr", "div", "p", "table"]):
        if el.name == "hr":
            page += 1          # SEC reports draw a line at each page break
            continue
        if el.find_parent("table"):
            continue           # handled together with its table
        if el.name == "table":
            rows = table_rows(el)
            if rows:
                blocks.append(("table", page, rows))
            else:
                # Some companies (Amazon) put chapter titles in a tiny one-row table.
                name = heading_of(clean(el.get_text(" ")))
                if name:
                    blocks.append(("heading", page, name))
            continue
        if el.find(["div", "p", "table"]):
            continue           # not a single paragraph; its inner paragraphs come separately
        text = clean(el.get_text(""))
        if not text:
            continue
        name = heading_of(text)
        if name:
            blocks.append(("heading", page, name))
            continue
        low = text.lower().replace("’", "'")
        for opening, chapter in OPENING_SENTENCES:
            if low.startswith(opening):
                blocks.append(("heading", page, chapter))   # new chapter, and keep the sentence
        blocks.append(("text", page, text))
    return blocks


# Some reports start a chapter with a sentence instead of a title (JPMorgan's quarterly report).
OPENING_SENTENCES = [
    ("the following is management's discussion and analysis", "MD&A"),
]


def heading_of(text):
    """If this line is a chapter title like 'Item 1A. Risk Factors', return the chapter name."""
    m = HEADING.match(text)
    if m and len(text) < 200:
        return chapter_name(m.group(2))
    title = text.lower().replace("’", "'").replace("(unaudited)", "").rstrip(". ").strip()
    return PAGE_TITLES.get(title)


# Banks like JPMorgan attach their whole annual report at the end, without "Item" titles.
# Instead each page starts with its chapter name; these lines switch the chapter too.
PAGE_TITLES = {
    "management's discussion and analysis": "MD&A",
    "notes to consolidated financial statements": "Financial Statements",
    "consolidated financial statements": "Financial Statements",
    "consolidated statements of income": "Financial Statements",
    "report of independent registered public accounting firm": "Financial Statements",
    "glossary of terms and acronyms": "Glossary",
}


def table_rows(table):
    """A table as a list of rows; each row is its non-empty cells.
    SEC tables put "$", ")" and "%" in their own cells, so glue those back on."""
    rows = []
    for tr in table.find_all("tr"):
        cells = []
        for td in tr.find_all(["td", "th"]):
            t = clean(td.get_text(" "))
            if not t:
                continue
            if cells and t in (")", "%", ")%", "%)"):
                cells[-1] += t
            elif cells and cells[-1] in ("$", "(", "$(", "($"):
                cells[-1] += t
            else:
                cells.append(t)
        if cells:
            rows.append(cells)
    # Layout tables (a heading or a checkbox placed in a table) are not real tables.
    if len(rows) < 2 or not any(re.search(r"\d", c) for r in rows for c in r):
        return None
    return rows


def drop_repeats(blocks):
    """Remove running headers/footers (like 'Apple Inc. | 2026 Form 10-K | 23') and bare page numbers."""
    def shape(t):
        return re.sub(r"\d+", "#", t)
    counts = Counter(shape(t) for kind, _, t in blocks if kind == "text" and len(t) < 120)
    keep = []
    for kind, page, t in blocks:
        if kind == "text" and (re.fullmatch(r"[\d\s\-–—|]*", t) or (len(t) < 120 and counts[shape(t)] >= 5)):
            continue
        keep.append((kind, page, t))
    return keep


def split_long(paragraph):
    """Break one huge paragraph into sentence-sized pieces that fit on a card."""
    sentences = re.split(r"(?<=[.!?;])\s+", paragraph)
    pieces, current = [], ""
    for s in sentences:
        if current and count_tokens(current + " " + s) > CARD_TOKENS:
            pieces.append(current)
            current = s
        else:
            current = (current + " " + s).strip()
    if current:
        pieces.append(current)
    return pieces


def tail(text, tokens=OVERLAP_TOKENS):
    """The last few sentences of a card, about `tokens` long, to repeat on the next card."""
    sentences = re.split(r"(?<=[.!?])\s+", text)
    out = ""
    for s in reversed(sentences):
        if count_tokens(s + " " + out) > tokens:
            break
        out = (s + " " + out).strip()
    return out


def make_cards(blocks):
    """Group blocks into cards. Text cards stay inside one chapter; each table is its own card."""
    cards = []
    chapter = "Cover and Contents"
    buf, buf_page, last_text = [], None, ""

    def flush():
        nonlocal buf, buf_page
        if buf:
            cards.append({"kind": "text", "section": chapter, "page": buf_page, "text": "\n".join(buf)})
        buf, buf_page = [], None

    for kind, page, item in blocks:
        if kind == "heading":
            if item == chapter:
                continue       # same chapter title repeated at the top of a new page
            flush()
            chapter = item
            last_text = ""
            continue

        if kind == "table":
            flush()
            # Keep any overlap text out; give the table the paragraph just before it as its title.
            title = last_text if 0 < len(last_text) < 250 else ""
            for part in split_table(item):
                body = "\n".join(" | ".join(r) for r in part)
                cards.append({"kind": "table", "section": chapter, "page": page,
                              "text": (f"Table: {title}\n" if title else "Table\n") + body})
            continue

        last_text = item
        for piece in (split_long(item) if count_tokens(item) > CARD_TOKENS else [item]):
            current = "\n".join(buf)
            if buf and count_tokens(current + "\n" + piece) > CARD_TOKENS:
                overlap = tail(current)
                flush()
                if overlap:
                    buf = [overlap]
            if buf_page is None:
                buf_page = page
            buf.append(piece)
    flush()
    return cards


def split_table(rows):
    """Huge tables are split into parts; every part repeats the header rows on top."""
    body = "\n".join(" | ".join(r) for r in rows)
    if count_tokens(body) <= TABLE_TOKENS:
        return [rows]
    header = rows[:2]
    parts, current = [], list(header)
    for r in rows[2:]:
        if len(current) > len(header) and count_tokens("\n".join(" | ".join(x) for x in current + [r])) > TABLE_TOKENS:
            parts.append(current)
            current = list(header)
        current.append(r)
    if len(current) > len(header):
        parts.append(current)
    return parts


def main():
    with open(MANIFEST) as f:
        filings = json.load(f)
    print(f"Cutting {len(filings)} reports into index cards...\n")

    total, by_kind, by_access = 0, Counter(), Counter()
    with open(OUT, "w", encoding="utf-8") as out:
        for filing in filings:
            blocks = drop_repeats(read_blocks(filing["path"]))
            cards = make_cards(blocks)
            year = filing["period"][:4]
            for n, card in enumerate(cards, 1):
                access = "restricted" if card["section"] in RESTRICTED else "public"
                record = {
                    "id": f'{filing["ticker"]}-{filing["form"]}-{filing["period"]}-{n:04d}',
                    "ticker": filing["ticker"],
                    "company": filing["company"],
                    "form": filing["form"],
                    "period": filing["period"],
                    "year": int(year),
                    "filing_date": filing["filing_date"],
                    "section": card["section"],
                    "page": card["page"],
                    "kind": card["kind"],
                    "access": access,
                    "tokens": count_tokens(card["text"]),
                    "source_url": filing["url"],
                    # A one-line label in front of the card, so even a short card like
                    # "None." makes sense on its own when the search finds it.
                    "context": f'{filing["company"]} ({filing["ticker"]}) {filing["form"]}, period ending '
                               f'{filing["period"]}, section: {card["section"]}, page {card["page"]}',
                    "text": card["text"],
                }
                out.write(json.dumps(record, ensure_ascii=False) + "\n")
                by_kind[card["kind"]] += 1
                by_access[access] += 1
            total += len(cards)
            tables = sum(1 for c in cards if c["kind"] == "table")
            print(f'  {filing["ticker"]} {filing["form"]} {filing["period"]}: '
                  f'{len(cards)} cards ({tables} tables), {len({c["section"] for c in cards})} chapters')

    print(f"\nDone: {total} cards saved to {OUT}")
    print(f'  {by_kind["text"]} text cards and {by_kind["table"]} table cards')
    print(f'  {by_access["public"]} public and {by_access["restricted"]} restricted')


if __name__ == "__main__":
    main()
