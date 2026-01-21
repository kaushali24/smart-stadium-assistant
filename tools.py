from utils import load_facility_data

def report_safety_issue(issue_description: str, location: str):
    """
    Simulates sending a safety report email.
    Recipients are determined based on the location in facility_map.json.
    """
    data = load_facility_data()
    access_points = data.get("safety_navigation", {}).get("access_points", {})
    
    # improved matching logic
    recipient_email = "safety.general@stadium.lk" # Default
    location_lower = location.lower()
    
    for key, point in access_points.items():
        if point["name"].lower() in location_lower or key in location_lower:
             recipient_email = point["staff_email"]
             break
             
    # Fallback/Additional logic if specific location isn't a direct match but mentioned
    if "entrance 1" in location_lower or "main" in location_lower:
         recipient_email = access_points.get("entrance_1", {}).get("staff_email", recipient_email)
    elif "entrance 2" in location_lower or "medical" in location_lower:
         recipient_email = access_points.get("entrance_2", {}).get("staff_email", recipient_email)
    elif "entrance 3" in location_lower or "service" in location_lower:
         recipient_email = access_points.get("entrance_3", {}).get("staff_email", recipient_email)

    cc_email = "facility.manager@stadium.lk"
    
    print(f"--- SAFETY ALERT ---\nTo: {recipient_email}\nCC: {cc_email}\nSubject: Safety Issue at {location}\nBody: {issue_description}\n--------------------")
    return f"Safety issue reported to {recipient_email} (CC: {cc_email})."
