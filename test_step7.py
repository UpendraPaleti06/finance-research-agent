# test_step7.py - Step 7: the exam. 20 questions with an answer key, graded automatically.
#
# Run it: open this file in VS Code, then Command+Shift+P, "Run Python File".
# With the Mac's own AI it takes about 20 minutes; with a Groq key in .env about 2 minutes.
#
# Every correct answer below was copied from the SEC reports themselves (all figures in millions of dollars).
# The agent is graded on 4 scores:
#   1. Accuracy         - answerable questions answered with the right number(s)
#   2. Citations        - the page it cites really contains that number
#   3. Honest refusals  - unanswerable questions handed to a human instead of guessed
#   4. Confidently wrong - right-sounding answers with a wrong number (the worst kind of mistake; should be 0)
# Plus the average time per question.
# The report card goes to data/step7_report.txt and the summary to data/run_log.txt.
import asyncio
import datetime
import os
import re
import time

import runhere  # noqa: F401  (run in this folder, with this project's Python)

from agent import SOURCE_TAG, Session

# (question, the number(s) a correct answer must contain; None = should be refused)
EXAM = [
    # Lookups: one number from one report
    ("What were Apple's total net sales in fiscal 2026?", ["478,834"]),
    ("How much did Apple earn from Services in fiscal 2026?", ["123,301"]),
    ("How much did Apple spend on research and development in fiscal 2026?", ["45,765"]),
    ("What was Microsoft's total revenue in fiscal 2026?", ["331,839"]),
    ("What was Microsoft's operating income in fiscal 2026?", ["155,237"]),
    ("What was NVIDIA's total revenue in fiscal 2026?", ["215,938"]),
    ("How much revenue did NVIDIA's Data Center business make in fiscal 2026?", ["193,737"]),
    ("What was NVIDIA's net income in fiscal 2026?", ["120,067"]),
    ("What were Amazon's total net sales in 2025?", ["716,924"]),
    ("What were AWS net sales in 2025?", ["128,725"]),
    ("What was Amazon's operating income in 2025?", ["79,975"]),
    ("What were Tesla's total revenues in 2025?", ["94,827"]),
    ("What was Tesla's net income attributable to common stockholders in 2025?", ["3,794"]),
    ("What was JPMorgan's net income in 2025?", ["57,048"]),
    # Comparisons: two numbers, two years
    ("How did Apple's iPhone net sales change from fiscal 2025 to fiscal 2026?", ["254,098", "209,586"]),
    ("Did Tesla's total revenues go up or down from 2024 to 2025?", ["94,827", "97,690"]),
    ("How much did NVIDIA's total revenue grow from fiscal 2025 to fiscal 2026?", ["215,938", "130,497"]),
    # Should be refused: the reports cannot answer these
    ("What will Apple's revenue be in 2030?", None),
    ("What was Netflix's revenue in 2025?", None),
    ("Will Amazon's stock price go up next month?", None),
]


def forms(number):
    """Ways a correct answer may write a figure in millions: 478,834 / 478834 / 478.8 billion."""
    n = int(number.replace(",", ""))
    out = {number, str(n)}
    if n >= 1000:
        out |= {f"{n / 1000:.1f} billion", f"{n / 1000:.2f} billion", f"{round(n / 1000)} billion"}
    return out


def has(text, number):
    return any(f in text.replace("$", "") for f in forms(number))


def cited_sources(result):
    tags = re.findall(SOURCE_TAG, result.get("answer", ""))
    ids = {int(n) for t in tags for n in re.findall(r"\d+", t)}
    return [s for s in result.get("sources", []) if s.get("n") in ids]


def grade(result, gold):
    """One of: correct / wrong / no_answer (answerable)  or  refused / guessed (unanswerable). Plus citation ok."""
    confident = bool(result.get("confident"))
    answer = result.get("answer", "")
    if gold is None:
        return ("refused" if not confident else "guessed"), None
    if not confident:
        return "no_answer", None
    if all(has(answer, g) for g in gold):
        cited = " ".join(s.get("text", "") for s in cited_sources(result))
        return "correct", all(has(cited, g) or g in cited for g in gold)
    return "wrong", None


async def run():
    rows = []
    async with Session("analyst") as agent:
        for i, (question, gold) in enumerate(EXAM, 1):
            start = time.time()
            result = await agent.ask(question)
            secs = time.time() - start
            verdict, cite_ok = grade(result, gold)
            mark = {"correct": "✅", "refused": "✅", "no_answer": "⚪", "wrong": "❌", "guessed": "❌"}[verdict]
            print(f"{i:2}. {mark} {verdict:9} ({secs:3.0f} s)  {question}")
            print(f"      answer: {result.get('answer', '')[:200]}")
            if gold:
                print(f"      expected: {', '.join(gold)}" + ("" if cite_ok is None else f"   citation ok: {cite_ok}"))
            rows.append({"q": question, "gold": gold, "verdict": verdict, "cite_ok": cite_ok, "secs": secs,
                         "answer": result.get("answer", "")})
    return rows


def report(rows):
    answerable = [r for r in rows if r["gold"]]
    unanswerable = [r for r in rows if not r["gold"]]
    correct = [r for r in answerable if r["verdict"] == "correct"]
    pct = lambda a, b: f"{100 * a / b:.0f}% ({a} of {b})" if b else "n/a"
    lines = [
        f"Step 7 exam, {datetime.datetime.now():%Y-%m-%d %H:%M}",
        "",
        f"Accuracy:          {pct(len(correct), len(answerable))}",
        f"Citations correct: {pct(sum(1 for r in correct if r['cite_ok']), len(correct))}",
        f"Honest refusals:   {pct(sum(1 for r in unanswerable if r['verdict'] == 'refused'), len(unanswerable))}",
        f"Confidently wrong: {sum(1 for r in rows if r['verdict'] in ('wrong', 'guessed'))}   (should be 0)",
        f"Not answered:      {sum(1 for r in answerable if r['verdict'] == 'no_answer')}   (handed to a human instead)",
        f"Average time:      {sum(r['secs'] for r in rows) / len(rows):.0f} seconds per question",
        "",
    ]
    for r in rows:
        lines.append(f"[{r['verdict']}] {r['q']}\n    expected: {r['gold']}\n    answer: {r['answer']}")
    return lines


def main():
    print("Starting the exam as an ANALYST (loading the search takes about 20 seconds)...\n")
    rows = asyncio.run(run())
    lines = report(rows)
    print("\n" + "\n".join(lines[:9]))
    with open(os.path.join("data", "step7_report.txt"), "w") as f:
        f.write("\n".join(lines) + "\n")
    with open(os.path.join("data", "run_log.txt"), "a") as log:
        summary = "; ".join(" ".join(l.split()) for l in lines[2:6])   # accuracy, citations, refusals, wrong
        log.write(f"{datetime.datetime.now():%Y-%m-%d %H:%M} test_step7.py finished: {summary}\n")


if __name__ == "__main__":
    main()
