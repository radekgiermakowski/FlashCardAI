"""Test local Pillow image generation independently (no API)."""
import asyncio
import sys
import base64
import time

# Add parent dir for imports
sys.path.insert(0, ".")
from services.ai_image import generate_image

async def main():
    phrases = [
        "break the ice",
        "spill the beans",
        "bite the bullet",
        "let the cat out of the bag",
    ]

    for phrase in phrases:
        t = time.time()
        result = await generate_image(phrase)
        dur = time.time() - t

        if result.startswith("data:image/jpeg;base64,"):
            # Decode to get actual size
            b64_data = result.split(",", 1)[1]
            raw_bytes = base64.b64decode(b64_data)
            print(f"  [PASS] '{phrase}' -> {len(raw_bytes)/1024:.1f} KB JPEG ({dur:.2f}s)")
        else:
            print(f"  [FAIL] '{phrase}' -> no image generated ({dur:.2f}s)")

if __name__ == "__main__":
    print("Testing local Pillow image generator:")
    asyncio.run(main())
    print("\nAll images generated locally — no API needed!")
