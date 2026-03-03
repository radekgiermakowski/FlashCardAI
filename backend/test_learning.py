import httpx

BASE = "http://127.0.0.1:8000"

print("Starting session...")
r = httpx.post(f"{BASE}/api/learn/start", json={"set_id": 1, "mode": "leitner"})
if r.status_code != 200:
    print("Start session failed:", r.status_code, r.text)
else:
    data = r.json()
    print("Session started:", data)
    session_id = data["session_id"]
    current_card = data["first_card"]
    
    print("Submitting answer...")
    r = httpx.post(f"{BASE}/api/learn/{session_id}/answer", json={"card_id": current_card["id"], "correct": True})
    print("Answer response:", r.status_code, r.text)
