# cost_report.py - Step 9: what does the agent cost to run?
#
# Every AI call is recorded in data/usage.jsonl by llm.py (tokens in, tokens out, seconds).
# This report adds them up and shows what the same work would cost on paid AI services.
# Run it (in Terminal, inside this folder):  .venv/bin/python cost_report.py
#
# Tokens are pieces of words (about 3/4 of a word each). AI services charge per million tokens,
# with a different price for tokens IN (our question + report pages) and tokens OUT (the answer).
import collections
import json
import os

import runhere  # noqa: F401  (run in this folder, with this project's Python)

from llm import USAGE_FILE

# Example list prices in US dollars per 1 million tokens (in, out). Prices change:
# check each provider's pricing page and edit these numbers before quoting them anywhere.
PRICES = {
    "Mac's own AI (Ollama)":     (0.00, 0.00),
    "Groq gpt-oss-120b":         (0.15, 0.60),
    "a small paid model":        (0.15, 0.60),
    "a large paid model":        (3.00, 15.00),
}
CALLS_PER_QUESTION = 2   # the agent asks the AI twice per question: once to plan, once to answer


def main():
    if not os.path.exists(USAGE_FILE):
        print("No usage recorded yet. Ask the agent some questions (or run a test), then run this again.")
        return
    rows = [json.loads(line) for line in open(USAGE_FILE) if line.strip()]
    tin = sum(r["in"] for r in rows)
    tout = sum(r["out"] for r in rows)
    secs = sum(r["seconds"] for r in rows)
    questions = max(1, len(rows) // CALLS_PER_QUESTION)

    print(f"AI calls recorded: {len(rows)} (about {questions} questions)   from {rows[0]['time']} to {rows[-1]['time']}\n")
    print("By brain:")
    by = collections.defaultdict(lambda: [0, 0, 0, 0.0])
    for r in rows:
        b = by[r["brain"]]
        b[0] += 1; b[1] += r["in"]; b[2] += r["out"]; b[3] += r["seconds"]
    for brain, (n, i, o, s) in by.items():
        print(f"  {brain:28} {n:5} calls  {i:>9,} tokens in  {o:>8,} out  {s / n:5.1f} s per call")

    print(f"\nPer question (average): {tin / questions:,.0f} tokens in, {tout / questions:,.0f} tokens out, "
          f"{secs / questions:.0f} seconds")
    print("\nWhat this would cost elsewhere (example prices, see the note in this file):")
    print(f"  {'':28} {'all recorded':>14} {'per question':>14} {'1,000 questions':>16}")
    for name, (p_in, p_out) in PRICES.items():
        total = tin / 1e6 * p_in + tout / 1e6 * p_out
        per_q = total / questions
        print(f"  {name:28} ${total:>13.4f} ${per_q:>13.5f} ${per_q * 1000:>15.2f}")
    print("\nTip: tokens IN are most of the cost (the report pages we send). Fewer or shorter pages = cheaper.")


if __name__ == "__main__":
    main()
