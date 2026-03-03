"""Quick test: generate with image."""
import httpx
import time

t = time.time()
r = httpx.post("http://127.0.0.1:8000/api/cards/generate", json={
    "phrase": "spill the beans",
    "generate_image": True,
}, timeout=30)
dur = time.time() - t
d = r.json()

print(f"Status: {r.status_code} ({dur:.1f}s)")
print(f"Explanation: {d.get('explanation', 'MISSING')}")
print(f"Example: {d.get('example_sentence', 'MISSING')}")

iu = d.get("image_url", "")
if iu.startswith("data:image/jpeg;base64,"):
    print(f"Image: YES! base64 data URL, {len(iu)//1024} KB")
elif iu:
    print(f"Image: unexpected format: {iu[:50]}")
else:
    print("Image: EMPTY/MISSING")
