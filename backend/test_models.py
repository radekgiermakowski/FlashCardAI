"""List available Gemini models with image support."""
import httpx

key = ""
with open(".env") as f:
    for line in f:
        if line.startswith("GEMINI_API_KEY="):
            key = line.split("=", 1)[1].strip()

url = f"https://generativelanguage.googleapis.com/v1beta/models?key={key}"
r = httpx.get(url, timeout=10)
models = r.json().get("models", [])

print(f"Total models: {len(models)}\n")
print("Models with image/flash/imagen in name:")
for m in models:
    name = m["name"]
    methods = m.get("supportedGenerationMethods", [])
    if any(k in name.lower() for k in ["image", "imagen", "flash"]):
        print(f"  {name:55s} {methods}")
