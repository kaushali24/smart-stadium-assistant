import os
from langchain_groq import ChatGroq
from dotenv import load_dotenv

load_dotenv()

def test_groq():
    if "GROQ_API_KEY" not in os.environ:
        print("ERROR: GROQ_API_KEY not found in environment.")
        return

    print(f"Testing Groq connection with key: {os.environ['GROQ_API_KEY'][:5]}...")
    try:
        llm = ChatGroq(
            model_name="llama-3.1-8b-instant",
            groq_api_key=os.environ["GROQ_API_KEY"]
        )
        response = llm.invoke("Hello, are you working?")
        print("SUCCESS: Groq responded!")
        print(f"Response: {response.content}")
    except Exception as e:
        print(f"FAILURE: Connection failed.")
        print(f"Error: {e}")

if __name__ == "__main__":
    test_groq()
