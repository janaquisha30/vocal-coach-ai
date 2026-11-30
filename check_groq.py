"""Run: python check_groq.py   (from the harmonaiz folder)
Checks your GROQ_API_KEY and lists the models it can use."""
import os
import sys
from pathlib import Path

import requests

key = os.environ.get("GROQ_API_KEY")
if not key:
    f = Path(__file__).parent / ".streamlit" / "secrets.toml"
    if f.exists():
        for line in f.read_text().splitlines():
            if line.strip().startswith("GROQ_API_KEY"):
                key = line.split("=", 1)[1].strip().strip("\"'")
if not key or not key.startswith("gsk_"):
    sys.exit("No gsk_ key found. Set GROQ_API_KEY or fill .streamlit/secrets.toml.")

r = requests.get("https://api.groq.com/openai/v1/models", headers={"Authorization": f"Bearer {key}"}, timeout=20)
if r.status_code != 200:
    sys.exit(f"Groq answered {r.status_code}: {r.text[:200]}")
ids = sorted(m["id"] for m in r.json()["data"])
print("Models available to your key:")
for i in ids:
    print("  ", i)

print("\nTesting a tiny request...")
# llama-3.3-70b-versatile and llama-3.1-8b-instant were retired by Groq on 16 Aug 2026
for m in ["openai/gpt-oss-120b", "openai/gpt-oss-20b"]:
    if m in ids:
        t = requests.post("https://api.groq.com/openai/v1/chat/completions",
                          headers={"Authorization": f"Bearer {key}"}, timeout=30,
                          json={"model": m, "max_tokens": 5, "messages": [{"role": "user", "content": "Say hi"}]})
        print(f"{m}: {t.status_code} {t.text[:120] if t.status_code != 200 else 'OK'}")
        break