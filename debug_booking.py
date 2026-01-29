from agent_graph import handle_booking
from langchain_core.messages import HumanMessage

# Test 1: Schedule Discovery
print("\n--- TEST 1: SCHEDULE DISCOVERY ---")
state_1 = {
    "language": "english",
    "original_query": "I want to book a ticket",
    "messages": [HumanMessage(content="I want to book a ticket")]
}
result_1 = handle_booking(state_1)
print(result_1["messages"][0].content)

# Test 2: Category Selection (Slot Filling)
print("\n--- TEST 2: CATEGORY SELECTION ---")
state_2 = {
    "language": "english",
    "original_query": "Match A",
    "messages": [HumanMessage(content="Match A")],
    "selected_match": {"id": "match_a", "name": "Match A", "prices": {"VIP": 5000, "General": 1500}, "booked": 0, "capacity": 50},
    "virtual_balance": 5000.0
}
# Simulate logic identifying "Match A" was passed. Ideally, the previous turn would set 'selected_match'.
# Here we test if it asks for VIP/General given a match is selected (or inferred).
# wait, my logic detects match from query if not in state.
state_2_fresh = {
    "language": "english",
    "original_query": "I want Match A",
    "messages": [HumanMessage(content="I want Match A")],
    "virtual_balance": 5000.0
}
result_2 = handle_booking(state_2_fresh)
print(result_2["messages"][0].content)

# Test 3: Payment (Success)
print("\n--- TEST 3: PAYMENT ---")
state_3 = {
    "language": "english",
    "original_query": "VIP",
    "messages": [HumanMessage(content="VIP")],
    "selected_match": {"id": "match_a", "name": "Match A", "prices": {"VIP": 5000, "General": 1500}, "booked": 0, "capacity": 50},
    "virtual_balance": 5000.0
}
result_3 = handle_booking(state_3)
print(result_3["messages"][0].content)

# Test 4: Insufficient Funds
print("\n--- TEST 4: INSUFFICIENT FUNDS ---")
state_4 = {
    "language": "english",
    "original_query": "VIP",
    "messages": [HumanMessage(content="VIP")],
    "selected_match": {"id": "match_a", "name": "Match A", "prices": {"VIP": 5000, "General": 1500}, "booked": 0, "capacity": 50},
    "virtual_balance": 1000.0
}
result_4 = handle_booking(state_4)
print(result_4["messages"][0].content)
