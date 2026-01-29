import os
import sys
from dotenv import load_dotenv
from agent_graph import app

# Load environment variables
load_dotenv()

from langchain_core.messages import HumanMessage

def test_greeting():
    print("--- TEST: Greeting Logic ---")
    inputs = {"messages": [HumanMessage(content="Hi")]}
    
    try:
        print(f"Query: Hi")
        result = app.invoke(inputs)
        
        last_message = result["messages"][-1].content
        lang = result.get("language", "unknown")
        
        print(f"Detected Language: {lang}")
        print(f"Final Response: {last_message}")
        
        # Validation
        if lang != "english":
             print("FAILURE: Language should be 'english' for 'Hi'.")
        if "Facility Locations" not in last_message and "Technology Specs" not in last_message and "Technical Specs" not in last_message:
             print("FAILURE: Response does not list core capabilities (Facilities, Specs, etc).")
        elif "9m" in last_message or "First Aid" in last_message or "User Query:" in last_message:
             print("FAILURE: Response contains technical specs or echoed metadata.")
        else:
             print("SUCCESS: Response is clear, structured, and helpful.")
             
    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    test_greeting()
