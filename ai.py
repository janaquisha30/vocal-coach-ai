"""AI provider for HarmonAIz (free tiers): Groq or Hugging Face, both via OpenAI-style chat endpoints.

Keys are read, in this order, from: a key pasted into the app (session only), then
.streamlit/secrets.toml or environment variables.
    GROQ_API_KEY = "gsk_..."            (preferred, free: https://console.groq.com)
    HF_TOKEN = "hf_..."                 (fallback, free: https://huggingface.co/settings/tokens)
    HARMONAIZ_GROQ_MODEL = "..."        (optional)
    HARMONAIZ_HF_MODEL = "..."          (optional, see check_hf.py)
Run check_groq.py / check_hf.py to test a key.

Free-tier models get retired from time to time (Groq shut down llama-3.3-70b-versatile and llama-3.1-8b-instant on
16 Aug 2026). If every listed model is refused, the provider's own model list is asked and the best chat model found is used,
so the coach keeps working without a code change.
"""
import json
import os
import re

import requests
import streamlit as st

GROQ_URL = "https://api.groq.com/openai/v1/chat/completions"
HF_URL = "https://router.huggingface.co/v1/chat/completions"
GROQ_MODELS = ["openai/gpt-oss-20b", "openai/gpt-oss-120b"]  # first is preferred (fast), second is the fallback (smarter, slower)
HF_DEFAULT = "Qwen/Qwen2.5-7B-Instruct"
HF_FALLBACKS = ["meta-llama/Llama-3.1-8B-Instruct", "Qwen/Qwen2.5-72B-Instruct", "openai/gpt-oss-20b", "Qwen/Qwen3-8B"]
GROQ_MODELS_URL = "https://api.groq.com/openai/v1/models"
HF_MODELS_URL = "https://router.huggingface.co/v1/models"
# used only when discovering models from the provider: what to skip, and what to try first
_SKIP = re.compile(r"whisper|tts|guard|safeguard|orpheus|embed|compound|playai|vision|-vl|vl-|transcri|flux|diffusion|image", re.I)
_PREFER = ["gpt-oss-120b", "gpt-oss-20b", "qwen3", "llama-3.3", "llama-3.1-8b", "qwen2.5-7b", "llama-4", "llama"]
TIMEOUT = 60


class AIError(Exception):
    def __init__(self, status, text=""):
        self.status = status
        self.text = text
        super().__init__(f"{status}: {text[:200]}")


# ---------------------------------------------------------------- keys
def _secret(name):
    v = os.environ.get(name)
    if v:
        return v
    try:
        return st.secrets.get(name)
    except Exception:  # no secrets file
        return None


def get_key():
    return st.session_state.get("pasted_key") or _secret("GROQ_API_KEY") or _secret("HF_TOKEN") or None


def _provider(key):
    return "hf" if str(key).startswith("hf_") else "groq"


def provider_label():
    key = get_key()
    return "Hugging Face" if key and _provider(key) == "hf" else "Groq"


def key_label():
    return "Paste a free Groq key (gsk_…) or Hugging Face token (hf_…)"


def missing_key_message():
    return ("The AI coach needs a free API key. Add `GROQ_API_KEY = \"gsk_...\"` (or `HF_TOKEN = \"hf_...\"`) to "
            "`.streamlit/secrets.toml` and restart the app, or paste a key below for this visit only.")


# ---------------------------------------------------------------- requests
def _configured(key):
    """Models named in the code or in secrets.toml, best first."""
    if _provider(key) == "hf":
        first = _secret("HARMONAIZ_HF_MODEL") or HF_DEFAULT
        return list(dict.fromkeys([first, *HF_FALLBACKS]))
    first = _secret("HARMONAIZ_GROQ_MODEL")
    return list(dict.fromkeys(([first] if first else []) + GROQ_MODELS))


@st.cache_data(ttl=1800, show_spinner=False)
def _discover(provider, key):
    """Ask the provider which chat models it offers right now (used only when the listed ones were refused)."""
    try:
        r = requests.get(HF_MODELS_URL if provider == "hf" else GROQ_MODELS_URL,
                         headers={"Authorization": f"Bearer {key}"}, timeout=15)
        ids = [m["id"] for m in r.json().get("data", []) if isinstance(m.get("id"), str)] if r.status_code == 200 else []
    except Exception:
        return []
    ids = [i for i in ids if not _SKIP.search(i)]
    ids.sort(key=lambda i: next((n for n, p in enumerate(_PREFER) if p in i.lower()), len(_PREFER)))
    return ids[:4]


def _iter_models(key):
    """The configured models first; the provider's own list only if we get that far."""
    seen = set()
    for m in _configured(key):
        seen.add(m)
        yield m
    for m in _discover(_provider(key), key):
        if m not in seen:
            seen.add(m)
            yield m


@st.cache_resource
def _session():
    """One shared HTTP session: the HTTPS connection is kept alive, so only the first message pays the TLS handshake."""
    return requests.Session()


def _post(key, model, system, messages, max_tokens, stream):
    url = HF_URL if _provider(key) == "hf" else GROQ_URL
    body = {"model": model, "max_tokens": max_tokens, "temperature": 0.6, "stream": stream,
            "messages": [{"role": "system", "content": system}, *messages]}
    if _provider(key) == "groq" and "gpt-oss" in model:
        # gpt-oss "thinks" first and the thinking counts toward max_tokens: keep it short and leave room for the answer
        body["reasoning_effort"] = "low"
        body["max_tokens"] = max_tokens + 400
    r = _session().post(url, headers={"Authorization": f"Bearer {key}"}, json=body, timeout=(5, TIMEOUT), stream=stream)
    if r.status_code != 200:
        raise AIError(r.status_code, r.text)
    return r


def _retry_with_next_model(e):
    # model unavailable / retired / rate-limited on this model: try the next one
    return e.status in (400, 404, 429, 503)


def stream(system, messages, max_tokens=600, key=None):
    """Yield the reply text piece by piece. `key`: pass it when calling from a background thread."""
    key = key or get_key()
    if not key:
        raise AIError(401, "No API key")
    last = None
    for model in _iter_models(key):
        got_text = False
        try:
            r = _post(key, model, system, messages, max_tokens, True)
            for raw in r.iter_lines(chunk_size=None):   # chunk_size=None: hand over each streamed event as it arrives; raw bytes: decode as UTF-8 ourselves (requests would guess Latin-1)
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
    """Clear the "Thinking…" placeholder `ph` as soon as the first token arrives (or when the stream fails)."""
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
    """One-shot (non-streaming) reply as a string."""
    key = key or get_key()
    if not key:
        raise AIError(401, "No API key")
    last = None
    for model in _iter_models(key):
        try:
            r = _post(key, model, system, [{"role": "user", "content": user_text}], max_tokens, False)
            return (r.json()["choices"][0]["message"].get("content") or "").strip()
        except AIError as e:
            if not _retry_with_next_model(e):
                raise
            last = e
    raise last or AIError(404, "No model available")


# ---------------------------------------------------------------- errors
def is_auth_error(e):
    return isinstance(e, AIError) and e.status in (401, 403)


def _detail(e):
    """What the provider actually said (short), so a refused model can be diagnosed."""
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
            return ("The AI model isn't available right now. Try again later or set a different model in secrets.toml."
                    + _detail(e))
        if e.status >= 500:
            return "The AI service is having problems. Try again in a moment."
        return f"The AI service returned an error ({e.status})."
    if isinstance(e, requests.exceptions.Timeout):
        return "The AI service took too long to answer. Try again."
    if isinstance(e, requests.exceptions.ConnectionError):
        return "Couldn't reach the AI service. Check your internet connection."
    return f"Something went wrong with the AI coach: {e}"