"""AI provider for HarmonAIz using Groq.
Reads the GROQ_API_KEY from .streamlit/secrets.toml or a pasted key.
Uses openai/gpt-oss-20b by default, with 120b as a fallback."""
import json
import os
import requests
import streamlit as st

GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
GROQ_MODELS = ["openai/gpt-oss-20b", "openai/gpt-oss-120b"]
TIMEOUT = 60


class AIError(Exception):
    def __init__(self, status, text=""):
        self.status = status
        self.text = text
        super().__init__(f"{status}: {text[:200]}")


def _secret(name):
    v = os.environ.get(name)
    if v:
        return v
    try:
        return st.secrets.get(name)
    except Exception:
        return None


def get_key():
    return st.session_state.get("pasted_key") or _secret("GROQ_API_KEY") or None


def provider_label():
    return "Groq"


def key_label():
    return "Paste a free Groq key (gsk_…)"


def missing_key_message():
    return ("The AI coach needs a free Groq API key. Add `GROQ_API_KEY = \"gsk_...\"` to "
            "`.streamlit/secrets.toml` and restart the app, or paste a key below for this visit only.")


@st.cache_resource
def _session():
    return requests.Session()


def _post(key, model, system, messages, max_tokens, stream):
    body = {"model": model, "max_tokens": max_tokens, "temperature": 0.6, "stream": stream,
            "messages": [{"role": "system", "content": system}, *messages]}
    if "gpt-oss" in model:
        body["reasoning_effort"] = "low"
        body["max_tokens"] = max_tokens + 400
    r = _session().post(GROQ_URL, headers={"Authorization": f"Bearer {key}"}, json=body, timeout=(5, TIMEOUT), stream=stream)
    if r.status_code != 200:
        raise AIError(r.status_code, r.text)
    return r


def _retry_with_next_model(e):
    return e.status in (400, 404, 429, 503)


def stream(system, messages, max_tokens=600, key=None):
    key = key or get_key()
    if not key:
        raise AIError(401, "No API key")
    last = None
    for model in GROQ_MODELS:
        got_text = False
        try:
            r = _post(key, model, system, messages, max_tokens, True)
            for raw in r.iter_lines(chunk_size=None):
                if isinstance(raw, bytes):
                    raw = raw.decode("utf-8", errors="replace")
                if not raw or not raw.startswith("data:"):
                    continue
                data = raw[5:].strip()
                if data == "[DONE]":
                    return
                try:
                    delta = json.loads(data)["choices"][0]["delta"].get("content")
                except (KeyError, IndexError, ValueError):
                    continue
                if delta:
                    got_text = True
                    yield delta
            return
        except AIError as e:
            if got_text or not _retry_with_next_model(e):
                raise
            last = e
    raise last or AIError(404, "No model available")


def with_placeholder(gen, ph):
    first = True
    try:
        for tok in gen:
            if first:
                ph.empty()
                first = False
            yield tok
    finally:
        if first:
            ph.empty()


def complete(system, user_text, max_tokens=500, key=None):
    key = key or get_key()
    if not key:
        raise AIError(401, "No API key")
    last = None
    for model in GROQ_MODELS:
        try:
            r = _post(key, model, system, [{"role": "user", "content": user_text}], max_tokens, False)
            return (r.json()["choices"][0]["message"].get("content") or "").strip()
        except AIError as e:
            if not _retry_with_next_model(e):
                raise
            last = e
    raise last or AIError(404, "No model available")


def is_auth_error(e):
    return isinstance(e, AIError) and e.status in (401, 403)


def _detail(e):
    try:
        msg = json.loads(e.text)["error"]["message"]
    except Exception:
        msg = " ".join((e.text or "").split())
    return f" (Provider said: {msg[:160]})" if msg else ""


def friendly_error(e):
    if isinstance(e, AIError):
        if e.status == 429:
            return "The free AI service is busy or you hit its rate limit. Wait a minute and try again."
        if e.status in (400, 404):
            return ("The AI model isn't available right now. Try again later." + _detail(e))
        if e.status >= 500:
            return "The AI service is having problems. Try again in a moment."
        return f"The AI service returned an error ({e.status})."
    if isinstance(e, requests.exceptions.Timeout):
        return "The AI service took too long to answer. Try again."
    if isinstance(e, requests.exceptions.ConnectionError):
        return "Couldn't reach the AI service. Check your internet connection."
    return f"Something went wrong with the AI coach: {e}"
