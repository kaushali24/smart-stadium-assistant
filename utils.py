import json
import os
import re
import qrcode
from io import BytesIO

# This finds the directory where THIS file (utils.py) is located
BASE_DIR = os.path.dirname(os.path.abspath(__file__))

# Dynamic path ensures portability for the lecturer's machine
FACILITY_MAP_PATH = os.path.join(BASE_DIR, "facility_map.json")

def generate_ticket_qr(fan_id, resource_id, role):
    """
    Generates a QR code image for the given fan ID and role.
    """
    # Create the data payload for the handshake
    data = f"ID:{fan_id}|RES:{resource_id}|ROLE:{role}"
    
    qr = qrcode.QRCode(version=1, box_size=10, border=5)
    qr.add_data(data)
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
    Retrieves grounded data from the SAI/GIZ JSON mapping.
    This replaces simulated data with the single source of truth.
    """
    data = load_facility_data()
    constraints = data.get('technical_constraints', {})
    
    return {
        "first_aid_room_size": f"${constraints.get('first_aid_room_size_m', '2.0m x 1.6m')}$",
        "main_hall_height_requirement": f"Main Indoor Hall requires a clear height of {constraints.get('main_hall_clear_height_m', 9)}m.",
        "technical_terms": ["Gate", "Vip Lounge", "First Aid", "Entrance", "Exit", "Court", "Hall", "Juice Bar"]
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