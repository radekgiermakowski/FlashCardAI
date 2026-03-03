"""
FlashMind Full Test Suite — Puter.js + Gemini Integration.

Tests:
  1. Health check
  2. List sets
  3. AI text only (no image)
  4. AI custom translation
  5. Simulated image storage (mimic frontend Puter.js data URL)
  6. Card with image in DB
  7. Image compression verification
  8. Image display in card data
"""

import base64
import io
import json
import sys
import time

import httpx
from PIL import Image

BASE = "http://127.0.0.1:8000"
RESULTS = []
AI_TIMEOUT = 30
RATE_LIMIT_DELAY = 15


def log_result(name, passed, duration, details=""):
    """Record and print a test result."""
    RESULTS.append({
        "test": name, "passed": passed,
        "duration_s": round(duration, 2), "details": details,
    })
    tag = "PASS" if passed else "FAIL"
    print(f"  [{tag}] {name}  ({duration:.1f}s)")
    if details:
        print(f"         {details}")


def wait_for_rate_limit():
    """Wait between Gemini API calls."""
    print(f"  ... waiting {RATE_LIMIT_DELAY}s for rate limit ...")
    time.sleep(RATE_LIMIT_DELAY)


def create_test_image_data_url():
    """
    Create a 1024x1024 test image data URL (simulating Puter.js output).

    Real Puter.js images are ~1024x1024 PNG, so we simulate that
    size for realistic compression testing.
    """
    # Create a 1024x1024 gradient test image (like a real AI image)
    img = Image.new("RGB", (1024, 1024))
    for y in range(1024):
        for x in range(1024):
            r = int(255 * x / 1024)
            g = int(255 * y / 1024)
            b = int(128 + 127 * ((x + y) % 256) / 255)
            img.putpixel((x, y), (r, g, b))

    buffer = io.BytesIO()
    img.save(buffer, format="PNG")
    png_bytes = buffer.getvalue()
    buffer.close()

    b64 = base64.b64encode(png_bytes).decode("ascii")
    return f"data:image/png;base64,{b64}"


# ====================== TESTS ======================

def test_health():
    """Test 1: Health check."""
    t = time.time()
    r = httpx.get(f"{BASE}/api/health", timeout=5)
    log_result("Health Check", r.status_code == 200, time.time() - t)


def test_list_sets():
    """Test 2: List sets."""
    t = time.time()
    r = httpx.get(f"{BASE}/api/sets/", timeout=5)
    d = r.json()
    log_result("List Sets", r.status_code == 200, time.time() - t,
               f"{len(d)} sets found")


def test_ai_text_only():
    """Test 3: AI text generation (no image)."""
    t = time.time()
    r = httpx.post(f"{BASE}/api/cards/generate", json={
        "phrase": "spill the beans",
        "generate_image": False,
    }, timeout=AI_TIMEOUT)
    dur = time.time() - t
    d = r.json()

    has_explanation = len(d.get("explanation", "")) > 5
    has_example = len(d.get("example_sentence", "")) > 5
    no_image = d.get("image_url") == ""
    passed = r.status_code == 200 and has_explanation and has_example and no_image

    log_result("AI Text Only (no image)", passed, dur,
               f"HTTP {r.status_code}, "
               f"explanation={'YES' if has_explanation else 'NO'}, "
               f"image={'NONE (correct)' if no_image else 'UNEXPECTED'}")
    return d if r.status_code == 200 else None


def test_ai_text_custom():
    """Test 4: AI text with custom translation."""
    t = time.time()
    r = httpx.post(f"{BASE}/api/cards/generate", json={
        "phrase": "bite the bullet",
        "custom_explanation": "Accept something difficult",
        "generate_image": False,
    }, timeout=AI_TIMEOUT)
    dur = time.time() - t
    d = r.json()

    correct_expl = d.get("explanation") == "Accept something difficult"
    has_example = len(d.get("example_sentence", "")) > 5
    passed = r.status_code == 200 and correct_expl and has_example

    log_result("AI Custom Translation", passed, dur,
               f"HTTP {r.status_code}, "
               f"kept_custom={'YES' if correct_expl else 'NO'}, "
               f"generated_example={'YES' if has_example else 'NO'}")


def test_image_storage(text_data):
    """Test 5: Save card with image data URL (simulating Puter.js)."""
    fake_image = create_test_image_data_url()
    print(f"  Test image: {len(fake_image)//1024} KB data URL")

    t = time.time()
    r = httpx.post(f"{BASE}/api/cards/", json={
        "set_id": 1,
        "phrase": text_data.get("phrase", "test phrase") if text_data else "test phrase",
        "explanation": text_data.get("explanation", "test") if text_data else "test explanation",
        "example_sentence": text_data.get("example_sentence", "test") if text_data else "test example",
        "image_url": fake_image,
    }, timeout=10)
    dur = time.time() - t
    d = r.json()

    has_image = d.get("image_url", "").startswith("data:image/jpeg;base64,")
    passed = r.status_code == 201 and has_image
    card_id = d.get("id", "?")

    log_result("Card with Image in DB", passed, dur,
               f"card_id={card_id}, "
               f"compressed_to_jpeg={'YES' if has_image else 'NO'}, "
               f"stored_size={len(d.get('image_url', ''))//1024} KB")
    return card_id if passed else None


def test_image_compression():
    """Test 6: Verify compression works (PNG→JPEG, size reduction)."""
    fake_image = create_test_image_data_url()
    original_size = len(fake_image)

    t = time.time()
    r = httpx.post(f"{BASE}/api/cards/", json={
        "set_id": 1,
        "phrase": "compression test",
        "explanation": "testing compression",
        "example_sentence": "This is a compression test.",
        "image_url": fake_image,
    }, timeout=10)
    dur = time.time() - t
    d = r.json()

    stored_url = d.get("image_url", "")
    stored_size = len(stored_url)

    is_jpeg = stored_url.startswith("data:image/jpeg;base64,")
    is_smaller = stored_size < original_size
    passed = r.status_code == 201 and is_jpeg and is_smaller

    reduction = (1 - stored_size / original_size) * 100 if original_size > 0 else 0

    log_result("Image Compression (PNG to JPEG)", passed, dur,
               f"original={original_size//1024}KB -> "
               f"compressed={stored_size//1024}KB "
               f"({reduction:.0f}% reduction)")


def test_card_retrieval_with_image(card_id):
    """Test 7: Verify image persists when reading card from DB."""
    if not card_id:
        log_result("Image Persisted in DB", False, 0, "Skipped — no card ID")
        return

    t = time.time()
    r = httpx.get(f"{BASE}/api/sets/1", timeout=5)
    dur = time.time() - t
    d = r.json()

    cards = d.get("cards", [])
    target_card = next((c for c in cards if c["id"] == card_id), None)

    if target_card:
        has_image = target_card.get("image_url", "").startswith(
            "data:image/jpeg;base64,"
        )
        passed = has_image
        log_result("Image Persisted in DB", passed, dur,
                   f"card_id={card_id}, "
                   f"image_in_response={'YES (JPEG base64)' if has_image else 'NO'}")
    else:
        log_result("Image Persisted in DB", False, dur,
                   f"Card {card_id} not found in set")


def test_no_image_when_toggle_off():
    """Test 8: Card without image (toggle off path)."""
    t = time.time()
    r = httpx.post(f"{BASE}/api/cards/", json={
        "set_id": 1,
        "phrase": "no image test",
        "explanation": "testing without image",
        "example_sentence": "This card has no image.",
        "image_url": "",
    }, timeout=10)
    dur = time.time() - t
    d = r.json()

    no_image = d.get("image_url") == ""
    passed = r.status_code == 201 and no_image
    log_result("Card Without Image (toggle off)", passed, dur,
               f"image_url={'empty (correct)' if no_image else 'UNEXPECTED'}")


# ====================== MAIN ======================

if __name__ == "__main__":
    print("=" * 60)
    print("  FlashMind Full Test Suite")
    print("  Gemini 2.5 Flash-Lite + Puter.js (FLUX.1-schnell)")
    print("=" * 60)

    test_health()
    test_list_sets()

    wait_for_rate_limit()
    text_data = test_ai_text_only()

    wait_for_rate_limit()
    test_ai_text_custom()

    # Image tests (no rate limit needed — local compression)
    card_id = test_image_storage(text_data)
    test_image_compression()
    test_card_retrieval_with_image(card_id)
    test_no_image_when_toggle_off()

    with open("test_results.json", "w", encoding="utf-8") as f:
        json.dump(RESULTS, f, indent=2, ensure_ascii=False, default=str)

    total = len(RESULTS)
    passed = sum(1 for r in RESULTS if r["passed"])
    print("\n" + "=" * 60)
    print(f"  TOTAL: {passed}/{total} passed")
    if passed == total:
        print("  ALL TESTS PASSED!")
    else:
        for r in RESULTS:
            if not r["passed"]:
                print(f"  FAILED: {r['test']} — {r['details']}")

    print(f"\n  Results saved to test_results.json")
    print("=" * 60)
    sys.exit(0 if passed == total else 1)
