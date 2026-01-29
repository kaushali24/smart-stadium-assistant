from agent_graph import app
from langchain_core.messages import HumanMessage
import re
import sys

def test_query(query, expected_lang, expected_script_regex, test_name):
    print(f"--- TEST: {test_name} ---")
    print(f"Query: {query}")
    inputs = {"messages": [HumanMessage(content=query)]}
    try:
        result = app.invoke(inputs)
        lang = result.get("language")
        response = result["messages"][-1].content
        print(f"Detected Language: {lang}")
        print(f"Response: {response}")
        
        failed = False
        if lang != expected_lang:
            print(f"FAILURE: Expected detected language '{expected_lang}', but got '{lang}'")
            failed = True
        
        if not re.search(expected_script_regex, response):
            print(f"FAILURE: Response does not match script regex for {expected_lang}")
            failed = True
            
        if not failed:
            print("SUCCESS")
            return True
        return False
    except Exception as e:
        print(f"EXCEPTION: {e}")
        return False

def run_tests():
    tests = [
        ("Where is the first aid room?", "english", r'[a-zA-Z]', "English Inquiry"),
        ("Kohomada?", "sinhala", r'[\u0D80-\u0DFF]', "Singlish Inquiry (Sinhala output)"),
        ("Vanakkam", "tamil", r'[\u0B80-\u0BFF]', "Tamil Transliterated Greeting (Tamil output)"),
        ("වතුර කොහෙද තියෙන්නේ?", "sinhala", r'[\u0D80-\u0DFF]', "Sinhala Script Inquiry"),
        ("தண்ணீர் எங்கே?", "tamil", r'[\u0B80-\u0BFF]', "Tamil Script Inquiry")
    ]
    
    failures = 0
    for q, lang, regex, name in tests:
        if not test_query(q, lang, regex, name):
            failures += 1
            
    if failures > 0:
        print(f"\nTotal Failures: {failures}")
        sys.exit(1)
    else:
        print("\nAll tests passed!")

if __name__ == "__main__":
    run_tests()
