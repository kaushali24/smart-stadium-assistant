import json
import os
import re
import qrcode
from io import BytesIO

# This finds the directory where THIS file (utils.py) is located
BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# Dynamic path ensures portability for the lecturer's machine
FACILITY_MAP_PATH = os.path.join(BASE_DIR, "facility_map.json")

def generate_ticket_qr(fan_id, resource_id, role, booking_data=None):
    """
    Generates a QR code image for the given fan ID and role with full booking context.
    
    Args:
        fan_id: Unique fan identifier
        resource_id: Court/Match identifier
        role: 'player' or 'spectator'
        booking_data: Optional dict with seat, zone, category, match info
    """
    import json
    from datetime import datetime
    
    # Build comprehensive data payload
    qr_data = {
        "fan_id": fan_id,
        "resource_id": resource_id,
        "role": role,
        "timestamp": datetime.now().isoformat(),
        "version": "2.0"  # For future compatibility
    }
    
    # Add booking context if provided
    if booking_data:
        qr_data.update(booking_data)
    
    # Encode as JSON string
    data_string = json.dumps(qr_data)
    
    qr = qrcode.QRCode(version=1, box_size=10, border=5)
    qr.add_data(data_string)
    qr.make(fit=True)
    
    img = qr.make_image(fill_color="black", back_color="white")
    
    buf = BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()

def check_operating_hours():
    """
    Checks if the stadium is currently open based on facility_map.json.
    Returns: (is_open: bool, message: str)
    """
    try:
        data = load_facility_data()
        hours = data['stadium_metadata']['operating_hours']
        open_time = hours['open']
        close_time = hours['close']
        
        # Simulating "Now" as 2 PM for demo purposes unless overridden
        # In production use: current_hour = datetime.datetime.now().hour
        import datetime
        current_hour = datetime.datetime.now().hour
        
        if open_time <= current_hour < close_time:
            return True, f"Stadium is OPEN ({open_time}:00 - {close_time}:00)"
        else:
            return False, f"Stadium is CLOSED. Operating hours are {open_time}:00 to {close_time}:00."
    except:
        return True, "Operating hours unavailable. Assuming OPEN."

def load_facility_data():
    """Loads facility map data from JSON with safety fallbacks."""
    if not os.path.exists(FACILITY_MAP_PATH):
        return {}
    try:
        with open(FACILITY_MAP_PATH, 'r', encoding='utf-8') as f:
            return json.load(f)
    except Exception:
        return {}

def get_technical_specs():
    """
    DEPRECATED: Legacy function for backward compatibility.
    Use rag_search() for real PDF retrieval.
    """
    data = load_facility_data()
    constraints = data.get('technical_constraints', {})
    
    return {
        "first_aid_room_size": f"${constraints.get('first_aid_room_size_m', '2.0m x 1.6m')}$",
        "main_hall_height_requirement": f"Main Indoor Hall requires a clear height of {constraints.get('main_hall_clear_height_m', 9)}m.",
        "technical_terms": ["Gate", "Vip Lounge", "First Aid", "Entrance", "Exit", "Court", "Hall", "Juice Bar"]
    }

def rag_search(query: str, k: int = 3):
    """
    Real PDF RAG Search: Semantic search across knowledge base PDFs
    
    Args:
        query: User's question (e.g., "What is the minimum hall height?")
        k: Number of relevant chunks to retrieve
    
    Returns:
        dict with 'answer' (synthesized) and 'sources' (citations)
    """
    try:
        from langchain_community.embeddings import HuggingFaceEmbeddings
        from langchain_community.vectorstores import FAISS
        
        VECTOR_STORE_PATH = os.path.join(BASE_DIR, "vectorstore", "faiss_index")
        
        # Check if vector store exists
        if not os.path.exists(VECTOR_STORE_PATH):
            return {
                "answer": "⚠️ Knowledge base not initialized. Run 'python ingest_pdfs.py' first.",
                "sources": []
            }
        
        # Load vector store
        embeddings = HuggingFaceEmbeddings(
            model_name="sentence-transformers/all-MiniLM-L6-v2",
            model_kwargs={'device': 'cpu'}
        )
        vectorstore = FAISS.load_local(
            VECTOR_STORE_PATH, 
            embeddings,
            allow_dangerous_deserialization=True  # Required for FAISS
        )
        
        # Semantic search
        results = vectorstore.similarity_search(query, k=k)
        
        if not results:
            return {
                "answer": "I couldn't find relevant information in the knowledge base.",
                "sources": []
            }
        
        # Build context from chunks
        context = "\n\n".join([doc.page_content for doc in results])
        
        # Extract sources with page numbers
        sources = []
        for doc in results:
            source_file = os.path.basename(doc.metadata.get('source', 'Unknown'))
            page_num = doc.metadata.get('page', 'N/A')
            sources.append(f"{source_file} (Page {page_num})")
        
        return {
            "context": context,
            "sources": list(set(sources)),  # Remove duplicates
            "chunks": results  # Raw results for advanced processing
        }
        
    except ImportError:
        return {
            "answer": "⚠️ RAG dependencies not installed. Run 'pip install -r requirements.txt'",
            "sources": []
        }
    except Exception as e:
        return {
            "answer": f"⚠️ RAG search failed: {str(e)}",
            "sources": []
        }


def verify_grounding(ai_response, facility_data):
    """
    Strict validation layer to override LLM hallucinations.
    Matches response text against SAI/GIZ technical constraints.
    """
    constraints = facility_data.get('technical_constraints', {})
    
    # 1. Validation for First Aid Room Standard Size
    if any(keyword in ai_response.lower() for keyword in ["first aid", "medical", "ආධාර", "உதவி"]):
        required_size = constraints.get('first_aid_room_size_m', '2.0m x 1.6m')
        # If model outputs numbers that don't match 2.0 and 1.6 exactly
        if "m" in ai_response and not ("2.0" in ai_response and "1.6" in ai_response):
            return False, f"The First Aid room size must be exactly {required_size}."

    # 2. Validation for Main Hall Height limit
    if any(keyword in ai_response.lower() for keyword in ["height", "clearance", "උස", "உயரம்"]):
        max_h = constraints.get('main_hall_clear_height_m', 9.0)
        found_heights = re.findall(r'(\d+)\.?\d*\s?m', ai_response)
        for h in found_heights:
            if float(h) > max_h:
                return False, f"The Main Hall clear height is limited to {max_h}m per SAI standards."
    
    return True, None

def get_safety_keywords():
    """Deterministic high-recall triggers for emergency routing."""
    return [
        "fire", "smoke", "gas", "leak", "explosion", "bleeding", 
        "unconscious", "fainted", "injury", "attack", "heart", 
        "panic", "collapse", "blood", "ගින්නක්", "තුවාල", 
        "සිහි නැති", "දුම", "தீ", "காயம்", "மயக்கம்", "புகை"
    ]

def normalize_input(text):
    """Handles informal user input variations (e.g., 'hiii' -> 'hi')."""
    return re.sub(r'(.)\1{2,}', r'\1', text.lower().strip())

BOOKINGS_PATH = os.path.join(BASE_DIR, "bookings.json")

def load_bookings():
    """Loads the persistent bookings matrix."""
    if not os.path.exists(BOOKINGS_PATH):
        return {}
    try:
        with open(BOOKINGS_PATH, 'r') as f:
            return json.load(f)
    except:
        return {}

def save_bookings(data):
    """Saves the bookings matrix."""
    with open(BOOKINGS_PATH, 'w') as f:
        json.dump(data, f, indent=2)

def get_slot_status(resource_id, hour, date=None):
    """
    Checks the status of a specific slot (08-22) for a given date.
    Returns: 'FREE', 'BOOKED', 'MAINTENANCE', or 'UNKNOWN'
    
    Args:
        resource_id: ID of the resource (e.g., "MH-VB-01")
        hour: Hour of the day (8-22)
        date: Date string in 'YYYY-MM-DD' format (defaults to today)
    """
    from datetime import datetime
    
    if date is None:
        date = datetime.now().strftime("%Y-%m-%d")
    
    data = load_bookings()
    inventory = data.get("inventory", {})
    
    if resource_id not in inventory:
        # Auto-initialize if missing
        inventory[resource_id] = {}
        data["inventory"] = inventory
        save_bookings(data)
    
    # Access date-specific slots
    resource_schedule = inventory.get(resource_id, {})
    date_slots = resource_schedule.get(date, {})
    slot_data = date_slots.get(str(hour), "FREE")
    
    # Handle both dictionary format (new) and string format (legacy)
    if isinstance(slot_data, dict):
        return slot_data.get("status", "FREE")
    else:
        return slot_data

def reserve_slot(resource_id, hour, fan_id):
    """
    Atomic-like reservation of a slot.
    Returns: (success: bool, message: str)
    """
    data = load_bookings()
    inventory = data.get("inventory", {})
    
    if resource_id not in inventory: inventory[resource_id] = {}
    
    current_status = inventory[resource_id].get(str(hour), "FREE")
    
    if current_status == "FREE":
        inventory[resource_id][str(hour)] = {"status": "BOOKED", "fan_id": fan_id}
        data["inventory"] = inventory
        save_bookings(data)
        return True, "Slot Reserved"
    elif current_status == "MAINTENANCE":
        return False, "Slot Unavailable (Maintenance)"
    else:
        return False, "Slot Already Booked"

def set_slot_maintenance(resource_id, hour, is_blocked):
    """Admin tool to block/unblock a slot."""
    data = load_bookings()
    inventory = data.get("inventory", {})
    if resource_id not in inventory: inventory[resource_id] = {}
    
    if is_blocked:
        inventory[resource_id][str(hour)] = "MAINTENANCE"
    else:
        # Only clear if it was maintenance? Or force clear?
        # Force clear for simplicity in this demo
        inventory[resource_id].pop(str(hour), None)
        
    data["inventory"] = inventory
    save_bookings(data)

def reserve_multi_slots(resource_id, start_hour, duration_hours, fan_id, date=None):
    """
    Reserves multiple consecutive time slots for a specific date.
    Returns: (success: bool, message: str, booked_hours: list)
    
    Args:
        resource_id: ID of the resource
        start_hour: Starting hour (8-22)
        duration_hours: Number of consecutive hours
        fan_id: Fan/user ID
        date: Date string in 'YYYY-MM-DD' format (defaults to today)
    """
    from datetime import datetime
    
    if date is None:
        date = datetime.now().strftime("%Y-%m-%d")
    
    data = load_bookings()
    inventory = data.get("inventory", {})
    
    if resource_id not in inventory:
        inventory[resource_id] = {}
    
    # Ensure date entry exists
    if date not in inventory[resource_id]:
        inventory[resource_id][date] = {}
    
    # Validate all slots are free
    end_hour = start_hour + duration_hours
    unavailable = []
    
    for h in range(start_hour, end_hour):
        slot_data = inventory[resource_id][date].get(str(h), "FREE")
        # Handle both dict and string formats
        if isinstance(slot_data, dict):
            if slot_data.get("status") != "FREE":
                unavailable.append(f"{h}:00")
        elif slot_data != "FREE":
            unavailable.append(f"{h}:00")
    
    if unavailable:
        return False, f"Slots unavailable: {', '.join(unavailable)}", []
    
    # Reserve all slots atomically
    booked_hours = []
    for h in range(start_hour, end_hour):
        inventory[resource_id][date][str(h)] = {"status": "BOOKED", "fan_id": fan_id}
        booked_hours.append(h)
    
    data["inventory"] = inventory
    save_bookings(data)
    
    return True, f"Reserved {duration_hours} hours successfully", booked_hours
