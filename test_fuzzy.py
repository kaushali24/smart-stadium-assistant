import os
from langchain_core.messages import HumanMessage
from agent_graph import app
from dotenv import load_dotenv

load_dotenv()

def test_fuzzy():
    print("--- TEST: Fuzzy Matching ---")
    # Test 1: Typos for First Aid (Intent Check & Spec Check)
    query = "What is the size of the fist ad room?"
    print(f"Query: {query}")
    inputs = {"messages": [HumanMessage(content=query)]}
    
    try:
        result = app.invoke(inputs)
        intent = result.get("intent", "unknown")
        response = result["messages"][-1].content
        
        print(f"Detected Intent: {intent}")
        print(f"Response: {response}")
        
        # Validation
        if intent != "inquiry":
             print("FAILURE: 'fist ad' incorrectly classified as Safety.")
        elif "2.0" not in response or "1.6" not in response:
             print("FAILURE: Did not identify 'fist ad' as First Aid query or retrieve correct specs.")
        else:
             print("SUCCESS: Fuzzy matching worked.")
             
    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    test_fuzzy()
