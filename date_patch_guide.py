"""
Patch script to add date-aware booking to agent_graph.py

Run this to manually apply the changes if needed.
"""

# Lines to add at the start of the date/time parsing section (around line 442-443):

date_parsing_imports = """
    # Parse time and duration from query
    import re
    from datetime import datetime
    from date_utils import parse_booking_date, has_date_keyword
"""

date_parsing_logic = """
    # Get persisted booking parameters
    selected_date = state.get("booking_date", None)
    selected_hour = state.get("booking_start_hour", None) 
    duration_hours = state.get("booking_duration", None)
    
    # DATE PARSING
    if has_date_keyword(query) and not selected_date:
        date_str, date_display, error = parse_booking_date(query)
        if error:
            return {"messages": [AIMessage(content=f"📅 {error}\\n\\nPlease specify like:\\n- 'January 24'\\n- 'tomorrow'\\n- 'next Friday'\\n- '24th'")]}
        selected_date = date_str
    
    # Default to today if no date
    if not selected_date:
        selected_date = datetime.now().strftime("%Y-%m-%d")
    
    date_obj = datetime.strptime(selected_date, "%Y-%m-%d")
    date_display = date_obj.strftime("%A, %B %d, %Y")
"""

time_parsing_improved = """
    # TIME PARSING - improved to avoid matching date numbers
    # Only match if 'am/pm' OR colon present
    time_match = None
    if not selected_hour:
        if "am" in query_lower or "pm" in query_lower:
            time_match = re.search(r'(\\d{1,2})(?::00)?\\s*(am|pm)', query_lower)
        elif ':' in query:
            time_match = re.search(r'(\\d{1,2}):(\\d{2})', query)
        
        if time_match:
            raw_num = int(time_match.group(1))
            if "pm" in query_lower and raw_num < 12:
                raw_num += 12
            elif "am" in query_lower and raw_num == 12:
                raw_num = 0
            selected_hour = raw_num
"""

# Update calls to get_slot_status (add date parameter):
# OLD: get_slot_status(selected_resource_id, h)
# NEW: get_slot_status(selected_resource_id, h, selected_date)

# Update calls to reserve_multi_slots (add date parameter):
# OLD: reserve_multi_slots(selected_resource_id, selected_hour, duration_hours, new_fan_id)
# NEW: reserve_multi_slots(selected_resource_id, selected_hour, duration_hours, new_fan_id, selected_date)

# Update availability display to show date:
# Change: f"""**Availability for {res_name}**
# To include selected_date info

print("Date parsing code ready. Apply manually to agent_graph.py around line 442-455")
