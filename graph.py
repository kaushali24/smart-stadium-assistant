from dotenv import load_dotenv
load_dotenv()

from typing import TypedDict, Annotated, List, Dict, Optional
from langgraph.graph import StateGraph, END
from langchain_core.messages import BaseMessage, HumanMessage, AIMessage
from langchain_google_genai import ChatGoogleGenerativeAI
from tools import report_safety_issue
from utils import load_facility_data, get_technical_specs, verify_grounding
import json 
import re

# Initialize LLM
import os
from langchain_google_genai import ChatGoogleGenerativeAI
from langchain_core.messages import AIMessage

class MockLLM:
    def invoke(self, prompt):
        prompt_text = str(prompt)
        # Mock Language Detection
        if "determine the language" in prompt_text:
            if "wathura" in prompt_text or "Sinhala" in prompt_text: return AIMessage(content="sinhala")
            if "Tamil" in prompt_text: return AIMessage(content="tamil")
            if "English" in prompt_text or "What is" in prompt_text or "Can we" in prompt_text: return AIMessage(content="english")
            return AIMessage(content="english") # Default
        
        # Mock Intent
        if "Classify the intent" in prompt_text:
            if "Fire" in prompt_text or "Help" in prompt_text: return AIMessage(content="safety")
            return AIMessage(content="inquiry")
        
        # Mock Safety Extraction
        if "Extract the 'issue'" in prompt_text:
            return AIMessage(content='{"issue": "Fire", "location": "Entrance 1"}')
            
        # Mock Inquiry Answer
        if "Stadium Concierge" in prompt_text:
            if "wathura" in prompt_text:
                 return AIMessage(content="The Juice Bar is operational. (Juice Bar location translated to Sinhala)")
            # Check for specific User Query content to avoid matching Context
            if "User Query: 'What is the size of the First Aid room?'" in prompt_text:
                return AIMessage(content="The First Aid room size is $2.0\\text{m} \\times 1.6\\text{m}$.")
            if "height" in prompt_text and "User Query" in prompt_text and ("10m" in prompt_text or "Can we play" in prompt_text):
                return AIMessage(content="The Main Indoor Hall (40m X 20m) requires a minimum clear height of 9m. Since 10m > 9m, it should be fine, but the clear height is limited to 9m.")
            return AIMessage(content="I can help with that inquiry.")

        # Mock Critic
        if "Critique the following" in prompt_text:
             return AIMessage(content="VALID")
             
        return AIMessage(content="Mock Response")

from langchain_groq import ChatGroq

if "GROQ_API_KEY" in os.environ:
    try:
        print("Attempting to connect to Groq (Llama-3)...")
        llm = ChatGroq(
            model_name="llama-3.1-8b-instant",
            groq_api_key=os.environ["GROQ_API_KEY"],
            temperature=0.1,
            max_tokens=512,   # Increased for Sinhala Unicode requirements
            model_kwargs={
                "top_p": 0.9,
                "frequency_penalty": 0.8,  # Strongly punishes repetition
                "presence_penalty": 0.5    # Encourages new topics
            }
        )
        # Test connection
        llm.invoke("Hi")
        print("Successfully connected to Groq!")
    except Exception as e:
        print(f"Groq connection failed: {e}. Falling back to Mock.")
        llm = MockLLM()
else:
    print("WARNING: No Groq API Key found. Using Mock LLM.")
    llm = MockLLM()

class AgentState(TypedDict):
    messages: List[BaseMessage]
    language: str # 'sinhala', 'tamil', 'english'
    intent: str # 'inquiry', 'safety', 'booking', 'handshake', 'out_of_scope'
    safety_status: str
    original_query: str
    critic_retry_count: int
    fan_id: Optional[str]      # Unique User ID
    resource_id: Optional[str] # Court or Seat ID
    role: str                  # 'player', 'spectator', or 'staff'

def detect_language(state: AgentState):
    """
    Detects language (Sinhala, Tamil, English) and handles Singlish/English Tech Terms.
    """
    last_message = state['messages'][-1].content
    
    # Fast-path for simple greetings, digits, and menu terms
    text_lower = last_message.strip().lower()
    
    # 1. Digits (1, 2, 3...)
    if text_lower.isdigit():
        return {"language": "english", "original_query": last_message}
        
    # 2. English Menu Terms (Facility, Location, Spec...) - ONLY if purely Latin chars
    menu_terms = ["facility", "location", "technical", "spec", "sport", "safe", "juice", "bar", 
                  "first", "aid", "room", "size", "entrance", "main", "hall"]
    if any(term in text_lower for term in menu_terms) and re.match(r'^[a-zA-Z0-9\s.,?!]+$', text_lower):
         return {"language": "english", "original_query": last_message}

    if text_lower in ["hi", "hello", "hey"] or re.match(r'^(hi+|hello+|hey+|thank|thanks)', text_lower):
        return {"language": "english", "original_query": last_message}
    
    prompt = f"""
    Analyze the following text and determine the language: '{last_message}'.
    Return ONLY one of the following strings: 'sinhala', 'tamil', 'english'.
    
    Rules:
    Rules:
    - If the text is English (e.g. 'Water', 'Fire at Entrance 1', 'Can we play?'), return 'english'.
    - If the text uses Sinhala script (curly, e.g. 'සිංහල', 'වතුර'), return 'sinhala'.
    - If the text uses Tamil script (angular, e.g. 'தமிழ்', 'தண்ணீர்'), return 'tamil'.
    - If the text is 'Singlish' (Sinhala written in English letters, e.g., 'Mata wathura one'), return 'sinhala'.
    - If the text is Tamil written in English letters, return 'tamil'.
    
    TASK: Identify language. OUTPUT: Only one word ('sinhala', 'tamil', or 'english'). DO NOT EXPLAIN. DO NOT CHAT.
    """
    
    response = llm.invoke(prompt).content.strip().lower()
    
    # Simple regex fallback if LLM is flaky or for fast path
    if re.search(r'[\u0D80-\u0DFF]', last_message):
        lang = 'sinhala'
    elif re.search(r'[\u0B80-\u0BFF]', last_message):
        lang = 'tamil'
    else:
        # Trust LLM for Singlish/English distinction
        lang = response

    return {"language": lang, "original_query": last_message}

from utils import load_facility_data, get_technical_specs, verify_grounding, get_safety_keywords, normalize_input

# ... (Previous imports remain if they are not part of the replacement block logic - wait, replace_file_content replaces the BLOCK)
# I need to match the target content exactly.

def detect_intent(state: AgentState):
    """
    Classifies intent into 'inquiry' or 'safety' using Hybrid Logic (Deterministic > Heuristic > Semantic).
    """
    query = state['original_query']
    user_input = query.strip().lower()
    safety_words = get_safety_keywords()
    
    # 0. Normalization (Handle "hiii" -> "hi", "thank uu" -> "thank u")
    normalized_input = normalize_input(user_input)
    
    # 0.5 REASONING BEFORE ROUTING (Water Context Analysis)
    if "water" in normalized_input or "wathura" in normalized_input or "vatura" in normalized_input:
        prompt = f"""
        Analyze the user's query regarding 'water' or its synonyms: "{query}"
        
        Classify into ONE category:
        - 'hazard': If water is spilled, floor is wet, or there is a leak (Safety Issue).
        - 'service': If the user wants to drink water, buy a bottle, or find a tap (Inquiry).
        - 'facility_issue': If a tap is broken or a cooler is empty (Maintenance -> Inquiry).
        - 'general': None of the above.
        
        Return ONLY the category word.
        """
        intent_category = llm.invoke(prompt).content.strip().lower()
        if "hazard" in intent_category: return {"intent": "safety"}
        return {"intent": "inquiry"}

    # 1. DETERMINISTIC SAFETY LAYER (High-Recall - HIGHEST PRIORITY)
    if any(word in normalized_input for word in safety_words):
        return {"intent": "safety"}

    # 2. NEW STATEFUL INTENTS (Handshake & Booking)
    if "token" in normalized_input or "access" in normalized_input:
        return {"intent": "handshake"}
        
    if any(word in normalized_input for word in ["book", "reserve", "order", "වෙන්කරන්න"]):
        return {"intent": "booking"}
    
    # 3. HEURISTIC LAYER (Fast-path)
    greetings = ["hi", "hello", "hey", "ayubowan", "vanakkam"]
    inquiry_keywords = ["facility", "location", "technical", "spec", "price", "time", "where", "how"]
    
    if (any(greet in normalized_input for greet in greetings) and len(normalized_input.split()) < 3) or user_input.isdigit():
        return {"intent": "inquiry"}
        
    if any(keyword in normalized_input for keyword in inquiry_keywords):
        return {"intent": "inquiry"}

    # Define Stadium Scope
    stadium_terms = ["water", "wathura", "vatura", "hall", "height", "size", "sport", "juice", "first aid", "location", "facility", "spec", "book", "token", "access"]
    if not any(term in normalized_input for term in stadium_terms) and len(normalized_input.split()) > 2:
         return {"intent": "out_of_scope"} # Politely refuse unrelated topics

    # 4. LLM LAYER (Semantic Intent)
    prompt = f"""
    Analyze Input: "{user_input}"
    Categorize as: 
    - 'social' (thanks/greetings)
    - 'inquiry' (facility info)
    - 'safety' (emergency)
    - 'booking' (reservations)
    - 'handshake' (QR access)
    Return ONLY the category word.
    """
    intent = llm.invoke(prompt).content.strip().lower()
    
    if "safety" in intent: return {"intent": "safety"}
    if "booking" in intent: return {"intent": "booking"}
    if "handshake" in intent: return {"intent": "handshake"}
    return {"intent": "inquiry"}

def handle_out_of_scope(state: AgentState):
    """
    Handles queries that are completely unrelated to the stadium.
    Logs them for analytics.
    """
    query = state['original_query']
    lang = state.get('language', 'english')
    
    # LOGGING ANALYTICS
    if "missed_queries" not in st.session_state:
        st.session_state["missed_queries"] = []
    st.session_state["missed_queries"].append({"query": query, "reason": "Out of Scope"})
    
    responses = {
        "english": "I am sorry, but I can only assist with Stadium Facility related queries (Courts, Safety, Specs).",
        "sinhala": "සමාවන්න, මට උදව් කළ හැක්කේ ක්‍රීඩාංගණ පහසුකම් සම්බන්ධව පමණි.",
        "tamil": "மன்னிக்கவும், மைதான வசதிகள் தொடர்பான கேள்விகளுக்கு மட்டுமே என்னால் உதவ முடியும்."
    }
    
    return {"messages": [AIMessage(content=responses.get(lang, responses['english']))]}

import uuid
from utils import check_operating_hours

def handle_booking(state: AgentState):
    """
    Generates a Fan ID and simulates a Booking Transaction.
    """
    lang = state.get('language', 'english')

    # 1. TEMPORAL CHECK (Operating Hours)
    is_open, time_msg = check_operating_hours()
    if not is_open:
        msg = {
            "english": f"⚠️ Booking Failed: {time_msg}",
            "sinhala": "⚠️ වෙන්කිරීම අසාර්ථකයි: ක්‍රීඩාංගණය වසා ඇත.",
            "tamil": "⚠️ பதிவு தோல்வியடைந்தது: அரங்கம் மூடப்பட்டுள்ளது."
        }
        return {"messages": [AIMessage(content=msg.get(lang, msg["english"]))]}

    # 2. SMART DISAMBIGUATION (Resource & Capacity)
    query_lower = state['original_query'].lower()
    
    # Load Schedule from JSON
    facility_data = load_facility_data()
    schedule = facility_data['stadium_metadata'].get('match_schedule', [])
    
    # Create a lookup dict: match_a -> {data}
    resources = {item['id']: item for item in schedule}
    
    selected_key = None
    if "match a" in query_lower: selected_key = "match a"
    if "match b" in query_lower: selected_key = "match b"
    
    if not selected_key:
         msg = {
            "english": "We have two matches at 2:00 PM: Match A (Main Hall) and Match B (East Wing). Which would you like to book?",
            "sinhala": "ප.ව. 2:00 ට තරඟ 2ක් ඇත: Match A (Main Hall) සහ Match B (East Wing). ඔබ වෙන්කරවා ගැනීමට කැමති කුමක්ද?",
            "tamil": "பிற்பகல் 2:00 மணிக்கு 2 போட்டிகள் உள்ளன: Match A மற்றும் Match B."
        }
         return {"messages": [AIMessage(content=msg.get(lang, msg["english"]))]}
    
    # 3. CAPACITY VALIDATION
    resource = resources[selected_key]
    if resource["booked"] >= resource["capacity"]:
         msg = {
            "english": f"⚠️ Sorry, {resource['name']} is FULLY BOOKED.",
            "sinhala": f"⚠️ සමාවන්න, {resource['name']} සම්පූර්ණයෙන්ම වෙන් කර ඇත.",
            "tamil": f"⚠️ மன்னிக்கவும், {resource['name']} முழுமையாக பதிவு செய்யப்பட்டுள்ளது."
        }
         return {"messages": [AIMessage(content=msg.get(lang, msg["english"]))]}
    
    # Generate unique IDs
    new_fan_id = f"FAN-{uuid.uuid4().hex[:6].upper()}"
    selected_resource = resource["name"]
    
    # Create the QR Payload
    qr_payload = f"ID:{new_fan_id}|RES:{selected_resource}|ROLE:spectator"
    
    lang = state.get('language', 'english')
    responses = {
        "english": f"Booking Confirmed! Your Fan ID is **{new_fan_id}**. Please save this ID for stadium access.",
        "sinhala": f"වෙන්කිරීම තහවුරුයි! ඔබගේ හැඳුනුම්පත **{new_fan_id}**. ක්රීඩාංගණයට ඇතුළු වීමට මෙය භාවිතා කරන්න.",
        "tamil": f"பதிவு உறுதிப்படுத்தப்பட்டது! உங்கள் ரசிகர் ID **{new_fan_id}**. மைதானத்திற்குள் நுழைய இதைப் பயன்படுத்தவும்."
    }
    
    return {
        "messages": [AIMessage(content=responses.get(lang, responses['english']))],
        "fan_id": new_fan_id,
        "resource_id": selected_resource,
        "role": "player"
    }

def handle_handshake(state: AgentState):
    """
    Simulates scanning a QR token to verify identity.
    """
    # Simulate decoding data (in real app, this comes from UI/Scanner)
    decoded_data = {"fan_id": "FAN-A1B2", "resource_id": "VB-01", "role": "player"}
    
    return {
        "fan_id": decoded_data["fan_id"],
        "resource_id": decoded_data["resource_id"],
        "role": decoded_data["role"],
        "messages": [AIMessage(content="✅ Identity Verified. Welcome to the East Wing.")]
    }

import streamlit as st

def handle_safety(state: AgentState):
    """
    Extracts location and issue, then calls the safety tool.
    Also provides immediate GIZ-standard precautions and logs to Admin Dashboard.
    """
    query = state['original_query']
    lang = state['language']
    
    prompt = f"""
    Extract the 'issue' and 'location' from this safety report: '{query}'.
    If no specific entrance or room is mentioned, use 'General Stadium Grounds' as the location.
    Return ONLY valid JSON format: {{"issue": "...", "location": "..."}}
    """
    try:
        response = llm.invoke(prompt).content
        cleaned_response = response.strip().replace('```json', '').replace('```', '')
        data = json.loads(cleaned_response)
        issue = data.get('issue', 'Unknown Issue')
        location = data.get('location', 'Unknown Location')
    except:
        issue = query
        location = "General Stadium Area"
        
    result = report_safety_issue(issue, location)
    
    # 2. IMMEDIATE PRECAUTIONARY ACTION (GIZ Standard)
    if any(word in query.lower() for word in ["wathura", "water", "spill", "පැතිරෙනවා"]):
        msg = {
            "english": "⚠️ HAZARD REPORTED: Please stay at least 5 meters away from the spill. A cleaning crew is on the way.",
            "sinhala": "⚠️ අනතුරක් වාර්තා විය: කරුණාකර දියරය හැලී ඇති ස්ථානයෙන් මීටර් 5ක් ඈතින් සිටින්න. පිරිසිදු කිරීමේ කණ්ඩායම දැන් පැමිණෙනු ඇත.",
            "tamil": "⚠️ **பாதுகாப்பு எச்சரிக்கை:** ஈரமான பகுதியிலிருந்து விலகி இருங்கள்."
        }
    else:
        msg = {
            "english": "⚠️ ALERT: Incident reported. Please follow staff instructions and move to the nearest exit if necessary.",
            "sinhala": "⚠️ අනතුරු ඇඟවීමයි: සිදුවීමක් වාර්තා වී ඇත. කරුණාකර නිලධාරී උපදෙස් පිළිපදින්න.",
            "tamil": "⚠️ பாதுகாப்பு எச்சரிக்கை"
        }

    # 3. Update 'active_alerts' for Admin Dashboard
    # Note: Accessing st.session_state directly in graph node for this demo architecture
    if "active_alerts" not in st.session_state:
        st.session_state["active_alerts"] = []
    
    st.session_state["active_alerts"].append({
        "id": state.get("fan_id", "ANON"),
        "type": "Safety Incident",
        "detail": issue,
        "status": "Pending"
    })
    
    precaution_msg = msg.get(lang, msg["english"])
    return {"safety_status": result, "messages": [AIMessage(content=f"{precaution_msg} (Internal: {result})")]}

def handle_inquiry(state: AgentState):
    """
    RAG-like node to answer questions using facility data.
    Heavily weights English technical terms.
    """
    facility_data = load_facility_data()
    specs = get_technical_specs()
    query = state['original_query']
    lang = state['language']
    
    # Check for greeting
    is_greeting = query.strip().lower() in ["hi", "hello", "hey"]
    
    # Menu Selection Handling
    menu_map = {
        "1": "Tell me about Facility Locations like the Juice Bar.",
        "2": "What are the Technical Specifications of the stadium?",
        "3": "Which sports can be played here?",
        "4": "How do I report a Safety Alert?"
    }
    if query.strip() in menu_map:
        query = menu_map[query.strip()] # Update query for LLM context
    
    # Fuzzy Greeting/Thanks Check
    query_lower = query.strip().lower()
    # Matches 'hiii', 'hellooo', 'thank youuu'
    is_greeting = any(x in query_lower for x in ["hi", "hello", "hey", "ayubowan", "vanakkam"])
    is_thanks = any(x in query_lower for x in ["thank", "stuthi", "nandri"])
    
    
    if is_greeting and not is_thanks:
        # Structured Greeting with 4 Core Capabilities
        responses = {
            "english": """Hello! Welcome to the Indoor Stadium. I am here to assist you. 
You can ask me about:
1. **Facility Locations** (e.g., 'Where is the Juice Bar?')
2. **Technical Specs** (e.g., 'What is the hall height?')
3. **Sports Queries** (e.g., 'Can we play Volleyball here?')
4. **Safety Alerts** (e.g., 'Report an issue at Entrance 1')

How can I help you today?""",
            "sinhala": "ආයුබෝවන්! Indoor Stadium එකට සාදරයෙන් පිළිගන්නවා. ඔයාට පහසුකම්, ක්‍රීඩා විස්තර හෝ හදිසි අවස්ථා ගැන මගෙන් අහන්න පුළුවන්. මොනවද දැනගන්න ඕන?",
            "tamil": "வணக்கம்! உட்புற மைதானத்திற்கு உங்களை வரவேற்கிறோம். வசதிகள், தொழில்நுட்ப விவரங்கள் அல்லது பாதுகாப்பு புகார்கள் பற்றி நீங்கள் என்னிடம் கேட்கலாம்."
        }
        response = responses.get(lang, responses["english"])
        return {"messages": [AIMessage(content=response)]}
        
    elif is_thanks:
         # Simple courteous response
         return {"messages": [AIMessage(content="You are welcome! Let me know if you need any other stadium information.")]}
    else:
        # Grounding Context
        context = f"""
        Facility Data: {json.dumps(facility_data, indent=2)}
        Technical Specs: {json.dumps(specs, indent=2)}
        
        Important Constraints:
        - Main Indoor Hall height must be > 9m.
        - First Aid Room size is exactly $2.0\\text{{m}} \\times 1.6\\text{{m}}$.
        """
        
        # SYSTEM PROMPT: Acting as a Guardrail
        system_instruction = """
        STRICT CONSTRAINTS:
        1. No gendered titles (මහතා/Sir).
        2. No religious hallucinations (Vihara).
        3. If they want water, tell them about the Juice Bar (refresh_01).
        4. Use natural, conversational Sinhala/Tamil/English script only.
        
        GRACEFUL FAILURE (DATABASE-ONLY):
        If the user asks about a facility NOT in the Provided Context (e.g., Prayer Room, Parking, Swimming Pool):
        - Do NOT hallucinate.
        - Respond exactly: "I'm sorry, that information is not in my database. Please ask a staff member at the Main Information Desk."
        """
        
        prompt = f"""
        You are the Indoor Stadium Facility Assistant. Your responses are based on the SAI technical manual and GIZ safety standards.
        
        USER QUERY: {query}
        DETECTED LANGUAGE: {lang}
        STADIUM DATA: {context}
        
        {system_instruction}
        
        
        STRICT RULES:
        1. YOU MUST MIRROR THE USER'S SCRIPT EXACTLY.
           - If input is English -> Output ENGLISH ONLY.
           - If input is Sinhala -> Output SINHALA SCRIPT (සිංහල).
           - If input is Tamil -> Output TAMIL SCRIPT (தமிழ்).
        2. ADAPTABILITY: Mirror the user's tone. 
           - If they are casual/friendly (e.g. 'hiii', 'machan', 'elakiri'), be warm and casual. 
           - If they are formal, be professional.
           - Make them feel comfortable.
        3. Technical Grounding: Use the dimensions provided ($2.0\\text{{m}} \\times 1.6\\text{{m}}$ for First Aid).
        """
    
    response = llm.invoke(prompt).content
    return {"messages": [AIMessage(content=response)]}

def critic_node(state: AgentState):
    """
    Cleans up the response and ensures grounding + helpful concierge tone.
    """
    last_message = state['messages'][-1].content
    lang = state.get('language', 'english')
    facility_data = load_facility_data()

    # 1. HARD FACT CHECK (SAI/GIZ Grounding)
    is_valid, correction = verify_grounding(last_message, facility_data)
    if not is_valid:
        new_prompt = f"REWRITE: '{last_message}'. CORRECT FACT: {correction}. LANGUAGE: {lang}."
        return {"messages": [AIMessage(content=llm.invoke(new_prompt).content)]}

    # 2. MULTI-LANGUAGE REPETITION GUARD
    # Check if the same word appears 4+ times in a row (Universal loop detector)
    words = last_message.split()
    for i in range(len(words) - 4):
        if len(set(words[i:i+4])) == 1:
            fix_prompt = f"Your answer in {lang} is repetitive. Provide a short 1-sentence summary instead."
            return {"messages": [AIMessage(content=llm.invoke(fix_prompt).content)]}

    # 3. SCRIPT PURITY CHECK (Fixes the English -> Tamil issue)
    is_sinhala = bool(re.search(r'[\u0D80-\u0DFF]', last_message))
    is_tamil = bool(re.search(r'[\u0B80-\u0BFF]', last_message))
    
    # Logic: If language is English, response MUST NOT have local scripts.
    # If language is Sinhala/Tamil, response MUST have the correct script.
    if (lang == 'english' and (is_sinhala or is_tamil)) or \
       (lang == 'sinhala' and not is_sinhala) or \
       (lang == 'tamil' and not is_tamil):
        
        print(f"CRITIC: Script Mismatch detected for {lang}. Forcing rewrite.")
        rewrite_prompt = f"""
        CRITICAL ERROR: SCRIPT MISMATCH.
        The user asked in {lang.upper()}, but your previous answer contained characters from another script.
        
        INSTRUCTION: Rewrite the following response using ONLY {lang.upper()} script.
        - If English: Use English Alphabet ONLY. No Sinhala/Tamil characters.
        - If Sinhala: Use Sinhala Script ONLY.
        - If Tamil: Use Tamil Script ONLY.
        
        ORIGINAL RESPONSE: {last_message}
        """
        return {"messages": [AIMessage(content=llm.invoke(rewrite_prompt).content)]}

    return {}


def handle_out_of_scope(state: AgentState):
    """
    Polite refusal for unrelated topics.
    """
    return {"messages": [AIMessage(content="I am sorry, but I can only assist with queries related to the Indoor Stadium facilities, technical specifications, and safety. Please ask me about the stadium.")]}

# Build Graph
workflow = StateGraph(AgentState)

workflow.add_node("detect_language", detect_language)
workflow.add_node("detect_intent", detect_intent)
workflow.add_node("handle_safety", handle_safety)
workflow.add_node("handle_inquiry", handle_inquiry)
workflow.add_node("handle_booking", handle_booking)
workflow.add_node("handle_handshake", handle_handshake)
workflow.add_node("handle_out_of_scope", handle_out_of_scope)
workflow.add_node("critic", critic_node)

workflow.set_entry_point("detect_language")

workflow.add_edge("detect_language", "detect_intent")

def route_intent(state):
    intent = state["intent"]
    if intent == "safety":
        return "handle_safety"
    elif intent == "booking":
        return "handle_booking"
    elif intent == "handshake":
        return "handle_handshake"
    elif intent == "out_of_scope":
        return "handle_out_of_scope"
    return "handle_inquiry"

workflow.add_conditional_edges("detect_intent", route_intent)
workflow.add_edge("handle_safety", END)
workflow.add_edge("handle_booking", END)
workflow.add_edge("handle_handshake", END)
workflow.add_edge("handle_inquiry", "critic")
workflow.add_edge("handle_out_of_scope", END)
workflow.add_edge("critic", END)

app = workflow.compile()
