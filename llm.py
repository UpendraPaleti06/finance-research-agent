# llm.py - the AI "brain" the agent talks to.
#
# Two brains, tried in this order:
#   1. Groq (fast, free online AI) - only if you put GROQ_API_KEY=... in the private file .env
#   2. Ollama on this Mac (free, private, slower) - always available as the backup
# Every call returns the text plus which brain answered, so we can see it.
import datetime
import json
import os
import time

import requests

GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"


def settings():
    """Read the private .env file into a dict."""
    values = {}
    if os.path.exists(".env"):
        with open(".env") as f:
            for line in f:
                if "=" in line and not line.lstrip().startswith("#"):
                    k, v = line.split("=", 1)
                    values[k.strip()] = v.strip().strip('"').strip("'")
    # On a cloud host (e.g. Streamlit Community Cloud) secrets arrive as environment variables instead.
    for key in ("GROQ_API_KEY", "GROQ_MODEL", "OLLAMA_MODEL"):
        if os.environ.get(key) and not values.get(key):
            values[key] = os.environ[key]
    return values


CFG = settings()
GROQ_KEY = CFG.get("GROQ_API_KEY", "")
GROQ_MODEL = CFG.get("GROQ_MODEL", "openai/gpt-oss-120b")
OLLAMA_MODEL = CFG.get("OLLAMA_MODEL", "qwen2.5:3b")


def chat(messages, schema=None):
    """Send messages to the AI. If schema is given, the reply must be JSON in that shape.
    Returns (reply_text, brain_name)."""
    if GROQ_KEY:
        try:
            return _groq(messages, schema), f"Groq {GROQ_MODEL}"
        except Exception as e:  # Groq down, out of free quota, no internet... use the Mac instead
            print(f"  (Groq failed: {str(e)[:80]}. Using the Mac's own AI instead.)")
    return _ollama(messages, schema), f"Ollama {OLLAMA_MODEL} on this Mac"


def _groq(messages, schema):
    body = {"model": GROQ_MODEL, "messages": messages, "temperature": 0}
    if schema:
        body["response_format"] = {"type": "json_object"}
        body["messages"] = messages[:-1] + [{
            "role": "user",
            "content": messages[-1]["content"] + "\nReply with JSON only, matching this schema: " + json.dumps(schema)}]
    start = time.time()
    r = requests.post(GROQ_URL, headers={"Authorization": f"Bearer {GROQ_KEY}"}, json=body, timeout=60)
    r.raise_for_status()
    data = r.json()
    use = data.get("usage", {})
    record(f"groq/{GROQ_MODEL}", use.get("prompt_tokens", 0), use.get("completion_tokens", 0), time.time() - start)
    return data["choices"][0]["message"]["content"]


def _ollama(messages, schema):
    body = {"model": OLLAMA_MODEL, "messages": messages, "stream": False,
            "options": {"temperature": 0, "num_ctx": 8192}, "keep_alive": "15m"}
    if schema:
        body["format"] = schema   # Ollama forces the reply into this JSON shape
    start = time.time()
    r = requests.post("http://localhost:11434/api/chat", json=body, timeout=600)
    r.raise_for_status()
    data = r.json()
    record(f"ollama/{OLLAMA_MODEL}", data.get("prompt_eval_count", 0), data.get("eval_count", 0), time.time() - start)
    return data["message"]["content"]


# Step 9, cost tracking: every AI call adds one line to data/usage.jsonl
# (when, which brain, tokens in, tokens out, seconds). cost_report.py turns it into money.
USAGE_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "usage.jsonl")


def record(brain, tokens_in, tokens_out, seconds):
    try:
        with open(USAGE_FILE, "a") as f:
            f.write(json.dumps({"time": datetime.datetime.now().isoformat(timespec="seconds"), "brain": brain,
                                "in": tokens_in, "out": tokens_out, "seconds": round(seconds, 2)}) + "\n")
    except OSError:
        pass   # a missed record must never stop an answer
