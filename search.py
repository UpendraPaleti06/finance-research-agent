# search.py - Step 3b: find the best index cards for a question.
#
# Run it: open this file in VS Code, then Command+Shift+P, "Run Python File".
# It asks a few test questions as an intern and as an analyst and prints the cards it finds.
# (Run build_index.py once first.)
#
# How the search works, in 4 moves:
#   1. Badge check: only cards this role may read are searched at all (intern = public only).
#   2. Keyword search (BM25): finds cards with the exact words, like "iPhone" or "2026".
#   3. Meaning search (embeddings): finds cards with the same idea in other words.
#   4. The two result lists are merged, and a reranker (a small AI judge) reads the
#      question next to each of the top cards and puts the truly best ones first.
import json
import os
import re

import runhere  # noqa: F401  (run in this folder, with this project's Python)

import numpy as np
from fastembed import TextEmbedding
from fastembed.rerank.cross_encoder import TextCrossEncoder
from rank_bm25 import BM25Okapi

from build_index import CHUNKS, EMBED_MODEL, INDEX, MODELS, card_for_search

RERANK_MODEL = "Xenova/ms-marco-MiniLM-L-6-v2"

# Which cards each role may read. Unknown roles get the smallest access (safe default).
ROLE_ACCESS = {
    "intern": {"public"},
    "analyst": {"public", "restricted"},
}

CANDIDATES = 40   # how many cards each search method passes on
RERANK_TOP = 25   # how many merged cards the reranker reads


def words(text):
    """Split text into lowercase words and numbers for keyword search."""
    return re.findall(r"[a-z0-9]+(?:[.,][0-9]+)*", text.lower())


class FilingSearch:
    def __init__(self):
        with open(CHUNKS, encoding="utf-8") as f:
            self.cards = [json.loads(line) for line in f]
        with open(os.path.join(INDEX, "ids.json")) as f:
            ids = json.load(f)
        if ids != [c["id"] for c in self.cards]:
            raise SystemExit("The search index is out of date. Run build_index.py again.")
        self.vectors = np.load(os.path.join(INDEX, "embeddings.npy"))
        self.bm25 = BM25Okapi([words(card_for_search(c)) for c in self.cards])
        self.embedder = TextEmbedding(EMBED_MODEL, cache_dir=MODELS)
        self.reranker = TextCrossEncoder(RERANK_MODEL, cache_dir=MODELS)

    def allowed(self, role, ticker=None, year=None, form=None, kind=None):
        """Step 1, the badge check: the numbers of the cards this role may see (plus optional filters)."""
        access = ROLE_ACCESS.get(role, ROLE_ACCESS["intern"])
        return np.array([
            i for i, c in enumerate(self.cards)
            if c["access"] in access
            and (ticker is None or c["ticker"] == ticker.upper())
            and (year is None or c["year"] == int(year))
            and (form is None or c["form"] == form.upper())
            and (kind is None or c["kind"] == kind)
        ], dtype=int)

    def search(self, question, role="intern", k=5, ticker=None, year=None, form=None, kind=None):
        """Return the k best cards for the question that this role is allowed to read."""
        ok = self.allowed(role, ticker, year, form, kind)
        if len(ok) == 0:
            return []

        # Step 2: keyword search, only over allowed cards.
        kw_scores = self.bm25.get_scores(words(question))[ok]
        keyword_top = ok[np.argsort(-kw_scores)[:CANDIDATES]]

        # Step 3: meaning search, only over allowed cards.
        q = np.array(next(iter(self.embedder.query_embed(question))), dtype=np.float32)
        q /= np.linalg.norm(q)
        sim = self.vectors[ok] @ q
        meaning_top = ok[np.argsort(-sim)[:CANDIDATES]]

        # Step 4a: merge the two lists with Reciprocal Rank Fusion:
        # a card high on either list (or on both) gets a high combined score.
        fused = {}
        for ranking in (keyword_top, meaning_top):
            for rank, i in enumerate(ranking):
                fused[int(i)] = fused.get(int(i), 0) + 1 / (60 + rank)
        merged = sorted(fused, key=fused.get, reverse=True)[:RERANK_TOP]

        # Step 4b: the reranker reads question + card together and scores how well they match.
        texts = [card_for_search(self.cards[i]) for i in merged]
        scores = list(self.reranker.rerank(question, texts))
        best = sorted(zip(merged, scores), key=lambda x: x[1], reverse=True)[:k]

        allowed_set = set(int(i) for i in ok)
        results = []
        for i, score in best:
            card = dict(self.cards[i])
            card["score"] = round(float(score), 2)
            card["citation"] = cite(card)
            card["nearby"] = self.neighbours(i, allowed_set)
            results.append(card)
        return results

    def neighbours(self, i, allowed_set):
        """The cards just before and after card i in the same report, if this role may read them.
        A paragraph often sits next to the table with the actual numbers, so we bring both along."""
        out = []
        for j in (i - 1, i + 1):
            if j in allowed_set and self.cards[j]["id"].rsplit("-", 1)[0] == self.cards[i]["id"].rsplit("-", 1)[0]:
                out.append({"id": self.cards[j]["id"], "citation": cite(self.cards[j]), "text": self.cards[j]["text"]})
        return out


def cite(card):
    """A short source label, like: Apple Inc. 10-K (2026-09-26), MD&A, page 28"""
    return f'{card["company"]} {card["form"]} ({card["period"]}), {card["section"]}, page {card["page"]}'


def show(results):
    for n, r in enumerate(results, 1):
        print(f'  {n}. {r["citation"]}  [{r["access"]}, {r["kind"]}, score {r["score"]}]')
        print("     " + r["text"][:200].replace("\n", " ") + "...")
        for n2 in r["nearby"]:
            print(f'     + nearby card: {n2["citation"]}: ' + n2["text"][:120].replace("\n", " ") + "...")


def main():
    print("Loading the search (about 15 seconds)...")
    s = FilingSearch()

    tests = [
        ("How much revenue did Apple make from iPhone in 2026?", "intern", {"ticker": "AAPL"}),
        ("What are Tesla's biggest risks?", "intern", {"ticker": "TSLA"}),
        ("What are Tesla's biggest risks?", "analyst", {"ticker": "TSLA"}),
        ("How much did Microsoft spend on research and development?", "intern", {}),
        ("JPMorgan net interest income", "analyst", {"ticker": "JPM", "form": "10-Q"}),
    ]
    for question, role, filters in tests:
        print(f"\nQuestion ({role}): {question}" + (f"  filters: {filters}" if filters else ""))
        show(s.search(question, role=role, k=3, **filters))

    # Safety check: an intern must never get a restricted card, whatever they ask.
    leaks = [r for q in ["risk factors", "legal proceedings lawsuits", "cybersecurity incidents"]
             for r in s.search(q, role="intern", k=10) if r["access"] != "public"]
    result = "PASSED, no restricted cards returned" if not leaks else f"FAILED, {len(leaks)} restricted cards leaked"
    print("\nSafety check, intern asking about restricted chapters:", result)

    # Leave a note, so Claude can check that the run finished.
    import datetime
    with open(os.path.join("data", "run_log.txt"), "a") as log:
        log.write(f"{datetime.datetime.now():%Y-%m-%d %H:%M} search.py finished: {len(tests)} test questions, safety check {result}\n")


if __name__ == "__main__":
    main()
