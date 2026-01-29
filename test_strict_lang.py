import re
from agent_graph import app
from langchain_core.messages import HumanMessage
from dotenv import load_dotenv

load_dotenv()

def test_strict_lang():
    print("--- TEST: Strict Language Mirroring ---")
    query = "Mata wathura one" # Singlish for "I want water"
    print(f"Query: {query}")
    inputs = {"messages": [HumanMessage(content=query)]}
    
    try:
        result = app.invoke(inputs)
        lang = result.get("language")
        response = result["messages"][-1].content
        
        print(f"Detected Language: {lang}")
        print(f"Response: {response}")
        
        # Validation
        if lang != "sinhala":
             print("FAILURE: Language should be detected as 'sinhala'.")
             return

        # Check for Sinhala script (Unicode range \u0D80-\u0DFF)
        has_sinhala = bool(re.search(r'[\u0D80-\u0DFF]', response))
        
        if not has_sinhala:
             print("FAILURE: Response does not contain Sinhala script.")
        else:
             print("SUCCESS: Response uses Sinhala script for Singlish input.")
             
    except Exception as e:
        print(f"Error: {e}")

if __name__ == "__main__":
    test_strict_lang()
