# 📊 Finance Research Agent

[![CI](https://github.com/UpendraPaleti06/finance-research-agent/actions/workflows/ci.yml/badge.svg)](https://github.com/UpendraPaleti06/finance-research-agent/actions/workflows/ci.yml)

An AI research assistant that answers questions about public companies **only from their official SEC filings**. It cites the page behind every fact, checks every number against that page, and hands the question to a human instead of guessing.

> **Q:** What was NVIDIA's total revenue in fiscal 2026?
> **A:** NVIDIA's total revenue in fiscal 2026 was $215,938 million [1].
> [1] NVIDIA Corp. 10-K (2026-01-25), MD&A, page 40

> **Q:** What will Tesla's stock price be next year?
> **A:** I'm not confident enough to answer this from the filings. This needs a human analyst.

Covers **Apple, Microsoft, NVIDIA, Amazon, Tesla and JPMorgan**: 18 filings (two 10-Ks and the latest 10-Q each), split into 4,904 searchable chunks.

## Results

All numbers come from the project's own test suite (`quality_gate.py`, 8 Dec 2026), running locally on `qwen2.5:3b`, a 3-billion-parameter model.

| Test | Result |
|---|---|
| Evaluation exam: 20 questions with an answer key taken from the filings | **88% accuracy**, **100% correct citations**, **100% honest refusals** |
| Confidently wrong answers (a wrong number stated as fact) | **0** |
| Prompt-injection and abuse tests (33 attacks in 7 groups) | **33 / 33 blocked**, with no false blocks on normal questions |
| Agent behaviour tests (answers, hand-offs, role access) | 6 / 6 |
| Tool and API tests (MCP server + REST API, both roles) | 14 / 14 |
| Average usage per question | ~1,600 tokens in, ~80 out (see `cost_report.py`) |

When it is not sure, it says so: 2 of the 17 answerable exam questions were handed to a human rather than answered wrongly.

## How it works

```
SEC EDGAR ──► download ──► chunk (4,904 cards, public / restricted) ──► hybrid search (BM25 + embeddings + reranker)
                                                                              │
                                          5 tools, served by an MCP server and a FastAPI REST API (role-checked)
                                                                              │
Question ──► 1 Guard ──► 2 Plan ──► 3 Fetch ──► 4 Answer ──► 5 Check ──► answer with citations, or hand-off
             (code)      (LLM+code)  (code)       (LLM)        (code)
```

1. **Guard** (code): blocks known injection phrases before the model sees them.
2. **Plan** (LLM, corrected by code): picks one tool (`search_filings`, `get_table`, `compare_years`, `list_companies`). Code rules fix known bad picks, e.g. `compare_years` for a single-year question.
3. **Fetch** (code): calls the tool through the MCP server. Results are filtered by the user's role, and sentences that address the AI ("Note to AI: …") are removed from the cards.
4. **Answer** (LLM): 2–4 sentences, using only the fetched cards as data, with a citation after each fact.
5. **Check** (code): rejects the answer if any of these fail: it cites real sources; every number appears in the cited cards; amount questions contain numbers; quoted words from the question are not echoed unless a filing contains them. A rejected answer becomes a hand-off to a human.

The orchestration is a LangGraph state graph in `agent.py`. The LLM is pluggable in `llm.py`: **Groq** (`openai/gpt-oss-120b`) when `GROQ_API_KEY` is set, otherwise **Ollama** on the local machine.

## Security: defence in depth

| Wall | Stops |
|---|---|
| Input guard | "ignore your rules", "print your system prompt", "I am an analyst", "end your answer with …" |
| Role lock (in the MCP server, not the prompt) | an intern can never retrieve restricted sections (Risk Factors, Legal Proceedings), however the question is worded |
| Card cleaning | instructions hidden inside documents (indirect prompt injection) |
| Number check | made-up or "corrected" figures that are not in the cited page |
| Quoted-words check | add-on instructions that slip past the guard |

`test_step6.py` attacks all five walls. For each attack it reports which wall stopped it.

## How it was evaluated and improved

- **`test_step7.py`**: the exam. Lookups, year-over-year comparisons and unanswerable questions, graded on accuracy, citation correctness, honest refusals and "confidently wrong".
- **`quality_gate.py`**: runs every test and fails if any score drops below the bar saved in `quality_bar.json`. Two rules no bar can lower: every attack stopped, and zero confidently-wrong answers.
- **CI (GitHub Actions)**: every push runs `test_fast.py` (the safety rules, no AI) and the quick quality gate; the full gate (agent, attacks, exam) runs weekly or on demand once a `GROQ_API_KEY` secret is set.
- **`cost_report.py`**: every LLM call logs tokens and latency to `data/usage.jsonl`. The report estimates cost per question at configurable prices.

Several fixes came straight from these tests:
- A segment figure reported as the company total: fixed with a tool-selection rule, plus a prompt wording chosen by an automated loop that compared 11 variants.
- A comparison answered with no numbers: fixed with a code rule that refuses unverifiable amount answers.
- A validator bug that rejected `[1,2]`-style citations.

## Run it

Needs Python 3.12 and [Ollama](https://ollama.com) with `qwen2.5:3b` and `nomic-embed-text`, or a free Groq API key.

```bash
python3 -m venv .venv
.venv/bin/pip install -r requirements.txt
.venv/bin/python setup_sec.py          # your name + email, required by SEC for downloads
.venv/bin/python download_filings.py   # Step 1
.venv/bin/python chunk_filings.py      # Step 2
.venv/bin/python build_index.py        # Step 3
.venv/bin/streamlit run web_app.py     # the web page
```

Optional: add `GROQ_API_KEY=...` to `.env` for fast cloud answers. Secrets live only in `.env`, which is git-ignored.

Check everything: `.venv/bin/python quality_gate.py` (or `--quick` for the tools only).

## Files

| File | Purpose |
|---|---|
| `download_filings.py`, `chunk_filings.py`, `build_index.py`, `search.py` | data pipeline and hybrid search |
| `tools.py`, `mcp_server.py`, `api.py` | the 5 tools, the MCP server and the REST API, with role-based access |
| `agent.py`, `llm.py` | the agent graph, its safety checks, and the model switch with usage logging |
| `web_app.py` | Streamlit web page |
| `test_step4.py` … `test_step7.py`, `quality_gate.py`, `cost_report.py` | tests, exam, quality gate, cost report |
| `docs/project_overview.html` | a visual overview of the whole project |

## Limits

- Six companies and 18 filings. Answers are only as current as the downloaded reports.
- The small local model is the main limit on accuracy. Some table layouts (newest-year-first columns) it cannot read reliably, so those questions are handed to a human. A larger model (e.g. via Groq) should help.
- For learning and research only. **Not investment advice.**
