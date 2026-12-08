# build_index.py - Step 3a: prepare the "meaning search" (run once, takes about 20 minutes).
#
# Run it: open this file in VS Code, then Command+Shift+P, "Run Python File".
#
# Every card from Step 2 is turned into a list of 384 numbers (an "embedding")
# that captures what the card MEANS. Cards about similar ideas get similar numbers,
# so "how much did they earn" can find a card that says "net sales".
# The numbers are saved to data/index/, and search.py uses them.
# Run it again only if you re-run Step 2 (chunk_filings.py).
import json
import os
import time

import runhere  # noqa: F401  (run in this folder, with this project's Python)

import numpy as np
from fastembed import TextEmbedding

CHUNKS = os.path.join("data", "chunks.jsonl")
INDEX = os.path.join("data", "index")
MODELS = os.path.join("data", "models")         # downloaded AI models are kept here
EMBED_MODEL = "BAAI/bge-small-en-v1.5"          # small, free, runs on a normal laptop


def card_for_search(card):
    """The words we search over: the card's label line plus its text."""
    return card["context"] + "\n" + card["text"]


def main():
    with open(CHUNKS, encoding="utf-8") as f:
        cards = [json.loads(line) for line in f]
    print(f"Turning {len(cards)} cards into meaning numbers. This takes about 20 minutes on this Mac...")

    model = TextEmbedding(EMBED_MODEL, cache_dir=MODELS)
    start = time.time()
    vectors = []
    for n, vec in enumerate(model.embed((card_for_search(c) for c in cards), batch_size=32), 1):
        vectors.append(vec)
        if n % 500 == 0:
            print(f"  {n} of {len(cards)} cards done")
    vectors = np.array(vectors, dtype=np.float32)
    vectors /= np.linalg.norm(vectors, axis=1, keepdims=True)   # same length, so we can compare angles

    os.makedirs(INDEX, exist_ok=True)
    np.save(os.path.join(INDEX, "embeddings.npy"), vectors)
    with open(os.path.join(INDEX, "ids.json"), "w") as f:
        json.dump([c["id"] for c in cards], f)
    print(f"\nDone: {len(cards)} cards indexed in {time.time() - start:.0f} seconds. Saved to {INDEX}")


if __name__ == "__main__":
    main()
