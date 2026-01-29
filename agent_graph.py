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
    virtual_balance: float     # Wallet Balance (LKR)
    booking_type: Optional[str]  # 'court' or 'seat'
    selected_match_id: Optional[str]  # For seat bookings
    selected_match: Optional[Dict]
    selected_category: Optional[str]

def detect_language(state: AgentState):
    """
    Detects language (Sinhala, Tamil, English) or uses user's preferred language from startup selection.
    """
    last_message = state['messages'][-1].content
    
    # Priority 1: Check if user selected language at startup
    import streamlit as st
    if hasattr(st, 'session_state') and 'preferred_language' in st.session_state:
        preferred_lang = st.session_state.preferred_language
        return {"language": preferred_lang, "original_query": last_message}
    
    # Priority 2: Auto-detect if no preference set
    # Fast-path for simple greetings, digits, and menu terms
    text_lower = last_message.strip().lower()
    
    # 1. Digits (1, 2, 3...)
    if text_lower.isdigit():
        return {"language": "english", "original_query": last_message}
    
    # 2. Unicode detection (most reliable)
    if re.search(r'[\u0D80-\u0DFF]', last_message):
        return {"language": "sinhala", "original_query": last_message}
    elif re.search(r'[\u0B80-\u0BFF]', last_message):
        return {"language": "tamil", "original_query": last_message}
    
    # 3. Pure English check (ONLY ASCII + common punctuation)
    # If text contains ONLY English alphabet, numbers, and basic punctuation → English
    if re.match(r'^[a-zA-Z0-9\s.,?!\'"()-]+$', last_message):
        return {"language": "english", "original_query": last_message}
    
    # 4. Common English greetings/words
    if text_lower in ["hi", "hello", "hey"] or re.match(r'^(hi+|hello+|hey+|thank|thanks)', text_lower):
        return {"language": "english", "original_query": last_message}
        
    # 5. LLM fallback for Singlish/Tamil transliteration
    prompt = f"""
    Analyze the following text and determine the language: '{last_message}'.
    Return ONLY one of the following strings: 'sinhala', 'tamil', 'english'.
    
    Rules:
    - If the text is English (e.g. 'Water', 'Fire at Entrance 1', 'Can we play?'), return 'english'.
    - If the text uses Sinhala script (curly, e.g. 'සිංහල', 'වතුර'), return 'sinhala'.
    - If the text uses Tamil script (angular, e.g. 'தமிழ்', 'தண்ணீர்'), return 'tamil'.
    - If the text is 'Singlish' (Sinhala written in English letters, e.g., 'Mata wathura one'), return 'sinhala'.
    - If the text is Tamil written in English letters, return 'tamil'.
    
    TASK: Identify language. OUTPUT: Only one word ('sinhala', 'tamil', or 'english'). DO NOT EXPLAIN. DO NOT CHAT.
    """
    
    response = llm.invoke(prompt).content.strip().lower()
    lang = response if response in ['sinhala', 'tamil', 'english'] else 'english'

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

    # 0. BOOKING CONTINUATION CHECK (if user has active booking state)
    if (state.get("resource_id") or state.get("selected_match_id") or 
        state.get("booking_date") or state.get("booking_type")):
        return {"intent": "booking"}
    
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
    stadium_terms = ["water", "wathura", "vatura", "hall", "height", "size", "sport", "juice", "first aid", "location", "facility", "spec", "book", "token", "access", 
                     "volleyball", "basketball", "netball", "badminton", "tennis", "table tennis", "judo", "court", "play", "match", "seat", "watch", "game"]
    if not any(term in normalized_input for term in stadium_terms) and len(normalized_input.split()) > 2:
         return {"intent": "out_of_scope"} # Politely refuse unrelated topics


    # 4. LLM LAYER (Semantic Intent + Stateful Router)
    # Integration 3: Distinguish Database queries from Knowledge Base queries
    prompt = f"""
    Analyze Input: "{user_input}"
    
    Categorize as ONE of:
    - 'social' (thanks/greetings)
    - 'inquiry_database' (asking about CURRENT bookings, availability, schedules - e.g., "Is  Court A free?")
    - 'inquiry_knowledge' (asking about STANDARDS, specs, designs - e.g., "What are flooring requirements?")
    - 'safety' (emergency)
    - 'booking' (reservations)
    - 'handshake' (QR access)
    
    CRITICAL: 
    - "Is X free?" or "Show availability" → 'inquiry_database' (checks bookings.json)
    - "What are requirements for X?" or "GIZ standard" → 'inquiry_knowledge' (searches PDFs)
    
    Return ONLY the category word.
    """
    intent = llm.invoke(prompt).content.strip().lower()
    
    if "safety" in intent: return {"intent": "safety"}
    if "booking" in intent: return {"intent": "booking"}
    if "handshake" in intent: return {"intent": "handshake"}
    
    # Stateful Router: Map both inquiry types to 'inquiry' but preserve distinction
    if "inquiry" in intent:
        return {"intent": "inquiry"}  # handle_inquiry will re-route based on query type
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
from utils import check_operating_hours, load_bookings, get_slot_status, reserve_slot, reserve_multi_slots

def handle_booking(state: AgentState):
    """
    Revised Booking Logic (Phase 10):
    1. Zone/Resource Selection.
    2. Matrix Availability Check (Guided Discovery).
    3. Slot Selection & Locking.
    4. Payment & Confirmation.
    """
    lang = state.get('language', 'english')
    query_lower = state['original_query'].lower()

    # 1. INIT STATE
    if "virtual_balance" not in state: state["virtual_balance"] = 5000.0
    
    # Load Data
    facility_data = load_facility_data()
    registry = facility_data.get('resource_registry', {})
    zones = registry.get('zones', {})
    all_resources = registry.get('resources', {})
    match_schedule = facility_data.get('stadium_metadata', {}).get('match_schedule', [])
    
    # --- STEP 0: DETERMINE BOOKING TYPE ---
    booking_type = state.get("booking_type")  # 'court' or 'seat'
    
    # Always check current query for explicit booking type keywords
    # This allows users to switch between court and seat bookings
    if any(word in query_lower for word in ["match", "watch", "spectator", "seat", "vip", "general"]):
        # Explicitly requesting seat booking
        if booking_type != "seat":
            # User is switching to seat booking - clear court-related state
            booking_type = "seat"
    elif any(word in query_lower for word in ["play", "court", "volleyball", "basketball", "judo", "tennis"]):
        # Explicitly requesting court booking
        if booking_type != "court":
            # User is switching to court booking - clear seat-related state
            booking_type = "court"
    elif not booking_type:
        # No explicit keywords and no saved type - ask user to clarify
        msg = """
I can help you with bookings! Please choose:

**1. 🏐 Book a Court** (To play sports)
   - Volleyball, Basketball, Table Tennis, Judo, etc.
   - Hourly rates from 1500 LKR
   
**2. 🎫 Book a Seat** (To watch matches)
   - Match A, B, C (VIP or General seating)
   - Prices from 1500-5000 LKR

Which would you like?
"""
        return {"messages": [AIMessage(content=msg)]}
    
    # === SEAT BOOKING PATH (Spectator - Watch Matches) ===
    if booking_type == "seat":
        # Phase 9 Logic: Match Schedule with VIP/General categories
        selected_match_id = state.get("selected_match_id")
        
        if not selected_match_id:
            # Detect from query
            if "match a" in query_lower: selected_match_id = "match_a"
            elif "match b" in query_lower: selected_match_id = "match_b"
            elif "match c" in query_lower: selected_match_id = "match_c"
        
        if not selected_match_id:
            # Show match schedule table
            table_rows = "| Match | Time | VIP Price | General Price |\n|---|---|---|---|\n"
            for m in match_schedule:
                table_rows += f"| **{m['name']}** | {m['time']} | {m['prices']['VIP']} LKR | {m['prices']['General']} LKR |\n"
            
            msg = f"""
**📅 Upcoming Matches:**

{table_rows}

Which match would you like to watch?
"""
            return {"messages": [AIMessage(content=msg)], "booking_type": "seat"}
        
        # Retrieve match data
        match_data = next((m for m in match_schedule if m['id'] == selected_match_id), None)
        if not match_data:
            return {"messages": [AIMessage(content="Match not found. Please try again.")]}
        
        # Category selection
        selected_category = state.get("selected_category")
        if not selected_category:
            if "vip" in query_lower: selected_category = "VIP"
            elif "general" in query_lower: selected_category = "General"
        
        if not selected_category:
            msg = f"""
**{match_data['name']}** - Seat Categories:

- **VIP**: {match_data['prices']['VIP']} LKR
- **General**: {match_data['prices']['General']} LKR

Which category?
"""
            return {"messages": [AIMessage(content=msg)], "booking_type": "seat", "selected_match_id": selected_match_id}
        
        # === SEAT QUANTITY (Group Booking) ===
        seat_quantity = state.get("seat_quantity", None)
        
        if not seat_quantity:
            # Check if user mentioned quantity
            import re
            qty_match = re.search(r'(\d+)\s*seats?', query_lower)
            
            if qty_match:
                seat_quantity = int(qty_match.group(1))
                if seat_quantity < 1 or seat_quantity > 10:
                    return {"messages": [AIMessage(content="ℹ️ Please book 1-10 seats at a time.")]}
            else:
                # Prompt for quantity
                qty_prompt = f"""**{match_data['name']} - {selected_category} Seats**

**How many seats?** (1-10)

Examples: "5 seats", "just 1", "3"
"""
                return {"messages": [AIMessage(content=qty_prompt)],
                        "booking_type": "seat",
                        "selected_match_id": selected_match_id,
                        "selected_category": selected_category}
        
        # Payment & Confirmation
        unit_price = match_data['prices'].get(selected_category, 600)
        total_price = unit_price * seat_quantity
        
        # Check group capacity
        available_seats = match_data["capacity"] - match_data["booked"]
        if available_seats < seat_quantity:
            return {"messages": [AIMessage(content=f"""❌ Not enough seats

**Requested**: {seat_quantity}
**Available**: {available_seats} {selected_category} seats

Book {available_seats} instead?
""")]}
        
        price = total_price  # For backward compatibility
        
        if match_data["booked"] >= match_data["capacity"]:
            return {"messages": [AIMessage(content=f"⚠️ Sorry, {match_data['name']} is FULLY BOOKED.")]}
        
        current_balance = state.get("virtual_balance", 5000.0)
        if current_balance < price:
            return {"messages": [AIMessage(content=f"⚠️ **Insufficient Funds.**\nRequired: {price} LKR\nBalance: {current_balance} LKR")]}
        
        new_balance = current_balance - price
        new_fan_id = f"FAN-{uuid.uuid4().hex[:6].upper()}"
        
        # Group-aware confirmation
        if seat_quantity > 1:
            seats_text = f"{seat_quantity} × {selected_category} Seats"
        else:
            seats_text = f"1 × {selected_category} Seat"
        
        msg = f"""✅ **Seat Booking Confirmed!**

🎫 **{seats_text}**
📅 **Match**: {match_data['name']}
💰 **Total**: {total_price} LKR ({seat_quantity} × {unit_price} LKR)
💳 **Balance**: {new_balance} LKR

🆔 **Ticket ID**: {new_fan_id}

{"**GROUP TICKET**: Admits " + str(seat_quantity) + " people" if seat_quantity > 1 else "Show at entrance"}
"""
        return {
            "messages": [AIMessage(content=msg)],
            "fan_id": new_fan_id,
            "resource_id": match_data['name'],
            "role": "spectator",
            "virtual_balance": new_balance,
            "booking_type": "seat"
        }
    
    # === COURT BOOKING PATH (Player - Play Sports) ===
    elif booking_type == "court":
        # Phase 10 Logic: Resource Registry with Time-Slot Matrix
        selected_resource_id = state.get("resource_id")
        
        if not selected_resource_id:
            # Try to detect Zone/Type from query
            detected_type = None
            if "volleyball" in query_lower: detected_type = "Volleyball"
            elif "basketball" in query_lower: detected_type = "Basketball"
            elif "netball" in query_lower: detected_type = "Netball"
            elif "table tennis" in query_lower: detected_type = "Table Tennis"
            elif "judo" in query_lower: detected_type = "Judo"
            
            if detected_type:
                # Show list of matching resources
                matches = [rid for rid, r in all_resources.items() if r['type'] == detected_type]
                if len(matches) == 1:
                    selected_resource_id = matches[0]  # Auto-select if only 1
                else:
                    msg = f"Available **{detected_type}** Courts:\n"
                    for rid in matches:
                        r = all_resources[rid]
                        msg += f"- **{r['name']}** ({r['zone']})\n"
                    msg += "\nWhich one would you like to book?"
                    return {"messages": [AIMessage(content=msg)], "booking_type": "court"}
            else:
                # Generic Discovery
                msg = "I can help you book a court! We have:\n"
                for zname, zdata in zones.items():
                    msg += f"- **{zname}**: {zdata['specs']}\n"
                msg += "\nPlease say 'Book Volleyball' or 'Book Table Tennis'."
                return {"messages": [AIMessage(content=msg)], "booking_type": "court"}

    # Retrieve Resource Data
    # Handle Legacy vs New Registry
    if selected_resource_id in all_resources:
        res_data = all_resources[selected_resource_id]
        res_name = res_data['name']
        price = 1500 # Standard Court Rate
    else:
        # Fallback for Match A/B legacy
        res_name = selected_resource_id
        price = 5000 
    
    # --- STEP 2: TEMPORAL SELECTION (SLOTS \u0026 DURATION) ---
    # Simplified: We assume "Today". In a real app, we'd extract date.
    
    # Parse time and duration from query
    import re
    from datetime import datetime
    from date_utils import parse_booking_date, has_date_keyword
    
    # Get persisted booking parameters
    selected_date = state.get("booking_date", None)
    selected_hour = state.get("booking_start_hour", None)
    duration_hours = state.get("booking_duration", None)
    
    # DATE PARSING
    if has_date_keyword(state['original_query']) and not selected_date:
        date_str, date_display, error = parse_booking_date(state['original_query'])
        if error:
            return {"messages": [AIMessage(content=f"📅 {error}\n\nPlease specify like:\n- 'January 24'\n- 'tomorrow'\n- 'next Friday'\n- '24th'")]}
        selected_date = date_str
    
    # Default to today
    if not selected_date:
        selected_date = datetime.now().strftime("%Y-%m-%d")
    
    date_obj = datetime.strptime(selected_date, "%Y-%m-%d")
    date_display = date_obj.strftime("%A, %B %d, %Y")
    
    # Improved time parsing - look for explicit time indicators to avoid date confusion
    time_match = None
    # First try to find explicit time markers like "at 2pm" or "2:00"
    explicit_time = re.search(r'(?:at\s+)?(\d{1,2})(:00)?\s*(am|pm)', query_lower)
    if explicit_time:
        time_match = explicit_time
    else:
        # Fallback: look for standalone time with am/pm
        time_match = re.search(r'\b(\d{1,2})\s*(am|pm)\b', query_lower)
    
    duration_match = re.search(r'(\d+)\s*(hour|hr|hours)', query_lower)
    
    # Parse time if matched and not already set
    if time_match and not selected_hour:
        raw_num = int(time_match.group(1))
        if "pm" in query_lower and raw_num < 12: 
            raw_num += 12
        elif "am" in query_lower and raw_num == 12:
            raw_num = 0
        selected_hour = raw_num
    
    # Parse duration
    if duration_match:
        duration_hours = int(duration_match.group(1))
        if duration_hours < 1 or duration_hours > 4:
            return {"messages": [AIMessage(content="⚠️ Duration must be between 1-4 hours. Please specify a valid duration.")]}
    
    if not selected_hour:
        # GUIDED FLOW: Prompt step-by-step instead of showing full table
        from date_utils import has_date_keyword
        
        # Step 1: If no clear date, ask for it
        if not has_date_keyword(state.get('original_query', '')):
            if selected_date == datetime.now().strftime("%Y-%m-%d"):
                date_prompt = f"""**Ready to book {res_name}!**

📅 **Which date would you like?**

Say:
• "today" for {datetime.now().strftime("%B %d")}
• "tomorrow"
• A specific date like "January 25"

💡 Tip: You can say it all at once: "tomorrow at 2pm for 3 hours"
"""
                return {"messages": [AIMessage(content=date_prompt)], 
                        "resource_id": selected_resource_id,
                        "booking_type": "court"}
        
        # Step 2: Have date, ask for time
        time_prompt = f"""**Booking {res_name}**
📅 **Date**: {date_display}

⏰ **What time and for how long?**

Examples:
• "2pm for 3 hours"
• "10:00 for 2 hours"
• "14:00 for 1 hour"
"""
        return {"messages": [AIMessage(content=time_prompt)],
                "resource_id": selected_resource_id,
                "booking_date": selected_date,
                "booking_type": "court"}
    
    # Ask for duration if not provided
    if not duration_hours:
        msg = f"""You selected **{selected_hour}:00**.

**How many hours?** (1-4 hours)

Examples: "2 hours", "3 hrs", "1 hour"
"""
        return {
            "messages": [AIMessage(content=msg)], 
            "resource_id": selected_resource_id,
            "booking_start_hour": selected_hour,
            "booking_date": selected_date,
            "booking_type": "court"
        }
    
    # Use stored start hour if duration was provided in a follow-up
    if "booking_start_hour" in state and not selected_hour:
        selected_hour = state["booking_start_hour"]


    # --- STEP 3: PRE-VALIDATION (Technical Compatibility Check) ---
    # Integration 1: Use RAG to verify sport-to-hall compatibility
    
    # Extract sport from resource type
    sport_type = res_data.get('type', 'Unknown')
    zone_specs = None
    for zone_name, zone_data in zones.items():
        if zone_name == res_data.get('zone'):
            zone_specs = zone_data.get('specs', '')
            break
    
    # RAG Pre-Validation Query
    if zone_specs and sport_type:
        from utils import rag_search
        
        compatibility_query = f"Is a hall with {zone_specs} suitable for {sport_type} according to standards?"
        rag_check = rag_search(compatibility_query, k=2)
        
        if "context" in rag_check and rag_check["context"]:
            # Ask LLM to validate compatibility
            validation_prompt = f"""
Based on the technical standards below, is this booking SAFE and COMPLIANT?

**Proposed Booking**: {sport_type} in a hall with {zone_specs}

**Technical Standards**:
{rag_check["context"]}

Respond with ONLY:
- "APPROVED" if compliant
- "REJECTED: [reason]" if not compliant
"""
            
            validation_result = llm.invoke(validation_prompt).content.strip()
            
            if "REJECTED" in validation_result:
                # Technical incompatibility detected!
                rejection_reason = validation_result.replace("REJECTED:", "").strip()
                return {"messages": [AIMessage(content=f"""
⚠️ **Booking Rejected: Technical Incompatibility**

{rejection_reason}

According to stadium safety standards, this configuration may not be suitable. 
Please contact staff for alternative options.

📚 **Source**: {', '.join(rag_check.get('sources', ['Technical Manual']))}
""")]}
    
    # --- STEP 4: CONCURRENCY & PAYMENT (Multi-Hour) ---
    
    # Validate booking doesn't extend past closing time
    end_hour = selected_hour + duration_hours
    if end_hour > 22:
        return {"messages": [AIMessage(content=f"⚠️ **Booking extends beyond closing time** (22:00).\n\nPlease choose an earlier start time or shorter duration.")]}
    
    # Calculate total price based on duration
    total_price = price * duration_hours
    
    # Wallet Check
    current_balance = state.get("virtual_balance", 5000.0)
    if current_balance < total_price:
        return {"messages": [AIMessage(content=f"⚠️ **Insufficient Funds.**\n\nRequired: {total_price} LKR ({duration_hours} hours × {price} LKR/hour)\nBalance: {current_balance} LKR")]}

    # EXECUTE MULTI-HOUR TRANSACTION
    new_fan_id = f"FAN-{uuid.uuid4().hex[:6].upper()}"
    success, book_msg, booked_hours = reserve_multi_slots(selected_resource_id, selected_hour, duration_hours, new_fan_id, selected_date)
    
    if success:
        new_balance = current_balance - total_price
        
        # Generate updated availability table
        availability_table = "\n| Time | Status |\n|------|--------|\n"
        for h in range(8, 22):
            status = get_slot_status(selected_resource_id, h, selected_date)
            if h >= selected_hour and h < end_hour:
                availability_table += f"| {h}:00 | ✅ **BOOKED (You)** |\n"
            else:
                icon = "✅" if status == "FREE" else "❌" if status == "BOOKED" else "🔧"
                availability_table += f"| {h}:00 | {icon} {status} |\n"
        
        msg = f"""✅ **Booking Confirmed!**

📅 **{res_name}**
⏰ **Time**: {selected_hour}:00 - {end_hour}:00 ({duration_hours} hours)
💰 **Price**: {total_price} LKR ({duration_hours} × {price} LKR/hour)
💳 **Balance**: {new_balance} LKR

🎫 **Your Access ID**: {new_fan_id}

Your court is reserved! Show your ticket at the entrance.

---

📊 **Updated Availability for {date_display}**:
{availability_table}
"""
        return {
            "messages": [AIMessage(content=msg)], 
            "fan_id": new_fan_id, 
            "virtual_balance": new_balance,
            "resource_id": selected_resource_id,
            "booking_duration": None,
            "booking_start_hour": None
        }
    else:
        return {"messages": [AIMessage(content=f"⚠️ Transaction Failed: {book_msg}")]}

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
    3-Step Location Extraction Pipeline:
    1. Named Entity Recognition (NER) - identify issue and location entities
    2. Semantic Matching (Grounding) - validate against facility_map.json
    3. Conflict Resolution - ask for clarification if location is unclear
    """
    query = state['original_query']
    lang = state['language']
    
    # Load valid locations from facility map
    facility_data = load_facility_data()
    
    # Build valid location list for grounding
    valid_locations = []
    try:
        if 'reservable_resources' in facility_data and isinstance(facility_data['reservable_resources'], dict):
            valid_locations.extend([r.get('name', '') for r in facility_data['reservable_resources'].values() if isinstance(r, dict)])
        if 'facilities' in facility_data and isinstance(facility_data['facilities'], list):
            valid_locations.extend([f.get('name', '') for f in facility_data['facilities'] if isinstance(f, dict)])
        if 'seating_sections' in facility_data and isinstance(facility_data['seating_sections'], dict):
            valid_locations.extend([s.get('name', '') for s in facility_data['seating_sections'].values() if isinstance(s, dict)])
    except Exception:
        pass  # Gracefully handle any data structure issues

    
    # Add common area names
    valid_locations.extend(["Main Hall", "East Wing", "VIP Entrance", "General Entrance", 
                           "Entrance 1", "Entrance 2", "Gate A", "Gate B"])
    
    # Step 1 & 2: NER + Semantic Matching with Grounding
    prompt = f"""
Analyze the user's safety report: "{query}"

Task:
1. Identify the 'Issue' (e.g., fire, spill, injury, smoke).
2. Identify the 'Location' based ONLY on these valid areas: {', '.join(valid_locations)}.
3. Use semantic matching - if user says "Eastern part" map to "East Wing", "VB court" to "Volleyball Court", etc.
4. If the location is unclear or not in the list, return 'UNKNOWN'.

Return ONLY valid JSON format: {{"issue": "...", "location": "..."}}
"""
    
    try:
        response = llm.invoke(prompt).content
        cleaned_response = response.strip().replace('```json', '').replace('```', '')
        data = json.loads(cleaned_response)
        issue = data.get('issue', 'Unknown Issue')
        location = data.get('location', 'UNKNOWN')
    except:
        issue = query
        location = "UNKNOWN"
    
    # Step 3: Conflict Resolution & Slot Filling
    if location == "UNKNOWN":
        # Ask for clarification but still alert staff
        location = "General Stadium Area (Unspecified)"
        result = report_safety_issue(issue, location)
        
        # Immediate precautionary advice based on issue type
        if any(word in query.lower() for word in ["wathura", "water", "spill", "පැතිරෙනවා"]):
            precaution_msg = {
                "english": "⚠️ HAZARD REPORTED: Water spill detected. Staff alerted. Please specify which area you're near so they can respond faster.",
                "sinhala": "⚠️ අනතුරක් වාර්තා විය: ජල පැතිර යාමක්. කාර්ය මණ්ඩලය දැනුම් දී ඇත. ඔබ සිටින ස්ථානය කියන්න පුළුවන්ද?",
                "tamil": "⚠️ எச்சரிக்கை: நீர் சிதறல். ஊழியர்கள் அறிவிக்கப்பட்டுள்ளனர்."
            }
        else:
            precaution_msg = {
                "english": f"⚠️ ALERT: {issue} reported. Staff notified. Could you specify which court or gate you're near?",
                "sinhala": f"⚠️ අනතුරු ඇඟවීමයි: {issue}. කාර්ය මණ්ඩලය දැනුම් දී ඇත. ඔබ සිටින ස්ථානය කියන්න පුළුවන්ද?",
                "tamil": f"⚠️ எச்சரிக்கை: {issue}. ஊழியர்கள் அறிவிக்கப்பட்டுள்ளனர்."
            }
    else:
        # Location identified - give immediate precautionary advice
        result = report_safety_issue(issue, location)
        
        # Integration 2: Smart Safety - Pull advice from SAI/GIZ PDFs
        from utils import rag_search
        
        safety_query = f"What are the immediate safety procedures for {issue} in an indoor stadium?"
        rag_safety = rag_search(safety_query, k=2)
        
        if "context" in rag_safety and rag_safety["context"]:
            # Generate RAG-based safety advice
            safety_prompt = f"""
You are a safety coordinator. Based on official safety protocols below, provide IMMEDIATE safety instructions in {lang}.

**Incident**: {issue} at {location}

**Safety Protocols**:
{rag_safety["context"]}

**Instructions**:
1. Be concise and actionable (2-3 sentences max)
2. Include specific exit routes or distances if mentioned
3. Start with "⚠️ HAZARD REPORTED at {location}:"
4. End with "Staff en route."

**Safety Advice**:
"""
            
            rag_advice = llm.invoke(safety_prompt).content.strip()
            
            # Add citation
            sources = rag_safety.get('sources', [])
            if sources:
                citation = f"\n\n📚 **Protocol Source**: {sources[0]}"
                rag_advice += citation
            
            precaution_msg = {
                "english": rag_advice,
                "sinhala": rag_advice,  # LLM already generated in correct language
                "tamil": rag_advice
            }
        else:
            # Fallback to hardcoded if RAG fails
            if any(word in query.lower() for word in ["wathura", "water", "spill", "පැතිරෙනවා"]):
                precaution_msg = {
                    "english": f"⚠️ HAZARD REPORTED at {location}: Please stay at least 5 meters away from the spill. A cleaning crew is on the way.",
                    "sinhala": f"⚠️ අනතුරක් වාර්තා විය ({location}): කරුණාකර දියරය හැලී ඇති ස්ථානයෙන් මීටර් 5ක් ඈතින් සිටින්න. පිරිසිදු කිරීමේ කණ්ඩායම දැන් පැමිණෙනු ඇත.",
                    "tamil": f"⚠️ பாதுகாப்பு எச்சரிக்கை ({location}): ஈரமான பகுதியிலிருந்து விலகி இருங்கள்."
                }
            else:
                precaution_msg = {
                    "english": f"⚠️ ALERT at {location}: Incident reported. Please follow staff instructions and move to the nearest exit if necessary.",
                    "sinhala": f"⚠️ අනතුරු ඇඟවීමයි ({location}): සිදුවීමක් වාර්තා වී ඇත. කරුණාකර නිලධාරී උපදෙස් පිළිපදින්න.",
                    "tamil": f"⚠️ பாதுகாப்பு எச்சரிக்கை ({location})"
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
    
    final_msg = precaution_msg.get(lang, precaution_msg["english"])
    return {"safety_status": result, "messages": [AIMessage(content=f"{final_msg} (Internal: {result})")]}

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
    
    # Menu Selection Handling - Guided Discovery
    if query.strip() in ["1", "2", "3", "4"]:
        menu_selection = query.strip()
        
        if menu_selection == "1":
            # Facility Locations Guidance
            response = """📍 **Facility Locations Guide**

Here are the key facilities in our stadium:

🍹 **Juice Bar** - Located in East Wing (refresh_01)
🏥 **First Aid** - Near Entrance 2
🎫 **Ticket Counter** - Main Entrance
🚻 **Restrooms** - Both wings (North and South)
🏐 **Courts** - Main Hall and Secondary Hall

**Try asking:**
- "Where is the Juice Bar?"
- "Where's the First Aid room?"
- "Show me all facilities"
"""
            return {"messages": [AIMessage(content=response)]}
        
        elif menu_selection == "2":
            # Technical Specs Guidance
            response = """📐 **Technical Specifications Guide**

Our stadium meets international standards:

🏗️ **Main Indoor Hall**: 9m clear height (GIZ standard)
📏 **First Aid Room**: 2.0m × 1.6m
💡 **Lighting**: 350 lux (exceeds 300 lux badminton requirement)
🏐 **Sports Courts**: Volleyball, Basketball, Netball, Table Tennis, Judo

**Try asking:**
- "What is the hall height?"
- "What are the GIZ standards?"
- "Can we play Volleyball here?"
"""
            return {"messages": [AIMessage(content=response)]}
        
        elif menu_selection == "3":
            # Sports & Booking Guidance
            response = """🏐 **Sports & Booking Guide**

**Available Sports:**
- 🏐 Volleyball (Main Hall, Secondary Hall)
- 🏀 Basketball (Main Hall)
- 🤾 Netball (Main Hall)
- 🏓 Table Tennis (Multi-purpose area)
- 🥋 Judo (Combat sports area)

**Booking Options:**
1. **Book a Court** (to play) - 1500 LKR/hour
2. **Book a Seat** (to watch matches) - 1500-5000 LKR

**Try asking:**
- "Book volleyball court"
- "Book seat for Match A"
- "Show available courts"
"""
            return {"messages": [AIMessage(content=response)]}
        
        elif menu_selection == "4":
            # Safety Alerts Guidance
            response = """🚨 **Safety Alert Reporting**

**How to Report:**
Simply describe the incident and location.

**Examples:**
- "Fire near VIP entrance"
- "Water spill at Gate 2"
- "Medical emergency at Court A"
- "Smoke in East Wing"

**What Happens:**
✅ Staff immediately alerted
✅ Safety protocols activated
✅ Precautionary advice provided
✅ Admin dashboard updated

**Priority Response:** Safety alerts bypass all menus for instant action!

**Try reporting now or type anything else to continue.**
"""
            return {"messages": [AIMessage(content=response)]}
    
    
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
        # ========================================
        # INQUIRY ROUTER: Smart Knowledge Source Selection
        # ========================================
        
        # SPECIAL HANDLING: Capacity Queries (Disambiguation)
        if "capacity" in query_lower or "accommodate" in query_lower or "how many" in query_lower:
            # Determine if asking about hall/zone or specific resource
            is_hall_query = any(word in query_lower for word in ["hall", "stadium", "main", "secondary"])
            is_court_query = any(word in query_lower for word in ["court", "volleyball", "basketball", "table tennis", "judo"])
            
            if is_hall_query:
                # Provide both player and spectator capacity
                registry = facility_data.get('resource_registry', {})
                zones = registry.get('zones', {})
                
                response_parts = []
                for zone_name, zone_data in zones.items():
                    if any(keyword in zone_name.lower() for keyword in ["main", "secondary"]) or "hall" in query_lower:
                        spectator_cap = zone_data.get('spectator_capacity', 'N/A')
                        
                        # Get player capacity from resources in this zone
                        zone_resources = zone_data.get('resources', [])
                        player_capacities = []
                        
                        resources_dict = registry.get('resources', {})
                        for res_id in zone_resources:
                            if res_id in resources_dict:
                                player_cap = resources_dict[res_id].get('player_capacity', resources_dict[res_id].get('capacity', 0))
                                res_name = resources_dict[res_id].get('name', res_id)
                                player_capacities.append(f"{res_name}: {player_cap} active players")
                        
                        response_parts.append(f"""**{zone_name}**:
- **Spectator Capacity**: {spectator_cap} seats (for watching matches)
- **Player Capacity**: 
  {chr(10).join(['  - ' + pc for pc in player_capacities]) if player_capacities else '  Not specified'}""")
                
                if response_parts:
                    capacity_response = {
                        "english": f"""📊 **Capacity Information**

{chr(10).join([chr(10) + part for part in response_parts])}

**Note**: 
- **Player Capacity** = Maximum active participants on court/field
- **Spectator Capacity** = Maximum audience members watching from seats
""",
                        "sinhala": f"""📊 **ධාරිතා තොරතුරු**

{chr(10).join([chr(10) + part for part in response_parts])}

**සටහන**: 
- **ක්‍රීඩක ධාරිතාව** = පිටියේ ක්‍රියාකාරී සහභාගිවන්නන්
- **ප්‍රේක්ෂක ධාරිතාව** = නරඹන ප්‍රේක්ෂකයින් සඳහා ආසන
""",
                        "tamil": f"""📊 **திறன் தகவல்**

{chr(10).join([chr(10) + part for part in response_parts])}

**குறிப்பு**: 
- **வீரர் திறன்** = விளையாடும் வீரர்கள்
- **பார்வையாளர் திறன்** = பார்வையாளர் இருக்கைகள்
"""
                    }
                    return {"messages": [AIMessage(content=capacity_response.get(lang, capacity_response["english"]))]}
            
            elif is_court_query:
                # Provide player capacity for specific resource
                registry = facility_data.get('resource_registry', {})
                resources_dict = registry.get('resources', {})
                
                for res_id, res_data in resources_dict.items():
                    res_name = res_data.get('name', '').lower()
                    res_type = res_data.get('type', '').lower()
                    
                    if any(keyword in res_name or keyword in res_type for keyword in query_lower.split()):
                        player_cap = res_data.get('player_capacity', res_data.get('capacity', 'N/A'))
                        zone = res_data.get('zone', 'Unknown')
                        
                        capacity_response = {
                            "english": f"""**{res_data.get('name')}** ({zone}):
- **Player Capacity**: {player_cap} active participants
- This refers to the maximum number of people who can actively play on this court at once.

*(The hall also has spectator seating separate from player capacity)*
""",
                            "sinhala": f"""**{res_data.get('name')}** ({zone}):
- **ක්‍රීඩක ධාරිතාව**: {player_cap} ක්‍රියාකාරී සහභාගිවන්නන්
- මෙය එකවර ක්‍රීඩා කළ හැකි උපරිම ප්‍රමාණයයි.
""",
                            "tamil": f"""**{res_data.get('name')}** ({zone}):
- **வீரர் திறன்**: {player_cap} செயலில் உள்ள வீரர்கள்
- ஒரே நேரத்தில் விளையாடக்கூடிய அதிகபட்ச எண்ணிக்கை.
"""
                        }
                        return {"messages": [AIMessage(content=capacity_response.get(lang, capacity_response["english"]))]}
        
        # Step 1: CLASSIFY QUERY TYPE
        is_factual_query = any(word in query_lower for word in ["where", "location", "find", "කොහෙද", "எங்கே"])
        is_technical_query = any(word in query_lower for word in ["height", "specification", "standard", "dimension", 
                                                                   "requirement", "SAI", "GIZ", "design", "lighting", 
                                                                   "ventilation", "why", "how much", "minimum", "maximum"])
        
        
        # Step 2: LOCAL LOOKUP (JSON) - PRIORITY 1 (FAST)
        # Check facility_map.json first for factual queries
        json_answer = None
        
        if is_factual_query or not is_technical_query:
            # Build context from JSON
            context = f"""
            Facility Data: {json.dumps(facility_data, indent=2)}
            Technical Specs: {json.dumps(specs, indent=2)}
            
            Important Constraints:
            - Main Indoor Hall height must be > 9m.
            - First Aid room size is standard.
            """
            
            prompt = f"""
You are an Indoor Stadium Assistant. Answer the user's question based on the facility data provided.

**LANGUAGE REQUIREMENT**: The user's language is '{lang}'. You MUST respond in {lang}.

**STRICT LANGUAGE RULES**:
- If lang='english': Respond ONLY in English. NO Sinhala, NO Tamil.
- If lang='sinhala': Respond ONLY in Sinhala script (Unicode 0D80-0DFF).
- If lang='tamil': Respond ONLY in Tamil script (Unicode 0B80-0BFF).

**User Query** (in {lang}): {query}

**Available Data**:
{context}

**Instructions**:
1. Answer factually using the data provided.
2. If the answer is NOT in the data, say: "I don't have that specific information."
3. Be concise and direct.
4. CRITICAL: Your entire response must be in {lang}. Check every word before responding.

**Your Answer** (in {lang}):
"""
            
            json_answer = llm.invoke(prompt).content.strip()
            
            # Validate language of response
            if lang == 'english':
                # Quick check: if response contains Tamil or Sinhala Unicode, reject it
                if re.search(r'[\u0B80-\u0BFF\u0D80-\u0DFF]', json_answer):
                    # LLM failed to follow instructions, regenerate
                    json_answer = llm.invoke(f"Translate the following to English and respond naturally:\n\nQuestion: {query}\n\nAnswer in English:").content.strip()

            
            # Check if JSON had the answer
            has_answer = "don't have" not in json_answer.lower() and "technical manual" not in json_answer.lower()
            
            if has_answer:
                # JSON successfully answered - return immediately (FAST PATH)
                return {"messages": [AIMessage(content=json_answer)]}
        
        # Step 3: RAG ESCALATION - PRIORITY 2 (DEEP SEARCH)
        # If JSON didn't have answer OR query is explicitly technical
        if is_technical_query or (json_answer and not has_answer):
            from utils import rag_search
            
            rag_result = rag_search(query, k=3)
            
            if "context" in rag_result and rag_result["context"]:
                rag_context = rag_result["context"]
                sources = rag_result["sources"]
                
                # Step 4: HYBRID RESPONSE (Combine JSON + RAG if applicable)
                combined_prompt = f"""
You are an Indoor Stadium Assistant. Answer using BOTH facility data and official technical documents.

**User Question**: {query}

**Facility Data (JSON)**:
{json.dumps(facility_data.get('stadium_metadata', {}), indent=2)[:500]}...

**Technical Documentation (PDFs)**:
{rag_context}

**Instructions**:
1. Answer in {lang}.
2. Combine both sources when relevant:
   - Use JSON for factual data (quantities, names)
   - Use PDFs for standards/requirements (cite with page numbers)
3. Format citations: "According to [Document] (Page X)..."
4. Be comprehensive but concise.

**Answer**:
"""
                
                response = llm.invoke(combined_prompt).content
                
                # Append citations
                if sources:
                    citations = "\n\n📚 **Sources:**\n" + "\n".join([f"- {s}" for s in sources])
                    response += citations
                
                return {"messages": [AIMessage(content=response)]}
            else:
                # RAG failed/no results
                if json_answer and has_answer:
                    # Fall back to JSON answer
                    return {"messages": [AIMessage(content=json_answer)]}
                else:
                    # Neither source worked
                    return {"messages": [AIMessage(content="I couldn't find detailed information on that. Please try rephrasing your question or contact staff at the Information Desk.")]}
        
        # Step 5: DEFAULT FALLBACK (JSON-only for non-technical, non-factual queries)
        # This handles edge cases like "Tell me about the stadium"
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
        1. CRITICAL: If the user's last message is in English script, you MUST respond ONLY in English script. Do not translate to Sinhala or Tamil unless explicitly asked.
        2. SCRIPT CONSISTENCY:
           - English Query -> English Response.
           - Sinhala Query -> Sinhala Script (සිංහල).
           - Tamil Query -> Tamil Script (தமிழ்).
        3. ADAPTABILITY: Mirror the user's tone. 
        4. Technical Grounding: Use the dimensions provided ($2.0\\text{{m}} \\times 1.6\\text{{m}}$ for First Aid).
        """
    
    
    response = llm.invoke(prompt).content
    
    # AGGRESSIVE STATE-BASED ENFORCEMENT
    # If English is expected, ensure no Sinhala/Tamil characters are present.
    if lang == 'english':
        if re.search(r'[\u0D80-\u0DFF]', response) or re.search(r'[\u0B80-\u0BFF]', response):
            print(f"GUARDRAIL: English response contaminated with local script. Sanitizing.")
            # Fallback or Retry (Deterministic Fallback is safer)
            response = "I apologize, but I can only answer in English based on your query. Please ask again if needed."
            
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


def get_context_aware_response(query, user_context, facility_data):
    """
    Generate context-aware response based on user's authenticated location.
    """
    from auth_utils import find_nearest_facility
    
    query_lower = query.lower()
    
    # Bathroom/restroom queries
    if any(word in query_lower for word in ["bathroom", "restroom", "toilet", "washroom"]):
        zone = user_context.get("zone", "Unknown")
        location = find_nearest_facility(zone, "bathroom")
        return f"**From your location ({zone}):** {location}"
    
    # Water queries
    if any(word in query_lower for word in ["water", "drink", "thirsty"]):
        zone = user_context.get("zone", "Unknown")
        category = user_context.get("category", "General")
        
        if category == "VIP":
            location = "Complimentary water available in VIP Lounge (10m to your right)"
        else:
            location = find_nearest_facility(zone, "water")
        
        return f"**From your seat:** {location}"
    
    # Food queries
    if any(word in query_lower for word in ["food", "eat", "hungry", "juice", "snack"]):
        zone = user_context.get("zone", "Unknown")
        location = find_nearest_facility(zone, "food")
        return f"**From your location ({zone}):** {location}"
    
    return None  # No context-aware response needed




# Graph compilation is already done above at line 1369 'app = workflow.compile()'
# The previous duplicate definition has been removed to ensure the full graph (with Critic & LangDetect) is used.
