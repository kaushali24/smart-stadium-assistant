from agent_graph import handle_booking
from langchain_core.messages import HumanMessage
import json

STATE_TEMPLATE = {
    "language": "english", 
    "virtual_balance": 5000.0,
    "messages": []
}

def test_flow():
    print("--- 1. ZONE DISCOVERY ---")
    state = STATE_TEMPLATE.copy()
    state["original_query"] = "I want to book volleyball"
    res = handle_booking(state)
    print(res["messages"][0].content)

    print("\n--- 2. MATRIX DISPLAY ---")
    state = STATE_TEMPLATE.copy()
    state["original_query"] = "I want to book MH-VB-01"
    state["resource_id"] = "MH-VB-01" # Simulating selection
    res = handle_booking(state)
    print(res["messages"][0].content)

    print("\n--- 3. BOOKING (10:00) ---")
    state = STATE_TEMPLATE.copy()
    state["original_query"] = "10:00"
    state["resource_id"] = "MH-VB-01"
    res = handle_booking(state)
    print(res["messages"][0].content)

    print("\n--- 4. CONCURRENCY CHECK (Retry 10:00) ---")
    state = STATE_TEMPLATE.copy()
    state["original_query"] = "10:00"
    state["resource_id"] = "MH-VB-01"
    res = handle_booking(state)
    print(res["messages"][0].content)

if __name__ == "__main__":
    # Reset bookings for test
    with open("bookings.json", "w") as f: json.dump({"inventory": {}}, f)
    test_flow()
