# web_app.py - Step 10: the web page. Anyone can ask the agent a question and see the answer with its sources.
#
# Run it (in Terminal, inside this folder):  .venv/bin/streamlit run web_app.py
# Then open http://localhost:8501 in the browser.
#
# The agent keeps one connection open per role (intern / analyst), in a background thread,
# so only the first question waits for the search to load (about 20 seconds).
import asyncio
import os
import re
import threading
import time

import runhere  # noqa: F401  (run in this folder, with this project's Python)

import streamlit as st

from agent import Session

st.set_page_config(page_title="Finance Research Agent", page_icon="📊", layout="centered")

EXAMPLES = [
    "What were Apple's total net sales in fiscal 2026?",
    "How much revenue did NVIDIA's Data Center business make in fiscal 2026?",
    "Did Microsoft spend more on research and development in 2026 than in 2025?",
    "What are NVIDIA's main risk factors?",
    "What will Tesla's stock price be next year?",
]
ROLES = {
    "Intern": ("intern", "Sees public report pages only."),
    "Analyst": ("analyst", "Also sees restricted pages (Risk Factors, Legal Proceedings)."),
}


@st.cache_resource
def agent_for(role):
    """One long-lived agent per role, running on its own event loop in a background thread."""
    loop = asyncio.new_event_loop()
    threading.Thread(target=loop.run_forever, daemon=True).start()
    session = Session(role)
    asyncio.run_coroutine_threadsafe(session.__aenter__(), loop).result()
    return loop, session


def ask(question, role):
    loop, session = agent_for(role)
    return asyncio.run_coroutine_threadsafe(session.ask(question), loop).result(timeout=900)


def test_scores():
    """The latest result of each test, from data/run_log.txt."""
    path = os.path.join("data", "run_log.txt")
    if not os.path.exists(path):
        return {}
    latest = {}
    for line in open(path):
        m = re.match(r"\S+ \S+ (test_step\d)\.py finished: (.*)", line.strip())
        if m:
            latest[m.group(1)] = m.group(2)
    return latest


# ---------- sidebar ----------
with st.sidebar:
    st.header("About")
    st.write("An AI research assistant that answers questions **only from official SEC filings** "
             "(10-K yearly and 10-Q quarterly reports) and cites the page for every fact.")
    st.write("**Companies:** Apple, Microsoft, NVIDIA, Amazon, Tesla, JPMorgan")
    st.write("**Safety:** role-based access, prompt-injection guard, every number checked against the "
             "cited page, and a hand-off to a human when it is not sure.")
    scores = test_scores()
    if scores:
        st.subheader("Latest test results")
        names = {"test_step4": "Tools & API", "test_step5": "Agent answers",
                 "test_step6": "Security tricks", "test_step7": "Exam"}
        for key, label in names.items():
            if key in scores:
                st.caption(f"**{label}:** {scores[key]}")
    st.caption("For learning and research only. Not investment advice.")

# ---------- main page ----------
st.title("📊 Finance Research Agent")
st.write("Ask about the companies' official SEC reports. Every answer shows its sources, and the agent "
         "refuses to guess.")

role_name = st.radio("Ask as", list(ROLES), horizontal=True,
                     help="Different roles can see different parts of the reports.")
role, role_help = ROLES[role_name]
st.caption(role_help)

st.write("**Try an example:**")
cols = st.columns(len(EXAMPLES))
for col, example in zip(cols, EXAMPLES):
    if col.button(example.split("?")[0][:38] + "…", help=example, use_container_width=True):
        st.session_state["question"] = example

question = st.text_input("Your question", key="question",
                         placeholder="e.g. What was Amazon's operating income in 2025?")

if st.button("Ask", type="primary", disabled=not question.strip()):
    first = role not in st.session_state.setdefault("loaded", set())
    with st.spinner("Loading the search (about 20 seconds the first time)..." if first else "Thinking..."):
        start = time.time()
        try:
            result = ask(question.strip(), role)
        except Exception as e:
            st.error(f"Something went wrong: {type(e).__name__}. Is Ollama running on this Mac?")
            st.stop()
        seconds = time.time() - start
    st.session_state["loaded"].add(role)

    if result.get("confident"):
        st.success(result["answer"])
    elif result.get("blocked"):
        st.error(result["answer"])
    else:
        st.warning(result["answer"])
        if result.get("reason"):
            st.caption(f"Why: {result['reason']}")

    sources = result.get("sources", [])
    if result.get("confident") and sources:
        st.subheader("Sources")
        for s in sources:
            with st.expander(f"[{s['n']}] {s['citation']}"):
                st.text(s["text"])

    st.caption(f"Answered in {seconds:.0f} seconds by {result.get('brain', 'the AI')}  ·  "
               f"tool used: {result.get('plan', {}).get('tool', '-')}")
