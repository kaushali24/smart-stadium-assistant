from agent_graph import app
from langchain_core.messages import HumanMessage

def run_test(query, description):
    print(f"\n--- TEST: {description} ---")
    print(f"Query: {query}")
    inputs = {"messages": [HumanMessage(content=query)]}
    result = app.invoke(inputs)
    
    print(f"Detected Language: {result.get('language')}")
    print(f"Detected Intent: {result.get('intent')}")
    if result.get('intent') != 'inquiry':
         print("FAILURE: Intent should be 'inquiry'")
    
    if query.isdigit() and result.get('language') != 'english':
         print(f"FAILURE: Digit language should be 'english', got '{result.get('language')}'")
         
    print(f"Final Response: {result['messages'][-1].content}")
    print("---------------------------------")

if __name__ == "__main__":
    # Test 1: Sinhala Inquiry (Singlish/Mixed)
    # run_test("Mata wathura one", "Sinhala Inquiry (Singlish) - Water")
    
    # Test 2: Safety Issue
    # run_test("Fire at Entrance 1!", "Safety Issue - Fire")
    
    # Test Verification for Viva (Hybrid Logic)
    # run_test("Smoke at the gate", "Safety - Deterministic (Smoke)")
    # run_test("Someone is bleeding", "Safety - Deterministic (Bleeding)")
    # run_test("Where is the first aid?", "Inquiry - Semantic (First Aid Info)")
    # run_test("Where is the first aid?", "Inquiry - Semantic (First Aid Info)")
    # run_test("hiii", "Social - Normalization (hi)")
    # run_test("thank uu", "Social - Normalization (thank u)")
    # run_test("Tell me about facility locations", "Inquiry - Keyword (Locations)")
    # run_test("Where is wathura?", "Reasoning - Water Inquiry")
    # run_test("Water spilled on floor", "Reasoning - Water Hazard")
    # run_test("Mata wathura one", "Reasoning - Singlish Context")
    # run_test("Tell me about cars", "Scope - Out of Scope (Cars)")
    
    # Test 8: Stateful Flows
    run_test("I want to book Match A", "Stateful - Booking (Match A - Main Hall)")
    # run_test("Scan my token", "Stateful - Handshake (QR Verification)")

    # Test 9: Logic Conflict (Safety Priority)
    # run_test("I want to book a court but there is a fire at the entrance", "Logic Conflict - Safety Priority")

    # Test 7: Technical Spec - First Aid
    # run_test("What is the size of the First Aid room?", "Technical Spec - First Aid")
    
    # Test 4: Height Constraint Check
    # run_test("Can we play a sport that needs 10m height in the main hall?", "Constraint - Height")

    # Test 5: Pure Sinhala
    # run_test("පළමු ආධාර කාමරය කොහොමද?", "Sinhala Inquiry - First Aid")
    
    # Test 6: Menu Selection (Digit 1)
    # run_test("1", "Menu Selection - Facility Locations")
