"""
Admin utilities for managing stadium match schedule
"""
import json
from pathlib import Path

FACILITY_FILE = Path("facility_map.json")


def load_facility_data():
    """Load facility data from JSON file"""
    with open(FACILITY_FILE, 'r', encoding='utf-8') as f:
        return json.load(f)


def save_facility_data(data):
    """Save facility data to JSON file"""
    with open(FACILITY_FILE, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=2, ensure_ascii=False)


def get_all_matches():
    """Get all matches from the schedule"""
    data = load_facility_data()
    return data.get('stadium_metadata', {}).get('match_schedule', [])


def add_match(match_data):
    """
    Add a new match to the schedule.
    
    Args:
        match_data (dict): Match information with keys:
            - id: Unique identifier (e.g., "match_d")
            - name: Display name (e.g., "Finals - Volleyball Tournament")
            - time: Time string (e.g., "18:00" or "15:00 (Sunday)")
            - capacity: Total seats
            - prices: Dict with VIP and General prices
            - booked: Number of seats already booked (default 0)
    
    Returns:
        bool: True if successful, False if match ID already exists
    """
    data = load_facility_data()
    matches = data['stadium_metadata']['match_schedule']
    
    # Check if match ID already exists
    if any(m['id'] == match_data['id'] for m in matches):
        return False
    
    # Add default values if not provided
    if 'booked' not in match_data:
        match_data['booked'] = 0
    
    matches.append(match_data)
    save_facility_data(data)
    return True


def update_match(match_id, updated_data):
    """
    Update an existing match.
    
    Args:
        match_id (str): ID of the match to update
        updated_data (dict): Fields to update
    
    Returns:
        bool: True if successful, False if match not found
    """
    data = load_facility_data()
    matches = data['stadium_metadata']['match_schedule']
    
    for i, match in enumerate(matches):
        if match['id'] == match_id:
            # Update only provided fields
            matches[i].update(updated_data)
            save_facility_data(data)
            return True
    
    return False


def delete_match(match_id):
    """
    Delete a match from the schedule.
    
    Args:
        match_id (str): ID of the match to delete
    
    Returns:
        bool: True if successful, False if match not found
    """
    data = load_facility_data()
    matches = data['stadium_metadata']['match_schedule']
    
    initial_count = len(matches)
    matches = [m for m in matches if m['id'] != match_id]
    
    if len(matches) < initial_count:
        data['stadium_metadata']['match_schedule'] = matches
        save_facility_data(data)
        return True
    
    return False


def get_match_by_id(match_id):
    """Get a specific match by ID"""
    matches = get_all_matches()
    return next((m for m in matches if m['id'] == match_id), None)


def generate_match_id():
    """Generate a unique match ID"""
    matches = get_all_matches()
    existing_ids = [m['id'] for m in matches]
    
    # Find the next available match_X id
    counter = 1
    while f"match_{chr(96 + counter)}" in existing_ids:
        counter += 1
    
    return f"match_{chr(96 + counter)}"
