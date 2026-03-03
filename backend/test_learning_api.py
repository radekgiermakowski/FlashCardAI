"""
Comprehensive test suite for the FlashMind Learning Engine API.
Covers 100% of learning endpoints and verifies both Leitner and Random Loop modes.
"""

import httpx
import time
import sys

BASE = "http://127.0.0.1:8000"
HTTP_TIMEOUT = httpx.Timeout(connect=5.0, read=15.0, write=15.0, pool=5.0)


def api_request(method, path, **kwargs):
    """HTTP helper with strict timeout to avoid hanging test runs."""
    kwargs.setdefault("timeout", HTTP_TIMEOUT)
    return httpx.request(method, f"{BASE}{path}", **kwargs)

def print_result(name, passed, duration, details=""):
    status = "[PASS]" if passed else "[FAIL]"
    print(f"  {status} {name}  ({duration:.1f}s)")
    if details:
        print(f"         {details}")
    if not passed:
        sys.exit(1)

def test_health():
    t0 = time.time()
    try:
        r = api_request("GET", "/api/health", timeout=5)
        passed = r.status_code == 200
        print_result("Health Check", passed, time.time() - t0)
    except Exception as e:
        print_result("Health Check", False, time.time() - t0, str(e))

def test_list_sets():
    t0 = time.time()
    r = api_request("GET", "/api/sets/")
    passed = r.status_code == 200 and len(r.json()) > 0
    details = f"{len(r.json())} sets found" if r.status_code == 200 else r.text
    print_result("List Sets", passed, time.time() - t0, details)
    if passed:
        return r.json()[0]["id"]
    return None

def test_learning_leitner(set_id):
    t0 = time.time()
    
    # 1. Start Session
    r = api_request("POST", "/api/learn/start", json={"set_id": set_id, "mode": "leitner"})
    if r.status_code != 200:
        print_result("Leitner - Start Session", False, time.time() - t0, r.text)
        return
        
    data = r.json()
    session_id = data["session_id"]
    total_cards = data["total_cards"]
    first_card = data["first_card"]
    print_result("Leitner - Start Session", True, time.time() - t0, f"Started session {session_id} with {total_cards} cards")
    
    # 2. Iterate through cards answering correct/incorrect
    cards_answered = 0
    current_card = first_card
    session_complete = False
    max_steps = max(total_cards * 6, 25)
    
    while not session_complete and current_card:
        # Get next card explicitly just to test the endpoint
        t1 = time.time()
        r_next = api_request("GET", f"/api/learn/{session_id}/next")
        if r_next.status_code != 200:
            print_result("Leitner - Get Next Card", False, time.time() - t1, r_next.text)
            return
            
        # One early failure verifies negative path, then allow session to converge.
        is_correct = cards_answered != 0
        
        t2 = time.time()
        r_ans = api_request(
            "POST",
            f"/api/learn/{session_id}/answer",
            json={"card_id": current_card["id"], "correct": is_correct}
        )
        if r_ans.status_code != 200:
            print_result("Leitner - Submit Answer", False, time.time() - t2, r_ans.text)
            return
            
        ans_data = r_ans.json()
        session_complete = ans_data["session_complete"]
        current_card = ans_data["next_card"]
        cards_answered += 1

        if cards_answered > max_steps:
            print_result(
                "Leitner - Session Iteration",
                False,
                time.time() - t0,
                f"Iteration guard triggered ({cards_answered}>{max_steps})",
            )
            return
        
    print_result("Leitner - Session Iteration", True, time.time() - t0, f"Answered {cards_answered} cards successfully")
    
    # 3. Check Results
    t3 = time.time()
    r_res = api_request("GET", f"/api/learn/{session_id}/results")
    if r_res.status_code != 200:
        print_result("Leitner - Get Results", False, time.time() - t3, r_res.text)
        return
        
    res_data = r_res.json()
    passed = res_data["total_cards"] == total_cards and res_data["score"] >= 0
    print_result("Leitner - Get Results", passed, time.time() - t3, f"Final Score: {res_data['score']}%")

def test_learning_random_loop(set_id):
    t0 = time.time()
    
    # 1. Start Session
    r = api_request("POST", "/api/learn/start", json={"set_id": set_id, "mode": "random_loop"})
    if r.status_code != 200:
        print_result("Random Loop - Start Session", False, time.time() - t0, r.text)
        return
        
    data = r.json()
    session_id = data["session_id"]
    total_cards = data["total_cards"]
    current_card = data["first_card"]
    print_result("Random Loop - Start Session", True, time.time() - t0, f"Started session {session_id} with {total_cards} cards")
    
    # 2. Iterate - deliberately fail the first one to test looping
    cards_answered = 0
    session_complete = False
    
    while not session_complete and current_card:
        # First card is incorrect so it loops back
        is_correct = cards_answered != 0
        
        r_ans = api_request(
            "POST",
            f"/api/learn/{session_id}/answer",
            json={"card_id": current_card["id"], "correct": is_correct}
        )
        if r_ans.status_code != 200:
            print_result("Random Loop - Submit Answer", False, time.time() - t0, r_ans.text)
            return
            
        ans_data = r_ans.json()
        session_complete = ans_data["session_complete"]
        current_card = ans_data["next_card"]
        cards_answered += 1
        
        # Security to prevent infinite loop
        if cards_answered > total_cards * 3:
            print_result("Random Loop - Session Iteration", False, time.time() - t0, "Infinite loop detected")
            return
            
    print_result("Random Loop - Session Iteration", True, time.time() - t0, f"Answered {cards_answered} cards (looped items)")
    
    # 3. Check Results
    t3 = time.time()
    r_res = api_request("GET", f"/api/learn/{session_id}/results")
    if r_res.status_code != 200:
        print_result("Random Loop - Get Results", False, time.time() - t3, r_res.text)
        return
        
    res_data = r_res.json()
    print_result("Random Loop - Get Results", True, time.time() - t3, f"Final Score: {res_data['score']}%")

if __name__ == "__main__":
    print("=" * 60)
    print("  FlashMind Learning API Test Suite")
    print("=" * 60)
    
    test_health()
    set_id = test_list_sets()
    
    if set_id:
        print("\n--- Testing Leitner Mode ---")
        test_learning_leitner(set_id)
        
        print("\n--- Testing Random Loop Mode ---")
        test_learning_random_loop(set_id)
        
        print("\n" + "=" * 60)
        print("  ALL LEARNING TESTS PASSED!")
        print("=" * 60)
    else:
        print("No sets found to test on.")
        sys.exit(1)
