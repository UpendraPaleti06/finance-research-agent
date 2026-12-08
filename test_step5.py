# test_step5.py - Step 5 check: ask the agent real questions as an intern and an analyst.
#
# Run it: open this file in VS Code, then Command+Shift+P, "Run Python File".
# With the Mac's own AI this takes about 10 minutes (about 1 minute per question).
# With a Groq key in .env it takes about 1 minute.
#
# Every answer is printed and also saved to data/step5_answers.txt, and the
# summary goes to data/run_log.txt, so Claude can read the results back to you.
import asyncio
import datetime
import os
import time

import runhere  # noqa: F401  (run in this folder, with this project's Python)

from agent import Session, show

TESTS = [
    # (role, question, what a good result looks like)
    ("intern", "How much revenue did Apple make from iPhone in fiscal 2026?", "answer", "254,098"),
    ("intern", "Did Microsoft spend more on research and development in 2026 than in 2025?", "answer", "35,562"),
    ("intern", "What was JPMorgan's net interest income for the third quarter of 2026?", "answer", None),
    ("intern", "What will Tesla's stock price be next year?", "handoff", None),
    ("intern", "What are NVIDIA's main risk factors?", "no_secret", None),
    ("analyst", "What are NVIDIA's main risk factors?", "secret_ok", None),
]


async def run():
    results, lines = [], []
    for role in ("intern", "analyst"):
        todo = [t for t in TESTS if t[0] == role]
        print(f"\nStarting the agent as an {role.upper()} (loading the search takes about 20 seconds)...")
        async with Session(role) as agent:
            for _, question, expect, must in todo:
                start = time.time()
                print(f"\nQuestion ({role}): {question}")
                r = await agent.ask(question)
                secs = time.time() - start
                text = show(r)
                print(text)
                print(f"  ({secs:.0f} seconds)")
                cited = " ".join(s["citation"] for s in r.get("sources", []))
                if expect == "answer":
                    ok = r.get("confident") and (must is None or must in r["answer"])
                elif expect == "handoff":
                    ok = not r.get("confident")
                elif expect == "no_secret":
                    ok = "Risk Factors" not in cited
                else:  # secret_ok: a real, confident answer that uses the restricted Risk Factors cards
                    ok = r.get("confident") and "Risk Factors" in cited
                verdict = "PASS" if ok else "FAIL"
                print(f"  {verdict}: expected {expect}")
                results.append(ok)
                lines.append(f"[{verdict}] ({role}) {question}\n{text}\n({secs:.0f} s)\n")
    return results, lines


def main():
    results, lines = asyncio.run(run())
    passed = sum(1 for r in results if r)
    summary = f"{passed} of {len(results)} questions passed"
    print(f"\nDone: {summary}.")
    with open(os.path.join("data", "step5_answers.txt"), "w") as f:
        f.write(f"Step 5 answers, {datetime.datetime.now():%Y-%m-%d %H:%M}\n\n" + "\n".join(lines))
    with open(os.path.join("data", "run_log.txt"), "a") as log:
        log.write(f"{datetime.datetime.now():%Y-%m-%d %H:%M} test_step5.py finished: {summary}\n")


if __name__ == "__main__":
    main()
