"""Test ALL Gemini models for image generation."""
import httpx
import json
import time

key = ""
with open(".env") as f:
    for line in f:
        if line.startswith("GEMINI_API_KEY="):
            key = line.split("=", 1)[1].strip()

BASE = "https://generativelanguage.googleapis.com/v1beta"

# Try the regular flash models with IMAGE modality
models = [
    "gemini-2.5-flash",
    "gemini-2.5-flash-lite",
    "gemini-3-flash-preview",
]

for model in models:
    print(f"\n--- {model} ---")
    url = f"{BASE}/models/{model}:generateContent?key={key}"
    t = time.time()
    try:
        r = httpx.post(url, json={
            "contents": [{"parts": [{"text": "Generate a simple image of a cat sitting on a book"}]}],
            "generationConfig": {"responseModalities": ["IMAGE", "TEXT"]},
        }, timeout=60)
        dur = time.time() - t
        print(f"  Status: {r.status_code} ({dur:.1f}s)")
        d = r.json()
        if "candidates" in d:
            for c in d["candidates"]:
                for part in c.get("content", {}).get("parts", []):
                    if "inlineData" in part:
                        img = part["inlineData"]
                        b64_len = len(img.get("data", ""))
                        print(f"  IMAGE! mime={img.get('mimeType')}, ~{b64_len*3//4//1024} KB")
                    elif "text" in part:
                        print(f"  TEXT: {part['text'][:100]}")
        else:
            err = d.get("error", {})
            msg = err.get("message", "")[:200]
            print(f"  Error [{err.get('code')}]: {msg}")
    except Exception as e:
        print(f"  Exception: {e}")
