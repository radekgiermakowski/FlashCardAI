"""Test HF API with different models and auth patterns."""
import httpx
import time

TOKEN = ""
with open(".env") as f:
    for line in f:
        if line.startswith("HUGGINGFACE_API_TOKEN="):
            TOKEN = line.split("=", 1)[1].strip()

print(f"Token: {TOKEN[:10]}...{TOKEN[-5:]}")
print(f"Token length: {len(TOKEN)}")

# Try different models and URL formats
tests = [
    ("router (FLUX.1-schnell)", 
     "https://router.huggingface.co/hf-inference/models/black-forest-labs/FLUX.1-schnell"),
    ("router (SDXL)",
     "https://router.huggingface.co/hf-inference/models/stabilityai/stable-diffusion-xl-base-1.0"),
    ("router (SD 2.1)",
     "https://router.huggingface.co/hf-inference/models/stabilityai/stable-diffusion-2-1"),
]

for name, url in tests:
    print(f"\n{name}: {url}")
    t = time.time()
    try:
        r = httpx.post(
            url,
            headers={"Authorization": f"Bearer {TOKEN}"},
            json={"inputs": "a cute cat on a book"},
            timeout=60,
        )
        dur = time.time() - t
        print(f"  Status: {r.status_code} ({dur:.1f}s)")
        if r.status_code == 200:
            print(f"  Size: {len(r.content)} bytes - SUCCESS!")
        else:
            print(f"  Error: {r.text[:200]}")
    except Exception as e:
        print(f"  Exception: {e}")
