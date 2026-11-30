"""Floating AI Coach: a round logo button on every page that opens a chat panel.
Memory lives only in the visitor's Streamlit session (nothing is saved to disk)."""
import base64
import threading
import uuid
from pathlib import Path

import streamlit as st

import ai
import coach_logic as cl

ASSETS = Path(__file__).parent / "assets"
STARTERS = ["What should I practice next?", "Why do I sing flat?", "How should I warm up?"]

# ---- Floating logo button: change these to resize it (pixels) ----
FAB_SIZE = 96          # desktop
FAB_SIZE_MOBILE = 72   # screens narrower than 640px

CSS = """
.st-key-coach_fab, .st-key-coach_fab_tip { position: fixed !important; __POS__ z-index: 999995; width: auto !important; min-width: 0 !important; }
.st-key-coach_fab [data-testid="stPopoverButton"], .st-key-coach_fab_tip [data-testid="stPopoverButton"],
.st-key-coach_fab [data-testid="stPopover"] > button, .st-key-coach_fab_tip [data-testid="stPopover"] > button {
    position: relative; width: __SIZE__px !important; height: __SIZE__px !important; min-height: 0 !important; padding: 0 !important;
    border: none !important; border-radius: 0 !important; box-shadow: none !important; font-size: 0 !important; overflow: visible !important;
    background: transparent url("__LOGO__") center / contain no-repeat !important;
    filter: drop-shadow(0 0 5px rgba(196,161,255,.8)) drop-shadow(0 0 12px rgba(168,85,247,.55));
    animation: coach-glow 2.8s ease-in-out infinite; transition: transform .15s; }
.st-key-coach_fab [data-testid="stPopoverButton"] *, .st-key-coach_fab_tip [data-testid="stPopoverButton"] *,
.st-key-coach_fab [data-testid="stPopover"] > button *, .st-key-coach_fab_tip [data-testid="stPopover"] > button * { display: none !important; }
.st-key-coach_fab [data-testid="stPopoverButton"]:hover, .st-key-coach_fab_tip [data-testid="stPopoverButton"]:hover,
.st-key-coach_fab [data-testid="stPopover"] > button:hover, .st-key-coach_fab_tip [data-testid="stPopover"] > button:hover,
.st-key-coach_fab [data-testid="stPopover"] > button:focus, .st-key-coach_fab_tip [data-testid="stPopover"] > button:focus,
.st-key-coach_fab [data-testid="stPopover"] > button:active, .st-key-coach_fab_tip [data-testid="stPopover"] > button:active {
    background-color: transparent !important; border: none !important; transform: scale(1.1); }
.st-key-coach_fab [data-testid="stPopover"] > button:focus-visible, .st-key-coach_fab_tip [data-testid="stPopover"] > button:focus-visible {
    outline: 2px solid #c4a1ff !important; outline-offset: 4px; }
@keyframes coach-glow {
  0%, 100% { filter: drop-shadow(0 0 5px rgba(196,161,255,.8)) drop-shadow(0 0 12px rgba(168,85,247,.55)); }
  50%      { filter: drop-shadow(0 0 9px rgba(216,180,254,1)) drop-shadow(0 0 24px rgba(168,85,247,.9)); } }
@media (prefers-reduced-motion: reduce) {
  .st-key-coach_fab [data-testid="stPopover"] > button, .st-key-coach_fab_tip [data-testid="stPopover"] > button { animation: none !important; } }
.st-key-coach_fab_tip [data-testid="stPopoverButton"]::after, .st-key-coach_fab_tip [data-testid="stPopover"] > button::after {
    content: ""; position: absolute; top: 8%; right: 8%; width: 16px; height: 16px; border-radius: 50%; background: #ec4899; border: 2px solid #1c1431; }
[data-testid="stPopoverBody"] { width: min(430px, calc(100vw - 24px)) !important; max-width: none !important; border: 1px solid #4b3a86 !important; border-radius: 18px !important; }
.coach-head { display: flex; align-items: center; gap: 10px; font-weight: 700; font-size: 1.05rem; margin-bottom: 4px; }
.coach-head img { width: 34px; height: 34px; border-radius: 50%; background: #f4f0ff; padding: 3px; }

/* --- NEW LAYOUT FIXES --- */
.st-key-coach_box { height: clamp(150px, calc(100vh - 430px), 340px) !important; height: clamp(150px, calc(100dvh - 430px), 340px) !important; }
/* The "Press Enter to submit form" hint sits inside the input and covers long text. The Send button is right there, so hide the hint (Enter still sends). */
.st-key-coach_input [data-testid="InputInstructions"] { display: none !important; }
.st-key-coach_input input { text-overflow: ellipsis; }
.st-key-coach_input { position: sticky; bottom: 0; z-index: 5; background: #1c1431; padding: 6px 0 2px; }
[data-testid="stPopoverBody"] { background: #1c1431; max-height: calc(100vh - 150px) !important; max-height: calc(100dvh - 150px) !important; }

@media (max-width: 640px) {
  .st-key-coach_fab [data-testid="stPopoverButton"], .st-key-coach_fab_tip [data-testid="stPopoverButton"],
  .st-key-coach_fab [data-testid="stPopover"] > button, .st-key-coach_fab_tip [data-testid="stPopover"] > button { width: __SIZE_M__px !important; height: __SIZE_M__px !important; } }
"""


@st.cache_resource
def _logo_uri():
    return "data:image/png;base64," + base64.b64encode((ASSETS / "coach_logo.png").read_bytes()).decode()


# ---------------------------------------------------------------- background replies
# The reply is generated in a background thread that does NOT depend on the script run. Streamlit stops a script run
# whenever the user clicks something else or changes page, which used to kill the streaming reply. Now the thread keeps
# going; every later run (on any page) picks the finished reply up and adds it to the chat.

@st.cache_resource
def _jobs():
    """Server-side store of replies being written, keyed by browser session. Survives reruns and page changes."""
    return {}


def _sid():
    return st.session_state.setdefault("_coach_sid", uuid.uuid4().hex)


def _job():
    sid = st.session_state.get("_coach_sid")
    return _jobs().get(sid) if sid else None


def _pending():
    j = _job()
    return bool(j and not j["done"])


def _start_job(msgs):
    """Start writing a reply in a background thread. Everything that needs st.session_state is read here, in the
    script thread, because the background thread cannot access it."""
    ss = st.session_state
    system = cl.SYSTEM.format(page=ss.get("_coach_page", "HarmonAIz"), session=cl.summarize_session(ss))
    key = ai.get_key()
    msgs = list(msgs)
    job = {"text": "", "done": False, "error": None}

    def run():
        try:
            for piece in ai.stream(system, msgs, max_tokens=600, key=key):
                job["text"] += piece
        except Exception as e:  # network, rate limit, bad key...
            job["error"] = e
        finally:
            job["done"] = True

    _jobs()[_sid()] = job
    threading.Thread(target=run, daemon=True).start()


def _collect():
    """If a background reply has finished, move it into the chat. Returns True if something was collected."""
    ss = st.session_state
    sid = ss.get("_coach_sid")
    job = _jobs().get(sid) if sid else None
    if not job or not job["done"]:
        return False
    _jobs().pop(sid, None)
    chat = ss.setdefault("coach_chat", [])
    if job["text"].strip():                       # a partial reply is kept even if the stream broke near the end
        chat.append({"role": "assistant", "content": job["text"]})
    else:
        if chat and chat[-1]["role"] == "user":   # no reply: take the question back, like before
            chat.pop()
        e = job["error"]
        if e is not None and ai.is_auth_error(e):
            ss.pop("pasted_key", None)
            ss["_coach_error"] = "The key was rejected. Check it and try again."
        else:
            ss["_coach_error"] = ai.friendly_error(e) if e is not None else "The coach sent an empty reply. Try again."
    return True


def _panel():
    """Runs as a fragment: typing and sending only rerun this panel, not the whole page.
    While a reply is being written it is wrapped with run_every=1 (see render_fab) so the text keeps updating."""
    ss = st.session_state
    if _collect():
        st.rerun(scope="app")           # reply finished while this panel was polling: leave polling mode
    chat = ss.setdefault("coach_chat", [])
    avatar = str(ASSETS / "coach_logo.png")
    st.markdown(f'<div class="coach-head"><img src="{_logo_uri()}" alt="">AI Vocal Coach</div>', unsafe_allow_html=True)

    if not ai.get_key():
        st.info(ai.missing_key_message())
        pasted = st.text_input(ai.key_label(), type="password", key="coach_key_input")
        if pasted:
            ss["pasted_key"] = pasted
            st.rerun(scope="app")
        return

    pending = _pending()
    question = None
    latest = cl.latest_result(ss)
    seen = ss.setdefault("_coach_seen", set())

    # Tip card, starters and messages all live INSIDE the scrolling box, so the input below never moves
    box = st.container(height=340, border=False, key="coach_box")
    with box:
        if latest and latest[0] not in seen:
            with st.container(border=True):
                st.caption("Coach tip about your last run")
                st.write(cl.quick_tip(latest[1]))
                b1, b2 = st.columns(2)
                if b1.button("Explain more", key="coach_more", use_container_width=True, disabled=pending):
                    seen.add(latest[0])
                    question = "Explain my last result and tell me what to practice next."
                if b2.button("Got it", key="coach_ok", use_container_width=True):
                    seen.add(latest[0])
                    st.rerun(scope="fragment")

        if not chat:
            st.caption("Ask me anything about singing. I can see the results from this visit.")
            if question is None:
                for i, q in enumerate(STARTERS):
                    if st.button(q, key=f"coach_s{i}", use_container_width=True, disabled=pending):
                        question = q

        for m in chat:
            with st.chat_message(m["role"], avatar=avatar if m["role"] == "assistant" else None):
                st.markdown(m["content"])

        job = _job()
        if job and not job["done"]:       # the reply that is being written right now (may be partly there)
            with st.chat_message("assistant", avatar=avatar):
                if job["text"]:
                    st.markdown(job["text"] + " ▌")
                else:
                    st.caption("Thinking…")
        elif ss.get("_coach_error"):
            st.error(ss["_coach_error"])

    with st.container(key="coach_input"):
        with st.form("coach_form", clear_on_submit=True, border=False):
            c1, c2 = st.columns([5, 1.4], vertical_alignment="bottom")
            typed = c1.text_input("Message", placeholder="Ask your vocal coach…", label_visibility="collapsed")
            sent = c2.form_submit_button("Send", use_container_width=True, disabled=pending)
    if sent and typed.strip():
        question = typed.strip()

    if question and not pending:
        ss.pop("_coach_error", None)
        chat.append({"role": "user", "content": question})
        msgs = chat[-20:]
        while msgs and msgs[0]["role"] != "user":
            msgs = msgs[1:]
        _start_job(msgs)
        st.rerun(scope="app")             # re-render with polling switched on

    if (chat or pending) and st.button("New chat", key="coach_clear"):
        _jobs().pop(ss.get("_coach_sid"), None)     # a reply still being written is thrown away
        ss["coach_chat"] = []
        ss.pop("_coach_error", None)
        st.rerun(scope="app")
    st.caption("AI can make mistakes. Not medical advice. Messages are sent to an online AI service; nothing is stored after your visit.")


def render_fab(page):
    st.session_state["_coach_page"] = page
    _collect()                            # a reply finished while the user was elsewhere: add it to the chat now
    if page == "AI Vocal Coach":      # this page has its own chat; the floating button would cover its send button
        return

    # FIXED: Always place at bottom right
    pos = "bottom: 24px; right: 24px;"

    st.markdown("<style>" + CSS.replace("__POS__", pos).replace("__LOGO__", _logo_uri())
                                             .replace("__SIZE_M__", str(FAB_SIZE_MOBILE)).replace("__SIZE__", str(FAB_SIZE)) + "</style>", unsafe_allow_html=True)
    latest = cl.latest_result(st.session_state)
    has_tip = bool(latest and latest[0] not in st.session_state.get("_coach_seen", set()))
    # While a reply is being written the panel polls once a second; otherwise it does not poll at all.
    panel = st.fragment(_panel, run_every=1) if _pending() else st.fragment(_panel)
    with st.container(key="coach_fab_tip" if has_tip else "coach_fab"):
        with st.popover("Coach", help="Ask the AI Coach"):
            panel()